#!/usr/bin/env python3
"""[EMULATED] 12-27 HW report (xcost1): the MG-30 display does not redraw the scene on the themed home page after a scene
change. Cause [HW 12-27, mg30_hmpeek]: home read the scene from element slot 11, which its own HIDE overwrites with 0xffff, and the
stock UI does not rewrite it on a scene change. Simulation now as on the unit: only the firmware scene state G18[0x36]
changes (slot 11 stays hidden); scene 0 -> 1 -> 2. Expect: home paints, hm.scene follows, both framebuffers end equal.
Builds before the fix (beta1, xcost1) FAIL this test.
Usage: fw_homescene_tests.py BUILD"""
import sys, os
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fw_ui_tests as T, struct
from unicorn import UC_HOOK_CODE
e = T.SCR.setup(B); T.frames(e); T.feat(e, 0x19); T.frames(e, 6)
GP = T.SYM['g_prof']; E11 = 0x20013488 + 11 * 12 + 6; HM = T.SYM['hm']
G18P = e.r32(0x20003688 + 0x18)                                   # G18 pointer; scene byte at +0x36
st = {'sc': 0}
T.frames(e, 4); fails = 0
def fb():
    b = e.r32(0x20014a1c); return e.r8(0x80000000 + b * 0xbb800, 0xbb800), e.r8(0x80000000 + (1 - b) * 0xbb800, 0xbb800)
prev = fb()[0]
for sc in (1, 2, 0):
    st['sc'] = sc; e.w8(G18P + 0x36, [sc]); n0 = e.r32(GP + 20); T.frames(e, 4)
    paints = e.r32(GP + 20) - n0; hs = e.r8(HM + 4 + 4 + 20 + 4, 1)[0]; f, g = fb()
    ok = paints > 0 and hs == sc and f == g and f != prev
    print('  %-4s scene -> %d: home paints %d, hm.scene %d, buffers equal %s, picture changed %s' % ('OK' if ok else 'FAIL', sc + 1, paints, hs, f == g, f != prev))
    fails += not ok; prev = f
print('homescene tests %s: %s' % (B, 'ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
