#!/usr/bin/env python3
"""[EMULATED] M8 spillover across models (FEAT_SPILL). Chain from fw_router_tests (MOD/DLY/RVB on), pluck, then the DLY
model changes while its tail rings (input silent by then):
  spill ON : out == the same run without a model change (old model carries the tail, new model gets silence) - bit-exact
  spill OFF: stock behaviour, DLY tail cut (energy after the change << no-change run)
then a second change back (ping-pong: stock slot LIVE again, clone carries the tail) and the tail end releases the clone.
Usage: fw_spill_tests.py BUILD"""
import sys, os, math
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_xslot_tests as XT
RT = XT.RT; SYM = XT.SYM
from fw_render import pluck, SR
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
NB = int(1.6 * SR) // 8 * 8; x = pluck(NB, t0=0.02, dur=0.15)
K1, K2 = int(0.45 * SR) // 8, int(0.9 * SR) // 8
def run(flags, changes, blk=7, xin=None, dly_off=False, budget=None):
    a = RT.make(True); a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], flags)
    if budget: a.w32(SYM['xs_budget'], budget)
    if dly_off: a.w8(RT.RR.LIVE + 7, [a.r8(RT.RR.LIVE + 7)[0] | 0x40])   # DLY off: no delay tail feeding the RVB
    m0 = a.r8(RT.RR.LIVE + blk)[0]
    def fn(a2, b):
        if b in changes: a2.w8(RT.RR.LIVE + blk, [(m0 & 0x40) | changes[b]])
    L, R = RT.run(a, xin or x, True, fn); return a, L, R, m0
E = lambda S, b0, b1: sum(v * v for v in S[b0 * 8:b1 * 8])
a0, L0, R0, m0 = run(0x20, {})
old = m0 & 0x3f; new = 1 if old != 1 else 3
print('== DLY model %d -> %d at %.2f s (tail ringing, input silent)' % (old, new, K1 * 8 / SR))
a1, L1, R1, _ = run(0x20, {K1: new})
d = max(abs(p - q) for p, q in zip(L1[K1 * 8:K2 * 8] + R1[K1 * 8:K2 * 8], L0[K1 * 8:K2 * 8] + R0[K1 * 8:K2 * 8]))
e0 = E(L0, K1, K2)
check(e0 > 1e-4 and d < 1e-6, 'spill ON: max |out - no-change| %.2e until %.2f s (tail energy %.3g)' % (d, K2 * 8 / SR, e0))
a2, L2, R2, _ = run(0x00, {K1: new})
e2 = E(L2, K1 + 120, K2)
check(e2 < 0.3 * E(L0, K1 + 120, K2), 'spill OFF (stock): DLY tail cut (RVB still rings), energy ratio %.3f' % (e2 / max(E(L0, K1 + 120, K2), 1e-30)))
print('== second change back (%d -> %d): stock slot LIVE again, clone carries the tail; finite; tail end releases' % (new, old))
a3, L3, R3, _ = run(0x20, {K1: new, K2: old})
fin = all(math.isfinite(v) for v in L3 + R3)
sp = SYM['sp']
d3 = max(abs(p - q) for p, q in zip(L3[K2 * 8:] + R3[K2 * 8:], L1[K2 * 8:] + R1[K2 * 8:]))
check(fin and d3 < 1e-6, 'back to the stock slot\'s own model: seamless, max |out - single-change run| %.2e' % d3)
print('== the new model plays: 2nd pluck 0.2 s after the change goes through the clone (LIVE)')
K3 = int(0.65 * SR) // 8; x2 = [p + q for p, q in zip(x, [0.0] * (K3 * 8) + pluck(NB - K3 * 8, t0=0.0, dur=0.1))]
a4, L4, R4, _ = run(0x20, {K1: new}, xin=x2)
d4 = E([p - q for p, q in zip(L4, L1)], K3, K3 + 2400)
check(d4 > 1e-3 and all(math.isfinite(v) for v in L4), 'pluck 2 audible through the new model (energy %.3g)' % d4)
print('== RVB (DLY off, so the RVB input is silent): model change while its tail rings -> out == no-change run')
r0 = run(0x20, {}, blk=8, dly_off=True); m8 = r0[3] & 0x3f; n8 = 2 if m8 != 2 else 3
# core7 F3 accounting: a running tail costs its OLD model (here RVB 2 = 19 455 + 300 on a 65 947 chain = 85 702 > 85 001)
# -> refused at the measured budget (stock cut); with room (budget 100 000) the mechanism is seamless as before.
r1 = run(0x20, {K1: n8}, blk=8, dly_off=True, budget=100000)
d5 = max(abs(p - q) for p, q in zip(r1[1][K1 * 8:K2 * 8] + r1[2][K1 * 8:K2 * 8], r0[1][K1 * 8:K2 * 8] + r0[2][K1 * 8:K2 * 8]))
check(d5 < 1e-6 and E(r0[1], K1, K2) > 1e-4, 'RVB %d -> %d with room (budget 100 000): max |diff| %.2e' % (m8, n8, d5))
if 'xslot_spill_warn' in SYM:
    r2 = run(0x20, {K1: n8}, blk=8, dly_off=True)
    d6 = max(abs(p - q) for p, q in zip(r2[1][K1 * 8:K2 * 8], r0[1][K1 * 8:K2 * 8]))
    check(d6 > 1e-3, 'RVB %d -> %d at the measured budget: tail over budget -> refused, stock cut (diff %.2e)' % (m8, n8, d6))
if 'xslot_spill_warn' in SYM:
    print('== F4 spill warnings (xs.swarn/sref via xslot_spill_warn; same arithmetic as admission)')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/fwpatch'); import gen_tables as GT
    def warn_run(flags, budget=None, changes=None, nb=K2):
        a = RT.make(True); a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], flags)
        RT.run(a, x[:8], True)
        if budget is not None: a.w32(SYM['xs_budget'], budget)
        m0 = a.r8(RT.RR.LIVE + 7)[0]
        def fn(a2, b):
            if changes and b in changes: a2.w8(RT.RR.LIVE + 7, [(m0 & 0x40) | changes[b]])
        L, R = RT.run(a, x[:nb * 8], True, fn)
        return a, a.call(SYM['xslot_spill_warn'] & ~1), a.r32(SYM['xs'] + 12), a.r8(SYM['xs'] + 11)[0], L
    a, w, load, over, _ = warn_run(0x20)
    lv = a.r8(RT.RR.LIVE, 0x8e)
    pred = sum(1 << k for k, t in enumerate(('DLY', 'RVB'))
               if load + GT.W[t][(lv[7 + k] & 0x3f) if (lv[7 + k] & 0x3f) < len(GT.W[t]) else 0] + GT.XS_OVH > GT.BUDGET)
    check(w == pred, 'default budget: warn %#x == python prediction %#x (load %d, budget %d)' % (w, pred, load, GT.BUDGET))
    a, w, load, over, _ = warn_run(0x20, budget=load + 1)
    check(w & 3 == 3, 'tight budget (load + 1): both types predicted "won\'t fit": warn %#x' % w)
    a, w, load, over, L5 = warn_run(0x20, budget=load + 1, changes={K1: new})
    e5 = E(L5, K1 + 120, K2); e_ref = E(L0, K1 + 120, K2)
    check(w & 4 and over == 0 and e5 < 0.3 * e_ref,
          'tight budget + DLY model change: tail refused -> latched bit2 (warn %#x), no extra over bit (%d), stock cut (ratio %.3f)' % (w, over, e5 / max(e_ref, 1e-30)))
    a, w, *_ = warn_run(0x00, budget=1000)
    check(w == 0, 'spill flag off: no warnings even at a tiny budget (%#x)' % w)
print('spill tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
