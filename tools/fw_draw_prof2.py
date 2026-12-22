#!/usr/bin/env python3
"""[EMULATED] core7d UI redraw cost per scenario, whole page-0 frames (stock draw + renderer + our code), until the screen
settles (both buffers). Counts instructions, framebuffer writes, writes into the SHOWN buffer (LCDIF current = buf
0x20014a1c before the frame), flips.  Usage: fw_draw_prof2.py BUILD [BUILD2 ...]  -> SUMMARY table."""
import sys, os, collections
TOP = '--top' in sys.argv
BUILDS = [a for a in sys.argv[1:] if not a.startswith('--')] or ['core7c']
import bisect
sys.path.insert(0, os.path.dirname(__file__))
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
import importlib

FB0, FBS = 0x80000000, 0xbb800
LIVE = 0x20003688

def run(B):
    sys.argv = [sys.argv[0], B]
    import fw_ui_tests as T; T = importlib.reload(T)
    e = T.SCR.setup(B); T.frames(e)
    st = {'n': 0, 'fb': 0, 'shown': 0, 'cur': 0}
    syms = sorted((a & ~1, n) for n, a in T.SYM.items() if a < 0x70000000); addrs = [a for a, _ in syms]
    fn = collections.Counter()
    def name(pc):
        i = bisect.bisect_right(addrs, pc) - 1
        if i >= 0 and pc - addrs[i] < 0x1000: return syms[i][1]
        return 'stock_%05x' % (pc & ~0xff)
    def code(uc, pc, sz, _):
        st['n'] += 1
        if TOP: fn[name(pc)] += 1
    def wr(uc, acc, addr, sz, val, _):
        st['fb'] += 1
        if (addr - FB0) // FBS == st['cur']: st['shown'] += 1
    hk = []
    def on():
        hk.append(e.uc.hook_add(UC_HOOK_CODE, code)); hk.append(e.uc.hook_add(UC_HOOK_MEM_WRITE, wr, begin=FB0, end=FB0 + 2 * FBS - 1))
    def off():
        while hk: e.uc.hook_del(hk.pop())
    def measure(nf=4):
        for k in st: st[k] = 0
        fn.clear()
        flips = 0; on()
        for _ in range(nf):
            st['cur'] = e.r32(0x20014a1c); b0 = st['cur']; e.call(T.DRAW0, limit=400_000_000); flips += e.r32(0x20014a1c) != b0
        off()
        if TOP and st['n'] > 200000: print(B, 'top:', ', '.join('%s %d' % x for x in fn.most_common(8)))
        return dict(st, flips=flips)
    res = collections.OrderedDict()
    T.feat(e, 0x19); T.frames(e, 4)                          # UI | HOME | THEME
    res['home idle'] = measure()
    lv = e.r32(LIVE); v = e.r8(lv + 122, 1)[0]; e.w8(lv + 122, [(v & ~0x1f) | (2 if (v & 0x1f) != 2 else 3)])
    res['home CTRL value'] = measure()
    e.w8(lv + 122, [v]); T.frames(e, 4)
    T.feat(e, 0x1b); T.frames(e, 4)
    T.enc(e, 2, 1); res['edit open'] = measure()
    res['edit idle'] = measure()
    T.enc(e, 0, 1); res['edit cursor'] = measure()
    T.enc(e, 0, 1, 2); T.frames(e, 4); T.enc(e, 1, -1); res['edit value (LEVEL A)'] = measure()
    return res

allr = {B: run(B) for B in BUILDS}
print('SUMMARY instructions / FB writes / writes into the SHOWN buffer / flips, 4 frames per scenario')
for sc in next(iter(allr.values())):
    print('  %-22s ' % sc + '   '.join('%s %9d %7d %7d %d' % (B, r[sc]['n'], r[sc]['fb'], r[sc]['shown'], r[sc]['flips']) for B, r in allr.items()))
