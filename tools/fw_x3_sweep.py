#!/usr/bin/env python3
"""[EMULATED] issue #2 step 2: X3 allow-list check under parameter extremes. For every allow-listed EFX/MOD model
(fw_slot_clone.X3_OK) the stock slot runs with its 6 params all 0, all 100, and each one at 100 alone (others at the
preset value), pluck input, NBLK blocks; reports the highest work-window offset touched (run + record copies) and any
OCRAM/SDRAM access outside the window. A model whose footprint exceeds 16 KiB in any variant must leave the allow-list.
Usage: fw_x3_sweep.py [EFX|MOD ...] [--blocks N]"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
args = [a for a in sys.argv[1:] if not a.startswith('--')]
NBLK = int(sys.argv[sys.argv.index('--blocks') + 1]) if '--blocks' in sys.argv else 1200
_a = sys.argv[:]; sys.argv = ['x', 'xw']
import fw_router_tests as RT
sys.argv = _a
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from fw_audio import SLOTS, SLOTFN
from fw_render import pluck
from fw_slot_clone import X3_OK, X3_WORK_LEN, PARAM
x = pluck(NBLK * 8, t0=0.002, dur=0.04)
WIN = {'EFX': 0x20210000, 'MOD': 0x20218000}
bad_models = {}
for slot in [a for a in args if a in WIN] or ('EFX', 'MOD'):
    blk, tab, stride, ctl = SLOTS[slot]; w0 = WIN[slot]; poff = PARAM[slot][0] + 1     # 6 params after the count byte
    for m in X3_OK[slot]:
        worst = (0, '', set())
        base = None
        for vi in range(8):
            a = RT.make(False); a.preload(slot, m); a.call(0x14a56, blk, 1)
            if base is None: base = list(a.r8(RT.RR.LIVE + poff, 6))
            p = [0] * 6 if vi == 0 else [100] * 6 if vi == 1 else [100 if k == vi - 2 else base[k] for k in range(6)]
            a.w8(RT.RR.LIVE + poff, bytes(p))
            e = a.r8(tab + m * stride, stride); cp = 0
            for k in range(0, stride - 11, 12):
                d, src, ln = struct.unpack_from('<III', e, k)
                if ln and src and w0 <= d < w0 + 0x8000: cp = max(cp, d + ln - w0)
            st = {'hi': cp, 'out': set()}
            def hk(uc, acc, addr, size, val, ud):
                if w0 <= addr < w0 + 0x8000: st['hi'] = max(st['hi'], addr + size - w0)
                else: st['out'].add(addr & ~0xfff)
            h = [a.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, hk, begin=0x20200000, end=0x2027ffff),
                 a.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, hk, begin=0x80000000, end=0x81ffffff)]
            try:
                for b in range(NBLK): a.block(SLOTFN[slot], x[b * 8:b * 8 + 8], x[b * 8:b * 8 + 8])
            except Exception as ex: st['out'].add(0xdead0000)
            if st['hi'] > worst[0] or st['out']: worst = (max(worst[0], st['hi']), 'p=%s' % p if st['hi'] >= worst[0] else worst[1], worst[2] | st['out'])
        ok = worst[0] <= X3_WORK_LEN and not worst[2]
        if not ok: bad_models.setdefault(slot, []).append(m)
        print('%s %2d max foot 0x%05x %s %s%s' % (slot, m, worst[0], 'OK ' if ok else 'BAD', worst[1],
                                                ' outside ' + ' '.join('%08x' % o for o in sorted(worst[2])) if worst[2] else ''), flush=True)
print('SUMMARY: models to drop from X3_OK: %s' % (bad_models or 'none'))
