#!/usr/bin/env python3
"""Partial MG-30 firmware update: send only the 4 KB sectors that differ between the build ON THE UNIT (base) and the
target build, using the official updater's transport (tools/mg30_flash.py, handshake + 9 reports per 540-B record).

Record layout `[STATIC]` (both images, 2026-12-20): rec 0 = type-1 header (identical in every build so far, incl. the two
unexplained u32 -> not a content checksum: patched builds booted), recs 1..30392 = type 3 (slave stream), then type 4
(master stream); hdr[12:16] BE = chunk index (512 B), the LAST chunk of each stream has index 0xFFFFFFFF.
Partial stream = rec 0 + every record of each changed 4 KB sector (chunk index // 8), in file order. Whole sectors, so it
is correct whether the bootloader erases on the sector's first chunk or on any write into it.

UNVERIFIED (B7, bootloader not analysed): whether the bootloader places a chunk by its index or sequentially (a running
pointer; the 0xFFFFFFFF last chunk hints at that). Sequential placement => a partial update writes data to the WRONG
addresses -> app broken -> recover with a full DFU flash (tools/mg30_flash.py). Hence --live also needs --accept-b7-risk.

  mg30_partial.py check BASE                    unit in NORMAL mode: firmware CRC over USB must be BASE's -> token (15 min)
  mg30_partial.py BASE TARGET                   dry run: changed sectors, records to send, estimated time
  mg30_partial.py BASE TARGET --live --yes --accept-b7-risk     (owner; unit in DFU, not attached to the VM)
BASE/TARGET = 'official' or a work/fw_patched/<BUILD> with a passing regress (same rule as mg30_flash.py)."""
import sys, os, struct, json, time, re, subprocess, hashlib, signal
sys.path.insert(0, os.path.dirname(__file__))
import mg30_flash as F

TOKEN = F.LOG + 'partial_base.json'
TOKEN_MAX_AGE = 15 * 60
SECTOR_CHUNKS = 8                                   # 8 x 512 B = 4 KB (device stalls ~137 ms per 4 KB [HW])
OFFICIAL_CRC = 'EC776A69'                           # op 70 R page 28 on stock V1.0.5 [HW] 2026-12-17


def idx(r): return struct.unpack_from('>I', r, 12)[0]


def expected_crc(label):
    if label == 'official': return OFFICIAL_CRC
    d = open(os.path.join(F.ROOT, 'work/fw_patched', label, 'DIFF.txt')).read()
    m = re.search(r'-> new ([0-9A-Fa-f]{8})', d)
    if not m: F.die('no CRC in work/fw_patched/%s/DIFF.txt' % label)
    return m.group(1).upper()


def resolve_base(base):
    """base = the image ON the unit (proven by the CRC check), so no regress requirement; still a known image."""
    if base == 'official': return F.resolve(base)
    import glob
    bins = glob.glob(os.path.join(F.ROOT, 'work/fw_patched', base, 'MG-30_EN_GEN2_V1.0.5_*.bin'))
    if len(bins) != 1: F.die('no image for base %s' % base)
    return bins[0], base


def check(base):
    resolve_base(base)
    out = subprocess.run([sys.executable, os.path.join(F.ROOT, 'tools/dev.py'), 'status'], capture_output=True, text=True).stdout
    m = re.search(r'firmware CRC ([0-9A-Fa-f]{8})', out)
    if not m: F.die('could not read the firmware CRC (unit in normal mode, on USB?)\n' + out[-400:])
    crc, want = m.group(1).upper(), expected_crc(base)
    if crc != want: F.die('unit runs CRC %s, base %s expects %s -> not the base build' % (crc, base, want))
    os.makedirs(F.LOG, exist_ok=True)
    json.dump({'base': base, 'crc': crc, 't': time.time()}, open(TOKEN, 'w'))
    print('base check OK: unit runs %s (CRC %s). Token valid %d min: enter DFU and run the partial update.' % (base, crc, TOKEN_MAX_AGE // 60))


def plan(base, target):
    pb, lb = resolve_base(base); pt, lt = F.resolve(target)
    _, A, _ = F.parse(pb); _, B, wait = F.parse(pt)
    if len(A) != len(B): F.die('record counts differ (%d vs %d): stream layout changed, use a full flash' % (len(A), len(B)))
    for i, (a, b) in enumerate(zip(A, B)):
        if a[:0x1c] != b[:0x1c]: F.die('record %d header differs: layout changed, use a full flash' % i)
    if A[0] != B[0]: F.die('type-1 header record differs: use a full flash')
    changed = [i for i in range(len(A)) if A[i] != B[i]]
    if not changed: F.die('base and target are identical: nothing to send')
    # map (type, sector) -> record numbers; the 0xFFFFFFFF last chunk belongs to the sector after its predecessor
    sec_of = {}
    for i, r in enumerate(B):
        t = r[3]
        if t == 1: continue
        k = idx(r)
        if k == 0xFFFFFFFF: k = idx(B[i - 1]) + 1
        sec_of[i] = (t, k // SECTOR_CHUNKS)
    want = {sec_of[i] for i in changed}
    send = [0] + [i for i in range(1, len(B)) if sec_of[i] in want]
    lastchunks = [i for i in send if i and idx(B[i]) == 0xFFFFFFFF]
    return B, send, sorted(want), changed, lastchunks, wait, (lb, lt)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if len(a) == 2 and a[0] == 'check': check(a[1]); return
    if len(a) != 2: print(__doc__); sys.exit(1)
    base, target = a
    B, send, secs, changed, lastchunks, wait, (lb, lt) = plan(base, target)
    types = sorted({t for t, _ in secs})
    est = len(secs) * 0.137 + len(send) * F.NPART * 0.0011
    print('%s -> %s: %d changed records in %d x 4 KB sectors (stream types %s); send %d of %d records (%d reports), est. ~%.0f s' % (
        lb, lt, len(changed), len(secs), types, len(send), len(B), len(send) * F.NPART, est))
    print('  sectors:', ', '.join('t%d:%#x' % (t, s * 4096) for t, s in secs[:12]) + (' ...' if len(secs) > 12 else ''))
    if lastchunks: print('  includes a stream\'s LAST chunk (index 0xFFFFFFFF) at record(s) %s' % lastchunks)
    if '--live' not in sys.argv:
        print('DRY RUN (nothing sent). Live (owner): 1) unit in normal mode: %s check %s\n'
              '  2) DFU (UP+DOWN at power-on), not attached to the VM  3) %s %s %s --live --yes --accept-b7-risk\n'
              '  If the unit does not boot afterwards: full flash with tools/mg30_flash.py %s (DFU stays available).' % (
                  __file__, base, __file__, base, target, target)); return
    if '--yes' not in sys.argv or '--accept-b7-risk' not in sys.argv: F.die('--live needs --yes and --accept-b7-risk')
    try: tok = json.load(open(TOKEN))
    except (OSError, ValueError): F.die('no base check token: run "%s check %s" with the unit in normal mode first' % (__file__, base))
    if tok.get('base') != base or time.time() - tok.get('t', 0) > TOKEN_MAX_AGE:
        F.die('base check token is for %s, %.0f min old: re-run the check' % (tok.get('base'), (time.time() - tok.get('t', 0)) / 60))
    node, desc = F.find_hidraw()
    if not node: F.die('no hidraw for 9527:c157 (unit not in DFU, or attached to the VM)')
    F.check_descriptor(desc)
    os.makedirs(F.LOG, exist_ok=True)
    logf = open(F.LOG + 'partial_%s_to_%s_%s.log' % (base, target, time.strftime('%Y%m%d_%H%M%S')), 'w')
    logf.write('partial %s -> %s, records %s\n' % (base, target, send))
    F.handshake(node); time.sleep(2.0)
    signal.signal(signal.SIGINT, signal.SIG_IGN)       # seconds long: no abort mid-transfer
    fd = F.hid_open(node); t0 = time.time()
    try:
        for n, i in enumerate(send):
            for rep in F.reports(B[i]): F.write_report(fd, rep)
    finally:
        os.close(fd)
    if wait: time.sleep(wait)
    os.remove(TOKEN)                                   # base on the unit is no longer `base`
    msg = 'DONE: %d records in %.1f s. Power-cycle normally, then: tools/dev.py postflash %s' % (len(send), time.time() - t0, target)
    print(msg); logf.write(msg + '\n'); logf.close()


if __name__ == '__main__':
    main()
