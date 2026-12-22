#!/usr/bin/env python3
"""[EMULATED] F1 (core7) free EXP mapping (FEAT_EXP): hooked stock EXP1/EXP2 write calls (0x117ee / 0x11830) apply the
current scene's map (payload PL_EXP) instead of the stock target; empty map / flag off -> stock call. Router targets:
blend / lane levels through router_exp_set, smoothed, audio checked against the stock lane-level mute. Usage: fw_exp_tests.py BUILD"""
import sys, os, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import fw_ext_tests as X, fw_build as FB, mg30ed as ED
from fw_emu import LIVE, G18
SYM = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3}
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
st = open(P + 'stream_t4.bin', 'rb').read()
H1, H2 = FB.bl_decode(st, 0x117ee), FB.bl_decode(st, 0x11830)
check(0x2c0 <= H1 < 0x3fc and 0x2c0 <= H2 < 0x3fc, 'EXP1/EXP2 call sites -> veneers %#x %#x' % (H1, H2))
def setup(flags=0x80, maps=None):
    e = X.setup(); e.stub(0x11984, 'stock_exp1'); e.stub(0x11a8c, 'stock_exp2')
    for (s, off, data) in maps or []:
        for m in ED.write_tail(0, s, 4 + off, bytes(data)): X.send(e, m)
    e.call(0x647a, 0); e.call(SYM['rt_init'] & ~1); X.send(e, X.op5a(1, 10, [flags & 0x7f, flags >> 7 & 0x7f])); e.log.clear(); return e   # via USB: feat_boot has run (beta default flags)
EXPS = 0x20000000                                                      # stock EXP state (FUN_11348 r4)
NEW = st[0x117d8:0x117da] == b'\x00\xbf'                               # core7c: guards NOPed, hk_exp1 every pass
def exp(e, h, val, t=5, ab=0, toe=1, changed=1):
    """one pass at the hooked call: pedal position = val (EXPS[0xe]); stock value G18[0x12] = val too (r2)."""
    e.log.clear(); e.w8(EXPS + 0x0e, [val]); e.w8(EXPS + 4, [changed]); e.w8(G18 + 0x11, [toe]); e.w8(EXPS + 0x15, [0])
    e.call(h, t, ab, val); return [n for n, _ in e.log]
M1 = [(0, 0x40, [1, 0x3f, 0, 100, 1, 0x48, 100, 20, 0, 0, 0, 0])]       # EXP1: byte 0x3f 0..100, byte 0x48 100..20 (reversed)
e = setup(flags=0, maps=M1)
n = exp(e, H1, 40); check(n == ['stock_exp1'] and e.log[0][1][:3] == [5, 0, 40], 'flag off: stock EXP1 call with the stock args')
e = setup(maps=None)
check(exp(e, H1, 40) == ['stock_exp1'], 'flag on, no map in this scene: stock EXP1')
e = setup(maps=M1); b3f, b48 = e.r8(LIVE + 0x3f)[0], e.r8(LIVE + 0x48)[0]
n = exp(e, H1, 30)
check(n == [] and e.r8(LIVE + 0x3f)[0] == 30 and e.r8(LIVE + 0x48)[0] == 76, 'EXP1 map at 30: byte 0x3f = %d (30), byte 0x48 = %d (76, reversed), stock not called' % (
    e.r8(LIVE + 0x3f)[0], e.r8(LIVE + 0x48)[0]))
n = exp(e, H1, 100); check(e.r8(LIVE + 0x3f)[0] == 100 and e.r8(LIVE + 0x48)[0] == 20, 'EXP1 at 100: ends of the ranges (100 / 20)')
check(exp(e, H2, 50) == ['stock_exp2'], 'EXP2 without map (EXP1 mapped): stock EXP2')
e = setup(maps=[(0, 0x40, [1, 0x07, 0, 100, 1, 0x84, 0, 100])])         # block byte, routing byte: refused
l7, l84 = e.r8(LIVE + 7)[0], e.r8(LIVE + 0x84)[0]
check(exp(e, H1, 60) == ['stock_exp1'] and e.r8(LIVE + 7)[0] == l7 and e.r8(LIVE + 0x84)[0] == l84, 'map only to a block byte / routing byte: ignored -> stock')
e = setup(maps=[(0, 0x4c, [1, 0x20, 0, 127])])
check(exp(e, H2, 100) == [] and e.r8(LIVE + 0x20)[0] == 127, 'EXP2 map: byte 0x20 = 127 at full travel')
e.w8(G18 + 0x36, [1]); check(exp(e, H2, 100) == ['stock_exp2'], 'scene 2 (index 1) has no map: stock EXP2')
e.w8(G18 + 0x36, [0])
e = setup(maps=[(0, 0x40, [2, 0, 0, 100])]); exp(e, H1, 25)
rx = SYM['rx']; tg = struct.unpack('<3f', e.r8(rx, 12)); on = e.r8(rx + 28)[0]
check(on == 1 and abs(tg[0] - 0.25) < 1e-6 and tg[1] == 1.0, 'router target via EXP1: blend target %.2f (0.25), levels untouched' % tg[0])
if NEW:
    print('== core7c: EXP1 hook runs every pass; stock branches replayed when unmapped; mapping in both toe states')
    raw = [st[0x117d8:0x117da], st[0x117de:0x117e0]]
    check(raw == [b'\x00\xbf'] * 2, 'guards at 0x117d8 / 0x117de NOPed')
    e = setup(flags=0, maps=M1)
    check(exp(e, H1, 40, toe=0) == [] and e.r8(EXPS + 0x15)[0] == 1, 'flag off, toe off: no stock call, EXPS[0x15] = 1 (stock 0x11808)')
    check(exp(e, H1, 40, toe=1, changed=0) == [] and e.r8(EXPS + 0x15)[0] == 0, 'flag off, toe on, unchanged: no stock call (stock bne 0x1180c)')
    check(exp(e, H1, 40, toe=1, changed=1) == ['stock_exp1'], 'flag off, toe on, changed: stock call')
    e = setup(maps=None)
    check(exp(e, H1, 40, toe=0) == [] and e.r8(EXPS + 0x15)[0] == 1, 'flag on, no map, toe off: stock volume path')
    e = setup(maps=M1); e.w8(G18 + 0x12, [37]); lv = e.r32(0x20003688)
    n = exp(e, H1, 30, toe=0)
    vf = 100 if e.r8(lv + 0x0b)[0] & 0x40 else min(51 + e.r8(lv + 0x58)[0] * 49 // 100, 100)
    check(n == [] and e.r8(LIVE + 0x3f)[0] == 30 and e.r8(LIVE + 0x48)[0] == 76, 'toe OFF + map: map applied (0x3f = %d, 0x48 = %d)' % (e.r8(LIVE + 0x3f)[0], e.r8(LIVE + 0x48)[0]))
    check(e.r8(G18 + 0x12)[0] == vf and e.r8(EXPS + 0x15)[0] == 1, 'toe OFF + map: volume pinned to full travel (%d, expected %d)' % (e.r8(G18 + 0x12)[0], vf))
    w0 = e.r32(SYM['ex']); exp(e, H1, 30, toe=0, changed=0)
    check(e.r32(SYM['ex']) == w0, 'same position next pass: no live write (idempotent)')
    n = exp(e, H1, 60, toe=1, changed=0)
    check(n == [] and e.r8(LIVE + 0x3f)[0] == 60, 'toe ON + map, stock "unchanged" flag: map follows the position anyway, no stock WAH write')
    e.w8(LIVE + 0x3f, [0]); exp(e, H1, 60, toe=1, changed=0)
    check(e.r8(LIVE + 0x3f)[0] == 60, 'live byte reloaded (scene/preset load): re-applied on the next pass')
    print('== whole stock routine FUN_11348 (pass reaches the hooked call in the toe-off state)')
    e = setup(maps=M1); e.w8(G18 + 0x11, [0]); e.w8(LIVE + 0x3f, [99])
    e.call(0x11348, limit=5_000_000)
    pos = e.r8(EXPS + 0x0e)[0]
    check(e.r8(LIVE + 0x3f)[0] == min(pos, 100) and 'stock_exp1' not in [n for n, _ in e.log],
          'FUN_11348 with toe off: map applied from the routine position (%d -> byte 0x3f %d), no stock EXP1 call' % (pos, e.r8(LIVE + 0x3f)[0]))
print('== router audio: blend / level targets (lane B = RVB: wet from the first block)')
import fw_router_tests as RT
from fw_render import pluck, SR
x = pluck(8 * 900, t0=0.002, dur=0.2)
RB, RBM = (0x00, 0x11, 0xff, 0x00), (0x00, 0x11, 0xff, 0xf0)
SET = 300
def rrun(route, sets=(), scene_at=None):
    a = RT.make(True, route=route); a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], 0x80)
    def fn(a2, b):
        if b == SET:
            for w, v in sets: a2.call(SYM['router_exp_set'] & ~1, w, v)
        if scene_at is not None and b == scene_at: a2.w8(G18 + 0x36, [1])
    return RT.run(a, x, True, fn)
E2 = lambda S, a, b: sum(v * v for v in S[a:b])
full = rrun(RB)[0]; muteB = rrun(RBM)[0]
K = (SET + 250) * 8
dB = E2([p - q for p, q in zip(full, muteB)], K, len(full))
check(dB > 1e-5, 'lane B contributes (energy of full - muteB after block %d: %.3g)' % (K // 8, dB))
L = rrun(RB, [(0, 0)])[0]
d = max(abs(p - q) for p, q in zip(L[K:], muteB[K:]))
check(d < 1e-4 * max(abs(v) for v in full[K:]), 'blend 0 (A only) == stock lane-B mute (byte 135 hi = 15) after the glide: max |diff| %.1e' % d)
L2 = rrun(RB, [(2, 50)])[0]
d = max(abs(p - (m + 0.25 * (f - m))) for p, f, m in zip(L2[K:], full[K:], muteB[K:]))
check(d < 1e-4 * max(abs(v) for v in full[K:]), 'lane B level 50 -> x0.25: out == A + 0.25 B, max |diff| %.1e' % d)
Bpart = [f - m for f, m in zip(full, muteB)]                    # lane B contribution
w = range(SET * 8, (SET + 4) * 8)
removed = [abs((f - l) / b) for l, f, b in zip(L[SET * 8:(SET + 4) * 8], full[SET * 8:(SET + 4) * 8], Bpart[SET * 8:(SET + 4) * 8]) if abs(b) > 1e-6]
check(max(abs(b) for b in Bpart[SET * 8:(SET + 4) * 8]) > 1e-5 and removed and max(removed) < 0.25,
      'blend 0.5 -> 0 glides: after 4 blocks only %.0f %% of lane B removed (instant = 100 %%)' % (100 * max(removed) if removed else -1))
L3 = rrun(RB, [(0, 0)], scene_at=SET + 100)[0]
d = max(abs(p - q) for p, q in zip(L3[(SET + 102) * 8:], full[(SET + 102) * 8:]))
check(d < 1e-6, 'scene change: router EXP gains dropped (output == no-EXP run), max |diff| %.1e' % d)
print('exp tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
