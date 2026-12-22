#!/usr/bin/env python3
"""Native Linux MG-30 firmware flasher (replaces the Windows VM + NUX Device Updater). Sends the update file EXACTLY as the
official updater does `[HW]` (usbmon capture 2026-12-20, captures/dfu_core6_timing_20261220.pcapng, notes/firmware.md):
  1. open the DFU HID device 9527:c157, OUT report 0x56 + 63 x 00, IN reply 00 00 00 "20200322" (bootloader id)
  2. close, reopen, ~2 s pause
  3. every 540-B BINA record, in file order, unchanged, as 9 OUT reports of 64 B: 01 <part 0..8> 00 00 <60 data bytes>
     (hidraw: 65-B writes, leading report id 0). No acks; the device stalls ~137 ms per 4 KB (sector erase) = normal.
Full image only (no partial update). DRY-RUN by default. The owner runs --live (CLAUDE.md: Claude never flashes).

  mg30_flash.py BUILD|FILE                         dry run: validate image, build the report stream, print summary
  mg30_flash.py BUILD|FILE --verify-pcap P.pcapng  dry run + compare against an official-updater capture (handshake + records)
  mg30_flash.py BUILD|FILE --live --yes            flash (unit in DFU: UP+DOWN at power-on; NOT passed through to the VM)
BUILD = a work/fw_patched/<BUILD> dir with a passing regress (REGRESS_OK sha256 match), or 'official' = stock V1.0.5."""
import sys, os, struct, hashlib, glob, time, signal, select, subprocess

import scissors_env as ENV
ROOT = ENV.USER
VID, PID = 0x9527, 0xC157
OFFICIAL = ROOT + '/work/fw_1.0.5/NUX_MG30_Firmware_EN_Gen2_V1.0.5_Windows/MG-30_EN_GEN2_V1.0.5.bin'
OFFICIAL_SHA = 'f66bf97e02c575d726f08a9b65e02de1266517696cc2d01cb1413e72f4ff9a62'
HANDSHAKE = bytes([0x56]) + bytes(63)
BOOT_ID = b'20200322'
REC = 540; PART = 60; NPART = 9
LOG = ROOT + '/work/flash/'


def die(msg): sys.exit('ABORT: ' + msg)


def trusted_sums():
    """sha256 of every published release image: release/*/SHA256SUMS (next to this tool or in the repo) -> {name: sha}."""
    here = os.path.dirname(os.path.abspath(__file__)); out = {}
    for base in (os.path.join(here, '..'), here, ROOT, ENV.DATA):
        for f in glob.glob(os.path.join(base, 'release', '*', 'SHA256SUMS')):
            for line in open(f):
                if len(line.split()) == 2: out[line.split()[1]] = line.split()[0]
    return out


def resolve(arg):
    """-> (path, label); only the official image or a regress-verified patched build."""
    if arg == 'official':
        p = OFFICIAL
        if hashlib.sha256(open(p, 'rb').read()).hexdigest() != OFFICIAL_SHA: die('official image sha256 mismatch')
        return p, 'official V1.0.5'
    if os.path.isfile(arg):                      # any file: trusted if its sha256 is published in a release (or official)
        sha = hashlib.sha256(open(arg, 'rb').read()).hexdigest()
        if sha == OFFICIAL_SHA: return arg, 'official V1.0.5'
        for name, s in trusted_sums().items():
            if s == sha: return arg, 'release %s' % name
        if not os.path.exists(os.path.join(os.path.dirname(os.path.abspath(arg)), 'REGRESS_OK')):
            die('%s: sha256 %s is not a published Scissors release image (release/*/SHA256SUMS) — refusing' % (arg, sha[:16]))
    bd = arg if os.path.isdir(arg) else os.path.join(ROOT, 'work/fw_patched', arg)
    if os.path.isfile(arg):
        bd = os.path.dirname(os.path.abspath(arg))
    bins = glob.glob(os.path.join(bd, 'MG-30_EN_GEN2_V1.0.5_*.bin'))
    if len(bins) != 1: die('no single MG-30_EN_GEN2_V1.0.5_*.bin in %s' % bd)
    p = bins[0]; sha = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    ok = os.path.join(bd, 'REGRESS_OK')
    if not os.path.exists(ok) or open(ok).read().strip() != sha:
        die('%s: no passing regress for this exact image (run tools/dev.py regress %s)' % (p, os.path.basename(bd)))
    return p, os.path.basename(bd)


def parse(path):
    f = open(path, 'rb').read()
    if f[:7] != b'NUX DFU': die('bad magic')
    if struct.unpack_from('<I', f, 8)[0] != len(f): die('length field != file size')
    vid, pid = struct.unpack_from('<HH', f, 0x10)
    if (vid, pid) != (VID, PID): die('header VID/PID %04x:%04x != %04x:%04x' % (vid, pid, VID, PID))
    if not f[0x14:0x34].startswith(b'NUX MG-30 DFU'): die('header product name is not NUX MG-30 DFU')
    toc, o = {}, 0x224
    while any(f[o:o + 4]):
        tag = f[o:o + 4].decode(); ln, off = struct.unpack_from('<II', f, o + 4); toc[tag] = (off, ln); o += 12
    boff, blen = toc['BINA']
    if blen % REC: die('BINA length not a multiple of 540')
    extr = toc.get('EXTR')
    wait = struct.unpack_from('<I', f, extr[0])[0] if extr else 0
    recs = [f[boff + i * REC:boff + (i + 1) * REC] for i in range(blen // REC)]
    return f, recs, wait


def reports(rec):
    return [bytes([1, k, 0, 0]) + rec[k * PART:(k + 1) * PART] for k in range(NPART)]


def verify_pcap(pcap, recs):
    """compare the official updater's OUT reports (first device that sent the 0x56 handshake) with our stream."""
    out = subprocess.run(['tshark', '-r', pcap, '-Y', 'usb.endpoint_address==0x02 && usb.urb_type==83 && usb.data_len==64',
                          '-T', 'fields', '-e', 'usb.bus_id', '-e', 'usb.device_address', '-e', 'usb.capdata'],
                         capture_output=True, text=True).stdout.split('\n')
    rows = [l.split('\t') for l in out if l.count('\t') == 2]
    hs = [r for r in rows if r[2].startswith('56')]
    if not hs: die('no 0x56 handshake in the capture')
    dev = (hs[0][0], hs[0][1]); got = [bytes.fromhex(r[2]) for r in rows if (r[0], r[1]) == dev]
    if got[0] != HANDSHAKE: die('handshake differs: %s' % got[0][:8].hex())
    want = [r for rec in recs for r in reports(rec)]
    n = len(got) - 1; same = got[1:] == want[:n]
    print('verify-pcap: device %s/%s, handshake identical, %d data reports (%d full records) %s' % (
        dev[0], dev[1], n, n // NPART, 'IDENTICAL to our stream' if same else 'DIFFER'))
    if not same:
        k = next(i for i in range(n) if got[1 + i] != want[i]); die('first difference at report %d' % k)


def find_hidraw():
    for d in sorted(glob.glob('/sys/class/hidraw/hidraw*')):
        ue = open(d + '/device/uevent').read()
        if 'HID_ID=0003:%08X:%08X' % (VID, PID) in ue.upper():
            desc = open(d + '/device/report_descriptor', 'rb').read()
            return '/dev/' + os.path.basename(d), desc
    return None, None


def check_descriptor(desc):
    """no Report ID items (0x85) -> hidraw write = 00 + 64 B, as on the wire."""
    i = 0
    while i < len(desc):
        b = desc[i]
        if b == 0xFE: i += 3 + desc[i + 1]; continue           # long item
        size = (0, 1, 2, 4)[b & 3]
        if b & 0xFC == 0x84: die('HID descriptor uses report IDs -> layout unverified, not flashing')
        i += 1 + size


def hid_open(node):
    return os.open(node, os.O_RDWR)


def write_report(fd, rep, tries=5):
    for t in range(tries):                                   # the updater retries 5x per report
        try:
            if os.write(fd, b'\x00' + rep) == 65: return
        except OSError as e:
            err = e; time.sleep(0.05)
    die('write failed after %d tries: %s' % (tries, err))


def handshake(node):
    fd = hid_open(node)
    try:
        while select.select([fd], [], [], 0)[0]: os.read(fd, 64)    # flush (as the updater does)
        write_report(fd, HANDSHAKE)
        if not select.select([fd], [], [], 2.0)[0]: die('no handshake reply within 2 s')
        r = os.read(fd, 64)
        if r[3:3 + len(BOOT_ID)] != BOOT_ID: die('unexpected bootloader reply %r (expected %r)' % (r[:16], BOOT_ID))
        print('handshake ok: bootloader %s' % BOOT_ID.decode())
    finally:
        os.close(fd)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if not a: print(__doc__); sys.exit(1)
    path, label = resolve(a[0])
    f, recs, wait = parse(path)
    nrep = len(recs) * NPART
    print('%s: %s\n  sha256 %s  %d B, %d records -> %d reports, EXTR wait %d s, est. ~%d min (device erase-bound)' % (
        label, path, hashlib.sha256(f).hexdigest()[:16], len(f), len(recs), nrep, wait, round(len(recs) * REC / 4096 * 0.137 / 60 + nrep * 0.0003 / 60)))
    if '--verify-pcap' in sys.argv:
        verify_pcap(sys.argv[sys.argv.index('--verify-pcap') + 1], recs)
    if '--live' not in sys.argv:
        print('DRY RUN (nothing sent). Flash: unit in DFU (UP+DOWN at power-on), NOT attached to the VM, then:\n'
              '  ! %s %s %s --live --yes' % (sys.executable, os.path.abspath(__file__), a[0])); return
    if '--yes' not in sys.argv: die('--live needs --yes')
    node, desc = find_hidraw()
    if not node: die('no hidraw for %04x:%04x (unit not in DFU, or passed through to the VM: device_del mg30dfu)' % (VID, PID))
    check_descriptor(desc)
    os.makedirs(LOG, exist_ok=True); logf = open(LOG + 'flash_%s_%s.log' % (label.replace(' ', '_'), time.strftime('%Y%m%d_%H%M%S')), 'w')
    logf.write('%s %s %s\n' % (label, path, hashlib.sha256(f).hexdigest()))
    handshake(node)
    time.sleep(2.0)                                          # the updater reopens ~2 s later
    stop = {'t': 0}
    def sigint(s, fr):
        now = time.time()
        if now - stop['t'] < 3: logf.write('ABORTED by user\n'); logf.close(); die('aborted mid-transfer: image incomplete -> DFU + full reflash needed')
        stop['t'] = now; print('\n!! Ctrl-C again within 3 s to abort (leaves a half-written image)', flush=True)
    signal.signal(signal.SIGINT, sigint)
    fd = hid_open(node); t0 = time.time()
    try:
        for i, rec in enumerate(recs):
            for rep in reports(rec): write_report(fd, rep)
            if i % 2000 == 0 or i == len(recs) - 1:
                el = time.time() - t0; eta = el / (i + 1) * (len(recs) - i - 1)
                msg = 'record %6d/%d  %5.1f %%  elapsed %4.0f s  ETA %4.0f s' % (i + 1, len(recs), 100 * (i + 1) / len(recs), el, eta)
                print(msg, flush=True); logf.write(msg + '\n'); logf.flush()
    finally:
        os.close(fd)
    if wait: time.sleep(wait)
    msg = 'DONE: %d records in %.0f s. Power-cycle the unit normally, then: tools/dev.py postflash %s' % (len(recs), time.time() - t0, a[0])
    print(msg); logf.write(msg + '\n'); logf.close()


if __name__ == '__main__':
    main()
