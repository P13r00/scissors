#!/usr/bin/env python3
"""[EMULATED] xed7 (owner 12-28): the stock knob-click menus on the main page (page-0 sub-mode G18[6] = 1/2/3, set by the
knob-1/2/3 clicks in FUN_240c [STATIC]) were invisible under the themed home page (FEAT_HOME). Expect, for each sub-mode:
home flags on -> both framebuffers == the stock firmware's picture of that sub-mode (flags off); sub-mode closed (G18[6] = 0)
-> home picture as before, both buffers equal.
Usage: fw_homemenu_tests.py BUILD"""
import sys, os
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fw_ui_tests as T
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
def fb(e):
    b = e.r32(0x20014a1c); return e.r8(0x80000000 + b * 0xbb800, 0xbb800), e.r8(0x80000000 + (1 - b) * 0xbb800, 0xbb800)
def ndiff(a, b): return sum(1 for i in range(0, len(a), 2) if a[i:i + 2] != b[i:i + 2])

def picture(flags, mode):
    e = T.SCR.setup(B); T.frames(e); T.feat(e, flags); T.frames(e, 6)
    g = e.r32(0x20003688 + 0x18)
    home = fb(e)[0]
    e.w8(g + 6, [mode]); T.frames(e, 6); pop = fb(e)
    e.w8(g + 6, [0]); T.frames(e, 6); back = fb(e)
    return home, pop, back

for mode in (1, 2, 3):
    print('== sub-mode %d (knob-%d click)' % (mode, mode))
    _, sp, _ = picture(0, mode)
    h, p, bk = picture(0x19, mode)
    check(p[0] == sp[0] and p[1] == sp[1], 'home on: picture == stock sub-mode picture (front %d px / back %d px differ)' % (ndiff(p[0], sp[0]), ndiff(p[1], sp[1])))
    check(sp[0] != h, 'stock sub-mode picture differs from the home page (the menu is really shown)')
    check(bk[0] == h and bk[0] == bk[1], 'closed: home picture back (%d px differ), buffers equal %s' % (ndiff(bk[0], h), bk[0] == bk[1]))
    hu, pu, bu = picture(0x01, mode)
    check(pu[0] == sp[0] and bu[0] == hu and bu[0] == bu[1], 'status line only (ui): sub-mode == stock (%d px), closed == before (%d px)' % (ndiff(pu[0], sp[0]), ndiff(bu[0], hu)))
print('homemenu tests %s: %s' % (B, 'ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
