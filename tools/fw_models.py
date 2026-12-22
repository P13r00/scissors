#!/usr/bin/env python3
"""List every overlay slot's models with a fingerprint of the coefficient (data) page, so the same
model can be recognised across slots. [STATIC] Usage: fw_models.py [--full]"""
import struct, hashlib, sys, collections
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
W = _REPO + '/work/fw_1.0.5'
code = open(f'{W}/master_t4_code.bin', 'rb').read()
dt = open(f'{W}/ram_t4/ram_20000000.bin', 'rb').read()
st = open(f'{W}/unpacked/stream_t4.bin', 'rb').read()
# SDRAM images copied at boot (FUN_c00a)  [STATIC]
# master stream t4 is flashed at 0x60040000 (122/124 modules contain their slot literal) [STATIC]
FLASH_BASE = 0x60040000
sdram = [(0x80260000, 0x600d0000 - FLASH_BASE, 0x150000), (0x803b0000, 0x60092000 - FLASH_BASE, 0x8000),
         (0x803b8000, 0x6009a000 - FLASH_BASE, 0x36000)]
def sd(a, n):
    for b, so, l in sdram:
        if b <= a < b + l: return st[so + a - b: so + a - b + n]
    return None
def rd(a, n):
    if a < 0x40000: return code[a:a + n]
    if 0x20000000 <= a < 0x20000000 + len(dt): return dt[a - 0x20000000: a - 0x20000000 + n]
SLOTS = [('WAH?', 0, 0x38000, 0x271e4, 0x3c), ('S39', 1, 0x39000, 0x2000094c, 0x6c),
         ('EFX?', 2, 0x3a000, 0x200014e0, 0x54), ('MOD?', 6, 0x3b000, 0x21dc8, 0x54),
         ('DLY?', 7, 0x3c000, 0x26690, 0x3c), ('RVB?', 8, 0x3d000, 0x256c8, 0x48)]
fp_names = collections.defaultdict(list)
rows = []
for nm, byte, itcm, base, stride in SLOTS:
    n = stride // 12; i = 0
    while True:
        b = rd(base + i * stride, stride)
        if not b or len(b) < stride: break
        tr = [struct.unpack_from('<3I', b, 12 * k) for k in range(n)]
        if not (tr[0][0] == itcm and tr[0][1] >= 0x80000000): break
        data = sd(tr[1][1], tr[1][2]) if tr[1][2] else b''
        codeb = sd(tr[0][1], tr[0][2]) or b''
        fp = hashlib.sha1(data).hexdigest()[:8] if data else '-'
        extra = ' '.join(f'{x[0]:x}<-{x[1]:x}+{x[2]:x}' for x in tr[2:] if x[2])
        clen = len(codeb.rstrip(b'\0'))
        rows.append((nm, byte, i, tr[0][1], fp, clen, extra)); fp_names[fp].append(f'{nm}[{i}]')
        i += 1
for nm, byte, i, src, fp, clen, extra in rows:
    others = [x for x in fp_names[fp] if not x.startswith(nm + '[')] if fp != '-' else []
    print(f'{nm} byte{byte} #{i:2d} code {src:#x} len {clen:4d} coef {fp} same-as {",".join(others) or "-"}'
          + (f' | {extra}' if '--full' in sys.argv else ''))
