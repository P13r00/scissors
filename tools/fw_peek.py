#!/usr/bin/env python3
"""Read memory of an MG-30 image (code @0 + emulated RAM dumps).
Usage: fw_peek.py <t3|t4> <addr> [count_words] [--str]   addr may be a list "a,b,c"
"""
import sys, glob, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
W = _REPO + '/work/fw_1.0.5'
t = sys.argv[1]
code = {'t3': 'slave_t3_code.bin', 't4': 'master_t4_code.bin'}[t]
segs = [(0, open(f'{W}/{code}', 'rb').read())]
for fn in glob.glob(f'{W}/ram_{t}/ram_*.bin'):
    segs.append((int(os.path.basename(fn)[4:12], 16), open(fn, 'rb').read()))
def rd(a, n):
    for b, d in segs:
        if b <= a and a + n <= b + len(d): return d[a - b:a - b + n]
    return None
n = int(sys.argv[3]) if len(sys.argv) > 3 and not sys.argv[3].startswith('--') else 1
for a in sys.argv[2].split(','):
    a = int(a, 16)
    if '--str' in sys.argv:
        b = rd(a, 64); print(hex(a), b.split(b'\0')[0] if b else None); continue
    b = rd(a, 4 * n)
    print(hex(a), ' '.join(f'{x:08x}' for x in struct.unpack(f'<{n}I', b)) if b else 'unmapped')
