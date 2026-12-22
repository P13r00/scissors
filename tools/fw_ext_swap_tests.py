#!/usr/bin/env python3
"""[EMULATED] M4 extension tail on the stock preset-copy paths (fw_spec.md M4 "Open: other copy paths").
[STATIC] FUN_6688 (op 06 W via FUN_6e38: QuickTone preset swap a<->b, then select + load b), FUN_6656 (persist slot n) and
FUN_6712 (persist range) all move the full 0x300-B RAM image record -> the 0x72-B tail travels with its chunk; the tail CRC
binds it to the chunk, not the slot number -> stays VALID. Here: op 06 W swap 5<->9 through the stock SysEx dispatcher
(flash erase/program + IR swap stubbed). Usage: fw_ext_swap_tests.py BUILD"""
import sys, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
sys.argv[1:] = [B]
sys.path.insert(0, os.path.dirname(__file__))
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import fw_ext_tests as X
from fw_emu import G18
import mg30_sysex as SX
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
e = X.setup()
for a in (0xaf88, 0xb094, 0xb4be): e.stub(a, 'flash_%x' % a)          # sector erase / program / IR swap (flash side)
pl = bytes(range(1, 17))
X.send(e, X.op5a(1, 2, bytes([5, 0, 4, len(pl)]) + X.nib(pl)))       # extension on preset 5 scene 0
st = lambda n, s: X.py_state(e, n, s)
t5 = e.r8(X.IMG + 5 * 0x300 + 0x8e, 0x72)
check(st(5, 0) == 1 and st(9, 0) == 0, 'before: preset 5 scene 0 VALID, preset 9 none (%d/%d)' % (st(5, 0), st(9, 0)))
c5, c9 = e.r8(X.IMG + 5 * 0x300, 0x300), e.r8(X.IMG + 9 * 0x300, 0x300)
X.send(e, SX.msg(0x06, 0x01, bytes([5, 9])))                          # QuickTone swap 5 <-> 9
n = [x for x, _ in e.log]
check('flash_b094' in n, 'swap path ran (flash program stub hit: %s)' % sorted(set(x for x in n if x.startswith('flash')))[:3])
check(e.r8(X.IMG + 9 * 0x300, 0x300) == c5 and e.r8(X.IMG + 5 * 0x300, 0x300) == c9, 'full 0x300 records swapped (tails included)')
check(st(9, 0) == 1 and st(5, 0) == 0, 'after: preset 9 scene 0 VALID, preset 5 none (%d/%d)' % (st(9, 0), st(5, 0)))
ext = X.SYM['ext'] if hasattr(X, 'SYM') else None
cur = e.r8(G18 + 1)[0]
X.send(e, X.op5a(0, 1, [9, 0, 4, 16])); r = X.last_reply(e)
check(cur == 9 and r and X.unnib(r[2][6:]) == pl, 'current preset %d, extension payload read back on 9 = written payload' % cur)
print('ext swap tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
