#!/usr/bin/env python3
"""Build per-device model catalog (markdown) from qt_listinit.py output.
Usage: qt_catalog.py INIT_SUMMARY TYPE_ID   (7 = NUX MG-30 MKII / Gen2, 1 = NUX MG-30 v1)"""
import sys,re
txt,tid=sys.argv[1],sys.argv[2]
# target -> (catalog field, category); from prologue at 0x855860 (STATIC)
T={'DWORD PTR [ebp-0x94]':('+0x04','WAH'),'DWORD PTR [ebp-0x90]':('+0x10','CMP'),
   '[ecx+0x1c]':('+0x1c','EFX (list A)'),'DWORD PTR [ebp-0x84]':('+0x28','EFX (list B)'),
   'esi@amp':('+0x40','AMP'),'edi@cab':('+0x4c','IR/CAB'),'[edi+0x58]':('+0x58','MIC'),
   '[edi+0x64]':('+0x64','EQ'),'DWORD PTR [ebp-0x98]':('+0x70','GATE'),'[edi+0x7c]':('+0x7c','MOD'),
   '[edi+0xb8]':('+0xb8','S/R'),'[edi+0xc4]':('+0xc4','PATCH LEVEL')}
lines=open(txt).read().split('\n'); on=False; out=[]; esi_n=0
for l in lines:
    if 'STORE DWORD PTR [eax+0xe0]' in l: on = l.strip().endswith('0x'+tid) or l.strip().endswith(hex(int(tid))); continue
    if not on: continue
    m=re.match(r'\s+ARRAY (.*?) \[\d+\]: (.*)',l)
    if not m: continue
    tgt,items=m.group(1),m.group(2).split(' | ')
    if tgt=='esi':
        esi_n+=1
        if esi_n==1: tgt='esi@amp'
        else:  # DLY/DLY2/RVB merged (esi = +0x94,+0xa0,+0xac), split on BYPASS
            groups=[];
            for it in items:
                if it=='BYPASS': groups.append([])
                groups[-1].append(it)
            for (f,c),g in zip([('+0x94','DLY (list A)'),('+0xa0','DLY (list B)'),('+0xac','RVB')],groups): out.append((f,c,g))
            continue
    if tgt=='edi': tgt='edi@cab'
    f,c=T.get(tgt,(tgt,'?')); out.append((f,c,items))
for f,c,items in out:
    print(f'### {c} — catalog field {f}, {len(items)} entries')
    print(', '.join(f'{i}={re.sub(r"^\d+\. ","",s)}' for i,s in enumerate(items))); print()
