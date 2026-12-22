#!/usr/bin/env python3
"""[EMULATED] core7c (b): multi-frame run of the play page with the editor open. Per frame: page-0 draw (FUN_23196, the
stock renderer via hk_render0 -> ui_edit_render), counts editor draw() calls, stock primitive calls (10028/10138/10264/102aa),
flips (0x2001478c / buf 0x20014a1c) and framebuffer hashes. Usage: fw_edit_frames.py [build=core7b] [frames=12]"""
import sys, os, hashlib, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'core7b'; NF = int(sys.argv[2]) if len(sys.argv) > 2 else 12
P = _REPO + '/work/fw_patched/%s/' % B
import fw_screen as SCR
from unicorn import UC_HOOK_CODE
SYM = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True,
       text=True).stdout.splitlines() if len(l.split()) == 3}
e = SCR.setup(B)
import fw_ext_tests as X
cnt = {}
WATCH = {SYM['draw']: 'ed.draw', 0x10028: 'blitA', 0x10138: 'blitB', 0x10264: 'rect', 0x102aa: 'full', 0x10300: 'fbcopy',
         0x103b6: 'render', SYM['ui_edit_render']: 'ui_edit_render'}
def hk(uc, a, sz, ud):
    n = WATCH.get(a)
    if n: cnt[n] = cnt.get(n, 0) + 1
for a in WATCH: e.uc.hook_add(UC_HOOK_CODE, hk, begin=a, end=a)
fbh = lambda: [hashlib.sha1(e.r8(0x80000000 + b * 0xbb800, 0xbb800)).hexdigest()[:8] for b in (0, 1)]
def frame(tag):
    cnt.clear(); e.call(0x23196, limit=400_000_000)
    print('%-8s buf=%d flipcnt=%d fb=%s %s' % (tag, e.r32(0x20014a1c), e.r32(0x2001478c), fbh(), dict(sorted(cnt.items()))))
for i in range(3): frame('stock%d' % i)
X.send(e, X.op5a(1, 10, [0x03]))                                 # UI | EDIT
for i in range(3): frame('ui%d' % i)
e.w8(0x20014a98 + 8 + 2, [2]); e.call(0x8408, limit=50_000_000)  # ENC3 (event k=2) opens
print('ed.open', e.r8(SYM['ed'] + 8, 1)[0])
tot = {}
for i in range(NF):
    frame('ed%d' % i)
    for k, v in cnt.items(): tot[k] = tot.get(k, 0) + v
ok = tot.get('ed.draw', 0) == 2 and sum(tot.get(k, 0) for k in ('blitA', 'blitB', 'full')) == 0
print('edit frames: %s (editor draw() calls %d over %d frames = once per buffer (core7c) or record + clipped pass of one paint (core7d), stock blits %d)' % (
    'ALL OK' if ok else 'FAILED', tot.get('ed.draw', 0), NF, sum(tot.get(k, 0) for k in ('blitA', 'blitB', 'full'))))
sys.exit(0 if ok else 1)
