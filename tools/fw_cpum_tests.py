#!/usr/bin/env python3
"""[EMULATED] tests for M5 CPU measurement (feature 'cpum', needs router+ext). Usage: fw_cpum_tests.py [build=core5]
DWT CYCCNT emulated as an instruction counter (1 cycle per instruction): CPI on the unit is the unknown M5 measures;
here we check the mechanism: transparency (audio bit-exact, pointers restored), per-block attribution, totals, drops,
and the op 0x5A sub 8/9 message path."""
import sys, os, struct, math, time
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else 'core5'
sys.argv = [sys.argv[0], B]
import fw_router_tests as RT
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from fw_render import pluck, SR
CYC = 0xE0001004
SYM, REC0 = RT.SYM, RT.REC0
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

def dwt(a):
    """instruction-count CYCCNT; st['jump'] = block index at which a read sees CYCCNT reset (SDK delay emulation)"""
    st = dict(c=0, jump=None, blk=-1)
    def code(uc, ad, sz, u): st['c'] += 1
    def rd(uc, access, addr, size, value, u):
        if st['jump'] is not None and st['blk'] == st['jump']: st['c'] = 0; st['jump'] = None
        uc.mem_write(CYC, struct.pack('<I', st['c'] & 0xffffffff))
    def wr(uc, access, addr, size, value, u): st['c'] = value
    a.uc.hook_add(UC_HOOK_CODE, code)
    a.uc.hook_add(UC_HOOK_MEM_READ, rd, begin=CYC, end=CYC + 3)
    a.uc.hook_add(UC_HOOK_MEM_WRITE, wr, begin=CYC, end=CYC + 3)
    return st

def ctl(a, fl): a.call(SYM['cpum_ctl'], fl)
OUT = 0x20066000
def g7(b, k): v = 0; [v := v << 7 | x for x in b[:k]]; return v
def acc(b): return dict(n=g7(b, 4), sum=g7(b[4:], 7), max=g7(b[11:], 4))
def page(a, p):
    a.call(SYM['cpum_page'], p, OUT); return a.r8(OUT, 96 if p < 2 else 43)
def read(a):
    recs = []
    for p in (0, 1):
        b = page(a, p)
        for i in range(6): r = b[16 * i:16 * i + 16]; recs.append(dict(id=r[0], **acc(r[1:])))
    t = page(a, 2)
    return recs, dict(on=t[0], dropped=g7(t[1:], 4), cal=g7(t[5:], 4), exe=acc(t[9:]), per=acc(t[24:]), pmin=g7(t[39:], 4))

def fns(a): return [a.r32(REC0 + i * 0x1c + 12) for i in range(12)]

if __name__ == '__main__':
    t0 = time.time()
    NB = 2400                                   # 50 ms
    x = RT.pluck(NB, t0=0.002, dur=0.04)
    ref = RT.make(False); refL, refR = RT.run(ref, x, False)
    exp_fns = fns(ref)

    print('== C0 measurement off (dormant): audio bit-exact vs stock, records untouched, no samples')
    a = RT.make(True); st = dwt(a); L, R = RT.run(a, x, True)
    recs, tot = read(a)
    check(L == refL and R == refR, 'audio bit-exact')
    check(fns(a) == exp_fns and sum(r['n'] for r in recs) == 0 and tot['exe']['n'] == 0, 'fn pointers stock, 0 samples')

    print('== C1 on, routing off (stock executor): bit-exact, per-block attribution, totals')
    a = RT.make(True); st = dwt(a)
    nb = NB // 8
    def fn(a, b):
        st['blk'] = b
        if b == 20: ctl(a, 3)                    # enable + reset after warm-up
    L, R = RT.run(a, x, True, fn); ctl(a, 0)
    recs, tot = read(a)
    check(L == refL and R == refR, 'audio bit-exact with thunks')
    check(fns(a) == exp_fns, 'fn pointers restored after every executor call')
    ns = {r['n'] for r in recs}
    check(ns == {nb - 20}, 'every record sampled once per block: n=%s (blocks %d)' % (sorted(ns), nb - 20))
    check([r['id'] for r in recs] == RT.STOCK, 'record ids = chain order %s' % [r['id'] for r in recs])
    mean = {r['id']: r['sum'] / max(1, r['n']) for r in recs}
    cal = tot['cal']
    print('     cal (thunk overhead) %d; per-block mean instr: %s' % (cal, ' '.join('%d:%.0f' % (i, mean[i]) for i in RT.STOCK)))
    # independent reference: tools/fw_cpu.py counts (work/p7/cpu_results.txt) for the models RR.make uses: MOD 1, DLY 2, RVB 2
    exp = {6: 3170, 7: 2566, 8: 11261}
    for bid, e in exp.items():
        m = mean[bid] - cal
        check(abs(m - e) / e < 0.05, 'block %d mean-cal %.0f vs fw_cpu %d (%.1f %%)' % (bid, m, e, 100 * (m - e) / e))
    bsum = sum(mean.values()); em = tot['exe']['sum'] / tot['exe']['n']
    check(tot['exe']['n'] == nb - 20 and bsum < em < bsum + 8000,
          'executor mean %.0f = blocks %.0f + %.0f fades/build (fw_cpu chain overhead ~5.9k)' % (em, bsum, em - bsum))
    pm = tot['per']['sum'] / max(1, tot['per']['n'])
    check(tot['per']['n'] == nb - 21 and abs(pm - em) < 0.1 * em, 'period n %d mean %.0f (emulator: no other code between calls)' % (tot['per']['n'], pm))
    check(tot['dropped'] == 0 and tot['on'] == 0, 'no drops; off after ctl(0)')

    print('== C2 CYCCNT reset (SDK delay) during the run -> sample dropped, no huge values')
    a = RT.make(True); st = dwt(a)
    def fn2(a, b):
        st['blk'] = b
        if b == 5: ctl(a, 3)
        if b == 40: st['jump'] = 40
    RT.run(a, x[:8 * 80], True, fn2); recs, tot = read(a)
    mx = max(r['max'] for r in recs)
    check(tot['dropped'] >= 1 and mx < 100000, 'dropped %d, largest block sample %d' % (tot['dropped'], mx))

    print('== C3 on with routing active (R3: B={DLY}) -> audio == routing without measurement')
    route = (0x80, 0x10, 0xff, 0x00)
    r0 = RT.make(True, route=route); L0, R0 = RT.run(r0, x, True)
    a = RT.make(True, route=route); st = dwt(a)
    L, R = RT.run(a, x, True, lambda a, b: ctl(a, 3) if b == 20 else None); ctl(a, 0)
    recs, tot = read(a)
    check(L == L0 and R == R0, 'audio bit-exact (router path)')
    check(fns(a) == fns(r0) and {r['n'] for r in recs} == {nb - 20}, 'pointers restored, all records sampled')

    print('== C4 toggle off mid-run -> sampling stops, pointers stock')
    a = RT.make(True); st = dwt(a)
    RT.run(a, x[:8 * 60], True, lambda a, b: ctl(a, 3) if b == 10 else (ctl(a, 0) if b == 30 else None))
    recs, tot = read(a)
    check({r['n'] for r in recs} == {20} and fns(a) == exp_fns, 'n=%s, pointers stock' % sorted({r['n'] for r in recs}))

    print('== C5 op 0x5A sub 8/9 through the SysEx hook')
    import fw_ext_tests as XT
    e = XT.setup()
    XT.send(e, XT.op5a(1, 8, [3])); op, mode, d = XT.last_reply(e)
    check(op == 0x5a and d == bytes([8, 1]), 'sub 8 enable -> %s' % d.hex())
    XT.send(e, XT.op5a(0, 9, [0])); op, mode, d = XT.last_reply(e)
    check(op == 0x5a and len(d) == 2 + 96 and d[:2] == bytes([9, 0]) and max(d) < 0x80, 'sub 9 page 0: %d B, 7-bit' % len(d))
    XT.send(e, XT.op5a(0, 9, [2])); op, mode, d = XT.last_reply(e)
    check(len(d) == 2 + 43 and d[2] == 1, 'sub 9 page 2: %d B, on=%d' % (len(d), d[2]))
    XT.send(e, XT.op5a(0, 9, [3])); op, mode, d = XT.last_reply(e)
    check(d[:2] == bytes([0x7f, 9]), 'bad page -> error %s' % d.hex())
    XT.send(e, XT.op5a(1, 8, [0])); op, mode, d = XT.last_reply(e)
    check(d == bytes([8, 0]), 'sub 8 disable -> %s' % d.hex())

    print('cpum tests: %s (%.0f s)' % ('ALL OK' if not fails else '%d FAILED' % fails, time.time() - t0))
    sys.exit(1 if fails else 0)
