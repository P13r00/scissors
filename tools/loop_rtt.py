#!/usr/bin/env python3
"""peek round-trip time (~ main-loop period: SysEx is served once per loop pass). Usage: loop_rtt.py [n=10]"""
import sys, os, time
sys.path.insert(0, os.path.dirname(__file__)); import mg30_cpu as C
n = int(sys.argv[1]) if len(sys.argv) > 1 else 10; u = C.Unit(); ts = []
for i in range(n): t = time.time(); u.peek(0x20003680, 1); ts.append((time.time() - t) * 1e3)
ts.sort(); print('peek rtt ms: min %.0f median %.0f max %.0f  (page byte %d)' % (ts[0], ts[n // 2], ts[-1], u.peek(0x20003680, 1)[0]))
