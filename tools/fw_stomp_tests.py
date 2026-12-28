#!/usr/bin/env python3
"""[EMULATED] tests for M3 stomp mode (build with features ext+stomp). Key events simulated through the stock key
state arrays (pressed 0x2000354c+k, latch 0x2000356c+k, held ms 0x20014d38+4k); the hooked page-0 call sites are
called through their veneer stubs, then the whole page-0 handler FUN_240c once. Usage: fw_stomp_tests.py [build]"""
import sys, os, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'stomp'
import fw_ext_tests as X
X.P = P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
from fw_emu import LIVE, G18
import mg30ed as ED
SYM = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3}
DOWN, UP, CTRL = 0x1a, 0x19, 0x18
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
def stub_of(fn):
    i = [k for k in range(16) if 'hk_stub_%d' % k in SYM and open(P + 'veneers.S').read().find('.set stock_%s' % fn) >= 0]
    src = open(P + 'hdr.S').read().split('\n'); fns = [l.split()[-1] for l in src if l.strip().startswith('.word hk_')]
    return SYM['hk_stub_%d' % fns.index(fn)]
PAIR, CTL = stub_of('hk_fs_pair'), stub_of('hk_fs_ctrl')
def key(e, k, down, latch=None, ms=0):
    e.w8(0x2000354c + k, [down]); e.w32(0x20014d38 + 4 * k, ms)
    if latch is not None: e.w8(0x2000356c + k, [latch])
def ctrl(e): return e.call(CTL, UP, CTRL)
def pair(e): return e.call(PAIR, DOWN, UP, 0)
def st(e): return e.r8(SYM['stomp'] + 4, 2)        # active, pending
def blk(e, i): return e.r8(LIVE + i)[0]

e = X.setup(); X.send(e, X.op5a(1, 10, [0, 0]))      # beta images boot with default flags: start all off
print('== DORMANT (no stomp lists): CTRL = stock, unchanged (action at 100 ms latch, hold bit passed through)')
key(e, CTRL, 1, 1, 150); r1 = ctrl(e); key(e, CTRL, 1, 0, 1100); r2 = ctrl(e); key(e, CTRL, 0, 0, 0); r3 = ctrl(e)
check(r1 & 4 and r2 & 8 and not r3 & 4 and list(st(e)) == [0, 0], 'press r=%#x (stock action now), hold r=%#x (stock hold bit), release r=%#x' % (r1, r2, r3))
for m in ED.write_tail(0, 0, 4, ED.stomp_payload(['L=DLY', 'M=MOD,RVB', 'C=AMP', 'ctrl=toggle'])): X.send(e, m)
e.call(0x647a, 0)
print('== CTRL short press, stomp off: stock action delayed to release, not at 100 ms')
key(e, CTRL, 1, 1, 150); r1 = ctrl(e); key(e, CTRL, 0, None, 160); r2 = ctrl(e)
check(not r1 & 4 and r2 & 4 and list(st(e)) == [0, 0], 'held 150 ms -> r=%#x (no action yet); release -> r=%#x (action)' % (r1, r2))
print('== hold CTRL 1.1 s -> stomp on, no CTRL action')
key(e, CTRL, 1, 1, 150); a = ctrl(e); key(e, CTRL, 1, 0, 1100); b = ctrl(e); key(e, CTRL, 0, 0, 0); c = ctrl(e)
check(not (a | b | c) & 4 and st(e)[0] == 1, 'r=%#x,%#x,%#x  active=%d' % (a, b, c, st(e)[0]))
print('== stomp mode: DOWN toggles list L (DLY), UP toggles list M (MOD,RVB) (stock fires DOWN/UP at release), holds swallowed')
d0, m0, r0 = blk(e, 7), blk(e, 6), blk(e, 8)
key(e, DOWN, 0, 1, 0); x = pair(e)
check(x == 0 and blk(e, 7) == d0 ^ 0x40, 'DOWN: r=%#x DLY %02x->%02x' % (x, d0, blk(e, 7)))
key(e, UP, 0, 1, 0); x = pair(e)
check(x == 0 and blk(e, 6) == m0 ^ 0x40 and blk(e, 8) == r0 ^ 0x40, 'UP: MOD %02x->%02x RVB %02x->%02x' % (m0, blk(e, 6), r0, blk(e, 8)))
print('== extra slot in a list (mask bit 12 = X1): DOWN toggles X1 on/off (payload byte +1 bit6)')
if 'ext' in SYM:
    plx = SYM['ext'] + 12                                  # struct ext_live: magic, preset, state[3]+dirty, payload[3][110]
    e.w8(plx + 8, [1, 0x02, 8, 0]); mL = e.r8(plx, 2); e.w8(plx, [mL[0], mL[1] | 0x10])
    b0 = e.r8(plx + 9)[0]; d0 = blk(e, 7)
    key(e, DOWN, 0, 1, 0); x = pair(e)
    check(e.r8(plx + 9)[0] == b0 ^ 0x40 and blk(e, 7) == d0 ^ 0x40, 'DOWN: X1 byte %02x->%02x, DLY %02x->%02x' % (b0, e.r8(plx + 9)[0], d0, blk(e, 7)))
    key(e, DOWN, 0, 1, 0); pair(e); e.w8(plx, mL); e.w8(plx + 8, [0, 0, 0, 0])
    if 'g_feat' in SYM:                                    # xed7 (12-28): X1 MOD (PHASE 90) in a list toggles only with FEAT_XED
        e.w8(plx + 8, [4, 0x07, 6, 0]); e.w8(plx, [mL[0], mL[1] | 0x10]); f0 = e.r32(SYM['g_feat'])
        e.w32(SYM['g_feat'], f0 & ~0x400); b0 = e.r8(plx + 9)[0]; key(e, DOWN, 0, 1, 0); pair(e); b1 = e.r8(plx + 9)[0]
        e.w32(SYM['g_feat'], f0 | 0x400); key(e, DOWN, 0, 1, 0); pair(e); b2 = e.r8(plx + 9)[0]
        check(b1 == b0 and b2 == b0 ^ 0x40, 'X1 MOD in list L: xed off untouched (%02x->%02x), xed on toggled (%02x)' % (b0, b1, b2))
        key(e, DOWN, 0, 1, 0); pair(e); e.w32(SYM['g_feat'], f0); e.w8(plx, mL); e.w8(plx + 8, [0, 0, 0, 0])
key(e, DOWN, 1, 0, 1500); x = pair(e); key(e, DOWN, 0, 0, 0)
check(x == 0, 'DOWN hold 1.5 s swallowed (stock would return bit1 -> bank/tuner page): r=%#x' % x)
print('== stomp mode CTRL short (mode toggle): list C (AMP) at release')
a0 = blk(e, 3); key(e, CTRL, 1, 1, 50); ctrl(e); key(e, CTRL, 0, None, 0); x = ctrl(e)
check(not x & 4 and blk(e, 3) == a0 ^ 0x40, 'r=%#x AMP %02x->%02x' % (x, a0, blk(e, 3)))
print('== mode scene rotation via stock action 10')
for m in ED.write_tail(0, 0, 4, ED.stomp_payload(['L=DLY', 'M=MOD,RVB', 'C=AMP', 'ctrl=scene'])): X.send(e, m)
e.call(0x647a, 0); e.w8(G18 + 0x36, [2])
key(e, CTRL, 1, 1, 50); ctrl(e); key(e, CTRL, 0, None, 0); x = ctrl(e)
check(st(e)[0] == 1 and e.r8(G18 + 0x36)[0] == 0, 'stomp stays on across preset load; scene 3 -> 1 (G18+0x36 = %d)' % e.r8(G18 + 0x36)[0])
print('== hold CTRL again -> stomp off; DOWN back to stock')
key(e, CTRL, 1, 1, 150); ctrl(e); key(e, CTRL, 1, 0, 1100); ctrl(e); key(e, CTRL, 0, 0, 0); ctrl(e)
key(e, DOWN, 0, 1, 0); x = pair(e)
check(st(e)[0] == 0 and x & 1, 'active=%d DOWN r=%#x (stock preset-down bit)' % (st(e)[0], x))
print('== preset without lists: hold does not enter stomp mode, short press = stock')
e.w8(G18 + 1, [1]); e.call(0x647a, 1)
key(e, CTRL, 1, 1, 150); ctrl(e); key(e, CTRL, 1, 0, 1100); ctrl(e); key(e, CTRL, 0, 0, 0); ctrl(e)
check(st(e)[0] == 0, 'active=%d' % st(e)[0])
print('== whole page-0 handler FUN_240c runs with the hooks (DOWN press in stomp mode)')
e.w8(G18 + 1, [0]); e.call(0x647a, 0); e.w8(SYM['stomp'] + 4, [1])
d0 = blk(e, 7); key(e, DOWN, 0, 1, 0)
try:
    e.log.clear(); calls = []
    from unicorn import UC_HOOK_CODE
    e.uc.hook_add(UC_HOOK_CODE, lambda uc, a, s_, u: calls.append(a), begin=0x3990, end=0x3990)
    e.call(0x240c, limit=2_000_000); ok = blk(e, 7) == d0 ^ 0x40
    check(ok and not calls and e.r8(G18 + 1)[0] == 0, 'DLY %02x->%02x, preset-step FUN_3990 not called, preset still 0 (stubs hit: %s)' % (
        d0, blk(e, 7), sorted({n for n, _ in e.log})))
except RuntimeError as ex:
    check(False, 'FUN_240c: %s' % ex)
print('== LEDs (hook 0x4442 after FUN_44ac): stomp on -> DOWN/UP/CTRL show the lists with mask 0x15; off -> stock')
LED = stub_of('hk_led'); SH = 0x2000a950
def leds(fn, pre=b'\0' * 8):
    e.w8(SH, list(pre)); e.call(fn); return e.r8(SH, 8)
def on(i): return not blk(e, i) & 0x40
for m in ED.write_tail(0, 0, 4, ED.stomp_payload(['L=DLY', 'M=MOD,RVB', 'C=AMP', 'ctrl=toggle'])): X.send(e, m)
e.call(0x647a, 0); e.w8(SYM['stomp'] + 4, [1, 0]); e.w8(0x20003680, [0])
for step in range(3):                                                              # step 2: L toggled alone -> DOWN != UP
    s = leds(LED); want = (0x15 if on(7) else 0, 0x15 if on(6) else 0, 0x15 if on(3) else 0)   # [HW] byte 3 = DOWN, 4 = UP
    check((s[3], s[4] & 0x15, s[5]) == want, 'DLY %d MOD %d AMP %d -> DOWN %02x UP %02x CTRL %02x (want %s)' % (
        on(7), on(6), on(3), s[3], s[4], s[5], ['%02x' % w for w in want]))
    key(e, DOWN, 0, 1, 0); pair(e)                                                # toggle L (and M on step 0), LEDs follow
    if step == 0: key(e, UP, 0, 1, 0); pair(e)
for m in ED.write_tail(0, 0, 4, ED.stomp_payload(['L=DLY', 'M=MOD,RVB', 'C=AMP', 'ctrl=scene'])): X.send(e, m)
e.call(0x647a, 0); e.w8(SYM['stomp'] + 4, [1, 0])
s, ref = leds(LED), leds(0x44ac)
check(s[5] == ref[5], 'ctrl=scene: CTRL LED stays stock (%02x == %02x)' % (s[5], ref[5]))
e.w8(0x20003680, [2]); s, ref = leds(LED, b'\x15' * 8), leds(0x44ac, b'\x15' * 8)
check(s[4] & 0x15 == 0 and s[:4] + s[5:] == ref[:4] + ref[5:] and s[4] & ~0x15 & 0xff == ref[4] & ~0x15 & 0xff,
      'stomp on, other page: stock + UP (byte 4) mask 0x15 cleared once (%s vs stock %s)' % (s.hex(), ref.hex()))
e.w8(0x20003680, [0]); leds(LED); e.w8(SYM['stomp'] + 4, [0])
s, ref = leds(LED, b'\x1f' * 8), leds(0x44ac, b'\x1f' * 8)
check(s[4] & 0x15 == 0 and e.r8(SYM['stomp'] + 10)[0] == 0, 'stomp off: UP (byte 4) mask 0x15 cleared once (%s)' % s.hex())
s, ref = leds(LED, b'\x1f' * 8), leds(0x44ac, b'\x1f' * 8)
check(s == ref, 'dormant afterwards: shadow identical to stock FUN_44ac (%s)' % s.hex())
if 'g_feat' in SYM and 'lmask' in open(P + 'blob.map').read() or 'pair_stomp2' in open(P + 'blob.map').read():
    print('== F2/F5 (FEAT_STOMP2): momentary, long-press, per-scene lists')
    import struct as _s
    def pl_bytes(L=0, M=0, C=0, cm=0, sw=0, dl=0, ul=0, lt=0):
        b = bytearray(0x3d); b[0:8] = _s.pack('<HHHBB', L, M, C, cm, sw); b[0x38:0x3d] = _s.pack('<HHB', dl, ul, lt); return bytes(b)
    def f2setup():
        e = X.setup()
        for m in ED.write_tail(0, 0, 4, pl_bytes(L=1 << 7, M=1 << 6, sw=1 << 2, dl=1 << 8)): X.send(e, m)   # L=DLY, M=MOD (UP momentary), DOWN long=RVB
        for m in ED.write_tail(0, 1, 4, pl_bytes(L=1 << 3)): X.send(e, m)                                    # scene 1: own L = AMP
        e.call(0x647a, 0); e.call(SYM['rt_init'] & ~1); X.send(e, X.op5a(1, 10, [0x40, 0]))
        pair(e); e.w8(SYM['stomp'] + 4, [1, 0]); pair(e); return e    # init stomp state, stomp on, one idle UI tick (keys up) arms F2
    def tap(e, k, ms_hold, other=None):
        key(e, k, 1, 1, 30); r1 = pair(e)
        key(e, k, 1, 1, ms_hold); r2 = pair(e)
        key(e, k, 0, 1, ms_hold); r3 = pair(e); key(e, k, 0, 0, 0)
        return r1 | r2 | r3
    e = f2setup(); d0, r0, m0 = blk(e, 7), blk(e, 8), blk(e, 6)
    x = tap(e, DOWN, 200)
    check(x == 0 and blk(e, 7) == d0 ^ 0x40 and blk(e, 8) == r0, 'DOWN short (200 ms): list L (DLY) at release, long list untouched, stock swallowed')
    d1 = blk(e, 7); x = tap(e, DOWN, 700)
    check(blk(e, 8) == r0 ^ 0x40 and blk(e, 7) == d1, 'DOWN held 700 ms: long list (RVB) fired, short list not at release')
    e.w8(LIVE + 6, [m0 | 0x40])                                   # MOD off
    key(e, UP, 1, 1, 30); pair(e); on = blk(e, 6); key(e, UP, 1, 1, 900); pair(e); held = blk(e, 6)
    key(e, UP, 0, 1, 900); pair(e); key(e, UP, 0, 0, 0)
    check(not on & 0x40 and not held & 0x40 and blk(e, 6) & 0x40, 'UP momentary, MOD off: on while held (%02x/%02x), off again after release (%02x)' % (on, held, blk(e, 6)))
    e.w8(LIVE + 6, [m0 & ~0x40]); x = tap(e, UP, 300)
    check(not blk(e, 6) & 0x40, 'UP momentary, MOD already on: stays on after release (%02x)' % blk(e, 6))
    d2 = blk(e, 7); e.w8(LIVE + 6, [m0 | 0x40])
    key(e, UP, 1, 1, 30); pair(e); key(e, DOWN, 1, 1, 30); pair(e)
    mid = blk(e, 6); key(e, DOWN, 0, 1, 100); key(e, UP, 0, 1, 100); pair(e); key(e, DOWN, 0, 0, 0); key(e, UP, 0, 0, 0); pair(e)
    check(blk(e, 7) == d2 and mid & 0x40 and blk(e, 6) & 0x40, 'combo DOWN+UP: no list action, momentary restored at once (MOD %02x)' % mid)
    e.w8(G18 + 0x36, [1]); a0, d3 = blk(e, 3), blk(e, 7); tap(e, DOWN, 150)
    check(blk(e, 3) == a0 ^ 0x40 and blk(e, 7) == d3, 'F5 scene 2 (index 1) has its own list L=AMP: DOWN toggles AMP, not DLY')
    e.w8(G18 + 0x36, [2]); d4 = blk(e, 7); tap(e, DOWN, 150)
    check(blk(e, 7) == d4 ^ 0x40, 'F5 scene 3 without lists: falls back to scene 1 (index 0) list L=DLY')
    e = f2setup()
    for m in ED.write_tail(0, 0, 4 + 0x3c, bytes([30])): X.send(e, m)
    e.call(0x647a, 0); e.w32(SYM['g_feat'], 0x40); e.w8(SYM['stomp'] + 4, [1, 0]); pair(e); r0 = blk(e, 8); tap(e, DOWN, 350)
    check(blk(e, 8) == r0 ^ 0x40, 'threshold 300 ms (byte 0x3c = 30): 350 ms hold = long')
    e = f2setup(); e.w8(LIVE + 6, [m0 | 0x40]); key(e, UP, 1, 1, 30); pair(e); held = blk(e, 6)
    e.w8(SYM['stomp'] + 4, [0, 0]); pair(e); key(e, UP, 0, 0, 0)
    check(not held & 0x40 and blk(e, 6) & 0x40, 'stomp mode left while a momentary is held: restored')
    # 12-27 mode 2 tap+hold (owner): DOWN tap = L (DLY) toggle, DOWN hold = long list (RVB) momentary, independent
    e = f2setup()
    for m in ED.write_tail(0, 0, 4, pl_bytes(L=1 << 7, M=1 << 6, sw=2 | 1 << 2, dl=1 << 8)): X.send(e, m)
    e.call(0x647a, 0); e.w32(SYM['g_feat'], 0x40); e.w8(SYM['stomp'] + 4, [1, 0]); pair(e)
    e.w8(LIVE + 8, [blk(e, 8) | 0x40]); d6, r6 = blk(e, 7), blk(e, 8)
    tap(e, DOWN, 200)
    check(blk(e, 7) == d6 ^ 0x40 and blk(e, 8) == r6, 'tap+hold: DOWN tap (200 ms) toggles DLY at release, RVB untouched')
    d7 = blk(e, 7)
    key(e, DOWN, 1, 1, 30); pair(e); a = blk(e, 8); key(e, DOWN, 1, 1, 700); pair(e); b = blk(e, 8); key(e, DOWN, 1, 1, 1500); pair(e); c = blk(e, 8)
    key(e, DOWN, 0, 1, 1500); pair(e); key(e, DOWN, 0, 0, 0); pair(e)
    check(a & 0x40 and not b & 0x40 and not c & 0x40 and blk(e, 8) & 0x40 and blk(e, 7) == d7,
          'tap+hold: hold -> RVB off until the threshold, ON from 600 ms while held, OFF again at release; DLY untouched (%02x %02x %02x -> %02x)' % (a, b, c, blk(e, 8)))
    e.w8(LIVE + 8, [blk(e, 8) & ~0x40]); key(e, DOWN, 1, 1, 30); pair(e); key(e, DOWN, 1, 1, 800); pair(e); key(e, DOWN, 0, 1, 800); pair(e); key(e, DOWN, 0, 0, 0)
    check(not blk(e, 8) & 0x40 and blk(e, 7) == d7, 'tap+hold: RVB already on -> stays on after the hold, DLY untouched')
    tap(e, DOWN, 150); check(blk(e, 7) == d7 ^ 0x40, 'tap+hold: next tap toggles DLY again (independent of the hold)')
    e = f2setup(); e.w32(SYM['g_feat'], 0); d5, r5 = blk(e, 7), blk(e, 8); key(e, DOWN, 1, 1, 700); x = pair(e); key(e, DOWN, 0, 0, 0)
    check(blk(e, 7) == d5 and blk(e, 8) == r5, 'flag off: M3 behaviour (no long list; hold swallowed r=%#x)' % x)
print('stomp tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
