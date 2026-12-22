#!/usr/bin/env python3
"""Summarise a QuickTone list-initializer disassembly (objdump -M intel).
For every StringArray::add (0x5ba830) record the last string pushed and the last ecx writer
(array target). Prints lists grouped by target, plus immediate stores / other calls.
Usage: qt_listinit.py ASM STRINGS_TXT(unused) [EXE]"""
import sys,re
asm,st=sys.argv[1],sys.argv[2]
EXE='work/qt_2.6.7.16/QuickTone.exe' if len(sys.argv)<4 else sys.argv[3]
D=open(EXE,'rb').read()
class Lit(dict):  # resolve any pushed .rdata VA to its NUL-terminated ASCII literal
    def __contains__(self,va):
        o=va-0x400e00
        if not (0x887200<=o<0x887200+0xac2212a): return False
        e=D.find(b'\0',o); b=D[o:e]
        return 2<=len(b)<64 and all(32<=c<127 for c in b)
    def __getitem__(self,va):
        o=va-0x400e00; return D[o:D.find(b'\0',o)].decode()
S=Lit()
TRIV={'0x90b450','0x90bc80'}
lastS=None; ecx=None; cur=None; items=[]
def flush():
    global items
    if items: print(f'   ARRAY {cur} [{len(items)}]: '+' | '.join(items)); items=[]
for line in open(asm):
    m=re.match(r'\s*([0-9a-f]+):\s+(\S+)\s*(.*)',line)
    if not m: continue
    a,op,arg=m.groups()
    if op=='push' and arg.startswith('0x') and int(arg,16) in S: lastS=S[int(arg,16)]; continue
    if op in('mov','lea') and arg.startswith('ecx,') and not re.match(r'ecx,\[ebp-0x1[0-9a-f]{2}\]$',arg) and not re.match(r'ecx,\[ebp-0x[2-9a-f][0-9a-f]{2}\]$',arg):
        ecx=arg[4:]
    if op=='call' and arg=='0x5ba830':
        if ecx!=cur: flush(); cur=ecx
        items.append(lastS or '?'); continue
    if op=='mov' and re.match(r'(DWORD|BYTE|WORD) PTR \[e[a-z]x\+0x[0-9a-f]+\],0x',arg):
        flush(); print(f'{a} STORE {arg}')
    elif op=='call' and arg not in TRIV:
        flush(); print(f'{a} CALL {arg}')
flush()
