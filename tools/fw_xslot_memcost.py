#!/usr/bin/env python3
"""[EMULATED] memory-access profile of the core6 xslot hang case (unit's 1A + X1 DLY:3@RVB): per audio block, instructions
and data accesses by region (SDRAM 0x8xxxxxxx = uncached/device on the unit [STATIC I2], XIP flash 0x6xxxxxxx, TCM).
Goal: the emulator counts instructions only; on the unit uncached SDRAM stores/loads cost many cycles. Compare the
first-load phase (staging + zero-fill inside the audio IRQ) with the steady state and the FEAT_XSLOT-off chain.
Usage: fw_xslot_memcost.py [build=core6] [blocks=120]"""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
NB = int(sys.argv[2]) if len(sys.argv) > 2 else 120
sys.argv = [sys.argv[0], B, _REPO + '/backups/presets/20261220_pre_core6_resume.mg30patch',
            _REPO + '/backups/presets/20261220_pre_core6_resume.tails.bin', str(NB)]
sys.path.insert(0, os.path.dirname(__file__))
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    import fw_xslot_unit_probe as U          # (its __main__ part does not run on import)
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from fw_render import pluck
from unicorn.arm_const import UC_ARM_REG_PC
UNAL = {}
CPI, SDR, SDW = (float(v) for v in os.environ.get('MEMCOST', '1.76,40,30').split(','))
ODD = {}
RR, XT = U.RR, U.XT

def region(a):
    if 0x80000000 <= a < 0x82000000: return 'sd'
    if 0x60000000 <= a < 0x62000000: return 'fl'
    if a < 0x40000 or 0x20000000 <= a < 0x20080000: return 'tcm'
    if 0x20200000 <= a < 0x20400000: return 'oc'
    return 'io'

def profile(name, flag):
    U.RT.ON = {}
    a = U.RT.make(True, order=U.order)
    XT.FEAT[0] = flag; XT.set_ext(a, [U.X1]); XT.FEAT[0] = True
    x = pluck(NB * 8, t0=0.05, dur=0.25)
    c = {}
    def mem(uc, acc, ad, sz, v, ud):
        k = ('w' if acc == UC_MEM_WRITE else 'r') + region(ad); c[k] = c.get(k, 0) + 1
        if ad >= 0x82000000 or 0x40000000 <= ad < 0x44000000:
            pc = uc.reg_read(UC_ARM_REG_PC); kk = (flag, 'W' if acc == UC_MEM_WRITE else 'R', ad & ~0xff, pc); ODD[kk] = ODD.get(kk, 0) + 1
        if sz > 1 and ad % min(sz, 4):
            pc = uc.reg_read(UC_ARM_REG_PC); UNAL[(flag, pc, sz)] = UNAL.get((flag, pc, sz), 0) + 1
    from unicorn import UC_MEM_WRITE
    globals()['UC_MEM_WRITE'] = UC_MEM_WRITE
    h1 = a.uc.hook_add(UC_HOOK_CODE, lambda uc, ad, sz, ud: c.__setitem__('i', c.get('i', 0) + 1))
    tot = {'base': 0}
    def cyc(uc, acc, ad, sz, v, ud):          # CYCCNT = cost model of everything executed so far
        cur = tot['base'] + int(CPI * c.get('i', 0) + SDR * c.get('rsd', 0) + SDW * c.get('wsd', 0))
        uc.mem_write(0xE0001004, (cur & 0xffffffff).to_bytes(4, 'little'))
    h3 = a.uc.hook_add(UC_HOOK_MEM_READ, cyc, begin=0xE0001004, end=0xE0001007)
    h2 = [a.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, mem, begin=lo, end=hi) for lo, hi in ((0x80000000, 0x81ffffff), (0x60000000, 0x61ffffff), (0x82000000, 0x83ffffff), (0x40000000, 0x43ffffff))]
    rows = []
    for b in range(NB):
        s = struct.pack('<8f', *x[b * 8:b * 8 + 8]); a.w8(RR.CHAIN_IN[0], s); a.w8(RR.CHAIN_IN[1], s)
        tot['base'] += 100000; c.clear()
        a.call(XT.SYM['hk_stub_0'], limit=5_000_000)
        act = a.r8(XT.SYM['xs'] + 10)[0] & 1
        rows.append((b, act, dict(c)))
    a.uc.hook_del(h1); a.uc.hook_del(h3); [a.uc.hook_del(h) for h in h2]
    return rows

def est(c, sd_r, sd_w, fl_r):
    return c.get('i', 0) + sd_r * c.get('rsd', 0) + sd_w * c.get('wsd', 0) + fl_r * c.get('rfl', 0)

if __name__ == '__main__':
    off = profile('off', False); on = profile('on', True)
    K = ('i', 'rsd', 'wsd', 'rfl', 'rtcm', 'wtcm')
    def show(tag, r):
        print('%-22s ' % tag + '  '.join('%s %7d' % (k, r[2].get(k, 0)) for k in K))
    med = lambda rows: sorted(rows, key=lambda r: r[2].get('i', 0))[len(rows) // 2]
    show('OFF median', med(off[5:]))
    eng = next((r[0] for r in on if r[1]), None)
    print('X1 engaged @ block', eng)
    loading = [r for r in on if eng is None or r[0] < eng]
    steady = [r for r in on if eng is not None and r[0] >= eng + 5]
    for r in sorted(loading, key=lambda r: -r[2].get('wsd', 0))[:3]: show('ON loading blk %d' % r[0], r)
    if steady: show('ON steady median', med(steady))
    print('loading blocks: %d; sum SDRAM writes %d, reads %d, flash reads %d' % (len(loading),
          sum(r[2].get('wsd', 0) for r in loading), sum(r[2].get('rsd', 0) for r in loading), sum(r[2].get('rfl', 0) for r in loading)))
    # cycle estimate for a range of per-access costs (uncached SDRAM, device type, SEMC 166 MHz)
    for sr, sw, fr in ((0, 0, 0), (10, 10, 10), (20, 15, 20), (40, 30, 40)):
        worst = max(est(r[2], sr, sw, fr) for r in on)
        print('cost sd_r %2d sd_w %2d fl_r %2d: OFF med %7d | ON loading max %8d | ON steady med %7d   (period 99 600)' % (
            sr, sw, fr, est(med(off[5:])[2], sr, sw, fr), max(est(r[2], sr, sw, fr) for r in loading) if loading else 0,
            est(med(steady)[2], sr, sw, fr) if steady else 0))
    print('unaligned SDRAM/flash accesses (flag, pc, size): count')
    for k, v in sorted(UNAL.items()): print('  ', k[0], hex(k[1]), k[2], v)
    print('peripheral / >32MB SDRAM accesses (flag, R/W, addr&~0xff, pc): count')
    for k, v in sorted(ODD.items(), key=lambda kv: (kv[0][0], kv[0][2], kv[0][3])): print('  ', k[0], k[1], hex(k[2]), hex(k[3]), v)
    cm = lambda r: CPI * r.get('i', 0) + SDR * r.get('rsd', 0) + SDW * r.get('wsd', 0)
    lo = [cm(r[2]) for r in loading[1:]]                                   # block 0 = one-time rt_init bss zeroing
    print('COST MODEL cpi %.2f sd_r %g sd_w %g: OFF med %d | loading blocks max %d | steady med %d | period 99600' % (
        CPI, SDR, SDW, cm(med(off[5:])[2]), max(lo) if lo else 0, cm(med(steady)[2]) if steady else 0))
    for r in sorted(loading[1:], key=lambda r: -cm(r[2]))[:4]: print('   top blk %d cost %d i %d rsd %d wsd %d' % (r[0], cm(r[2]), r[2].get('i', 0), r[2].get('rsd', 0), r[2].get('wsd', 0)))
    print('SUMMARY unaligned sites %d' % len(UNAL))
