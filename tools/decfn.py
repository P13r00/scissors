#!/usr/bin/env python3
"""Print decompiled function(s) from work/fw_1.0.5/ghidra/dec_t4_all.c by entry address or name. Usage: decfn.py 103b6 [name ...]"""
import sys, re
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
T = open(_REPO + '/work/fw_1.0.5/ghidra/dec_t4_all.c').read().split('// ===== ')
for q in sys.argv[1:]:
    for blk in T[1:]:
        head = blk.split('\n', 1)[0]
        name, _, ent = head.split(' ')[:3]
        if q == name or (re.fullmatch(r'[0-9a-fA-F]+', q) and int(ent, 16) == int(q, 16)):
            print('// ===== ' + blk.rstrip()); break
    else: print('// not found', q)
