#!/usr/bin/env python3
"""Find runs of Thumb code pointers (possibly with stride) in an image + RAM dumps.
Usage: fw_ptrtables.py <t3|t4> [minrun]"""
import sys, glob, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
W=_REPO + '/work/fw_1.0.5'; t=sys.argv[1]; minrun=int(sys.argv[2]) if len(sys.argv)>2 else 6
code=open(f'{W}/{"slave_t3_code.bin" if t=="t3" else "master_t4_code.bin"}','rb').read()
cend={'t3':0x3a516,'t4':0x30213}[t]
funcs=set(int(l.split('\t')[0],16) for l in open(f'{W}/ghidra/funcs_{t}.tsv'))
segs=[(0,code[:cend])]+[(int(os.path.basename(f)[4:12],16),open(f,'rb').read()) for f in glob.glob(f'{W}/ram_{t}/ram_*.bin')]
def isptr(v): return v&1 and 0x400<=v<cend and (v&~1) in funcs
for base,d in segs:
    n=len(d)//4; w=struct.unpack(f'<{n}I',d[:n*4])
    for stride in (1,2,4,8):
        i=0
        while i<n:
            j=i; 
            while j<n and isptr(w[j]): j+=stride
            cnt=(j-i)//stride
            if cnt>=minrun and (stride==1 or not all(isptr(w[k]) for k in range(i,j))):
                print(f'{t} table @{base+i*4:#x} stride {stride*4} count {cnt} first {[hex(w[k]) for k in range(i,min(j,i+4*stride),stride)]}')
                i=j
            else: i+=1
