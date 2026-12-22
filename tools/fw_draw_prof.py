#!/usr/bin/env python3
"""[EMULATED] profile one UI redraw: instructions per function, framebuffer pixel writes, XIP (flash) data reads.
Usage: fw_draw_prof.py BUILD [home|edit]   -> SUMMARY on stdout (top functions only)."""
import sys, os, collections, bisect
B = sys.argv[1]; WHAT = sys.argv[2] if len(sys.argv) > 2 else 'home'
sys.argv = [sys.argv[0], B]
sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ
import subprocess

syms = sorted((a & ~1, n) for n, a in T.SYM.items() if 0x0 <= a < 0x70000000)
addrs = [a for a, _ in syms]
def name(pc):
    i = bisect.bisect_right(addrs, pc) - 1
    if i >= 0 and pc - addrs[i] < 0x2000: return syms[i][1]
    return 'stock_%05x' % (pc & ~0xff) if pc < 0x60000000 else 'xip_%08x' % (pc & ~0xff)

e = T.SCR.setup(B); T.frames(e)
flags = 0x19 if WHAT == 'home' else 0x1b
T.feat(e, flags); T.frames(e, 3)                       # settle: first draws done
if WHAT == 'home':                                     # force one content change
    e.w32(T.SYM['hm'] + 4, e.r32(T.SYM['hm'] + 4) ^ 1)   # hm.hash changed -> full redraw, as on any content change
else:                                                  # open editor + one cursor step
    T.ev(e, 2, 2); T.frames(e, 2); T.ev(e, 1, 2)

cnt = collections.Counter(); st = {'fb': 0, 'xipr': 0, 'n': 0}
def code(uc, pc, sz, _): cnt[name(pc)] += 1; st['n'] += 1
def wr(uc, acc, addr, sz, val, _):
    if 0x80000000 <= addr < 0x80000000 + 4 * 0xbb800: st['fb'] += 1
def rd(uc, acc, addr, sz, val, _):
    if 0x60000000 <= addr < 0x70000000: st['xipr'] += 1
h = [e.uc.hook_add(UC_HOOK_CODE, code), e.uc.hook_add(UC_HOOK_MEM_WRITE, wr, begin=0x80000000, end=0x80000000 + 4 * 0xbb800),
     e.uc.hook_add(UC_HOOK_MEM_READ, rd, begin=0x60000000, end=0x6fffffff)]
T.frames(e, 1)
for x in h: e.uc.hook_del(x)
print('SUMMARY %s %s: %d instructions, %d framebuffer writes, %d flash(XIP) data reads' % (B, WHAT, st['n'], st['fb'], st['xipr']))
for n, c in cnt.most_common(12): print('  %-28s %9d  %4.1f %%' % (n, c, 100 * c / max(st['n'], 1)))
