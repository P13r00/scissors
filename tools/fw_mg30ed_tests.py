#!/usr/bin/env python3
"""[EMULATED] mg30ed.py encodings through the firmware's own SysEx hook (op 0x5A WRITE + COMMIT): stomp (F2 modes, F5 scene,
long lists), exp (F1), srmix (F7), xslot EFX/MOD (F6). Each payload is read back from the RAM preset image; tail must be VALID.
Usage: fw_mg30ed_tests.py BUILD"""
import sys, os, struct
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ext_tests as X, mg30ed as ED
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
e = X.setup()
def run(msgs):
    for m in msgs: X.send(e, m)
def pl(n, s): return bytes(e.r8(X.IMG + n * 0x300 + s * 0x100 + 0x8e + 4, 110))

n = 5
run(ED.write_tail(n, 1, 4, ED.stomp_payload(['L=DLY', 'M=MOD', 'down=mom', 'up=toggle'])) +
    ED.write_tail(n, 1, 4 + 0x38, ED.long_payload(['longD=RVB', 'longU=EFX,AMP', 'longt=800'])) + [ED.m5a(1, 3, [n])])
p = pl(n, 1)
check(struct.unpack_from('<HHH', p, 0) == (1 << 7, 1 << 6, 0) and p[7] == 1, 'stomp scene 1: L=DLY M=MOD, DOWN momentary (%s)' % p[:8].hex())
check(struct.unpack_from('<HHB', p, 0x38) == (1 << 8, (1 << 2) | (1 << 3), 80), 'long lists DOWN=RVB UP=EFX+AMP, 800 ms (%s)' % p[0x38:0x3d].hex())
check(X.py_state(e, n, 1) == 1, 'scene 1 tail VALID after COMMIT')
check(ED.stomp_payload(['L=EFX', 'down=tap+hold', 'up=mom'])[7] == 2 | 1 << 2, 'down=tap+hold encodes mode 2 (byte 7 bits 0-1), up=mom 1')
check(pl(n, 0)[:8] == bytes(8), 'scene 0 untouched')
run(ED.write_tail(n, 0, 4 + 0x40, ED.exp_entries('DLY.3:0-99,router.blend:100-0')) +
    ED.write_tail(n, 0, 4 + 0x4c, ED.exp_entries('live.0x40:10-20')) + [ED.m5a(1, 3, [n])])
p = pl(n, 0)
check(p[0x40:0x48] == bytes([1, 64, 0, 99, 2, 0, 100, 0]) and p[0x4c:0x50] == bytes([1, 0x40, 10, 20]), 'exp maps EXP1 DLY.3 + router blend reversed, EXP2 live 0x40')
run(ED.write_tail(n, 2, 4 + 0x58, bytes([1])) + [ED.m5a(1, 3, [n])])
check(pl(n, 2)[0x58] == 1 and X.py_state(e, n, 2) == 1, 'srmix scene 2 on, VALID')
xs, rep = ED.xslot_payload(0, 0, ['X1=EFX:3@AMP', 'X2=MOD:12@DLY'], force=True)
run([m for off, d in xs for m in ED.write_tail(0, 0, 4 + off, d)] + [ED.m5a(1, 3, [0])])
p = pl(0, 0)
check(p[0x08:0x0b] == bytes([3, 3, 3]) and p[0x20:0x23] == bytes([4, 12, 7]), 'xslot X1 EFX 3 @AMP, X2 MOD 12 @DLY (%s / %s)' % (p[8:11].hex(), p[0x20:0x23].hex()))
try: ED.exp_entries('DLY.40:0-1'); check(False, 'param byte range check')
except AssertionError: check(True, 'out-of-range param byte refused by mg30ed')
print('mg30ed tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
