#!/usr/bin/env python3
"""[EMULATED] issue #2: an extra in WAH's place. Descriptor byte +3: bit0 REPLACE (anchor WAH: stock WAH skipped while the
extra is active, WAH weight freed), bit1 TOE (extra on/off = WAH on/off bit, live byte 0 bit 6).
Step 2 (owner 2026-12-27: only X1/X2, one at a time): X1 = EFX/MOD @WAH+replace with an allow-listed model runs in WAH's own
memory (physical slot 2: ITCM 0x38000, DTCM 0x20028000, OCRAM 0x20204000 16 KiB). X2 keeps its own memory (WAH_MEM_SLOTS 1)
-> X2 with the same descriptor is the own-memory reference.
Usage: fw_xwah_tests.py [build=xw]"""
import sys, os, math
sys.argv = sys.argv[:2] if len(sys.argv) > 1 else sys.argv + ['xw']
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fw_xslot_tests as XT                     # loads the build named in argv[1] (RT.P, SYM)
RT = XT.RT; SYM = XT.SYM
from fw_render import pluck, SR
from fw_emu import G18
from unicorn import UC_HOOK_CODE
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)) + '/fwpatch'); import gen_tables as GT
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
def md(x, y): return max(abs(p - q) for p, q in zip(x, y))

WAH_ON, WAH_OFF = 0x02, 0x42                    # WAH model 2, bit 6 = off
REPL, TOE = 1, 2
EFX_M = 3                                       # EFX 12 (hard clipper) masks anything before it -> EFX 3
WAH_CTL, WAH_WIN = 0x20002460, (0x38000, 0x38fff)
CMP_OCRAM = (0x20208000, 0x8000)

def desc(typ, model, flags, live, anchor=0):
    d = bytearray(XT.xdesc(typ, model, anchor, live)); d[3] = flags; return bytes(d)
def set_pl(a, x1=None, x2=None):
    """extension tail for preset 0 scene 0; x1/x2 = (typ, model, flags[, anchor]) or None."""
    live = a.r8(RT.RR.LIVE, 0x8e); a.w8(XT.IMG, live); a.w8(G18 + 1, [0]); a.w8(G18 + 0x36, [0])
    pl = bytearray(110)
    for off, x in ((0x08, x1), (0x20, x2)):
        if x: d = desc(x[0], x[1], x[2], live, x[3] if len(x) > 3 else 0); pl[off:off + len(d)] = d
    c = XT.X.crc16(bytes(pl), XT.X.crc16(XT.X.norm(live)))
    a.w8(XT.IMG + 0x8e, bytes([0xE7, 1, c & 0xff, c >> 8]) + bytes(pl)); a.w32(SYM['ext'], 0)
    a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], 0x04)
def go(wah, x, x1=None, x2=None, fn=None):
    RT.ON = {0: wah, 6: 0x01, 7: 0x02, 8: 0x02}
    a = RT.make(True); set_pl(a, x1, x2); L, R = RT.run(a, x, True, fn); return a, L, R
def stock(wah, x):
    RT.ON = {0: wah, 6: 0x01, 7: 0x02, 8: 0x02}; r = RT.make(False); return RT.run(r, x, False)
def act(a): return a.r8(SYM['xs'] + 10)[0]      # physical bits: 0 X1 own, 1 X2 own, 2 WAH memory
def load(a): return a.r32(SYM['xs'] + 12)

NB = int(0.75 * SR) // 8 * 8; x = pluck(NB, t0=0.2, dur=0.25)     # onset after the extra's first load (~400 blocks)
on = slice(int(0.2 * SR), None)

print('== X1 EFX 3 @WAH+replace (WAH on) runs in WAH\'s memory == X2 same descriptor (own memory) == extra after a WAH that is OFF')
a1, L1, R1 = go(WAH_ON, x, x1=('EFX', EFX_M, REPL))
a2, L2, R2 = go(WAH_ON, x, x2=('EFX', EFX_M, REPL))
a3, L3, R3 = go(WAH_OFF, x, x1=('EFX', EFX_M, 0))
a4, L4, R4 = go(WAH_ON, x, x1=('EFX', EFX_M, 0))
check(act(a1) == 4 and act(a2) == 2 and act(a3) == 1, 'placement: X1 -> WAH memory (%s), X2 -> own (%s), no replace -> own (%s)' % (bin(act(a1)), bin(act(a2)), bin(act(a3))))
check(md(L1 + R1, L2 + R2) == 0, 'WAH memory vs own memory: max |diff| %.3g (want 0)' % md(L1 + R1, L2 + R2))
check(md(L1 + R1, L3 + R3) == 0, 'replace vs WAH off + extra: max |diff| %.3g (want 0)' % md(L1 + R1, L3 + R3))
check(md(L1[on], L4[on]) > 1e-3, 'replace vs WAH on + extra (no replace) differs %.3g (WAH really skipped)' % md(L1[on], L4[on]))
check(a1.r8(*CMP_OCRAM) == a2.r8(*CMP_OCRAM), 'CMP OCRAM 0x20208000..0x2020ffff identical to the own-memory run (no write past 16 KiB)')
live = a1.r8(RT.RR.LIVE, 0x8e)
chain = GT.RESIDENT + sum(GT.W[t][(live[GT.W_BYTE[t]] & 0x3f) if (live[GT.W_BYTE[t]] & 0x3f) < len(GT.W[t]) else 0] for t in GT.W_TYPES)
ww = GT.W['WAH'][WAH_ON & 0x3f]; wx = GT.W['EFX'][EFX_M] + GT.XS_OVH
check(load(a1) == chain - ww + wx and load(a2) == load(a1) and load(a4) == chain + wx,
      'load: replace %d / %d (want %d), no replace %d (want %d), WAH weight %d' % (load(a1), load(a2), chain - ww + wx, load(a4), chain + wx, ww))

print('== MOD 3 (chorus) in WAH\'s memory: audible, finite')
S_off = stock(WAH_OFF, x)
b2, M2, N2 = go(WAH_ON, x, x1=('MOD', 3, REPL))
check(act(b2) == 4 and all(math.isfinite(v) for v in M2 + N2) and md(M2[on], S_off[0][on]) > 1e-3, 'MOD 3 in WAH memory, differs from stock by %.3g' % md(M2[on], S_off[0][on]))

print('== model not on the allow-list (EFX 8, 30 KiB work) @WAH+replace -> runs in X1\'s own memory, still replaces WAH')
b3, M3, N3 = go(WAH_ON, x, x1=('EFX', 8, REPL)); b3r, M3r, N3r = go(WAH_OFF, x, x1=('EFX', 8, 0))
check(act(b3) == 1 and md(M3 + N3, M3r + N3r) == 0, 'own memory (%s), == EFX 8 after a WAH that is off (diff %.3g)' % (bin(act(b3)), md(M3 + N3, M3r + N3r)))

print('== TOE: WAH byte off -> extra off (== stock WAH off); toe on before the note -> extra on (== replace from the start)')
b4, M4, N4 = go(WAH_OFF, x, x1=('EFX', EFX_M, REPL | TOE))
check(act(b4) == 4 and md(M4 + N4, S_off[0] + S_off[1]) == 0, 'toe off: WAH memory, == stock chain with WAH off (diff %.3g)' % md(M4 + N4, S_off[0] + S_off[1]))
TB = 1000
b5, M5, N5 = go(WAH_OFF, x, x1=('EFX', EFX_M, REPL | TOE), fn=lambda a, b: a.w8(RT.RR.LIVE, [WAH_ON]) if b == TB else None)
check(md(M5[on], L1[on]) < 1e-6 and md(M5[on], S_off[0][on]) > 1e-3, 'toe on at block %d: == replace from start (%.3g), audible' % (TB, md(M5[on], L1[on])))

print('== X1 in WAH memory + X2 DLY after PATCH (own memory): both active (budget raised)')
def hib(a, b):
    if b == 1: a.w32(SYM['xs_budget'], 200000)
b6, M6, N6 = go(WAH_ON, x, x1=('EFX', EFX_M, REPL), x2=('DLY', 3, 0, 11), fn=hib)
check(act(b6) == 6 and all(math.isfinite(v) for v in M6 + N6), 'physical bits %s (want WAH memory + X2)' % bin(act(b6)))
print('== X1 and X2 both EFX @WAH+replace: only X1 uses WAH memory (WAH_MEM_SLOTS 1), WAH weight freed once')
b7, M7, N7 = go(WAH_ON, x, x1=('EFX', EFX_M, REPL), x2=('EFX', 5, REPL), fn=hib)
w7 = chain - ww + wx + GT.W['EFX'][5] + GT.XS_OVH
check(act(b7) == 6 and load(b7) == w7, 'physical bits %s (want 0b110), load %d (want %d)' % (bin(act(b7)), load(b7), w7))

print('== X1 removed mid-run -> WAH reloads its own model; nothing runs in WAH\'s window until that is done')
# Release = WAH "model change" for the stock builder: whole-chain stock fade (tails dip) until WAH is reloaded (~70 blocks).
x2s = x + x; REL = len(x) // 8 + 10; bad = []; blk = [0]
RT.ON = {0: WAH_ON, 6: 0x01, 7: 0x02, 8: 0x02}
c = RT.make(True); set_pl(c, ('EFX', EFX_M, REPL))
def win(uc, ad, sz, ud):
    k = c.r8(WAH_CTL, 2)
    if blk[0] >= REL and k[0] != k[1]: bad.append((blk[0], ad))
c.uc.hook_add(UC_HOOK_CODE, win, begin=WAH_WIN[0], end=WAH_WIN[1])
def drop(a, b):
    blk[0] = b
    if b == REL: set_pl(a)
M8, N8 = RT.run(c, x2s, True, drop)
ctl = c.r8(WAH_CTL, 5)
check(not bad, 'no code executed in WAH\'s window between release and WAH reloaded (%d hits)' % len(bad))
check(ctl[0] == ctl[1] == (WAH_ON & 0x3f) and ctl[4] == 0 and act(c) == 0 and all(math.isfinite(v) for v in M8 + N8),
      'WAH ctl after release %s (wanted == loaded, phase 0), no extra, finite' % ctl.hex())
S2 = stock(WAH_ON, x2s); late = slice(len(x2s) - int(0.15 * SR), None); pk = max(abs(v) for v in S2[0][len(x):])
check(md(M8[late], S2[0][late]) <= 1e-2 * pk, 'WAH plays again: last 150 ms within %.3g of the stock WAH chain (peak %.3f; note-1 tails differ)' % (md(M8[late], S2[0][late]), pk))

print('== X1 switches placement: EFX 3 (WAH memory) -> EFX 8 (own memory) mid-run -> WAH windows released safely')
# while EFX 8 does its first load (own memory, not yet active) WAH runs stock again (step-1 rule) -> WAH reloads its model
RT.ON = {0: WAH_ON, 6: 0x01, 7: 0x02, 8: 0x02}; SW = 700; bad9 = []; blk9 = [0]
d9 = RT.make(True); set_pl(d9, ('EFX', EFX_M, REPL))
def win9(uc, ad, sz, ud):
    k = d9.r8(WAH_CTL, 2)
    if blk9[0] >= SW and k[0] != k[1]: bad9.append(blk9[0])
d9.uc.hook_add(UC_HOOK_CODE, win9, begin=WAH_WIN[0], end=WAH_WIN[1])
def sw(a, b):
    blk9[0] = b
    if b == SW: set_pl(a, ('EFX', 8, REPL))
M9, N9 = RT.run(d9, x, True, sw); k9 = d9.r8(WAH_CTL, 2)
check(act(d9) == 1 and not bad9 and k9[0] == k9[1] and all(math.isfinite(v) for v in M9 + N9),
      'X1 now in own memory (%s), 0 instructions in WAH\'s window before WAH reloaded (%d), WAH loaded again (%s)' % (bin(act(d9)), len(bad9), k9.hex()))
print('xwah tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
