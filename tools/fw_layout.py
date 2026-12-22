#!/usr/bin/env python3
"""Build a Ghidra layout file for one MG-30 image.

Usage: fw_layout.py <svd> <ram_dir> <out_layout.tsv> <out_syms.tsv>
layout.tsv lines:  init <hexbase> <hexsize> <file> <name>
                   uninit <hexbase> <hexsize> - <name> [volatile]
syms.tsv lines:    <hexaddr> <name>     (peripheral bases + registers, from SVD)
RAM regions (DTCM/OCRAM/SDRAM) are uninitialised except where ram_dir has an
emulator dump (tools/fw_initemu.py) — those become initialised blocks.
"""
import sys, os, glob, xml.etree.ElementTree as ET

svd, ram_dir, out_l, out_s = sys.argv[1:5]

def num(t):
    t = t.strip().lower()
    return int(t, 16) if t.startswith('0x') else int(t)

# ---- SVD -> symbols
root = ET.parse(svd).getroot()
perips = {}
for p in root.iter('peripheral'):
    perips[p.findtext('name')] = p
syms = []
for name, p in perips.items():
    base = num(p.findtext('baseAddress'))
    syms.append((base, name))
    src = p
    df = p.get('derivedFrom')
    if df and p.find('registers') is None and df in perips:
        src = perips[df]
    regs = src.find('registers')
    if regs is None: continue
    def walk(node, off, prefix):
        for ch in node:
            if ch.tag == 'register':
                o = num(ch.findtext('addressOffset'))
                dim = ch.findtext('dim')
                rn = ch.findtext('name').replace('[%s]', '').replace('%s', '')
                if dim:
                    inc = num(ch.findtext('dimIncrement'))
                    for i in range(min(num(dim), 64)):
                        syms.append((base + off + o + i * inc, f'{name}_{rn}{i}'))
                else:
                    syms.append((base + off + o, f'{name}_{rn}'))
            elif ch.tag == 'cluster':
                o = num(ch.findtext('addressOffset'))
                cn = ch.findtext('name').replace('[%s]', '').replace('%s', '')
                dim = ch.findtext('dim')
                if dim:
                    inc = num(ch.findtext('dimIncrement'))
                    for i in range(min(num(dim), 64)):
                        walk(ch, off + o + i * inc, f'{prefix}{cn}{i}_')
                else:
                    walk(ch, off + o, f'{prefix}{cn}_')
    walk(regs, 0, '')
seen = set()
with open(out_s, 'w') as f:
    for a, n in sorted(syms):
        if a in seen: continue
        seen.add(a); f.write(f'{a:x}\t{n}\n')

# ---- layout
dumps = []
for fn in sorted(glob.glob(os.path.join(ram_dir, 'ram_*.bin'))):
    a = int(os.path.basename(fn)[4:12], 16)
    dumps.append((a, os.path.getsize(fn), os.path.abspath(fn)))
spaces = [(0x20000000, 0x80000, 'DTCM'), (0x20200000, 0x200000, 'OCRAM'),
          (0x80000000, 0x4000000, 'SDRAM')]
lines = []
for base, size, nm in spaces:
    cur = base; end = base + size
    for a, s, fn in dumps:
        if a < base or a >= end: continue
        a0 = max(a, cur)
        if a0 > cur: lines.append(f'uninit {cur:x} {a0-cur:x} - {nm}_{cur:x}')
        lines.append(f'init {a:x} {s:x} {fn} {nm}_init_{a:x}')
        cur = a + s
    if cur < end: lines.append(f'uninit {cur:x} {end-cur:x} - {nm}_{cur:x}')
lines.append('uninit 40000000 3000000 - PERIPH volatile')
lines.append('uninit e0000000 100000 - PPB volatile')
open(out_l, 'w').write('\n'.join(lines) + '\n')
print(f'{len(seen)} symbols, {len(lines)} layout lines')
