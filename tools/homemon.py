#!/usr/bin/env python3
"""12-22: per-second home repaint monitor (hdbg, ed, page byte). Usage: homemon.py [secs=90]"""
import sys, os, time, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__)); import mg30_cpu as C
secs = float(sys.argv[1]) if len(sys.argv) > 1 else 90
nm = subprocess.run(['arm-none-eabi-nm', _REPO + '/work/fw_patched/core7e/blob.elf'], capture_output=True, text=True).stdout
S = {l.split()[2]: int(l.split()[0], 16) for l in nm.splitlines() if len(l.split()) == 3}
u = C.Unit(); LOG = open(_REPO + '/work/dev/homemon_%s.log' % time.strftime('%H%M%S'), 'w')
def snap():
    v = struct.unpack('<8I2H8I', u.peek(S['hdbg'], 64) + u.peek(S['hdbg'] + 64, 4)); e = u.peek(S['ed'] + 8, 8)
    return v, e[0], e[4], u.peek(0x20003680, 1)[0], struct.unpack('<I', u.peek(S['ui_dbg_ch'], 4))[0], struct.unpack('<I', u.peek(S['ui_dbg_f'], 4))[0]
p = snap(); t0 = time.time()
while time.time() - t0 < secs:
    time.sleep(1); s = snap(); v, pv = s[0], p[0]
    line = '%5.1f page %2d ed.open %d ed.page %d | frames %3d paints %2d mis %2d hashchg %2d chainrow %d flag %d | mis field %d copy %d list %d' % (
        time.time() - t0, s[3], s[1], s[2], v[1] - pv[1], v[4] - pv[4], v[2] - pv[2], v[3] - pv[3], s[4] - p[4], s[5] - p[5], v[7], v[8], v[9])
    print(line); LOG.write(line + '\n'); LOG.flush(); p = s
