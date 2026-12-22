#!/usr/bin/env python3
"""core7d: read-only live probe of the editor input path (op 0x5A PEEK). Polls editor cursor/page, stock key arrays
(down 0x2000354c, pending 0x2000356c), debounced keys 0x20014d00 and encoder events 0x20014aa0; prints every change.
Usage: edkeys_probe.py [secs=20]"""
import sys, os, time, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__)); import mg30_cpu as C
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
nm = subprocess.run(['arm-none-eabi-nm', _REPO + '/work/fw_patched/core7d/blob.elf'], capture_output=True, text=True).stdout
ED = [int(l.split()[0], 16) for l in nm.splitlines() if l.split()[-1] == 'ed'][0]
u = C.Unit()
LOG = open(_REPO + '/work/inputmap/edkeys_%s.log' % time.strftime('%Y%m%d_%H%M%S'), 'w')
_p = print
def print(*a):
    _p(*a); LOG.write(' '.join(map(str, a)) + '\n'); LOG.flush()
R = [('ed', ED + 8, 6), ('down', 0x2000354c, 32), ('pend', 0x2000356c, 32), ('key', 0x20014d00, 64), ('enc', 0x20014aa0, 5),
     ('page', 0x20003680, 1)]
snap = lambda: {n: u.peek(a, l) for n, a, l in R}
p = snap(); t0 = time.time(); print('ed open=%d cur=%d page=%d  uipage=%d' % (p['ed'][0], p['ed'][1], p['ed'][4], p['page'][0]))
while time.time() - t0 < secs:
    s = snap(); t = time.time() - t0
    for n, a, l in R:
        for i in range(l):
            if s[n][i] != p[n][i] and not (n == 'key' and i % 2): print('%6.2f %-4s +%-3d %3d -> %3d' % (t, n, i // 2 if n == 'key' else i, p[n][i], s[n][i]))
    p = s
print('end ed open=%d cur=%d page=%d  uipage=%d' % (p['ed'][0], p['ed'][1], p['ed'][4], p['page'][0]))
