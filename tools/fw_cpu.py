#!/usr/bin/env python3
"""Instruction count per 8-sample block for every model of every master DSP slot (real module code, steady state),
plus the whole chain executor. Budget: RT1052 @ 600 MHz, 48 kHz / 8 = 6000 blocks/s → 100 000 cycles per block.
Instructions ≠ cycles (FP latency, SDRAM waits): report both raw counts and the share of the budget at CPI 1.0/1.5."""
import sys, os, math, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_audio import AudioEmu, SLOTS, SLOTFN, LIVE
from unicorn import UC_HOOK_CODE
REC = open(_REPO + '/backups/presets/20261213_gen2_v105_1A_CT-RectoBeast.mg30patch', 'rb').read()
COUNT = {'WAH': 6, 'CMP': 23, 'EFX': 36, 'MOD': 36, 'DLY': 9, 'RVB': 14}
NAMES = {}
for l in open(_REPO + '/work/fw_1.0.5/block_models.tsv'):
    p = l.rstrip('\n').split('\t'); NAMES[(p[0], int(p[2]))] = p[3]

def measure(slot, model, warm=64, n=16):
    a = AudioEmu(REC[4:146]); a.preload(slot, model); a.w8(LIVE + SLOTS[slot][0], [model])
    sine = lambda b: [0.3 * math.sin(2 * math.pi * 220 * (b * 8 + i) / 48000) for i in range(8)]
    for b in range(warm): a.block(SLOTFN[slot], sine(b), sine(b))
    c = [0]
    h = a.uc.hook_add(UC_HOOK_CODE, lambda uc, ad, sz, u: c.__setitem__(0, c[0] + 1))
    for b in range(warm, warm + n): a.block(SLOTFN[slot], sine(b), sine(b))
    a.uc.hook_del(h)
    return c[0] / n

if __name__ == '__main__' and '--chain' not in sys.argv:
    worst = {}
    for slot, n in COUNT.items():
        res = []
        for m in range(n):
            try: res.append((measure(slot, m), m))
            except Exception as e: res.append((-1, m)); print(slot, m, 'ERR', str(e)[:60])
        res.sort(reverse=True); worst[slot] = res[0]
        print('%s: max %d instr/block (model %d %s), median %d, min %d' % (slot, res[0][0], res[0][1],
              NAMES.get(('MOD' if slot == 'MOD' else slot, res[0][1]), '?'), res[len(res) // 2][0], res[-1][0]))
        print('   all:', ' '.join('%d:%d' % (m, i) for i, m in sorted(res, key=lambda x: x[1])))
    tot = sum(v[0] for v in worst.values())
    print('worst-case sum of the 6 overlay slots: %d instr/block = %.0f%% of 100k cycles at CPI 1.0, %.0f%% at CPI 1.5' % (tot, tot / 1000, tot * 1.5 / 1000))

def chain_worst():
    """Whole executor FUN_14924 per block with the heaviest model in every overlay slot (+ resident EQ/GATE/S-R/PATCH)."""
    from fw_route_render import make, CHAIN_IN
    blocks = {0: 4, 1: 6, 2: 25, 6: 12, 7: 7, 8: 1, 4: 1, 5: 1, 10: 1}       # all on, heaviest models
    a = make([5, 0, 1, 2, 3, 9, 4, 10, 6, 7, 8, 11], 0, blocks)
    sine = lambda b: [0.3 * math.sin(2 * math.pi * 220 * (b * 8 + i) / 48000) for i in range(8)]
    for b in range(1200):
        s = struct.pack('<8f', *sine(b)); a.w8(CHAIN_IN[0], s); a.w8(CHAIN_IN[1], s); a.call(0x14924, limit=20_000_000)
    c = [0]; h = a.uc.hook_add(UC_HOOK_CODE, lambda uc, ad, sz, u: c.__setitem__(0, c[0] + 1))
    for b in range(1200, 1216):
        s = struct.pack('<8f', *sine(b)); a.w8(CHAIN_IN[0], s); a.w8(CHAIN_IN[1], s); a.call(0x14924, limit=20_000_000)
    a.uc.hook_del(h)
    return c[0] / 16

if __name__ == '__main__' and '--chain' in sys.argv:
    n = chain_worst()
    print('whole chain, heaviest models everywhere: %d instr/block = %.0f%% (CPI 1.0) / %.0f%% (CPI 1.5) of 100k cycles; '
          'AMP proxy = passthrough here (on the unit it is a buffer copy)' % (n, n / 1000, n * 1.5 / 1000))
