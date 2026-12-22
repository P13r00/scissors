#!/usr/bin/env python3
"""[EMULATED] S3 (core7): scene copy in the save dialog (bl FUN_6354 at 0x2afc, hooked -> hk_scenecopy) carries the
extension payload to the target scene; then the stock on-unit save (FUN_6566, hooked hk_save) signs it into the RAM image.
Usage: fw_scenecopy_tests.py BUILD"""
import sys, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import fw_ext_tests as X, fw_build as FB
from fw_emu import G18
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
stub = FB.bl_decode(open(P + 'stream_t4.bin', 'rb').read(), 0x2afc)
check(stub is not None and 0x2c0 <= stub < 0x3fc, 'bl at 0x2afc -> veneer %s' % (hex(stub) if stub else None))
TAIL = lambda e, n, s: e.r8(X.IMG + n * 0x300 + s * 0x100 + 0x92, 110)
SCB = lambda e, s: e.r8(X.SCB + s * 0x8e, 0x8e)
def wr(e, n, s, off, data): X.send(e, X.op5a(1, 2, bytes([n, s, 4 + off, len(data)]) + X.nib(data)))
def fresh(n):
    e = X.setup()
    for a in (0xaf88, 0xb094, 0x677c, 0x675a): e.stub(a, 'stub_%x' % a)
    e.w8(G18 + 1, [n]); e.call(0x647a, n); return e
STOMP = bytes([3, 0, 0x80, 0, 4, 0, 1, 0]); X1 = bytes([1, 5, 7]) + bytes(21); X2 = bytes([2, 3, 8]) + bytes(21)
# 1: scene 0 has stomp + X1, scene 1 none -> copy 0 -> 1, save
e = fresh(0); wr(e, 0, 0, 0, STOMP); wr(e, 0, 0, 8, X1)
e.call(stub, 0, 1); e.call(0x6566, 0)
t = TAIL(e, 0, 1)
check(SCB(e, 1) == SCB(e, 0), 'stock chunk copy ran (scene 1 chunk == scene 0)')
check(X.py_state(e, 0, 1) == 1 and t[:8] == STOMP and t[8:32] == X1, 'copy 0->1 + save: scene 1 VALID with scene 0 payload')
# 2: scene 2 has X2 only (no stomp list) -> copy 2 -> 0: scene 0 keeps its effective stomp lists, X1 replaced by scene 2's (none)
wr(e, 0, 2, 0x20, X2); e.call(0x647a, 0)
e.call(stub, 2, 0); e.call(0x6566, 0)
t = TAIL(e, 0, 0)
check(X.py_state(e, 0, 0) == 1 and t[:8] == STOMP and t[8:32] == bytes(24) and t[32:56] == X2,
      'copy 2->0 (source without lists): scene 0 keeps the stomp lists, gets X2, X1 cleared')
# 3: target device-global bytes 0x6c/0x6d kept
wr(e, 0, 1, 0x6c, b'F\x03'); e.call(0x647a, 0); e.call(stub, 2, 1); e.call(0x6566, 0)
t = TAIL(e, 0, 1)
check(X.py_state(e, 0, 1) == 1 and t[0x6c:0x6e] == b'F\x03' and t[32:56] == X2, 'copy 2->1: target flag bytes kept, payload from scene 2')
# 4: preset without any extension -> untouched (stock)
e = fresh(3); before = [e.r8(X.IMG + 3 * 0x300 + s * 0x100 + 0x8e, 0x72) for s in range(3)]
e.call(stub, 0, 2); e.call(0x6566, 3)
check(all(X.py_state(e, 3, s) == 0 for s in range(3)), 'preset without extension: copy + save leaves no tails (stock)')
# 5: out-of-range / same scene -> nothing
e = fresh(0); wr(e, 0, 0, 8, X1); e.call(0x647a, 0); e.call(stub, 1, 1); e.call(stub, 0, 3)
e.call(0x6566, 0)
check(X.py_state(e, 0, 1) == 0 and X.py_state(e, 0, 2) == 0, 'src==dst / dst>2: no extension created')
print('scenecopy tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
