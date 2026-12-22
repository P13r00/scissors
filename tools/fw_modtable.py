#!/usr/bin/env python3
"""Find all model-overlay tables in master DTCM RW init data ([EMULATED] dump).
A record starts with a code-copy triple {dst<0x40000 (ITCM), src in SDRAM, len<=0x8000},
followed by more {dst, src, len} triples; record stride is auto-detected per table.
Usage: fw_modtable.py [--list]"""
import struct, sys
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
d = open(_REPO + '/work/fw_1.0.5/ram_t4/ram_20000000.bin', 'rb').read()
def tri(o): return struct.unpack_from('<3I', d, o)
def is_code(o):
    a, b, l = tri(o)
    return 0x400 <= a < 0x40000 and 0x80000000 <= b < 0x82000000 and 0 < l <= 0x8000
offs = [o for o in range(0, len(d) - 12, 4) if is_code(o)]
tables = []
for o in offs:
    if tables and o - tables[-1][-1] in (tables[-1][-1] - tables[-1][-2] if len(tables[-1]) > 1 else o - tables[-1][-1],) and o - tables[-1][-1] <= 0x200 and (len(tables[-1]) < 2 or o - tables[-1][-1] == tables[-1][1] - tables[-1][0]):
        tables[-1].append(o)
    else:
        tables.append([o])
out = []
for t in tables:
    stride = t[1] - t[0] if len(t) > 1 else None
    out.append((t, stride))
for ti, (t, stride) in enumerate(out):
    n = (stride or 0x6c) // 12
    recs = [[tri(o + 12 * k) for k in range(n)] for o in t]
    code = sorted({r[0][0] for r in recs}); data = sorted({r[1][0] for r in recs if r[1][2]})
    big = [x for r in recs for x in r[2:] if x[2] and x[0] >= 0x20000000]
    lo = min((x[0] for x in big), default=0); hi = max((x[0] + x[2] for x in big), default=0)
    print(f'T{ti} @{0x20000000+t[0]:#x} stride={stride and hex(stride)} models={len(t)} code->{[hex(x) for x in code]} data->{[hex(x) for x in data]} big->{lo:#x}..{hi:#x}')
    if '--list' in sys.argv:
        for i, (o, r) in enumerate(zip(t, recs)):
            print(f'  {i:3d} {0x20000000+o:#x} ' + ' '.join(f'{x[0]:x}<-{x[1]:x}+{x[2]:x}' for x in r if x[2]))
