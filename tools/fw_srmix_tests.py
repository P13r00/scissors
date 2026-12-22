#!/usr/bin/env python3
"""[EMULATED] F7 (core7) S/R return-mix (FEAT_SRMIX): sr_wrap vs stock mg_block_sr in two identical emulators; RETURN
input = synthetic tone written into the stock return buffer 0x2000a59c each block, jacks via G18[0x1a]/[0x1b].
Usage: fw_srmix_tests.py BUILD"""
import sys, os, struct, math, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import fw_ext_tests as X, mg30ed as ED
from fw_emu import LIVE, G18
from fw_render import pluck, SR
SYM = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3}
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
IL, IR, OL, OR, RET, S = 0x20066000, 0x20066020, 0x20066040, 0x20066060, 0x2000a59c, 0x20000404
NB = 1000; x = pluck(NB * 8, t0=0.001, dur=0.3); ret = [0.3 * math.sin(2 * math.pi * 220 * i / SR) for i in range(NB * 8)]
def setf(e, v):                                       # flags set directly: mark the flag boot done first (beta images
    if 'feat_tries' in SYM: e.w32(SYM['feat_tries'], 2000)   # would apply their built-in default flags later otherwise)
    e.w32(SYM['g_feat'], v)
def env(flags, mode):
    e = X.setup()
    if mode: [X.send(e, m) for m in ED.write_tail(0, 0, 4 + 0x58, bytes([1]))]
    e.call(0x647a, 0); e.call(SYM['rt_init'] & ~1); setf(e, flags)
    e.w8(LIVE + 10, [e.r8(LIVE + 10)[0] & ~0x40 & 0xff]); e.w8(LIVE + 0x53, [60]); e.w8(LIVE + 0x54, [80]); e.w8(LIVE + 0x55, [0])
    return e
def run(e, fn, plug, n0=0, n1=NB, trace=None):
    out = []
    for b in range(n0, n1):
        e.w8(G18 + 0x1a, [1]); e.w8(G18 + 0x1b, [plug(b)])
        blk = struct.pack('<8f', *x[b * 8:b * 8 + 8]); e.w8(IL, blk); e.w8(IR, blk)
        e.w8(RET, struct.pack('<8f', *ret[b * 8:b * 8 + 8]))
        e.call(fn, IL, IR, OL, OR)
        out += struct.unpack('<8f', e.r8(OL, 32))
        if trace is not None: trace.append((struct.unpack('<f', e.r8(S + 0x24, 4))[0], struct.unpack('<f', e.r8(SYM['sm'], 4))[0]))
    return out
W, ST = SYM['sr_wrap'] & ~1, 0xeaa0
always = lambda b: 1
for flags, mode, lab in ((0, 1, 'flag off'), (0x100, 0, 'flag on, scene mode LOOP (bit clear)')):
    a = run(env(flags, mode), W, always); r = run(env(flags, mode), ST, always)
    check(a == r and max(abs(v) for v in r[-800:]) > 1e-3, '%s: bit-exact stock (serial loop, return only)' % lab)
NB2 = 1300 * 8; x = x + [0.0] * (2600 * 8 - len(x)); ret = [0.3 * math.sin(2 * math.pi * 220 * i / SR) for i in range(len(x))]
x = [v + 0.2 * math.sin(2 * math.pi * 330 * i / SR) for i, v in enumerate(x)]      # chain signal present everywhere
a = run(env(0x100, 1), W, always, n1=1300); r = run(env(0x100, 1), ST, always, n1=1300)
K = 1200 * 8
d = max(abs(p - (q + s)) for p, q, s in zip(a[K:], r[K:], x[K:NB2]))
check(d < 1e-4, 'MIX, return plugged (settled): out == stock (return only) + chain signal, max |diff| %.2e' % d)
def settled(e):                                                  # unit running unplugged: stock dry cur = target = 1
    e.w8(S + 0x24, struct.pack('<ff', 1.0, 1.0)); return e
a = run(settled(env(0x100, 1)), W, lambda b: 0, n1=300); r = run(settled(env(0x100, 1)), ST, lambda b: 0, n1=300)
check(a == r, 'MIX, return jack unplugged (stock dry settled at 1): extra g (1 - d) = 0 -> bit-exact stock')
tr = []; e = env(0x100, 1)
plug = lambda b: 0 if 1300 <= b < 1700 else 1
run(e, W, plug, n1=2100, trace=tr)
tot = [sd + g * (1 - sd) for sd, g in tr]
dev = max(abs(v - 1.0) for v in tot[1300:])
check(dev < 1e-4 and tr[1690][0] > 0.9 and tr[2090][0] < 0.1, 'MIX settled, return unplugged then plugged again: total dry stays 1 (max dev %.1e; stock dry %.3f / %.3f)' % (
    dev, tr[1690][0], tr[2090][0]))
tr = []; e = env(0x100, 1); run(e, W, always, n1=300, trace=tr); setf(e, 0); run(e, W, always, 300, 2300, trace=tr)
check(tr[299][1] > 0.5 and tr[-1][1] == 0.0, 'flag cleared while mixing: g fades out and snaps to exact 0 (g %.3f -> %r)' % (tr[299][1], tr[-1][1]))
print('== executor swap (router hk_exec): S/R record fn -> sr_wrap during the call, restored after')
import fw_router_tests as RT
a = RT.make(True); a.call(SYM['rt_init'] & ~1); setf(a, 0x100)
runs0 = a.r32(SYM['sm'] + 4); RT.run(a, x[:80], True)
recs = [(a.r8(RT.REC0 + p * 0x1c + 8)[0], a.r32(RT.REC0 + p * 0x1c + 12)) for p in range(12)]
srfn = [f for i, f in recs if i == 10]
check(srfn == [SYM['sr_wrap'] | 1] and a.r32(0x200000c8) == SYM['sr_wrap'] | 1 and a.r32(SYM['sm'] + 4) - runs0 == 10,
      'flag on: record + block table hold sr_wrap (survives rebuilds), ran %d x in 10 blocks (first block = build)' % (a.r32(SYM['sm'] + 4) - runs0))
setf(a, 0); a.w32(SYM['sm'], 0); RT.run(a, x[:16], True)
recs = [a.r32(RT.REC0 + p * 0x1c + 12) for p in range(12) if a.r8(RT.REC0 + p * 0x1c + 8)[0] == 10]
check(recs == [0xeaa1] and a.r32(0x200000c8) == 0xeaa1, 'flag off again (g 0): stock pointers restored in record and table')
a = RT.make(True); a.call(SYM['rt_init'] & ~1); setf(a, 0); runs0 = a.r32(SYM['sm'] + 4); RT.run(a, x[:80], True)
check(a.r32(SYM['sm'] + 4) == runs0, 'flag off: no swap (stock S/R fn called directly)')
print('srmix tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
