#!/usr/bin/env python3
"""[EMULATED] F3 (core7) light spillover: tail end at -70 dBFS (default) vs -100 dBFS (old) / cap; tunable over op 0x5A sub 11;
budget: spill costs only OVH once its tail has ended (live model = chain block). Usage: fw_spill_f3_tests.py BUILD"""
import sys, os
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_xslot_tests as XT, fw_ext_tests as X
from fw_render import pluck, SR
RT, SYM = XT.RT, XT.SYM
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/fwpatch'); import gen_tables as GT
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
SPT = SYM['sp'] + 44                                           # struct sp: s8 tail[2] at +44 (init2 live2 cur2 held2 curp18 heldp18)
K1 = int(0.25 * SR) // 8
def run(nblk, cfg=None, change_to=None, rec=None):
    a = RT.make(True); a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], 0x20)
    RT.run(a, [0.0] * 8, True)
    if cfg: X.send(a, X.op5a(1, 11, cfg)); r = X.last_reply(a); assert r and r[2][0] == 11, r
    m0 = a.r8(RT.RR.LIVE + 7)[0]; new = 1 if (m0 & 0x3f) != 1 else 3; ends = [None]
    def fn(a2, b):
        if b == K1: a2.w8(RT.RR.LIVE + 7, [(m0 & 0x40) | new])
        if b > K1 and ends[0] is None and a2.r8(SPT)[0] == 0xff: ends[0] = b
        if rec is not None and b in rec: rec[b] = a2.r32(SYM['xs'] + 12)
    x = pluck(nblk * 8, t0=0.01, dur=0.15)
    RT.run(a, x, True, fn)
    return a, ends[0], m0 & 0x3f, new
N = int(2.2 * SR) // 8
a, e70, m0, new = run(N)
a, e100, _, _ = run(N, cfg=[100, 12])
t = lambda b: (b - K1) * 8 / SR if b else None
check(e70 is not None and (e100 is None or e70 < e100), 'default -70 dBFS: tail ends %.2f s after the change; -100 dBFS: %s' % (
    t(e70) or -1, '%.2f s' % t(e100) if e100 else 'still ringing at %.1f s' % ((N - K1) * 8 / SR)))
a, ec, _, _ = run(int(1.6 * SR) // 8, cfg=[120, 1])
check(ec is not None and abs(t(ec) - 1.0) < 0.01, 'cap 1 s (threshold -120 dBFS): tail ends at %.3f s' % (t(ec) or -1))
X.send(a, X.op5a(1, 11, [30, 5])); r = X.last_reply(a)
check(r and r[2][0] == 0x7f, 'out-of-range config (-30 dBFS) rejected')
print('== budget: spill weight = running tail model + OVH; after the tail: OVH only')
rec = {K1 - 2: None, K1 + 4: None}
a, ee, m0, new = run(N, rec=rec)
rec[ee + 4] = None; a, ee2, _, _ = run(ee + 8, rec=rec)
lv = a.r8(RT.RR.LIVE, 0x8e)
def chain(live): return GT.RESIDENT + sum(GT.W[tt][(live[GT.W_BYTE[tt]] & 0x3f) if (live[GT.W_BYTE[tt]] & 0x3f) < len(GT.W[tt]) else 0] for tt in GT.W_TYPES)
wold = GT.W['DLY'][m0]
check(rec[K1 + 4] == chain(lv) + wold + GT.XS_OVH, 'tail running: load %s = chain %d + old DLY model %d + OVH %d' % (rec[K1 + 4], chain(lv), wold, GT.XS_OVH))
check(rec[ee + 4] == chain(lv) + GT.XS_OVH, 'tail ended: load %s = chain + OVH (%d)' % (rec[ee + 4], chain(lv) + GT.XS_OVH))
print('spill F3 tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
