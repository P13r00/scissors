#!/usr/bin/env python3
"""[EMULATED] core7d drawing: same action sequence on a REFERENCE build (full repaint, core7c code) and the NEW build
(dirty tiles, back buffer + flip). After every action + settle frames: shown framebuffer must be pixel-identical to the
reference, both buffers identical (sync), and no write into the shown buffer during any frame of the NEW build.
Usage: fw_draw_tests.py NEW [REF=core7d0]"""
import sys, os, hashlib, importlib
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
NEW = sys.argv[1]; REF = sys.argv[2] if len(sys.argv) > 2 else 'core7d0'
sys.path.insert(0, os.path.dirname(__file__))
from unicorn import UC_HOOK_MEM_WRITE
FB0, FBS, LIVE, BUF = 0x80000000, 0xbb800, 0x20003688, 0x20014a1c

def seq(B, watch):
    sys.argv = [sys.argv[0], B]
    import fw_ui_tests as T; T = importlib.reload(T)
    e = T.SCR.setup(B); T.frames(e)
    bad = {'shown': 0}; cur = {'b': 0}
    if watch:
        def wr(uc, acc, a, sz, v, _):
            if (a - FB0) // FBS == cur['b']: bad['shown'] += 1
        e.uc.hook_add(UC_HOOK_MEM_WRITE, wr, begin=FB0, end=FB0 + 2 * FBS - 1)
    def settle(n=6):
        for _ in range(n): cur['b'] = e.r32(BUF); e.call(T.DRAW0, limit=400_000_000)
        b = e.r32(BUF); f = e.r8(FB0 + b * FBS, FBS); g = e.r8(FB0 + (1 - b) * FBS, FBS)
        return hashlib.sha1(f).hexdigest()[:10], f == g, f
    lv = e.r32(LIVE); out = []
    def step(tag, act):
        act(); h, same, f = settle(); out.append((tag, h, same, f))
    step('home on', lambda: T.feat(e, 0x19))
    step('home CTRL', lambda: e.w8(lv + 122, [(e.r8(lv + 122, 1)[0] & ~0x1f) | 3]))
    step('home routing', lambda: e.w8(lv + 132, [e.r8(lv + 132, 1)[0] ^ 0x10]))
    step('home theme off', lambda: T.feat(e, 0x09))
    step('edit flag', lambda: T.feat(e, 0x1b))
    step('edit open', lambda: T.enc(e, 2, 1))
    step('cursor 1', lambda: T.enc(e, 0, 1))
    step('routing on', lambda: (T.enc(e, 0, -1), T.enc(e, 1, 1)))
    step('cursor 3', lambda: T.enc(e, 0, 1, 3))
    step('level A -1', lambda: T.enc(e, 1, -1))
    step('cursor down x6', lambda: T.enc(e, 0, 1, 6))
    step('lane toggle', lambda: T.enc(e, 1, 1))
    step('page next', lambda: T.enc(e, 2, 1))
    step('btn value', lambda: T.enc(e, 1, 1))
    step('page EXP', lambda: T.enc(e, 2, 1, 2))
    step('exp target', lambda: T.enc(e, 1, 1))
    step('page wrap', lambda: T.enc(e, 2, 1))
    step('close', lambda: T.enc(e, 3, 1))
    step('home after close', lambda: None)
    return out, bad['shown']

ref, _ = seq(REF, False); new, shown = seq(NEW, True)
import subprocess
_sy = lambda b: subprocess.run(['arm-none-eabi-nm', _REPO + '/work/fw_patched/%s/blob.elf' % b], capture_output=True, text=True).stdout
FOOT = ('ed_take_key' in _sy(NEW)) != ('ed_take_key' in _sy(REF))
NOXS = (' xslot_prepare' in _sy(REF)) and (' xslot_prepare' not in _sy(NEW))   # beta: no CPU meter, EXTRA rows 'not in this firmware'
fails = 0
print('== core7d drawing: %s vs reference %s (shown frame after each action)' % (NEW, REF))
for (t, h0, s0, f0), (t1, h1, s1, f1) in zip(ref, new):
    ok = f0 == f1 and s1; note = ''
    if not ok and s1 and FOOT and t not in ('home on', 'home CTRL', 'home routing', 'home theme off', 'edit flag', 'close', 'home after close'):
        import numpy as np                                    # core7d hint text (big knob) vs core7c: footer band only
        a = np.frombuffer(f0, '<u2').reshape(800, 480); b = np.frombuffer(f1, '<u2').reshape(800, 480)
        if (a[:, :446] == b[:, :446]).all() and (a[600:, 446:] == b[600:, 446:]).all(): ok = True; note = ' (footer hint differs: input map)'
    if not ok and s1 and NOXS and t.startswith(('edit', 'cursor', 'routing', 'level', 'lane', 'page', 'btn', 'exp')):
        import numpy as np                                    # allowed: CPU meter (x>=540, y<45) + EXTRA rows (y 346..405, x>=240)
        a = np.frombuffer(f0, '<u2').reshape(800, 480).copy(); b = np.frombuffer(f1, '<u2').reshape(800, 480).copy()
        for m in (a, b): m[540:, :45] = 0; m[:, 346:436] = 0   # rows 5..7: EXTRA hidden, S/R MODE moved up
        if FOOT: a[:, 446:] = b[:, 446:] = 0
        if (a == b).all(): ok = True; note = ' (no xslot: CPU meter / EXTRA rows differ, as intended)'
    if not ok:
        fails += 1
        import numpy as np
        a = np.frombuffer(f0, '<u2').reshape(800, 480); b = np.frombuffer(f1, '<u2').reshape(800, 480); d = np.argwhere(a != b)
        extra = ' %d px differ, x %d..%d y %d..%d' % (len(d), d[:, 0].min(), d[:, 0].max(), d[:, 1].min(), d[:, 1].max()) if len(d) else ''
    else: extra = ''
    print('  %-4s %-18s ref %s new %s buffers-synced %s%s%s' % ('OK' if ok else 'FAIL', t, h0, h1, s1, extra, note))
print('  %-4s writes into the shown buffer during NEW frames: %d' % ('OK' if shown == 0 else 'FAIL', shown)); fails += shown != 0
print('draw tests:', 'ALL OK' if not fails else '%d FAILED' % fails)
sys.exit(1 if fails else 0)
