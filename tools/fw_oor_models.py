#!/usr/bin/env python3
"""Classify out-of-table model indices per master DSP slot: each model entry = n × {dst, src, len} copy records
(code window, coef window, work RAM). For indices past the table, decode the bytes there as copy records and flag
anything that would copy outside the slot's own windows. [STATIC] risk table for p5_plan T11."""
import sys, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.argv = ['x', 't4', '0']
exec(open(_REPO + '/tools/fw_cctable.py').read().split("L=int")[0])
SLOTS = [('WAH', 0, 0x271e4, 0x3c, 6), ('CMP', 1, 0x2000094c, 0x6c, 23), ('EFX', 2, 0x200014e0, 0x54, 36),
         ('MOD', 6, 0x21dc8, 0x54, 36), ('DLY', 7, 0x26690, 0x3c, 9), ('RVB', 8, 0x256c8, 0x48, 14)]
def ok_dst(d, own):
    return d in own or 0x80000000 <= d < 0x84000000 or 0x20200000 <= d < 0x20280000
for name, blk, base, stride, n in SLOTS:
    own = set()
    for i in range(n):
        e = rd(base + i * stride, stride)
        for k in range(0, stride, 12):
            d, s, l = struct.unpack_from('<III', e, k)
            if l: own.add(d)
    res = {}
    for i in range(n, 64):
        e = rd(base + i * stride, stride)
        if e is None: res[i] = 'unreadable'; continue
        bad = []; total = 0
        for k in range(0, stride, 12):
            d, s, l = struct.unpack_from('<III', e, k)
            if l == 0: continue
            total += l
            if not ok_dst(d, own) or l > 0x60000: bad.append('%x<-%x len %x' % (d, s, l))
        res[i] = 'DANGER ' + '; '.join(bad[:2]) if bad else ('no copy (old code stays)' if total == 0 else 'copies into own windows (junk model)')
    print('== %s (blk %d, %d models): ' % (name, blk, n))
    groups = {}
    for i, r in res.items(): groups.setdefault(r.split(' ')[0], []).append(i)
    for k, v in groups.items(): print('   %-8s %s' % (k, v))
    for i in (n, 40, 63):
        if i in res: print('   e.g. %d: %s' % (i, res[i][:110]))
