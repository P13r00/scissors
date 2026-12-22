#!/usr/bin/env python3
"""Find every inline MG-30 SysEx header QuickTone builds: imm32 0x705843f0 (f0 43 58 70) stored to the stack,
followed (<=40 B) by a 16-bit store whose imm16 = op | mode<<8 (or byte stores op, mode). Maps hits to functions.
Usage: qt_sysex_ops.py [exe] [functions.tsv]   -> SUMMARY: op/mode -> functions"""
import sys, struct, bisect, collections
exe = sys.argv[1] if len(sys.argv) > 1 else 'work/qt_2.6.7.16/QuickTone.exe'
ft = sys.argv[2] if len(sys.argv) > 2 else 'work/qt_2.6.7.16_ghidra/functions.tsv'
d = open(exe, 'rb').read()
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]
optsz = struct.unpack_from('<H', d, pe + 20)[0]; base = struct.unpack_from('<I', d, pe + 24 + 28)[0]
secs = []
for i in range(nsec):
    o = pe + 24 + optsz + 40 * i
    va, vs, ro, rs = struct.unpack_from('<IIII', d, o + 8)[1], *struct.unpack_from('<III', d, o + 12)
    va = struct.unpack_from('<I', d, o + 12)[0]; rs = struct.unpack_from('<I', d, o + 16)[0]; ro = struct.unpack_from('<I', d, o + 20)[0]
    secs.append((ro, rs, va))
def f2va(off):
    for ro, rs, va in secs:
        if ro <= off < ro + rs: return base + va + off - ro
fs = sorted(int(l.split('\t')[0], 16) for l in open(ft))
def func(va):
    i = bisect.bisect_right(fs, va) - 1; return fs[i] if i >= 0 else None
pat = bytes.fromhex('f0435870'); hits = collections.defaultdict(set); i = 0
while True:
    i = d.find(pat, i)
    if i < 0: break
    va = f2va(i); tail = d[i + 4:i + 44]; om = None
    for j in range(len(tail) - 4):
        # 66 c7 45 disp8 imm16 | 66 c7 85 disp32 imm16 | 66 c7 44 24 disp8 imm16
        if tail[j:j + 3] == b'\x66\xc7\x45': om = tail[j + 4:j + 6]; break
        if tail[j:j + 3] == b'\x66\xc7\x85': om = tail[j + 7:j + 9]; break
        if tail[j:j + 4] == b'\x66\xc7\x44\x24': om = tail[j + 5:j + 7]; break
    if va and om and len(om) == 2:
        hits[(om[0], om[1])].add(func(va))
    elif va: hits[('?', '?')].add(func(va))
    i += 1
for (op, mode), f in sorted(hits.items(), key=lambda x: str(x[0])):
    print(f'op {op if op == "?" else f"{op:02x}"} mode {mode if mode == "?" else f"{mode:02x}"}: ' + ' '.join(f'{x:#x}' for x in sorted(f)))
