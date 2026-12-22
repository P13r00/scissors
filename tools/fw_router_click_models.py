#!/usr/bin/env python3
"""[EMULATED] router switch-click sweep over every MOD/DLY/RVB model: B = {that block}, auto anchors, 0 dB; routing ON at
0.10 s, OFF at 0.25 s; error vs stock executor with a forced rebuild at the same blocks. Click = transient error in the first
10 ms after a switch > 2x the steady error 30-60 ms after it (+1e-3). Usage: fw_router_click_models.py BUILD"""
import sys, os, math, io, contextlib
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
import fw_router_tests as RT
from fw_render import SR
CASES = [('MOD', 6, 15, (0x40, 0x10, 0xff, 0)), ('DLY', 7, 8, (0x80, 0x10, 0xff, 0)), ('RVB', 8, 6, (0x00, 0x11, 0xff, 0))]
S_ON, S_OFF, NB = int(0.10 * SR) // 8, int(0.25 * SR) // 8, int(0.40 * SR) // 8
x = [0.1 * math.sin(2 * math.pi * 200 * i / SR) for i in range(NB * 8)]
bad = 0
for name, bid, n, route in CASES:
    for m in range(1, n + 1):
        RT.ON = {6: 0x01, 7: 0x02, 8: 0x02}; RT.ON[bid] = m
        def fn(a, b):
            if b == S_ON: RT.set_route(a, route)
            if b == S_OFF: RT.set_route(a, (0, 0, 0, 0))
        def fr(a, b):
            if b in (S_ON, S_OFF): a.w8(0x2000002c, [0xff])
        with contextlib.redirect_stdout(io.StringIO()):
            a = RT.make(True); L, _ = RT.run(a, x, True, fn)
            r = RT.make(False); R, _ = RT.run(r, x, False, fr)
        e = np.abs(np.array(L) - np.array(R)); out = []
        for s in (S_ON, S_OFF):
            s *= 8; tr = e[s:s + int(0.01 * SR)].max(); st = e[s + int(0.03 * SR):s + int(0.06 * SR)].max()
            c = tr > 2 * st + 1e-3; bad += c; out.append('%.3f/%.3f%s' % (tr, st, ' CLICK' if c else ''))
        print('%s %2d  ON trans/steady %s   OFF %s' % (name, m, out[0], out[1]), flush=True)
print('model sweep %s: %s' % (RT.B, 'OK' if not bad else '%d switches CLICK' % bad))
sys.exit(1 if bad else 0)
