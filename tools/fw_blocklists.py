#!/usr/bin/env python3
"""Per-block model lists of the master (display names, firmware model index) [STATIC].
Source: SDRAM image 0x80180000 ([EMULATED] init dump): name table @0x80186828 (10 B each),
6-byte records {name_idx, 2, ...} @0x80186450 (164 records), split by list sizes that match the
overlay tables (tools/fw_models.py). Usage: fw_blocklists.py -> TSV block, preset_byte, index, name"""
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
d = open(_REPO + '/work/fw_1.0.5/ram_t4/ram_80180000.bin', 'rb').read()
NB = 0x6828
names = []; o = NB
while 32 <= d[o] < 127:
    names.append(d[o:o + 10].split(b'\0')[0].decode()); o += 10
recs = [d[o:o + 6] for o in range(0x6450, NB, 6)]
LISTS = [('WAH', 0, 5), ('EFX', 2, 36), ('AMP', 3, 64), ('MOD', 6, 36), ('DLY', 7, 9), ('RVB', 8, 14)]
i = 0
for blk, byte, n in LISTS:
    for k in range(n):
        print(f'{blk}\t+{byte}\t{k}\t{names[recs[i][0]]}\t{recs[i][1:].hex()}'); i += 1
assert i == len(recs), (i, len(recs))
