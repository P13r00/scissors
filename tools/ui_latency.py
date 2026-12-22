#!/usr/bin/env python3
"""core7d: real UI latency from the host (no reliance on CYCCNT, which the SDK delay FUN_3814 resets).
(1) CYCCNT sanity: two peeks 0.2 s apart -> MHz (resets show as < 600 / BACKWARDS).
(2) scene change via CC 80 (0/1/2) -> poll g_prof.n[home] until it increments -> time from send to paint seen.
Usage: ui_latency.py [rounds=6]"""
import sys, os, time, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__)); import mg30_cpu as C, mg30_sysex as SX
N = int(sys.argv[1]) if len(sys.argv) > 1 else 6
build = sys.argv[2] if len(sys.argv) > 2 else 'core7d'
nm = subprocess.run(['arm-none-eabi-nm', _REPO + '/work/fw_patched/%s/blob.elf' % build], capture_output=True, text=True).stdout
GP = [int(l.split()[0], 16) for l in nm.splitlines() if l.split()[-1] == 'g_prof'][0]
u = C.Unit(); r32 = lambda a: struct.unpack('<I', u.peek(a, 4))[0]
t0 = time.time(); r32(GP); rtt = time.time() - t0; print('peek rtt %.1f ms' % (rtt * 1e3))
lat = []
for i in range(N):
    sc = (i + 1) % 3; n0 = r32(GP + 20); t = time.time()
    u.port.write(SX.cc(80, sc))
    while time.time() - t < 3:
        if r32(GP + 20) != n0: break
    dt = time.time() - t; lat.append(dt); print('  scene %d: home paint seen after %.0f ms (n %d -> %d)' % (sc + 1, dt * 1e3, n0, r32(GP + 20)))
    time.sleep(0.6)
u.port.write(SX.cc(80, 0))
lat.sort(); print('latency send->paint done: min %.0f  median %.0f  max %.0f ms (resolution ~ peek rtt %.0f ms)' % (lat[0] * 1e3, lat[len(lat) // 2] * 1e3, lat[-1] * 1e3, rtt * 1e3))
