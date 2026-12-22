#!/usr/bin/env python3
"""MG-30 Gen2 (fw 6.0.5) SysEx codec + message builder. DRY-RUN ONLY: never talks to the unit.

Frame: f0 43 58 70 <op> <mode> <body...> f7
  mode 00 = read request, 02 = read reply, 01 = write, 03 = write ack.
Packing (8-bit data in 7-bit SysEx): each byte pair (b1,b2) -> 3 bytes
  b1>>6, ((b1<<8|b2)>>7)&0x7f, b2&0x7f.
See notes/preset_format.md "P4 transport".

Usage:
  mg30_sysex.py build-write PRESET.mg30patch SLOT OUT.syx   # full import sequence (09,10,11,0b) as .syx
  mg30_sysex.py build-dump OUT.syx                          # read requests a QuickTone connect sends
  mg30_sysex.py selftest                                    # rebuild capture o_import_1A, compare
  mg30_sysex.py build-cc CC VAL OUT.syx [CH]                # one short CC message (ch 1..16, default 1)
  mg30_sysex.py build-pc N OUT.syx [CH]                     # program change = preset select N (0..127)
  mg30_sysex.py build-edit PRESET.mg30patch SLOT OUT.syx [off=val ...]
        # op 0x0c edit-buffer write (3 scene chunks), chunk offsets patched in ALL scenes; s1:off=val = one scene
  mg30_sysex.py build-ccmap-read OUT.syx                    # op 0x0f read (reply: 86 raw CC numbers)
  mg30_sysex.py build-ccmap-write OUT.syx [idx=cc ...]      # op 0x0f write: identity map + overrides
  mg30_sysex.py build-editread SLOT OUT.syx                 # op 0x0c read of the 3 edit-buffer chunks
  mg30_sysex.py build-order ORDER B93 OUT.syx               # op 0x0d write: 12 block ids "5,0,1,.." + byte 93 (raw)
  mg30_sysex.py decode-log LOG.jsonl                        # summary of a mg30_send.py log (replies, CC echoes)
Send later (NOT now, see CLAUDE.md hard rules): amidi -p hw:N,0,0 -s OUT.syx  (one message at a time,
wait for the 03 ack each time; QuickTone does).
"""
import struct, sys, json

HDR = bytes([0xF0, 0x43, 0x58, 0x70])
REC = 9902            # one preset record in .mg30patch
CHUNK = 142           # one scene chunk; record = u32 slot + 3 chunks + IR part
OFF_IRFLAG, OFF_IR, OFF_TAIL = 0x1ae, 0x1fe, 0x21fe


def pack(data: bytes) -> bytes:
    if len(data) % 2:
        data += b'\0'
    o = bytearray()
    for i in range(0, len(data), 2):
        b1, b2 = data[i], data[i + 1]
        o += bytes([b1 >> 6, ((b1 << 8 | b2) >> 7) & 0x7F, b2 & 0x7F])
    return bytes(o)


def unpack(p: bytes) -> bytes:
    o = bytearray()
    for i in range(0, len(p) - 2, 3):
        x0, x1, x2 = p[i:i + 3]
        o += bytes([((x0 << 6) | (x1 >> 1)) & 0xFF, ((x1 & 1) << 7) | x2])
    return bytes(o)


def msg(op, mode, body=b''):
    assert all(b < 0x80 for b in body)
    return HDR + bytes([op, mode]) + bytes(body) + b'\xf7'


def addr7(slot, off, unit_bytes):
    """6-byte address used by ops 0x10/0x11: s_hi s_lo b8 b9 b10 b11.
    value 2*slot as 14-bit (s_hi<<7|s_lo); offset in units: off_u = b11<<9 | b9<<7 | b10 (b8 = 0 seen)."""
    v = 2 * slot
    u = off // unit_bytes
    return bytes([v >> 7, v & 0x7F, 0, (u >> 7) & 0x03, u & 0x7F, u >> 9])


def write_sequence(rec: bytes, slot: int):
    """Messages QuickTone sends to import one preset record into SLOT (capture o_import_1A)."""
    assert len(rec) == REC
    seq = []
    if int.from_bytes(rec[OFF_IRFLAG:OFF_IRFLAG + 4], 'little') == 0:
        # QuickTone import (FUN_004beff0 / FUN_004bf2e0): IR flag 0 -> only the 3 chunk writes [STATIC]
        return [msg(0x0B, 1, bytes([slot, ch]) + pack(rec[4 + ch * CHUNK:4 + (ch + 1) * CHUNK])) for ch in range(3)]
    seq = [msg(0x09, 1, bytes([slot]) + pack(rec[OFF_IRFLAG:OFF_IRFLAG + 36]))]
    ir = rec[OFF_IR:OFF_IR + 0x2000]
    for i in range(64):  # IR data, 128 B per msg, offset unit = 16-bit word
        seq.append(msg(0x10, 1, addr7(slot, i * 128, 2) + pack(ir[i * 128:(i + 1) * 128])))
    tail = rec[OFF_TAIL:OFF_TAIL + 1200] + b'\0' * 80  # QuickTone pads 1200 -> 1280 (pad content: see selftest)
    for i in range(10):  # offset unit = byte
        seq.append(msg(0x11, 1, addr7(slot, i * 128, 1) + pack(tail[i * 128:(i + 1) * 128])))
    for ch in range(3):
        c = rec[4 + ch * CHUNK:4 + (ch + 1) * CHUNK]
        seq.append(msg(0x0B, 1, bytes([slot, ch]) + pack(c)))
    return seq


def dump_requests():
    q = [bytes([0xF0, 0x43, 0x58, 0x00, 0xF7])]  # version query -> "6.0.5" + "MG-30"
    for op in (0x14, 0x15, 0x0F, 0x18, 0x19):
        q.append(msg(op, 0))
    for s in range(128):
        q.append(msg(0x09, 0, bytes([s]) + b'\0' * 7))
    for s in range(128):
        for ch in range(3):
            q.append(msg(0x0B, 0, bytes([s, ch]) + b'\0' * 6))
    for i in range(24):
        q.append(msg(0x6C, 0, bytes([i]) + b'\0' * 7))
    return q


def cc(c, v, ch=1):
    assert 0 <= c < 128 and 0 <= v < 128 and 1 <= ch <= 16
    return bytes([0xB0 | (ch - 1), c, v])


def pc(n, ch=1):
    return bytes([0xC0 | (ch - 1), n & 0x7F])


def edit_sequence(rec: bytes, slot: int, patches):
    """op 0x0c write (edit buffer, NOT persisted) [STATIC fw 0x707e]: body = slot, scene, pack(142 B chunk).
    Same frame as the 0x0b write and the 0x0c read reply (222 B) [HW captures]. QuickTone never sent it."""
    seq = []
    for ch in range(3):
        c = bytearray(rec[4 + ch * CHUNK:4 + (ch + 1) * CHUNK])
        for sc, off, val in patches:
            if sc is None or sc == ch:
                c[off] = val
        seq.append(msg(0x0C, 1, bytes([slot, ch]) + pack(bytes(c))))
    return seq


def ccmap_write(over):
    """op 0x0f write [STATIC fw 0x737b]: 86 raw bytes (CC number per target), persisted as global record 0xf.
    Identity = factory default [HW a_connect reply]."""
    m = list(range(86))
    for i, c in over.items():
        assert 0 <= i < 86 and 0 <= c < 128
        m[i] = c
    return msg(0x0F, 1, bytes(m))


def parse_patches(args):
    out = []
    for a in args:
        k, v = a.split('=')
        sc = None
        if k.startswith('s'):
            sc, k = k[1:].split(':'); sc = int(sc) - 1
        off, val = int(k, 0), int(v, 0)
        assert 0 <= off < CHUNK and 0 <= val < 256
        out.append((sc, off, val))
    return out


def decode_log(path):
    """Summary of a send log: chunk replies (0b/0c mode 02) -> block bytes, flags byte 93, CTRL/FS2; 0f map;
    acks; unsupported; short messages from the unit."""
    from collections import Counter
    short = Counter()
    for l in open(path):
        j = json.loads(l); m = bytes.fromhex(j['msg'])
        if j['dir'] == 'out':
            print(f"{j['t']:8.3f} OUT {m[:8].hex(' ')}{' ...' if len(m) > 8 else ''}"); continue
        if m[:4] != HDR:
            short[m.hex(' ')] += 1; print(f"{j['t']:8.3f} IN  {m.hex(' ')}"); continue
        op, mode = m[4], m[5]
        if op in (0x0B, 0x0C) and mode == 2:
            c = unpack(m[8:-1])[:CHUNK]
            print(f"{j['t']:8.3f} IN  op{op:02x} slot {m[6]} scene {m[7]+1}: blocks "
                  + ' '.join(f'{x:02x}' for x in c[:12]) + f" | b93 {c[93]:08b} | ctrl {c[122]} fs2 {c[126]}")
        elif op == 0x0F and mode == 2:
            mp = list(m[6:-1]); d = {i: v for i, v in enumerate(mp) if v != i}
            print(f"{j['t']:8.3f} IN  op0f CC map ({len(mp)}): " + ('identity' if not d else f'non-identity {d}'))
        else:
            print(f"{j['t']:8.3f} IN  op{op:02x} mode {mode:02x} len {len(m)}" + (' UNSUPPORTED' if op == 0x7F else ''))
    if short: print('short msgs from unit:', dict(short))


def selftest():
    rec = open('backups/presets/20261213_gen2_v105_1A_CT-RectoBeast.mg30patch', 'rb').read()
    cap = [bytes.fromhex(json.loads(l)['msg']) for l in open('work/p4/o_import_1A.jsonl')
           if json.loads(l)['dir'] == 'out' and json.loads(l)['msg'].startswith('f0')]
    mine = write_sequence(rec, 0)
    print('captured writes', len(cap), 'built', len(mine))
    same = sum(a == b for a, b in zip(cap, mine))
    print('identical messages', same)
    for i, (a, b) in enumerate(zip(cap, mine)):
        if a != b:
            d = [j for j in range(min(len(a), len(b))) if a[j] != b[j]]
            print('  diff msg', i, 'op %02x' % a[4], 'len', len(a), len(b), 'first diff idx', d[:6])


def main():
    a = sys.argv[1:]
    if not a or a[0] == 'selftest':
        return selftest()
    if a[0] == 'build-write':
        rec = open(a[1], 'rb').read()
        seq = write_sequence(rec, int(a[2]))
        open(a[3], 'wb').write(b''.join(seq))
        print('wrote', len(seq), 'messages to', a[3], '(NOT sent)')
    elif a[0] == 'build-dump':
        seq = dump_requests()
        open(a[1], 'wb').write(b''.join(seq))
        print('wrote', len(seq), 'read requests to', a[1], '(NOT sent)')
    elif a[0] == 'build-order':
        order = [int(x, 0) for x in a[1].split(',')]
        assert sorted(order) == list(range(12)), 'order must be a permutation of 0..11 (fw does not validate!)'
        b = msg(0x0D, 1, bytes(order + [int(a[2], 0) & 0x7F]))
        open(a[3], 'wb').write(b); print(b.hex(' '), '->', a[3], '(NOT sent)')
    elif a[0] == 'decode-log':
        decode_log(a[1])
    elif a[0] == 'build-cc':
        b = cc(int(a[1], 0), int(a[2], 0), int(a[4]) if len(a) > 4 else 1)
        open(a[3], 'wb').write(b); print(b.hex(' '), '->', a[3], '(NOT sent)')
    elif a[0] == 'build-pc':
        b = pc(int(a[1], 0), int(a[3]) if len(a) > 3 else 1)
        open(a[2], 'wb').write(b); print(b.hex(' '), '->', a[2], '(NOT sent)')
    elif a[0] == 'build-edit':
        rec = open(a[1], 'rb').read()[:REC]
        pt = parse_patches(a[4:])
        seq = edit_sequence(rec, int(a[2]), pt)
        open(a[3], 'wb').write(b''.join(seq))
        print('wrote', len(seq), 'op0c edit msgs,', len(pt), 'patches ->', a[3], '(NOT sent)')
    elif a[0] == 'build-ccmap-read':
        open(a[1], 'wb').write(msg(0x0F, 0)); print('op0f read ->', a[1], '(NOT sent)')
    elif a[0] == 'build-ccmap-write':
        over = dict((int(k, 0), int(v, 0)) for k, v in (x.split('=') for x in a[2:]))
        b = ccmap_write(over); open(a[1], 'wb').write(b)
        print('op0f write', len(b), 'B, overrides', over, '->', a[1], '(NOT sent)')
    elif a[0] == 'build-editread':
        b = b''.join(msg(0x0C, 0, bytes([int(a[1]), ch]) + b'\0' * 6) for ch in range(3))
        open(a[2], 'wb').write(b); print('3 op0c reads ->', a[2], '(NOT sent)')


if __name__ == '__main__':
    main()
