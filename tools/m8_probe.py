#!/usr/bin/env python3
"""[EMULATED] M8 feasibility probe: what the stock DLY slot does, block by block, when the DLY model changes on a preset
change (6A -> 6B: DLY 7 -> 1, RVB same). Per block: model code in the ITCM window executed? work-RAM (SDRAM 0x80200000,
0x60000) bytes written (model writes vs loader zero-fill), output level. -> work/m8/probe.txt (summary printed)."""
import sys, os, math
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
import fw_render as FR
from fw_audio import AudioEmu
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE
SR = FR.SR
a = AudioEmu(); FR.setup(a, 20)                         # 6A
st = dict(code=0, wr=0, zero=0)
def hc(uc, addr, size, ud): st['code'] += 1
def hw(uc, acc, addr, size, val, ud):
    st['wr'] += size; st['zero'] += size if val == 0 else 0
a.uc.hook_add(UC_HOOK_CODE, hc, begin=0x3c000, end=0x3cfff)
WORK = (0x80200000, 0x60000)
snap = {}
import hashlib
n = int(1.6 * SR); x = FR.pluck(n); sw = int(0.7 * SR) // 8
rows = []
for blk in range(n // 8):
    if blk == sw: a.call(0x647a, 21)                    # 6B
    for k in st: st[k] = 0
    l = x[blk * 8:blk * 8 + 8]
    l, r = a.block(FR.SLOTFN['DLY'], l, l)
    rows.append((blk, st['code'], st['wr'], st['zero'], math.sqrt(sum(v * v for v in l) / 8)))
    if sw - 1 <= blk <= sw + 500 and (blk - sw) in (-1, 0, 8, 15, 16, 17, 30, 60, 100, 200, 300, 400, 470, 478, 479, 480, 500):
        w = a.r8(*WORK); snap[blk - sw] = (hashlib.md5(w).hexdigest()[:8], sum(1 for i in range(0, len(w), 4) if w[i:i + 4] != bytes(4)))
with open(_REPO + '/work/m8/probe.txt', 'w') as f:
    for r in rows[sw - 4:]: f.write('%5d code %6d wr %6d zero %6d rms %.5f\n' % r)
def phase(lo, hi, pred): return [r[0] - sw for r in rows[sw + lo:sw + hi] if pred(r)]
pre = rows[sw - 4:sw]
print('before switch: code instr/block %d, work bytes written/block %d' % (pre[-1][1], pre[-1][2]))
k = sw; seg = []
cur = None
for r in rows[sw:]:
    kind = ('model' if r[1] > 50 else 'nomodel') + ('+zerofill' if r[3] > 1000 else '')
    if kind != cur: seg.append([kind, r[0] - sw, r[0] - sw]); cur = kind
    else: seg[-1][2] = r[0] - sw
print('after switch (block offsets):', ', '.join('%s %d..%d' % tuple(s) for s in seg[:8]))
zf = sum(r[3] for r in rows[sw:]); print('work RAM snapshots (offset: md5, non-zero words):', ', '.join('%d:%s/%d' % (k, v[0], v[1]) for k, v in sorted(snap.items())))
print('rms at switch-1 %.4f, +60 %.4f, +200 %.4f' % (rows[sw - 1][4], rows[sw + 60][4], rows[sw + 200][4]))
