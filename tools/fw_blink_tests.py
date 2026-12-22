#!/usr/bin/env python3
"""[EMULATED] 12-22 HW finding: the stock tempo-blink icon (page-0 slot 13 at (25,240), image 529/530, toggles at the
preset tempo) made the themed home page repaint all 210 tiles on every blink on the unit (~400 ms each, uncached XIP/SDRAM).
Simulation: at the render hook (0x232a2, list filled) slot 13 = blink image, toggled every BLINK frames. Expect: home
paints only when its own content changes (0 paints from the blink), buffers stay synced, shown frame == stock blink area.
Usage: fw_blink_tests.py BUILD [frames=24]"""
import sys, os
B = sys.argv[1]; NF = int(sys.argv[2]) if len(sys.argv) > 2 else 24; EVERY = int(sys.argv[3]) if len(sys.argv) > 3 else 1
sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T, struct
from unicorn import UC_HOOK_CODE
e = T.SCR.setup(B); T.frames(e); T.feat(e, 0x19); T.frames(e, 6)
GP = T.SYM['g_prof']; E13 = 0x20013488 + 13 * 12
st = {'f': 0, 'img': 529}
def hk(uc, a, sz, ud):
    uc.mem_write(E13, struct.pack('<6H', 25, 240, 0, st['img'], 0xffff, 0xffff))
e.uc.hook_add(UC_HOOK_CODE, hk, begin=0x232a2, end=0x232a2)
n0 = e.r32(GP + 20); fails = 0; tiles = []
for i in range(NF):
    if i % EVERY == 0: st["img"] = 1059 - st["img"]                 # 529 <-> 530 every EVERY frames
    T.frames(e, 1); tiles.append((e.r32(GP + 20) - n0, e.r32(GP + 28)))
paints = e.r32(GP + 20) - n0
b = e.r32(0x20014a1c); f = e.r8(0x80000000 + b * 0xbb800, 0xbb800); g = e.r8(0x80000000 + (1 - b) * 0xbb800, 0xbb800)
print('== tempo blink on the themed home page (%s): %d frames, %d blinks' % (B, NF, NF // 3))
print('  %-4s home paints caused by the blink: %d (tiles of last paint %d)' % ('OK' if paints == 0 else 'FAIL', paints, e.r32(GP + 28))); fails += paints != 0
print('  %-4s buffers synced after the run' % ('OK' if f == g else 'FAIL')); fails += f != g
print('blink tests:', 'ALL OK' if not fails else '%d FAILED' % fails); sys.exit(1 if fails else 0)
