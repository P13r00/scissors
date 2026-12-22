#!/usr/bin/env python3
"""[EMULATED] tests for the M4 extension tail + SysEx op 0x5A (build with feature 'ext'). Usage: fw_ext_tests.py [build]"""
import sys, os, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'ext'
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
from fw_emu import Emu, LIVE, G18
import mg30_sysex as SX
ALL = open(_REPO + '/backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch', 'rb').read()
IMG = 0x80190000; MSG = 0x20065000; SCB = 0x200152e0
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

def crc16(data, c=0xffff):
    for b in data:
        c ^= b << 8
        for _ in range(8): c = ((c << 1) ^ 0x1021) & 0xffff if c & 0x8000 else (c << 1) & 0xffff
    return c
def norm(ch):
    t = bytearray(ch); t[93] &= ~4 & 0xff
    if t[9] & 0x3f == 0x19: t[9] = (t[9] & 0x40) | 0x14
    return bytes(t)
def py_state(e, n, s):
    ch = e.r8(IMG + n * 0x300 + s * 0x100, 0x8e); t = e.r8(IMG + n * 0x300 + s * 0x100 + 0x8e, 0x72)
    if t[0] != 0xE7 or t[1] != 1: return 0
    return 1 if struct.unpack('<H', t[2:4])[0] == crc16(t[4:], crc16(norm(ch))) else 2

def setup():
    e = Emu(); e.load_flash()
    for s in range(128):
        r = ALL[s * 9902:(s + 1) * 9902]
        for ch in range(3): e.w8(IMG + s * 0x300 + ch * 0x100, r[4 + ch * 142:4 + (ch + 1) * 142])
    e.call(0xd50e)                                  # boot: SysEx op table
    e.stub(0x8126, 'preset_msg'); e.stub(0x677c, 'ir_677c'); e.stub(0x675a, 'ir_675a')
    e.w8(G18 + 1, [0]); e.w8(G18 + 0x36, [0])
    e.call(0x647a, 0)                               # load preset 0 (hooked entry)
    return e
def send(e, m):
    e.log.clear(); e.w8(MSG, m); e.call(0xd556, MSG)
    reps = [r for n, r in e.log if n in ('reply_a', 'reply_b', 'reply_c', 'sysex_send')]
    return e.log, reps
def last_reply(e):
    r = [x for n, x in e.log if n == 'reply_a' or n == 'sysex_send']
    if not r: return None
    op, mode, d, ln = r[-1] if len(r[-1]) == 4 else (None,) * 4
    return op, mode, e.r8(d, ln) if d else b''
def op5a(mode, sub, body=b''): return SX.msg(0x5a, mode, bytes([sub]) + bytes(body))
def nib(b): return bytes(x for v in b for x in (v >> 4, v & 15))
def unnib(b): return bytes(b[2 * i] << 4 | b[2 * i + 1] for i in range(len(b) // 2))

if __name__ == '__main__':
    e = setup()
    print('== op 0x5A dispatch (stock table has no 0x5A -> would reply 7f)')
    send(e, op5a(0, 0)); op, mode, d = last_reply(e)
    check(op == 0x5a and d[0] == 0 and d[1] == 1, 'INFO reply op %#x mode %s data %s' % (op, mode, d.hex()))
    send(e, SX.msg(0x5b, 0, b'')); log = e.log
    check([n for n, _ in log] == ['reply_b'], 'other op (0x5b) reaches the stock dispatcher -> stock unsupported reply (reply_b): %s' % [n for n, _ in log][:3])
    send(e, op5a(0, 1, [0, 0, 0, 16])); op, mode, d = last_reply(e)
    check(d[:6] == bytes([1, 0, 0, 0, 16, 0]), 'READ preset 0 scene 0 header: state NONE (%s)' % d[:6].hex())

    print('== WRITE payload (stomp masks) to preset 5 scene 0 + scene 1, sign, COMMIT')
    pl = bytes([0x80, 0x00, 0x40, 0x01, 0x09, 0x00, 0x01, 0x00])   # maskL=DLY, maskM=MOD|RVB, maskC=AMP|IR, ctrl toggle
    send(e, op5a(1, 2, bytes([5, 0, 4, 8]) + nib(pl))); op, mode, d = last_reply(e)
    check(d[:5] == bytes([2, 5, 0, 4, 8]), 'WRITE ack %s' % d.hex())
    send(e, op5a(1, 2, bytes([5, 1, 10, 3]) + nib(b'\x11\x22\x33')))
    check(py_state(e, 5, 0) == 1 and py_state(e, 5, 1) == 1 and py_state(e, 5, 2) == 0, 'Python CRC check: scene0 VALID, scene1 VALID, scene2 NONE')
    t = e.r8(IMG + 5 * 0x300 + 0x8e, 0x72)
    check(t[4:12] == pl and not any(t[12:]), 'tail bytes in RAM image = payload, rest 0')
    send(e, op5a(1, 3, [5]))
    pr = [r for n, r in e.log if n == 'preset_persist']
    check(pr and pr[-1][0] == 5, 'COMMIT -> stock mg_preset_persist(5) (RAM image 0x300 B -> flash; stubbed in Emu)')
    send(e, op5a(0, 1, [5, 0, 4, 8])); op, mode, d = last_reply(e)
    check(d[5] == 1 and unnib(d[6:6 + 16]) == pl, 'READ back state VALID + payload')
    send(e, op5a(1, 2, [5, 0, 2, 2, 0, 0, 0, 0])); op, mode, d = last_reply(e)
    check(d[:3] == bytes([0x7f, 2, 2]), 'WRITE into header (off < 4) refused: %s' % d.hex())
    send(e, op5a(1, 2, [5, 3, 4, 1, 0, 0])); op, mode, d = last_reply(e)
    check(d[:3] == bytes([0x7f, 2, 1]), 'WRITE scene 3 refused: %s' % d.hex())

    print('== load preset 5 -> ext_live; QuickTone 0x0b overwrite -> stale; on-unit save re-signs')
    e.w8(G18 + 1, [5]); e.call(0x647a, 5)
    ext = 0
    import subprocess
    for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines():
        if l.endswith(' ext'): ext = int(l.split()[0], 16)
    st = e.r8(ext + 8, 3); check(list(st) == [1, 1, 0], 'ext_live state after load %s' % list(st))
    check(e.r8(ext + 12, 8) == pl, 'ext_live payload scene 0 = stomp masks')
    # QuickTone import of a different preset record into slot 5 (0x0b x3)
    rec = ALL[9 * 9902:10 * 9902]
    for m in SX.write_sequence(rec[:len(rec)], 5)[-3:]:
        e.w8(MSG, m); e.call(0xd556, MSG)
    check(py_state(e, 5, 0) == 2, 'after QuickTone 0x0b write: scene 0 STALE (Python CRC)')
    e.call(0x647a, 5); st = e.r8(ext + 8, 3)
    check(list(st) == [2, 2, 0] and not any(e.r8(ext + 12, 8)), 'reload: ext_live state %s, payload ignored' % list(st))
    # rewrite extension, then edit the live chunk (knob) and save on the unit
    send(e, op5a(1, 2, bytes([5, 0, 4, 8]) + nib(pl))); e.call(0x647a, 5)
    check(e.r8(ext + 8, 1)[0] == 1, 'rewritten -> VALID')
    lv = bytearray(e.r8(LIVE, 0x8e)); lv[0x10] ^= 0x05; e.w8(LIVE, lv)          # change a CMP parameter
    e.log.clear(); e.call(0x6566, 5)
    check(py_state(e, 5, 0) == 1 and e.r8(IMG + 5 * 0x300 + 0x10)[0] == lv[0x10], 'on-unit save: chunk changed AND tail still VALID (re-signed)')
    pr = [r for n, r in e.log if n == 'flash_prog']
    check(pr and pr[-1][2] == 0x300, 'save programmed 0x300 B (tails included)')
    e.call(0x6566, 7)
    check(py_state(e, 7, 0) == 1 and e.r8(IMG + 7 * 0x300 + 0x92, 8) == pl, 'save current preset (5) into slot 7: extension carried + valid')
    check(py_state(e, 7, 2) == 0, 'slot 7 scene 2 (no ext on source) -> NONE')
    print('== boot reload normalisation: FUN_68fa on the RAM chunk (byte 93 bit2) keeps VALID')
    e.call(0x68fa, IMG + 5 * 0x300); check(py_state(e, 5, 0) == 1, 'VALID after FUN_68fa')
    print('== PEEK')
    a = 0x2a8ba; send(e, op5a(0, 5, [a & 127, a >> 7 & 127, a >> 14 & 127, a >> 21 & 127, a >> 28, 6])); op, mode, d = last_reply(e)
    check(unnib(d[1:13]) == e.r8(a, 6), 'PEEK 6 B at %#x = %r' % (a, unnib(d[1:13])))
    a = 0x40000000; send(e, op5a(0, 5, [a & 127, a >> 7 & 127, a >> 14 & 127, a >> 21 & 127, a >> 28, 4])); op, mode, d = last_reply(e)
    check(d[:2] == bytes([0x7f, 5]), 'PEEK peripheral range refused')

def mg30ed_roundtrip():
    """mg30ed message builders -> emulated firmware -> mg30ed reply parsing."""
    import mg30ed as ED
    e = setup()
    for m in ED.write_tail(9, 0, 4, ED.stomp_payload(['L=DLY,RVB', 'M=MOD', 'C=AMP,IR', 'ctrl=scene'])) + [ED.m5a(1, 3, [9])]:
        send(e, m)
    rx = []
    for off in (0, 57):
        send(e, ED.m5a(0, 1, [9, 0, off, 57])); op, mode, d = last_reply(e); rx.append(d)
    t = b''.join(ED.unnib(r[6:]) for r in rx)
    ok = t[0] == 0xE7 and struct.unpack('<HHHB', t[4:11]) == (0x180, 0x40, 0x208, 2) and rx[0][5] == 1
    print('  %-4s mg30ed stomp -> firmware -> read back: %s' % ('OK' if ok else 'FAIL', struct.unpack('<HHHB', t[4:11])))
    print('  route bytes example:', ED.route_bytes(['B=DLY,RVB', 'split=AMP', 'levelB=-6']).hex(' '), ED.describe_route(ED.route_bytes(['B=DLY,RVB', 'split=AMP', 'levelB=-6'])))
    return ok

def mg30ed_xslot():
    """mg30ed xslot -> firmware tail (preset 0 scene 1) -> read back; XINFO / BUDGET replies (needs feature xslot)."""
    import mg30ed as ED
    sym = subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout
    if ' xslot_load' not in sym: print('  (build without xslot: skipped)'); return True
    e = setup()
    pl, rep = ED.xslot_payload(0, 1, ['X1=DLY:5@AMP', 'X2=RVB:8@RVB'])
    for off, d in pl:
        for m in ED.write_tail(0, 1, 4 + off, d): send(e, m)
    t = e.r8(IMG + 0x100 + 0x8e, 0x72); ch = e.r8(IMG + 0x100, 0x8e)
    ok = py_state(e, 0, 1) == 1 and t[4 + 8:4 + 32] == pl[0][1] and t[4 + 32:4 + 56] == pl[1][1] and pl[0][1][4:13] == ch[61:70]
    print('  %-4s mg30ed xslot -> tail VALID, X1/X2 descriptors at payload 0x08/0x20, DLY params = scene bytes 61..69' % ('OK' if ok else 'FAIL'))
    send(e, ED.m5a(0, 6)); op, mode, d = last_reply(e); r1 = ED.describe_xinfo(d)
    send(e, ED.m5a(1, 7, [3, 0, 0])); op, mode, d2 = last_reply(e); r2 = ED.describe_xinfo(d2)
    ok2 = d[0] == 6 and d2[0] == 7 and (d2[6] << 14 | d2[7] << 7 | d2[8]) == 3 << 14
    print('  %-4s XINFO: %s | BUDGET 49152: %s' % ('OK' if ok2 else 'FAIL', r1, r2))
    send(e, ED.m5a(1, 7, [0, 0, 5])); op, mode, d3 = last_reply(e)
    ok3 = d3[:2] == bytes([0x7f, 7]); print('  %-4s BUDGET < 1000 refused' % ('OK' if ok3 else 'FAIL'))
    return ok and ok2 and ok3

if __name__ == '__main__':
    print('== mg30ed round trip')
    fails += not mg30ed_roundtrip()
    print('== mg30ed xslot + XINFO/BUDGET')
    fails += not mg30ed_xslot()
    print('ext tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
