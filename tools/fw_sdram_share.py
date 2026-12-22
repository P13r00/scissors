#!/usr/bin/env python3
"""[EMULATED] 12-22: data accesses of one FULL home repaint by region: framebuffers, blob RAM (gcache/tile state, SDRAM),
other SDRAM, flash (image/font data), DTCM/OCRAM. Usage: fw_sdram_share.py BUILD"""
import sys, os
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
e = T.SCR.setup(B); T.frames(e); T.feat(e, 0x19); T.frames(e, 6)
c = {}
def reg(a):
    if 0x80000000 <= a < 0x80177000: return 'FB'
    if 0x81fb0000 <= a < 0x82000000: return 'blobRAM'
    if 0x80000000 <= a < 0x90000000: return 'SDRAM'
    if 0x60000000 <= a < 0x70000000: return 'flash'
    return 'TCM/OCRAM'
def h(uc, acc, a, sz, v, ud):
    k = (reg(a), 'W' if acc == 17 else 'R'); c[k] = c.get(k, 0) + 1
for b in (0, 1):
    for k in range(128): e.w8(0x20013a88 + b * 0x600 + 12 * k, [0xff, 0xff])
for lo, hi in ((0x80000000, 0x8fffffff), (0x60000000, 0x6fffffff)):
    e.uc.hook_add(UC_HOOK_MEM_READ, h, begin=lo, end=hi); e.uc.hook_add(UC_HOOK_MEM_WRITE, h, begin=lo, end=hi)
T.frames(e, 1)
print(B, ' '.join('%s/%s %d' % (k[0], k[1], v) for k, v in sorted(c.items())))
