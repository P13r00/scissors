#!/usr/bin/env python3
"""[EMULATED] core7c (a): xslot staging/first load under a HW-like cycle model, WITHOUT code hooks.
Cycle model: CYCCNT is an MMIO register (every read calls back) = extra cycles per uncached SDRAM access (MEMCOST
reads,writes; default 40,30 = tools/fw_xslot_memcost.py model, memory hooks only) + a chain cost K that is added right
after the first CYCCNT read of each block (= inside the executor window the router times, before the loader runs), so K
plays the role of the measured chain + resident cost. Instructions themselves are not counted (on the unit they are part
of the measured chain cost; the loader's own instruction overhead is small next to 128 uncached accesses per step).
Why no code hooks: Unicorn mis-tracks the Thumb IT state when code/block hooks are installed — after `itett hi` in
xslot_prepare the following `bl ld_done` and ld_done's first two instructions ran as IT-conditional and were skipped
(cpsr IT bits still set at the bl, [EMULATED 2026-12-20 debug]); without code hooks the same code runs correctly.
Checks: (1) light chain: every timed block (load phase included, prepare bit 0x40) <= W_BUDGET, X1 engages; (2) heavy chain
(base ~12k under the budget): still bounded, load progresses; (3) no room: no load step at all, stall -> refused;
(4) guard cap: budget + guard raised to 92 000 (the 12-20 lock-up setting) -> guard still sheds at W_BUDGET.
Usage: fw_xslot_loadtime_tests.py BUILD"""
import sys, os, struct, re, functools
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core7c1'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_xslot_tests as XT
from fw_render import pluck
print = functools.partial(print, flush=True)
RT, SYM = XT.RT, XT.SYM
SDR, SDW = (int(v) for v in os.environ.get('MEMCOST', '40,30').split(','))
WB = int(re.search(r'#define W_BUDGET (\d+)', open(_REPO + '/tools/fwpatch/weights.h').read()).group(1))
XS = SYM['xs']; ACT, OVER, LDM, LSTOP, STALL, DPREV, LDUSED, STEP_EST, STEPS = 10, 11, 52, 53, 56, 64, 72, 76, 80   # xs layout with NX = 3 (2026-12-27; ctypes-checked)
LD_STALL = 12000
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

u8 = lambda a, o: a.r8(XS + o)[0]
u32 = lambda a, o: struct.unpack('<I', a.r8(XS + o, 4))[0]
x = pluck(8 * 6000, t0=0.01, dur=0.1)
REF = RT.make(False); LIVE = REF.r8(RT.RR.LIVE, 0x8e)

# Uncached SDRAM the xslot path touches (xslot_assets.h): clone work RAM X1/X2 0x80580000.., staging/fake/out/aux pages
# 0x80640000/0x80650000, data pack 0x80660000; blob .bss 0x81fb0000 (xs, sp, ...). Backed as MMIO (python bytearray):
# memory hooks would instrument the TBs and trigger the IT-state bug, MMIO callbacks do not. Stock chain SDRAM (delay lines
# of the original blocks) is part of K.
_ram = [l for l in open(RT.P + 'link.ld').read().splitlines() if 'RAM (rw)' in l][0]
_ram_lo = int(_ram.split('ORIGIN =')[1].split(',')[0], 16)
MMIO_RAM = ((0x80580000, 0xf0000),) + (((0x81fb0000, 0x10000),) if _ram_lo >= 0x80000000 else ())   # 2026-12-27: .bss in DTCM
def mmio_ram(a, base, size, on_r, on_w):
    mem = bytearray(a.r8(base, size)); a.uc.mem_unmap(base, size)
    def rd(uc, off, sz, u): on_r(uc, 0, base + off, sz, 0, u); return int.from_bytes(mem[off:off + sz], 'little')
    def wr(uc, off, sz, v, u): on_w(uc, 0, base + off, sz, v, u); mem[off:off + sz] = (v & ((1 << 8 * sz) - 1)).to_bytes(sz, 'little')
    a.uc.mmio_map(base, size, rd, None, wr, None)
    orig_r8, orig_w8 = a.r8, a.w8                       # host-side reads/writes of these ranges go to the backing store
    def r8(ad, n=1):
        if base <= ad < base + size: return bytes(mem[ad - base:ad - base + n])
        return orig_r8(ad, n)
    def w8(ad, b):
        if base <= ad < base + size: mem[ad - base:ad - base + len(b)] = bytes(b); return
        return orig_w8(ad, b)
    a.r8, a.w8 = r8, w8
    a.r32 = lambda ad: struct.unpack('<I', a.r8(ad, 4))[0]; a.w32 = lambda ad, v: a.w8(ad, struct.pack('<I', v))

def setup(K, flags=0x04):
    a = RT.make(True); XT.set_ext(a, [XT.xdesc('DLY', 5, 3, LIVE)]); a.w32(SYM['g_feat'], 0)
    st = dict(c=0, K=K, arm=False, pos=0)
    def sd_r(uc, acc, ad, sz, v, u): st['c'] += SDR
    def sd_w(uc, acc, ad, sz, v, u): st['c'] += SDW
    def cyc(uc, off, sz, u):
        if off != 4: return 0
        v = st['c']
        if st['arm']: st['arm'] = False; st['c'] += st['K']        # chain cost inside the timed window
        return v & 0xffffffff
    for base, size in MMIO_RAM: mmio_ram(a, base, size, sd_r, sd_w)
    a.uc.mem_unmap(0xE0001000, 0x1000)
    a.uc.mmio_map(0xE0001000, 0x1000, cyc, None, lambda uc, off, sz, v, u: None, None)
    run(a, st, 5)                         # boot-time work first (rt_init clears .bss on the first hook call; on the unit at boot)
    a.w32(SYM['g_feat'], flags)           # then the USB flag goes on, as on the unit
    return a, st

def run(a, st, nblk, rec=None):
    for _ in range(nblk):
        p = st['pos']; st['pos'] += 1; st['arm'] = True
        RT.run(a, x[(p % 6000) * 8:(p % 6000) * 8 + 8], True)
        if rec is not None: rec.append((u32(a, DPREV), u8(a, LDM), u8(a, ACT), u32(a, STEPS)))

def until_active(a, st, maxblk):
    rec = []
    while len(rec) < maxblk:
        run(a, st, 25, rec)
        if rec[-1][2] & 1: break
    return rec

a, st = setup(40000); r0 = []; run(a, st, 6, r0)
OVH = max(r[0] for r in r0[1:]) - 40000                   # per-block xslot load-phase overhead under this cost model
print('   (load-phase overhead per block without steps: %d cycles)' % OVH)
print('== (1) light chain (K 40 000), SDRAM cost %d/%d cycles per read/write: load bounded by measured time' % (SDR, SDW))
a, st = setup(40000)
rec = until_active(a, st, 3000)
ld = [r for r in rec if r[1]]; mx = max(r[0] for r in ld) if ld else 0
check(rec[-1][2] & 1, 'X1 engaged after %d blocks (%d load/stage steps, step cost est. %d cycles)' % (len(rec), rec[-1][3], u32(a, STEP_EST)))
check(ld and mx <= WB, 'every load-phase block <= W_BUDGET: max %d (budget %d), steady %d' % (mx, WB, rec[-1][0]))
A1, ST1, N1 = a, st, len(rec)
if 'xl' in SYM:                                            # core7d first-load trace
    import xtrace
    t = xtrace.parse(a.r8(SYM['xl'], xtrace.SIZE)); print(xtrace.describe(t))
    lm = max((r[0] for r in rec if r[1]), default=0)
    check(t['ok'] and t['ph'][1]['n'] + t['ph'][2]['n'] > 0 and t['ph'][3]['n'] > 0 and not t['nshed'],
          'trace: staging/load blocks %d+%d, running %d recorded, no shed' % (t['ph'][1]['n'], t['ph'][2]['n'], t['ph'][3]['n']))
    check(max(t['ph'][1]['max'], t['ph'][2]['max']) == lm or not lm, 'trace load-phase max %d == measured %d' % (max(t['ph'][1]['max'], t['ph'][2]['max']), lm))
print('== (2) heavy chain: base ~12k under the budget')
K2 = WB - 12000 - OVH
a, st = setup(K2); rec2 = until_active(a, st, 6000)
ld2 = [r for r in rec2 if r[1]]; mx2 = max(r[0] for r in ld2) if ld2 else 0
check(ld2 and mx2 <= WB, 'heavy: every load-phase block <= W_BUDGET: max %d (K %d)' % (mx2, K2))
# 2026-12-27: compare blocks until engaged, not step counts: step size scales with the room, so a heavy chain makes MORE,
# smaller steps (the old check only passed while the SDRAM .bss made every block costlier)
check(rec2[-1][2] & 1 and len(rec2) >= N1, 'heavy: load completes, never sooner than light (%d blocks vs %d light, %d vs %d steps)' % (
    len(rec2), N1, rec2[-1][3], rec[-1][3]))
print('== (3) no room: base just under the budget (no guard shed) but room < one step')
K3 = WB - 3700 - OVH                                  # + ~5.3k per-block xslot overhead -> base ~WB-3.7k: room 0, not shed
a, st = setup(K3); rec3 = []; run(a, st, 60, rec3)
check(all(r[3] == 0 for r in rec3) and max(r[0] for r in rec3[1:]) <= WB and u32(a, 0) and not (u8(a, OVER) & 1),
      'no load/stage step in 60 blocks, blocks <= budget (max %d), not shed' % max(r[0] for r in rec3[1:]))
a.w8(XS + STALL, struct.pack('<H', LD_STALL - 3)); run(a, st, 10)
check(u8(a, LSTOP) & 1 and u8(a, OVER) & 1, 'after LD_STALL blocks without progress: lstop %d, over %d (CPU LIMIT)' % (u8(a, LSTOP), u8(a, OVER)))
print('== (4) guard cap: budget + guard 92 000 over USB, X1 active, executor ~89k -> shed at W_BUDGET')
a, st = A1, ST1
a.call(SYM['xslot_set_budget'] & ~1, 92000); a.w32(SYM['xs_guard'], 92000)      # (op 0x5A sets xs_guard directly)
if 'xl' in SYM: a.w8(SYM['xl'] + 16, [1, 0, 0, 0]); a.w8(SYM['xl'] + 4, bytes(4)); a.w8(SYM['xl'] + 20, bytes(84))   # re-arm (on, no shed, run_n + stats 0)
st['K'] += 89000 - u32(a, DPREV)
run(a, st, 120)
sh = a.call(SYM['xslot_shed'] & ~1)
check((sh & 3) == 3 and u8(a, ACT) == 0, 'executor %d > %d (cap), guard 92 000 requested -> shed level %d, X1 off' % (u32(a, DPREV), WB, sh & 3))
if 'xl' in SYM:
    t = xtrace.parse(a.r8(SYM['xl'], xtrace.SIZE)); print(xtrace.describe(t))
    check(t['nshed'] and t['shed_ph'] == 3 and all(e['d'] > WB for e in t['pre'][-4:]),
          'trace caught the shed (phase %s) with the 4 blocks before it over W_BUDGET: %s' % (xtrace.PH[t['shed_ph']], [e['d'] for e in t['pre']]))
print('xslot loadtime tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
