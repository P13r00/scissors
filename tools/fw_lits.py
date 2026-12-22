#!/usr/bin/env python3
"""List pc-relative literal loads (ldr rX,[pc,#]) of a function: address, register, value. Usage: fw_lits.py <entry hex> [..]"""
import sys, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
I = open(_REPO + '/work/fw_1.0.5/master_t4_code.bin', 'rb').read()
T = open(_REPO + '/work/fw_1.0.5/ghidra/dec_t4_all.c').read().split('// ===== ')[1:]
SIZE = {int(b.split(' ')[2], 16): (int(b.split('\n')[0].split('size ')[1]), b.split(' ')[0]) for b in T}
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); md.skipdata = True
for q in sys.argv[1:]:
    ent = int(q, 16); n, name = SIZE[ent]
    print('==', name, hex(ent))
    for ins in md.disasm(I[ent:ent + n + 2], ent):
        if ins.mnemonic.startswith('ldr') and '[pc' in ins.op_str:
            imm = int(ins.op_str.split('#')[-1].rstrip(']'), 0) if '#' in ins.op_str else 0
            a = ((ins.address + 4) & ~3) + imm; v = struct.unpack_from('<I', I, a)[0]
            print('  %x %-6s %s = %#x' % (ins.address, ins.mnemonic, ins.op_str.split(',')[0], v))
