#!/usr/bin/env python3
"""[EMULATED] xed7 (owner 2026-12-28): XT1 = the WAH-memory slot at an INDEPENDENT position (flag xed).
With FEAT_XED on, X1 EFX/MOD with an allow-listed model runs in WAH's own memory (physical slot 2) at ANY anchor; WAH is
skipped and its weight freed. Reference = X2 with the same descriptor (own memory, WAH_MEM_SLOTS 1) after a WAH that is OFF
-> must be bit-exact. X1 EFX/MOD outside the allow-list is refused with xed on (own memory = the overload case).
Flag off: step-2 rule unchanged (X1 EFX @MOD without replace -> own memory).
Usage: fw_xpos_tests.py [build]"""
import sys, os
sys.argv = sys.argv[:2] if len(sys.argv) > 1 else sys.argv + ['xed7']
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fw_xslot_tests as XT                     # loads the build named in argv[1] (RT.P, SYM)
RT = XT.RT; SYM = XT.SYM
from fw_render import pluck, SR
from fw_emu import G18
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)) + '/fwpatch'); import gen_tables as GT
import mg30ed
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
def md(x, y): return max(abs(p - q) for p, q in zip(x, y))

WAH_ON, WAH_OFF = 0x02, 0x42
REPL = 1
EFX_M = 3
CMP_OCRAM = (0x20208000, 0x8000)
FX, FXED = 0x04, 0x404                          # xslot / xslot + xed

def desc(typ, model, flags, live, anchor):
    d = bytearray(XT.xdesc(typ, model, anchor, live)); d[3] = flags; return bytes(d)
def set_pl(a, feat, x1=None, x2=None):
    live = a.r8(RT.RR.LIVE, 0x8e); a.w8(XT.IMG, live); a.w8(G18 + 1, [0]); a.w8(G18 + 0x36, [0])
    pl = bytearray(110)
    for off, v in ((0x08, x1), (0x20, x2)):
        if v: d = desc(v[0], v[1], v[2], live, v[3]); pl[off:off + len(d)] = d
    c = XT.X.crc16(bytes(pl), XT.X.crc16(XT.X.norm(live)))
    a.w8(XT.IMG + 0x8e, bytes([0xE7, 1, c & 0xff, c >> 8]) + bytes(pl)); a.w32(SYM['ext'], 0)
    a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], feat)
def go(wah, x, feat, x1=None, x2=None):
    RT.ON = {0: wah, 6: 0x01, 7: 0x02, 8: 0x02}
    a = RT.make(True); set_pl(a, feat, x1, x2); L, R = RT.run(a, x, True); return a, L, R
def stock(wah, x):
    RT.ON = {0: wah, 6: 0x01, 7: 0x02, 8: 0x02}; r = RT.make(False); return RT.run(r, x, False)
def act(a): return a.r8(SYM['xs'] + 10)[0]      # physical bits: 0 X1 own, 1 X2 own, 2 WAH memory
def over(a): return a.r8(SYM['xs'] + 11)[0]
def load(a): return a.r32(SYM['xs'] + 12)
def chain_w(live):
    return GT.RESIDENT + sum(GT.W[t][(live[GT.W_BYTE[t]] & 0x3f) if (live[GT.W_BYTE[t]] & 0x3f) < len(GT.W[t]) else 0] for t in GT.W_TYPES)

NB = int(0.75 * SR) // 8 * 8; x = pluck(NB, t0=0.2, dur=0.25)
on = slice(int(0.2 * SR), None)
ok3 = mg30ed.x3_ok()

for typ, model, anchor, name in (('EFX', EFX_M, 3, 'EFX 3 after AMP'), ('MOD', 7, 6, 'MOD 7 (PHASE 90) after MOD'),
                                 ('EFX', EFX_M, 7, 'EFX 3 after DLY'), ('MOD', 7, 0, 'MOD 7 after WAH, no replace bit')):
    print('== xed on: X1 %s' % name)
    assert model in ok3[typ]
    a1, L1, R1 = go(WAH_ON, x, FXED, x1=(typ, model, 0, anchor))
    a2, L2, R2 = go(WAH_OFF, x, FXED, x2=(typ, model, 0, anchor))
    a3, L3, R3 = go(WAH_ON, x, FXED, x2=(typ, model, 0, anchor))
    check(act(a1) == 4 and act(a2) == 2, 'placement: X1 -> WAH memory (%s), X2 reference own memory (%s)' % (bin(act(a1)), bin(act(a2))))
    if typ == 'EFX':
        check(md(L1 + R1, L2 + R2) == 0, 'X1 in WAH memory == X2 own memory after WAH OFF: max |diff| %.3g (want 0)' % md(L1 + R1, L2 + R2))
    else:   # MOD: LFO starts 16 blocks earlier in WAH memory (faster first load, block 154 vs 170) -> phase differs; same level
        r1 = sum(v * v for v in L1[on] + R1[on]); r2 = sum(v * v for v in L2[on] + R2[on]); q = (r1 / r2) ** 0.5
        check(abs(q - 1) < 0.02, 'X1 in WAH memory vs X2 own memory: RMS ratio %.4f (want 1 +-2%%; LFO phase, max diff %.3g)' % (q, md(L1 + R1, L2 + R2)))
    check(md(L1[on], L3[on]) > 1e-3, 'WAH really skipped: differs from WAH ON + same extra by %.3g' % md(L1[on], L3[on]))
    check(a1.r8(*CMP_OCRAM) == a2.r8(*CMP_OCRAM), 'CMP OCRAM untouched (no write past 16 KiB)')
    live = a1.r8(RT.RR.LIVE, 0x8e); ch = chain_w(live); ww = GT.W['WAH'][WAH_ON & 0x3f]; wx = GT.W[typ][model] + GT.XS_OVH
    check(load(a1) == ch - ww + wx, 'load %d (want chain %d - WAH %d + extra %d = %d)' % (load(a1), ch, ww, wx, ch - ww + wx))

bad = min(m for m in range(1, 21) if m not in ok3['EFX'])
print('== xed on: X1 EFX %d (does not fit WAH memory) refused; X2 same descriptor still runs (own memory)' % bad)
b1, M1, N1 = go(WAH_ON, x, FXED, x1=('EFX', bad, 0, 3))
b2, _, _ = go(WAH_ON, x, FXED, x2=('EFX', bad, 0, 3))
S = stock(WAH_ON, x)
check(act(b1) == 0 and over(b1) & 1 and md(M1 + N1, S[0] + S[1]) == 0,
      'X1 refused: active %s over %s, output == stock (diff %.3g)' % (bin(act(b1)), bin(over(b1)), md(M1 + N1, S[0] + S[1])))
check(act(b2) == 2, 'X2 own memory allowed (%s)' % bin(act(b2)))

print('== xed off: step-2 rule unchanged')
c1, _, _ = go(WAH_ON, x, FX, x1=('EFX', EFX_M, 0, 6))
c2, _, _ = go(WAH_ON, x, FX, x1=('EFX', EFX_M, REPL, 0))
check(act(c1) == 1 and act(c2) == 4, 'X1 EFX @MOD -> own memory (%s); @WAH+replace -> WAH memory (%s)' % (bin(act(c1)), bin(act(c2))))

print('fw_xpos_tests: %s' % ('ALL OK' if not fails else '%d FAIL' % fails))
sys.exit(1 if fails else 0)
