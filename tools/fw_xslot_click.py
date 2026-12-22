#!/usr/bin/env python3
"""[EMULATED] extra slot on lane B: lane switch continuity (fw_spec.md "router click FIXED" follow-up, item 'M6 lane B').
Setup: WAH off (bypass) on lane B, X1 = extra DLY anchored after WAH, lanes 0 dB, merge right after WAH. Then
  routing OFF: out = X1 serial (dry + wet)          routing ON: A = in, B = X1 wet only -> A + B = the same signal.
So toggling routing must not change the output at all (float rounding only). The old xslot_run switched the model's
internal dry target 1<->0 (the model glides it ~8 ms) -> doubled / missing dry at every switch = click.
Usage: fw_xslot_click.py BUILD   (exit 1 on failure)"""
import sys, os, math
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
sys.argv[1:] = [B]
sys.path.insert(0, os.path.dirname(__file__))
import fw_xslot_tests as XT
RT = XT.RT
from fw_render import SR
NB = int(0.8 * SR) // 8
x = [0.1 * math.sin(2 * math.pi * 200 * i / SR) for i in range(NB * 8)]
ROUTE = (0x01, 0x10, 0x00, 0x00)        # lane B = {WAH}, split before WAH, merge after WAH (S = M = 0), 0 dB / 0 dB
sw = {int(t * SR) // 8: r for t, r in ((0.2, ROUTE), (0.4, (0, 0, 0, 0)), (0.6, ROUTE))}
def make():
    a = RT.make(True); a.w8(RT.RR.LIVE + 0, [a.r8(RT.RR.LIVE)[0] | 0x40])      # WAH off
    live = a.r8(RT.RR.LIVE, 0x8e); XT.set_ext(a, [XT.xdesc('DLY', 3, 0, live)]); return a
def toggles(a, b):
    if b in sw: RT.set_route(a, sw[b])
ref = make(); rL, rR = RT.run(ref, x, True)                 # routing off throughout
a = make(); L, R = RT.run(a, x, True, toggles)
act = a.r8(XT.SYM['xs'] + 10)[0]
err = [max(abs(p - q) for p, q in zip(L[k * 8:k * 8 + 2400], rL[k * 8:k * 8 + 2400])) for k in sorted(sw)]
wet = math.sqrt(sum(v * v for v in rL[-4800:]) / 4800)
ok = act == 1 and all(e < 1e-5 for e in err) and wet > 1e-3
for k, e in zip(sorted(sw), err): print('  switch at %.2f s: max |out - no-switch| over 50 ms = %.2e' % (k * 8 / SR, e))
print('  extra active %d, out rms %.4f' % (act, wet))
print('xslot lane-B click: %s' % ('ALL OK' if ok else 'FAILED')); sys.exit(0 if ok else 1)
