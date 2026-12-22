#!/usr/bin/env python3
"""Carve embedded JSON documents from QuickTone.exe. Usage: qt_carve_json.py EXE OUTDIR"""
import json, re, sys, os
exe, out = sys.argv[1], sys.argv[2]
data = open(exe, 'rb').read()
dec = json.JSONDecoder()
pos, n = 0, 0
pat = re.compile(rb'[{\[]\s*"')
summary = []
while True:
    m = pat.search(data, pos)
    if not m: break
    s = m.start()
    # find end: try decoding a window as latin-1 text up to first NUL
    e = data.find(b'\x00', s)
    chunk = data[s:e if e != -1 else len(data)]
    try:
        txt = chunk.decode('utf-8')
        obj, end = dec.raw_decode(txt)
    except Exception:
        pos = s + 1; continue
    if end < 200:
        pos = s + 1; continue
    n += 1
    fn = os.path.join(out, f'j_{s:08x}.json')
    with open(fn, 'w') as f: json.dump(obj, f, indent=1, ensure_ascii=False)
    keys = list(obj.keys())[:6] if isinstance(obj, dict) else f'list[{len(obj)}]'
    summary.append(f'{s:08x} len={end:8d} keys={keys}')
    pos = s + len(txt[:end].encode('utf-8'))
print(f'{n} JSON docs'); print('\n'.join(summary))
