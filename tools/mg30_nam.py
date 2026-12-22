#!/usr/bin/env python3
"""NAM (Neural Amp Modeler) slots of the MG-30 Gen2 — load a .nam into a USER AMP slot, list the slots.
Protocol [HW capture 2026-12-22 captures/20261222_nam_upload_5150.pcapng, QuickTone 2.6.7.16; firmware op 0x58
handler 0xb672, unpacker FUN_6b2c — notes/firmware.md "NAM upload"]:
  op 0x58, body = 7-bit LSB-first bitstream of {u8 kind=0, u8 slot 0..9, u8 sub, u8 type, u32 offset, u32 total, data}
  sub 4 (read)  : 128-byte slot record (name...)
  sub 3 (write) : 128-byte slot record = name (32 B, NUL-padded) | 03 01 | f32 1.0 at +52 | 5 x 50 at +100 | zeros
  sub 1 (write) : 8 KiB item in 136-byte pieces, type 3 = the A2 *Lite* submodel weights as float32 LE, zero-padded
The pedal accepts NAM A2 (SlimmableContainer) files; it runs the Lite submodel (submodel 0).
  mg30_nam.py load FILE.nam SLOT(1-10) [--name TEXT] [--live]    dry run unless --live
  mg30_nam.py list [--live]"""
import sys, os, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HDR = b'\xf0\x43\x58\x70'
ITEM = 0x2000
PIECE = 0x88


def pack(data):
    """bytes -> 7-bit bytes (LSB-first bitstream; inverse of the firmware's FUN_6b2c)."""
    out, acc, bits = bytearray(), 0, 0
    for b in data:
        acc |= b << bits; bits += 8
        while bits >= 7: out.append(acc & 0x7f); acc >>= 7; bits -= 7
    if bits: out.append(acc & 0x7f)
    return bytes(out)


def unpack(p, n=None):
    """exact port of FUN_6b2c"""
    n = (len(p) * 7) // 8 if n is None else n
    out = bytearray(); r4 = r5 = r6 = 0
    for _ in range(n):
        r7 = 8 - r6
        if r7 == 8:
            r4 = p[r5]; r5 += 1; r6 += 1
            if r6 >= 8: r6 -= 8
            r7 = 8 - r6
        ip = p[r5]; r5 += 1; r6 += 1
        r4 = r4 + (ip << r7)
        if r6 >= 8: r6 -= 8
        out.append(r4 & 0xff); r4 >>= 8
    return bytes(out)


def msg(mode, slot, sub, typ, off, total, data=b''):
    return HDR + bytes([0x58, mode]) + pack(bytes([0, slot, sub, typ]) + struct.pack('<II', off, total) + data) + b'\xf7'


def lite_weights(path):
    j = json.load(open(path))
    if j.get('architecture') != 'SlimmableContainer':
        raise SystemExit('%s: architecture %r — the MG-30 loads NAM A2 files (SlimmableContainer, e.g. from TONE3000 with the A2 filter)'
                         % (os.path.basename(path), j.get('architecture')))
    sm = j['config']['submodels'][0]['model']
    if sm.get('architecture') != 'WaveNet': raise SystemExit('unexpected Lite submodel architecture %r' % sm.get('architecture'))
    if j.get('sample_rate', 48000) != 48000: raise SystemExit('sample rate %s: the MG-30 runs at 48 kHz' % j.get('sample_rate'))
    w = sm['weights']
    if 4 * len(w) > ITEM: raise SystemExit('Lite submodel has %d weights (%d B) > %d B slot' % (len(w), 4 * len(w), ITEM))
    return struct.pack('<%df' % len(w), *w), len(w)


def record(name):
    r = bytearray(128)
    nb = name.encode('ascii', 'replace')[:32]; r[:len(nb)] = nb
    r[32], r[33] = 3, 1                                   # [HW capture] constant for A2 models (meaning not decoded)
    struct.pack_into('<f', r, 52, 1.0)                    # [HW capture] 1.0 (level/gain? not decoded)
    r[100:105] = bytes([50] * 5)                          # [HW capture] 5 x 50 = knob defaults of the USER AMP (gain/EQ/master?)
    return bytes(r)


def load_msgs(path, slot, name=None):
    """slot 0..9 -> the messages QuickTone sends (byte-identical to the capture)."""
    wb, n = lite_weights(path)
    item = wb + bytes(ITEM - len(wb))
    name = name or os.path.splitext(os.path.basename(path))[0]
    ms = [msg(1, slot, 3, 0, 0, 128, record(name))]
    offs = [0] + list(range(0, ITEM, PIECE))               # QuickTone sends the first piece twice [HW capture]
    ms += [msg(1, slot, 1, 3, o, ITEM, item[o:o + PIECE]) for o in offs]
    return ms, n, name


def read_item_msgs(slot):
    """read back the 8 KiB model of a slot (op 0x58 read sub 0, firmware 0xb768) in 136-byte pieces."""
    return [msg(0, slot, 0, 0, o, ITEM, bytes(PIECE)) for o in range(0, ITEM, PIECE)]


def read_item(slot, port=None, log=None):
    import mg30_send as MS, scissors_env as ENV, time, io, contextlib
    log = log or os.path.join(ENV.ensure(ENV.WORK), 'nam_read_%d_%s.jsonl' % (slot + 1, time.strftime('%H%M%S')))
    with contextlib.redirect_stdout(io.StringIO()):
        MS.send_messages(read_item_msgs(slot), True, port, log, label='NAM read')
    item = bytearray(ITEM)
    for l in open(log):
        j = json.loads(l); m = bytes.fromhex(j['msg'])
        if j['dir'] == 'in' and m[:6] == HDR + b'\x58\x02':
            u = unpack(m[6:-1]); off = struct.unpack_from('<I', u, 4)[0]; n = min(PIECE, ITEM - off)
            item[off:off + n] = u[12:12 + n]
    return bytes(item)


def list_msgs():
    return [msg(0, s, 4, 0, 0, 0, bytes(PIECE)) for s in range(10)]


def parse_reply(m):
    u = unpack(m[6:-1]); return u[1], u[2], u[12:12 + struct.unpack_from('<I', u, 8)[0]]


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ('load', 'list'): sys.exit(__doc__)
    live = '--live' in a
    import mg30_send as MS, scissors_env as ENV, time
    log = os.path.join(ENV.ensure(ENV.WORK), 'nam_%s.jsonl' % time.strftime('%Y%m%d_%H%M%S'))
    if a[0] == 'list':
        ok = MS.send_messages(list_msgs(), live, None, log, label='NAM slot list')
        if live:
            for l in open(log):
                j = json.loads(l); m = bytes.fromhex(j['msg'])
                if j['dir'] == 'in' and m[:6] == HDR + b'\x58\x02':
                    s, sub, rec = parse_reply(m); print('USER AMP slot %2d: %s' % (s + 1, rec[:32].split(b'\0')[0].decode('ascii', 'replace') or '(empty)'))
        return
    path = a[1]; slot = int(a[2]) - 1
    if not 0 <= slot < 10: sys.exit('NAM slots are 1..10')
    name = a[a.index('--name') + 1] if '--name' in a else None
    ms, n, name = load_msgs(path, slot, name)
    print('%s -> NAM slot %d "%s": A2 Lite, %d weights, %d messages' % (os.path.basename(path), slot + 1, name[:32], n, len(ms)))
    ok = MS.send_messages(ms, live, None, log, label='NAM load')
    if live and ok:
        got = read_item(slot); wb, _ = lite_weights(path)
        same = got == wb + bytes(ITEM - len(wb))
        print('read-back: %s' % ('the pedal holds exactly this model' if same else 'DIFFERENT from the file — load it again'))
        print('done — select USER AMP %d in the AMP block' % (slot + 1))
        if not same: sys.exit(1)
    elif live: sys.exit('stopped: the unit did not confirm a piece')


if __name__ == '__main__':
    main()
