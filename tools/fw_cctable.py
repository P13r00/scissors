#!/usr/bin/env python3
"""Dump the master (t4) MIDI-CC <-> live-buffer map table (SDRAM 0x80187030, 5 words/entry:
{type, cc_array*, live*, shadow*, count}, max 32, type 0xff ends). [STATIC] init data from fw_initemu.
Usage: fw_cctable.py [live_base_hex]"""
import sys, glob, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
W=_REPO + '/work/fw_1.0.5'
segs=[(0,open(f'{W}/master_t4_code.bin','rb').read())]
for fn in glob.glob(f'{W}/ram_t4/ram_*.bin'):
    segs.append((int(os.path.basename(fn)[4:12],16),open(fn,'rb').read()))
def rd(a,n):
    for b,d in segs:
        if b<=a and a+n<=b+len(d): return d[a-b:a-b+n]
L=int(sys.argv[1],16) if len(sys.argv)>1 else 0x20003770
a=0x80187030; allcc={}
for i in range(32):
    t,cc,live,sh,n=struct.unpack('<5I',rd(a,20)); a+=20
    if t&0xff==0xff: print('END'); break
    ccs=list(rd(cc,n)) if n<256 else None
    print(f'#{i:2} type {t:#04x} n={n:3} live=+{live-L:#05x} shadow={sh:#x} ccs={ccs}')
    for k,c in enumerate(ccs or []): allcc.setdefault(c,[]).append((t,live-L+k))
print('SUMMARY: distinct CCs', len(allcc), 'range', min(allcc), max(allcc))
dup={c:v for c,v in allcc.items() if len(v)>1}
print('CCs mapped twice:', dup)
print('unmapped 0..127:', [c for c in range(128) if c not in allcc])
