#!/usr/bin/env python3
"""[EMULATED] S2 (core7) runtime CPU-overrun guard: router hk_exec times the executor (DWT CYCCNT, emulated as an instruction
counter by fw_cpum_tests.dwt) while extras/spill are armed; sustained overrun -> shed tails, then X2, then X1; stock blocks
never touched; reset on a scene change; events in XINFO. The threshold is lowered (xs_guard) to emulate an inflated real
cost while admission still admits both extras. Usage: fw_guard_tests.py BUILD"""
import sys, os
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_xslot_tests as XT, fw_cpum_tests as CT
from fw_render import pluck, SR
RT, SYM = XT.RT, XT.SYM
from fw_emu import G18
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
x = pluck(8 * 700, t0=0.01, dur=0.1)
ref = RT.make(False); live = ref.r8(RT.RR.LIVE, 0x8e)
def setup(flags=0x04):
    a = RT.make(True); XT.set_ext(a, [XT.xdesc('DLY', 5, 3, live), XT.xdesc('RVB', 8, 8, live)])
    a.w32(SYM['g_feat'], flags); st = CT.dwt(a); return a, st
act = lambda a: a.r8(SYM['xs'] + 10)[0]
shed = lambda a: a.call(SYM['xslot_shed'] & ~1)
def settle(a, maxblk=6000):                # until both extras are loaded (first load is cycle-bounded since 2026-12-20)
    n = 0
    while act(a) != 3 and n < maxblk: RT.run(a, x[:8 * 40], True); n += 40
    return n
a, st = setup()
print('  (both extras loaded after %d blocks)' % settle(a))
lv0 = a.r8(RT.RR.LIVE, 0x8e)
check(act(a) == 3 and shed(a) == 0, 'normal threshold: both extras active, guard idle (active %d, shed %#x)' % (act(a), shed(a)))
a.w32(SYM['xs_guard'], 1000)                                     # emulate an executor that costs more than the budget
seen = []
def fn(a2, b): seen.append((b, act(a2), shed(a2) & 3))
RT.run(a, x[8 * 120:8 * 400], True, fn)
lv = [s for _, s, _ in seen]
first2 = next((b for b, s, l in seen if l >= 2), None); first3 = next((b for b, s, l in seen if l >= 3), None)
check(first2 is not None and 60 <= first2 <= 70, 'sustained overrun: level 2 (X2 off; no tails to shed -> level 1 skipped) after %s blocks' % first2)
check(first3 is not None and first3 - first2 >= 60, 'still over: level 3 (X1 off) %s blocks later' % (first3 - first2 if first3 else None))
check(seen[-1][1] == 0 and seen[-1][2] == 3 and (shed(a) >> 8) == 2, 'end: no extra active, level 3, 2 events (%#x)' % shed(a))
check(a.r8(RT.RR.LIVE, 0x8e) == lv0, 'stock live chunk untouched (blocks on/off, models, params)')
L, R = RT.run(a, x[:8 * 40], True); L0, R0 = RT.run(ref, x[:8 * 40], False)
d = max(abs(p - q) for p, q in zip(L[-80:], L0[-80:]))
check(all(abs(v) < 10 for v in L), 'output finite and bounded after shedding')
# XINFO over SysEx
import fw_ext_tests as X
X.send(a, X.op5a(0, 6)); r = X.last_reply(a)
check(r and len(r[2]) >= 11 and r[2][9] == 3 and r[2][10] == 2, 'XINFO reports shed level 3, 2 events: %s' % (r[2][9:11].hex() if r else None))
# scene change -> reset
a.w8(G18 + 0x36, [1]); RT.run(a, x[:8 * 4], True)
check(shed(a) & 3 == 0, 'scene change: shed level reset (%#x)' % shed(a))
# short spikes do not fire (leaky counter)
a, st = setup(); settle(a); a.w32(SYM['xs_guard'], 1000)
for k in range(10):
    RT.run(a, x[:8 * 30], True); a.w32(SYM['xs_guard'], 0); RT.run(a, x[:8 * 40], True); a.w32(SYM['xs_guard'], 1000)
a.w32(SYM['xs_guard'], 0)
check(shed(a) == 0 and act(a) == 3, 'bursts of 30 over / 40 under: no shedding (%#x)' % shed(a))
# flags off: guard never runs
a, st = setup(flags=0); RT.run(a, x[:8 * 20], True); a.w32(SYM['xs_guard'], 1000); RT.run(a, x[:8 * 200], True)
check(shed(a) == 0, 'features off (stock chain): guard idle (%#x)' % shed(a))
print('guard tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
