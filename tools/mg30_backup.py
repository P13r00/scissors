#!/usr/bin/env python3
"""Linux-native MG-30 preset backup -> QuickTone-compatible .mg30patch (128 × 9902-B records), and restore files.
DRY-RUN builders only; sending is done with tools/mg30_send.py (--live).

Backup (2 phases, like QuickTone's connect):
  1. mg30_sysex.py build-dump D1.syx ; mg30_send.py D1.syx --live --log L1.jsonl     (09 headers + 0b chunks + globals)
  2. mg30_backup.py ir-requests L1.jsonl D2.syx ; mg30_send.py D2.syx --live --log L2.jsonl  (0x10/0x11 for IR slots)
  3. mg30_backup.py assemble OUT.mg30patch L1.jsonl L2.jsonl
Restore: mg30_backup.py build-restore ALL.mg30patch OUT.syx [slots,..]  (persistent writes; same msgs as QuickTone import)
Check:  mg30_backup.py selftest   (rebuild all 128 records from capture a_connect, compare with QuickTone's AllPatch export)
"""
import sys, json, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from mg30_sysex import HDR, REC, CHUNK, OFF_IRFLAG, OFF_IR, OFF_TAIL, unpack, msg

OFF_WAV = 0x1d2      # 44-B WAV header written by QuickTone when the IR flag is set (constant, not read from the unit)
WAV = bytes.fromhex('524946462418000057415645666d7420100000000100010080bb000080320200030018006461746100180000')  # 24-bit mono 48k, 0x1800 data


def replies(logs):
    for p in logs:
        for l in open(p):
            j = json.loads(l)
            if j['dir'] == 'in' and j['msg'].startswith('f0435870'):
                yield bytes.fromhex(j['msg'])


def addr_slot_off(a, unit):
    """inverse of mg30_sysex.addr7: 6-B address -> (slot, byte offset)"""
    v = a[0] << 7 | a[1]
    u = a[5] << 9 | a[3] << 7 | a[4]
    return v // 2, u * unit


def assemble(logs):
    hdr, chunks, ir, tail = {}, {}, {}, {}
    for m in replies(logs):
        op, mode = m[4], m[5]
        if mode != 2: continue
        if op == 0x09:
            hdr[m[6]] = unpack(m[7:-1])[:36]
        elif op == 0x0B:
            chunks[(m[6], m[7])] = unpack(m[8:-1])[:CHUNK]
        elif op in (0x10, 0x11):
            s, off = addr_slot_off(m[6:12], 2 if op == 0x10 else 1)
            (ir if op == 0x10 else tail).setdefault(s, {})[off] = unpack(m[12:-1])[:128]
    out, missing = [], []
    for s in range(128):
        r = bytearray(REC)
        r[0:4] = s.to_bytes(4, 'little')
        for ch in range(3):
            if (s, ch) in chunks: r[4 + ch * CHUNK:4 + (ch + 1) * CHUNK] = chunks[(s, ch)]
            else: missing.append((s, 'chunk%d' % ch))
        if s in hdr: r[OFF_IRFLAG:OFF_IRFLAG + 36] = hdr[s]
        else: missing.append((s, 'hdr'))
        flag = int.from_bytes(r[OFF_IRFLAG:OFF_IRFLAG + 4], 'little')
        if flag:
            r[OFF_WAV:OFF_WAV + 44] = WAV
            for off, b in ir.get(s, {}).items(): r[OFF_IR + off:OFF_IR + off + 128] = b
            for off, b in tail.get(s, {}).items():
                n = max(0, min(128, 1200 - off)); r[OFF_TAIL + off:OFF_TAIL + off + n] = b[:n]
            if len(ir.get(s, {})) != 64 or len(tail.get(s, {})) != 10: missing.append((s, 'ir/tail'))
        else:
            r[OFF_IRFLAG:OFF_IRFLAG + 36] = bytes(36)   # unit reports name '--------'; QuickTone exports zeros
        out.append(bytes(r))
    return out, missing


def ir_requests(log1):
    """0x10/0x11 read requests for every slot whose 09 header has the IR flag set (what QuickTone does)."""
    from mg30_sysex import addr7
    seq, slots = [], []
    for m in replies([log1]):
        if m[4] == 0x09 and m[5] == 2 and int.from_bytes(unpack(m[7:-1])[:4], 'little'):
            slots.append(m[6])
    for s in sorted(set(slots)):
        seq += [msg(0x10, 0, addr7(s, i * 128, 2) + b'\0\0') for i in range(64)]
        seq += [msg(0x11, 0, addr7(s, i * 128, 1) + b'\0\0') for i in range(10)]
    return seq, sorted(set(slots))


def full_backup(out=None, port=None):
    """Read all 128 presets (+ IRs) from the unit -> .mg30patch (QuickTone format). Same two phases as dev.py backup,
    in-process (works in the packaged program). -> (path, missing parts)."""
    import time, mg30_sysex as SX, mg30_send as MS, scissors_env as ENV
    d = ENV.ensure(os.path.join(ENV.WORK, 'backup_' + time.strftime('%Y%m%d_%H%M%S')))
    l1, l2 = os.path.join(d, 'L1.jsonl'), os.path.join(d, 'L2.jsonl')
    if not MS.send_messages(SX.dump_requests(), True, port, l1, label='backup 1/2 (presets)'): raise SystemExit('backup: unit stopped answering (phase 1)')
    seq, slots = ir_requests(l1)
    if seq and not MS.send_messages(seq, True, port, l2, label='backup 2/2 (user IRs %s)' % slots): raise SystemExit('backup: unit stopped answering (phase 2)')
    recs, miss = assemble([l1] + ([l2] if seq else []))
    out = out or os.path.join(ENV.ensure(ENV.BACKUPS), time.strftime('%Y%m%d_%H%M%S') + '_backup.mg30patch')
    open(out, 'wb').write(b''.join(recs))
    try:                                         # Scissors data per preset (extension tails) -> <name>.tails.bin (editor + restore)
        import mg30ed as E
        rx = E.replies(E.send(E.backup_msgs(), 'backup_tails', True, port), 1)
        img = E.backup_image(rx)
        if rx: open(out[:-len('.mg30patch')] + '.tails.bin', 'wb').write(img)
    except SystemExit:
        pass                                     # stock firmware: no tails to read
    return out, miss


def parse_presets(spec):
    """'all' | '1A,2B,5' (unit names or slot numbers 0..127) -> sorted slot list."""
    if not spec or spec == 'all': return list(range(128))
    out = set()
    for x in spec.replace(' ', '').split(','):
        x = x.upper()
        if x[-1:] in 'ABCD' and x[:-1].isdigit(): out.add((int(x[:-1]) - 1) * 4 + 'ABCD'.index(x[-1]))
        elif x.isdigit(): out.add(int(x))
        else: raise SystemExit('bad preset name %r (use e.g. 2B or all)' % x)
    if any(not 0 <= n < 128 for n in out): raise SystemExit('presets go from 1A to 32D')
    return sorted(out)


def restore(backup, presets='all', live=False, port=None):
    """Write presets (+ their user IRs, + Scissors data if <backup>.tails.bin exists) from a backup back to the unit.
    LIVE: 1. fresh safety backup  2. QuickTone-import messages per preset (stored writes)  3. Scissors tails + COMMIT
    4. read everything back and compare the restored presets. Dry run otherwise. -> True when the read-back matches."""
    from mg30_sysex import write_sequence
    import mg30_send as MS, scissors_env as ENV, time
    d = open(backup, 'rb').read()
    if len(d) != 128 * REC: raise SystemExit('%s is not a full MG-30 backup (128 presets)' % backup)
    slots = parse_presets(presets)
    name = lambda n: '%d%s' % (n // 4 + 1, 'ABCD'[n % 4])
    seq = []
    for n in slots: seq += write_sequence(d[n * REC:(n + 1) * REC], n)
    tf = backup[:-len('.mg30patch')] + '.tails.bin' if backup.endswith('.mg30patch') else None
    tmsgs, img = [], None
    if tf and os.path.exists(tf):
        import mg30ed as E
        img = bytearray(open(tf, 'rb').read())
        for n in range(128):
            if n not in slots: img[n * 3 * 0x72:(n + 1) * 3 * 0x72] = bytes(3 * 0x72)
        tmsgs = E.restore_msgs(bytes(img))
    nir = sum(1 for n in slots if int.from_bytes(d[n * REC + OFF_IRFLAG:n * REC + OFF_IRFLAG + 4], 'little'))
    print('restore %d preset(s) %s from %s: %d messages, %d with user IR%s' % (len(slots), ','.join(map(name, slots[:8])) + ('…' if len(slots) > 8 else ''),
          os.path.basename(backup), len(seq), nir, ', + Scissors data (%d messages)' % len(tmsgs) if tmsgs else ''))
    if not live:
        print('DRY RUN (nothing sent). Add --live --yes to write these presets into the MG-30.'); return True
    safety, miss = full_backup(port=port)
    print('safety backup of the current presets ->', safety)
    if not MS.send_messages(seq, True, port, os.path.join(ENV.ensure(ENV.WORK), 'restore_%s.jsonl' % time.strftime('%Y%m%d_%H%M%S')), label='restore'):
        raise SystemExit('restore stopped: the unit did not confirm a write (safety backup: %s)' % safety)
    if tmsgs:
        import mg30ed as E
        E.commit_guard([n for n in slots if any(img[(n * 3 + s_) * 0x72] == 0xE7 for s_ in range(3))], True)
        E.send(tmsgs, 'restore_tails', True, port)
    check, _ = full_backup(port=port)
    c = open(check, 'rb').read(); bad = []
    for n in slots:
        a_, b_ = d[n * REC:(n + 1) * REC], c[n * REC:(n + 1) * REC]
        same = a_[4:4 + 3 * CHUNK] == b_[4:4 + 3 * CHUNK]                     # the 3 scene chunks
        if int.from_bytes(a_[OFF_IRFLAG:OFF_IRFLAG + 4], 'little'):              # with a user IR: IR part too
            same = same and a_[OFF_IRFLAG:] == b_[OFF_IRFLAG:]
        if not same: bad.append(name(n))
    print('read-back:', 'all %d restored presets match the backup' % len(slots) if not bad else 'DIFFERENT: %s' % ','.join(bad))
    print('read-back backup ->', check)
    return not bad


def main():
    a = sys.argv[1:]
    if not a or a[0] == 'selftest':
        recs, miss = assemble([_REPO + '/work/p4/a_connect.jsonl'])
        ref = open(_REPO + '/backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch', 'rb').read()
        same = 0
        for s in range(128):
            b = ref[s * REC:(s + 1) * REC]
            if b == recs[s]: same += 1
            else:
                d = [i for i in range(REC) if b[i] != recs[s][i]]
                print('slot', s, 'diff bytes', len(d), 'first', [hex(x) for x in d[:6]])
        print('records identical to QuickTone AllPatch export: %d/128; missing parts: %d' % (same, len(miss)))
    elif a[0] == 'ir-requests':
        seq, slots = ir_requests(a[1]); open(a[2], 'wb').write(b''.join(seq))
        print(len(seq), 'requests for IR slots', slots, '->', a[2], '(NOT sent)')
    elif a[0] == 'restore':
        if len(a) < 2: sys.exit('usage: mg30_backup.py restore BACKUP.mg30patch [PRESETS: all | 1A,2B,...] [--live --yes]')
        ok = restore(a[1], next((x for x in a[2:] if not x.startswith('--')), 'all'), '--live' in a and '--yes' in a)
        sys.exit(0 if ok else 1)
    elif a[0] == 'full':
        out, miss = full_backup(a[1] if len(a) > 1 else None)
        print('backup ->', out, '| missing parts:', len(miss))
    elif a[0] == 'assemble':
        recs, miss = assemble(a[2:]); open(a[1], 'wb').write(b''.join(recs))
        print('wrote 128 records ->', a[1], '| missing:', miss[:10], '...' if len(miss) > 10 else '')
    elif a[0] == 'build-restore':
        # all records of a .mg30patch -> QuickTone import sequence per slot (09, 10×64, 11×10, 0b×3). PERSISTENT writes.
        from mg30_sysex import write_sequence
        d = open(a[1], 'rb').read(); seq = []
        slots = [int(x) for x in a[3].split(',')] if len(a) > 3 else range(len(d) // REC)
        for s in slots:
            rec = d[s * REC:(s + 1) * REC]; seq += write_sequence(rec, int.from_bytes(rec[:4], 'little'))
        open(a[2], 'wb').write(b''.join(seq)); print(len(seq), 'write msgs for slots', list(slots)[:8], '... ->', a[2], '(NOT sent)')
    elif a[0] == 'extract':
        d = open(a[1], 'rb').read(); s = int(a[2])
        open(a[3], 'wb').write(d[s * REC:(s + 1) * REC]); print('slot', s, '->', a[3])


if __name__ == '__main__':
    main()
