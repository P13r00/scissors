#!/usr/bin/env python3
"""Find code that loads a given 32-bit constant via a PC-relative literal (ldr rX,[pc,#imm]).
Scans every halfword for ldr-literal encodings (T1 16-bit and T2 32-bit) -> no disasm desync.
Usage: fw_litref.py <t3|t4> <value_hex>[,<value_hex>...] [--range lo,hi]"""
import sys, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
W = _REPO + '/work/fw_1.0.5/'
d = open(W + {'t3': 'slave_t3_code.bin', 't4': 'master_t4_code.bin'}[sys.argv[1]], 'rb').read()
vals = [int(v, 16) for v in sys.argv[2].split(',')]
lo, hi = 0, 0
if '--range' in sys.argv:
    lo, hi = (int(x, 16) for x in sys.argv[sys.argv.index('--range') + 1].split(','))
lits = {}
for i in range(0, len(d) - 3, 4):
    v = struct.unpack_from('<I', d, i)[0]
    if v in vals or (hi and lo <= v < hi): lits[i] = v
for pc in range(0, len(d) - 3, 2):
    h = struct.unpack_from('<H', d, pc)[0]
    if h >> 11 == 0b01001:                     # T1 ldr Rt,[pc,#imm8*4]
        t = ((pc + 4) & ~3) + (h & 0xff) * 4
        if t in lits: print(f'{pc:#07x} ldr r{(h>>8)&7} = {lits[t]:#x} (lit @{t:#x})')
    elif h & 0xff7f == 0xf85f:                 # T2 ldr.w Rt,[pc,#+-imm12]
        h2 = struct.unpack_from('<H', d, pc + 2)[0]
        off = h2 & 0xfff; off = off if h & 0x80 else -off
        t = ((pc + 4) & ~3) + off
        if t in lits: print(f'{pc:#07x} ldr.w r{h2>>12} = {lits[t]:#x} (lit @{t:#x})')
