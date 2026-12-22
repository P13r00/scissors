#!/usr/bin/env python3
"""P-par emulation: stock FUN_114c clears non-adjacent parallel bits (must match [HW] 2026-12-17 T12a/c/d/g);
patched image (work/fw_patched/parfree) keeps them and the audio builder routes them. Prints [EMULATED] results."""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_emu import Emu, LIVE
import fw_emu_tests as T
PATCHED = _REPO + '/work/fw_patched/%s/master_t4_code.bin' % (sys.argv[1] if len(sys.argv) > 1 else 'parfree')
CASES = [  # name, order (block ids), b93, HW result for byte 93 on the live scene
    ('T12a stock MOD DLY RVB', [5, 0, 1, 2, 3, 9, 4, 10, 6, 7, 8, 11], 1, 1),
    ('T12c MOD EFX DLY (DLY||EFX)', [5, 0, 1, 6, 2, 7, 3, 9, 4, 10, 8, 11], 1, 0),
    ('T12d MOD DLY AMP RVB (RVB||AMP)', [5, 0, 1, 2, 6, 7, 3, 8, 9, 4, 10, 11], 2, 0),
    ('T12g EFX MOD DLY AMP (pre-amp)', [5, 0, 1, 2, 6, 7, 3, 9, 4, 10, 8, 11], 1, 1),
]
ok = True
for img in (None, PATCHED):
    print('== image', 'stock' if img is None else 'parfree')
    for name, order, b93, hw in CASES:
        e = Emu(image=img); e.w8(LIVE, T.REC[4:146])
        e.call(0x7264, T.sysex(e, 0x0D, 1, order + [b93]))
        before = e.r8(LIVE + 0x5d)[0]
        e.call(0x114c)
        after = e.r8(LIVE + 0x5d)[0]
        exp = hw if img is None else b93
        good = (after & 3) == exp; ok &= good
        print(f'   {name:34} b93 {before:#04x} -> {after:#04x}  expect {exp}  {"OK" if good else "MISMATCH"}')
        if img and name.startswith(('T12c', 'T12d')):
            r = T.routing(e); T.show_routing(*r)
print('ALL OK' if ok else 'FAIL')
