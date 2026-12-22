#!/usr/bin/env python3
"""Thumb disassembly of an MG-30 code image with literal-pool values resolved.
Usage: fw_dis.py <t3|t4> <start_hex> <end_hex>"""
import sys, re, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
W = _REPO + '/work/fw_1.0.5/'
d = open(W + {'t3': 'slave_t3_code.bin', 't4': 'master_t4_code.bin'}[sys.argv[1]], 'rb').read()
a, e = int(sys.argv[2], 16), int(sys.argv[3], 16)
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
for i in md.disasm(d[a:e], a):
    x = ''
    if i.mnemonic.startswith('ldr') and '[pc' in i.op_str:
        m = re.search(r'#(-?0x[0-9a-f]+|-?\d+)', i.op_str)
        t = ((i.address + 4) & ~3) + (int(m.group(1), 0) if m else 0)
        x = f'  ; ={struct.unpack_from("<I", d, t)[0]:#x}'
    print(f'{i.address:#07x} {i.mnemonic:8} {i.op_str}{x}')
