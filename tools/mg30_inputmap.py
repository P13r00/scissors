#!/usr/bin/env python3
"""Read-only input mapping probe (op 0x5A PEEK, patched firmware): polls the encoder state block 0x20014a98 (64 B) and the
debounced key table 0x20014d00 (64 B, u16 per key, key 0x18 = CTRL at 0x20014d30) as fast as USB allows, logs every byte
change with a timestamp. Bytes that change during the first 2 s (owner idle) are treated as noise and ignored.
Usage: mg30_inputmap.py [SECS=120]  -> work/inputmap/inputmap_<stamp>.txt"""
import sys, os, time
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from mg30_cpu import Unit
A = [('enc', 0x20014a98), ('key', 0x20014d00)]
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 120
u = Unit(); os.makedirs(_REPO + '/work/inputmap', exist_ok=True)
out = open(_REPO + '/work/inputmap/inputmap_%s.txt' % time.strftime('%Y%m%d_%H%M%S'), 'w')
def snap(): return [u.peek(a, 64) for _, a in A]
prev = snap(); noise = set(); t0 = time.time(); n = 0
while time.time() - t0 < secs:
    cur = snap(); n += 1; t = time.time() - t0
    for i, (name, a) in enumerate(A):
        for k in range(64):
            if cur[i][k] != prev[i][k]:
                if t < 2: noise.add((i, k)); continue
                if (i, k) in noise: continue
                line = '%7.2f %s +0x%02x (%08x) %3d -> %3d' % (t, name, k, a + k, prev[i][k], cur[i][k])
                print(line, flush=True); out.write(line + '\n')
    prev = cur
out.write('polls %d in %.0f s (%.1f ms each); noise %s\n' % (n, secs, 1000 * secs / max(n, 1), sorted(noise)))
print('polls %d (%.1f ms each); noise bytes ignored: %s' % (n, 1000 * secs / max(n, 1), sorted(noise)))
