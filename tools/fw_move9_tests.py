#!/usr/bin/env python3
"""[EMULATED] core7d FEAT_MOVE9: page 9 (chain move) big-knob turn selects the block (G18[0x18]) along the page-9 order;
flag off = stock; page-9 marker follows; page 0 still reaches the editor. Usage: fw_move9_tests.py BUILD"""
import sys, os
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T
SCR = T.SCR
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
e = SCR.setup(B); T.frames(e)
g18 = e.r32(0x20003688 + 0x18); order = list(e.r8(0x20003bfc, 12))
sel = lambda: e.r8(g18 + 0x18)[0]
def turn(d, n=1):
    for _ in range(n): e.w8(T.ENC + 0, [2 if d > 0 else 1]); e.call(T.ENC_DISPATCH, limit=50_000_000)
def marker():
    e.call(0x28cbe, limit=200_000_000)
    return [(x, y) for k, x, y, t, i, w, h in SCR.elements(e) if k == 31][0]
print('== core7d page 9: order %s, selection G18[0x18] = %d' % (order, sel()))
e.w8(0x20003680, [9]); m0 = marker()
T.feat(e, 0x00); turn(+1); check(sel() == 0 and e.r8(T.ENC + 0)[0] == 0, 'flag off: turn -> stock handler (event consumed by stock), selection unchanged')
X = T.X; X.send(e, X.op5a(1, 10, [0x00, 0x04])); r = X.last_reply(e)
check(r and r[2][4] == 4 and r[2][5] & 4, 'flag move9 (bit 9) set over USB, linked (reply %s)' % (r[2][:6] if r else None))
p0 = order.index(sel())
turn(+1); check(sel() == order[p0 + 1], 'cw: next block in the chain (%d -> %d)' % (order[p0], sel()))
m1 = marker(); check(m1 != m0, 'page-9 marker moved %s -> %s' % (m0, m1))
turn(-1, 2); check(sel() == order[max(p0 - 1, 0)], 'ccw x2: previous (%d)' % sel())
turn(-1, 3); check(sel() == order[0], 'clamped at the first position (%d)' % sel())
turn(+1, 20); check(sel() == order[11], 'clamped at the last position (%d)' % sel())
e.w8(T.KEY_ARM + 6, [1]); e.w8(T.KEY_ARM + 9, [1]); turn(-1)
check(e.r8(T.KEY_ARM + 6)[0] == 1 and e.r8(T.KEY_ARM + 9)[0] == 1, 'tilt pending flags left to the stock move')
e.w8(T.KEY_ARM + 6, [0]); e.w8(T.KEY_ARM + 9, [0])
e.w8(0x20003680, [0]); X.send(e, X.op5a(1, 10, [0x03, 0x04])); e.w8(T.KEY_DOWN, [0, 0, 0, 0])
T.ev(e, 2, +1); check(e.r8(T.SYM['ed'] + 8)[0] == 1, 'page 0 + FEAT_EDIT: knob 4 still opens the editor through the dispatcher')
s0 = sel(); turn(+1); check(sel() == s0, 'page 0: big knob turn is the editor value, page-9 selection untouched')
print('move9 tests:', 'ALL OK' if not fails else '%d FAILED' % fails); sys.exit(1 if fails else 0)
