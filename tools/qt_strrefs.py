#!/usr/bin/env python3
"""Find 32-bit absolute refs to strings in a file-offset range of QuickTone.exe.
Usage: qt_strrefs.py EXE STRINGS_TXT LO HI   (file offsets, hex). Prints per-string ref VAs + section."""
import sys, struct, re, collections
exe, st, lo, hi = sys.argv[1], sys.argv[2], int(sys.argv[3],16), int(sys.argv[4],16)
data = open(exe,'rb').read()
# sections: (name, va, size, fileoff)
secs=[('.text',0x401000,0x886db1,0x400),('.rdata',0xc88000,0xac2212a,0x887200),('.data',0xb8ab000,0x2e600,0xb4a9400)]
def off2va(o):
    for n,va,sz,fo in secs:
        if fo<=o<fo+sz: return va+o-fo,n
    return None,None
strs=[]
for line in open(st):
    p=line.strip().split(' ',1)
    o=int(p[0],16)
    if lo<=o<hi: strs.append((o,p[1] if len(p)>1 else ''))
# index all aligned/unaligned dwords lazily: build dict va->string
want={}
for o,s in strs:
    va,_=off2va(o); want[va]=(o,s)
refs=collections.defaultdict(list)
for va in want:
    pat=struct.pack('<I',va)
    i=data.find(pat)
    while i!=-1:
        rva,sec=off2va(i); refs[va].append((rva,sec)); i=data.find(pat,i+1)
for va,(o,s) in sorted(want.items()):
    r=refs.get(va,[])
    print(f'{va:08x} {s[:22]:22s} n={len(r)} '+' '.join(f'{x:08x}{sec[1]}' for x,sec in r[:4]))
