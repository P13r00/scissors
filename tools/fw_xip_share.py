#!/usr/bin/env python3
"""[EMULATED] 12-22: instructions of one FULL home repaint (stock copies cleared = page entry / preset change) split by
where the code runs: XIP flash gap (uncached on HW: slow) vs ITCM/other. Usage: fw_xip_share.py BUILD"""
import sys, os
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T
from unicorn import UC_HOOK_CODE
e = T.SCR.setup(B); T.frames(e); T.feat(e, 0x19); T.frames(e, 6)
c = {'xip': 0, 'other': 0}
def hx(uc, a, sz, ud): c['xip'] += 1
def ha(uc, a, sz, ud): c['other'] += 1
for b in (0, 1):                                     # page entry: FUN_10e12 clears both copies
    for k in range(128): e.w8(0x20013a88 + b * 0x600 + 12 * k, [0xff, 0xff])
h1 = e.uc.hook_add(UC_HOOK_CODE, hx, begin=0x60000000, end=0x6fffffff)
h2 = e.uc.hook_add(UC_HOOK_CODE, ha, begin=0, end=0x5fffffff)
n0 = e.r32(T.SYM['g_prof'] + 20); T.frames(e, 1)
print('%s: full home repaint (paints %d, tiles %d): XIP %d instr, ITCM/other %d instr (XIP share %.0f%%)' % (
    B, e.r32(T.SYM['g_prof'] + 20) - n0, e.r32(T.SYM['g_prof'] + 28), c['xip'], c['other'], 100 * c['xip'] / max(1, c['xip'] + c['other'])))
