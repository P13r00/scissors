#!/usr/bin/env python3
"""Print call tree from funcs_<t>.tsv. Usage: fw_calltree.py <funcs.tsv> <root_name_or_addr> [depth]"""
import sys
rows={}
for l in open(sys.argv[1]):
    p=l.rstrip('\n').split('\t')
    rows[p[3]]=p; rows[p[0].lstrip('0')]=p
root=sys.argv[2]; depth=int(sys.argv[3]) if len(sys.argv)>3 else 3
seen=set()
def go(n,d,ind):
    p=rows.get(n) or rows.get(n.replace('FUN_','').lstrip('0'))
    if not p: print(ind+n+' ?'); return
    tag=f"{p[3]} sz={p[1]} callers={p[2]}"
    extra=(' S:'+p[5][:60] if p[5] else '')+(' P:'+p[6][:80] if p[6] else '')
    if p[3] in seen: print(ind+tag+' (seen)'); return
    seen.add(p[3]); print(ind+tag+extra)
    if d==0: return
    for c in [x for x in p[4].split(',') if x]: go(c,d-1,ind+'  ')
go(root,depth,'')
