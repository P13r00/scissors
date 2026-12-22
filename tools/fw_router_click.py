#!/usr/bin/env python3
"""[EMULATED] router on<->off switch continuity (HW bug 2026-12-18, fw_spec.md "M2-dev"): steady 200 Hz sine through the
chain, route B={DLY} auto anchors 0 dB toggled on/off; period residual |y[n]-y[n-240]| around each switch vs baseline.
Usage: fw_router_click.py BUILD [--wav]   (exit 1 if any switch > 3x baseline max)"""
import sys, os, math
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import fw_router_tests as RT
from fw_render import SR
P = 240
ROUTE = (0x80, 0x10, 0xff, 0x00)
NB = int(0.9 * SR) // 8
sw = {int(t * SR) // 8: r for t, r in ((0.15, ROUTE), (0.40, (0, 0, 0, 0)), (0.65, ROUTE))}
x = [0.1 * math.sin(2 * math.pi * 200 * i / SR) for i in range(NB * 8)]
def fn(a, b):
    if b in sw: RT.set_route(a, sw[b])
a = RT.make(True); L, R = RT.run(a, x, True, fn)
def fref(a, b):
    if b in sw: a.w8(0x2000002c, [0xff])    # stock rebuild + fade at the same blocks (= stock reorder, no click on HW)
ref = RT.make(False); refL, _ = RT.run(ref, x, False, fref)
e = np.abs(np.array(L) - np.array(refL))   # routed B={DLY} 0 dB == stock serial in steady state (R3)
y = np.array(L); r = np.zeros_like(y); r[P:] = np.abs(y[P:] - y[:-P])
bad = 0; base = []
edges = sorted(sw) + [NB]
for k in range(len(edges) - 1):          # quiet part: from 0.12 s after a switch to the next switch
    c, d = edges[k] * 8 + int(0.12 * SR), edges[k + 1] * 8
    if d > c: base.append(r[c:d].max())
c0 = int(0.05 * SR); base.append(r[c0:edges[0] * 8].max())
bmax = max(base)
print('out rms %.4f; baseline max |r| %.2e' % (np.sqrt(np.mean(y[c0:] ** 2)), bmax))
for b, rt in sorted(sw.items()):
    s = b * 8; seg = r[s:s + int(0.12 * SR)]; j = int(np.argmax(seg))
    per = [np.sqrt(np.mean(y[s + k * P:s + (k + 1) * P] ** 2)) for k in range(-1, 6)]
    print('  switch %s at %.3f s: peak |r| %.2e (x%.1f) at +%.1f ms; per-period rms %s' % (
        'ON ' if rt[1] else 'OFF', s / SR, seg[j], seg[j] / bmax, j / SR * 1000, ' '.join('%.3f' % v for v in per)))
    bad += seg[j] > 3 * bmax
    es = e[s - 8:s + int(0.12 * SR)]; nz = np.nonzero(es > 1e-3)[0]
    print('      vs stock: max |err| %.3f, err > 1e-3 for %.1f ms (from %+.1f ms)' % (es.max(), (nz[-1] - nz[0] + 1) / SR * 1000 if len(nz) else 0, (nz[0] - 8) / SR * 1000 if len(nz) else 0))
    bad += es.max() > 0.01
    print('      |err| per ms:', ' '.join('%.3f' % es[8 + k * 48:8 + (k + 1) * 48].max() for k in range(16)))
if '--wav' in sys.argv:
    from fw_audio import write_wav; write_wav(_REPO + '/work/p9/m2dev/emu_click_%s.wav' % RT.B, L, R)
print('click test: %s' % ('OK' if not bad else '%d/%d switches CLICK' % (bad, len(sw))))
sys.exit(1 if bad else 0)
