#!/usr/bin/env python3
"""[EMULATED] xed7 (owner 2026-12-28) block page: both XT entries always present, filtered model scrolling.
Harness copied from fw_xed_tests.py. Old docstring: 2026-12-27 FEAT_XED (tools/fwpatch/xed.c): X1 = EFX/MOD @WAH+replace edited on the stock block page (page 1)
in WAH's place. Oracle = the stock page 1 with the EFX (MOD) block selected holding the same model + params:
elements (outside the block row) and encoder results must match, the live chunk must stay untouched.
Usage: fw_xed7_tests.py BUILD"""
import sys, os, struct
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T
SCR, X = T.SCR, T.X
from unicorn.arm_const import UC_ARM_REG_SP
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
e = SCR.setup(B); T.frames(e)
ORDER9 = 0x20003bfc
S = T.SYM
G = 0x20003688
g18 = e.r32(G + 0x18); live = lambda: e.r32(G)
PAGE, ELEM = 0x20003680, 0x20013488
FEAT_EDIT, FEAT_XSLOT, FEAT_XED = 0x02, 0x04, 0x400
def flags(v):
    X.send(e, X.op5a(1, 10, [v & 127, v >> 7 & 127])); r = X.last_reply(e)
    return (r[2][1] | r[2][4] << 7, r[2][2] | r[2][5] << 7) if r else None
def draw1():
    """page-1 draw through the stock dispatcher FUN_10d4c from 0x10d94 (page index, table, blx r0) -> returns at 0x10db0."""
    e.w8(PAGE, [1]); uc = e.uc; uc.reg_write(UC_ARM_REG_SP, 0x2007f000)
    uc.emu_start(0x10d94 | 1, 0x10db0, count=300_000_000)
    E = [tuple(struct.unpack_from('<6H', e.r8(ELEM + 12 * k, 12))) for k in range(96)]
    return [x if x[3] != 0xffff else (0xffff,) * 6 for x in E]     # id 0xffff = never drawn (stock text leftovers keep x/y)
def keyd(page):
    """main-loop key dispatcher FUN_eb8 from 0xeca (page table + 4, blx at 0xee8) -> returns at 0xeea"""
    e.w8(PAGE, [page]); e.uc.reg_write(UC_ARM_REG_SP, 0x2007f000); e.uc.emu_start(0xeca | 1, 0xeea, count=100_000_000)
def enc(k, d, n=1):
    e.w8(PAGE, [1])
    for _ in range(n): e.w8(T.ENC + k, [2 if d > 0 else 1]); e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(1)   # main loop pass (xed7: model walk)
e.call(S['ext_payload_current'] | 1)
sc = e.r8(g18 + 0x36)[0] & 3
PL = S['ext'] + 12 + sc * 110
def set_x1(t, m, anchor=0, fl=1, src=None):
    po = 20 if t == 3 else 54
    p = list(e.r8(live() + po, 20)) if src is None else src
    e.w8(PL + 8, [t, m, anchor, fl] + p); e.w8(S['ext'] + 8 + sc, [1])
x1 = lambda: list(e.r8(PL + 8, 24))
def sel(i): e.w8(g18 + 4, [i]); e.w8(g18 + 3, [0])
X7 = 'xt_step' in S                                  # xed7 (12-28): both XT entries always shown, filtered model list
def x2lab(E):                                        # xed7: XT2's icon + label in free slots 32..59 of the block-page strip
    return {k for k in range(32, 60) if E[k][0] != 0xffff and E[k][1] in (388, 446, 447)} if X7 else set()


print('== xed7 block page (build %s)' % B)
XS = S['xed']; XSEL = XS + 32
KEYMS = 0x20014d38; SELPOS, ORDER = 0x20003c0c, 0x20003bfc
order = list(e.r8(ORDER, 12))
def goto(b): e.w8(SELPOS, [order.index(b)]); e.w8(g18 + 4, [b]); e.w8(g18 + 3, [0])
def tilt(k):
    e.w8(PAGE, [1]); e.w8(T.KEY_DOWN + k, [1]); e.w8(T.KEY_ARM + k, [1]); e.w32(KEYMS + 4 * k, 100)
    e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(1)
    e.w8(T.KEY_DOWN + k, [0]); e.w8(T.KEY_ARM + k, [0]); e.w32(KEYMS + 4 * k, 0); e.call(T.ENC_DISPATCH, limit=50_000_000)
xsel = lambda: e.r8(XSEL)[0]
xv = lambda n: list(e.r8(PL + (0x20 if n else 0x08), 24))
def put(n, b): e.w8(PL + (0x20 if n else 0x08), list(b) + [0] * (24 - len(b))); e.w8(S['ext'] + 8 + sc, [1])
def on_entry(n): goto(xv(n)[2] if xv(n)[0] or xv(n)[3] & 4 else (8 if n else 0)); e.w8(XSEL, [n + 1]); e.w8(XS + 33, [e.r8(g18 + 4)[0]])
ok3 = {3: [i for i in range(36) if 0x6beffeefe >> i & 1], 4: [i for i in range(36) if 0xff77f6bee >> i & 1]}
cnt = {t: e.call(S['xslot_model_count'] | 1, t - 1) for t in (1, 2, 3, 4)}
print('     model counts', cnt)
check(X7, 'xed7 build (xt_step linked)')
flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); bud = e.call(S['xslot_budget'] | 1); e.call(S['xslot_set_budget'] | 1, 1 << 20)
L0 = bytes(e.r8(live(), 0x8e)); e.w8(PL + 8, [0] * 48)

print('-- empty entries')
goto(0); e.w8(XSEL, [0]); tilt(6)
check(xsel() == 1 and e.r8(g18 + 4)[0] == 0, 'tilt RIGHT on WAH -> empty XT1 entry')
Ee = draw1(); draw1(); SCR.fb_png(e, T._REPO + '/work/p9/ui/xt7_empty_xt1.png')
goto(0); e.w8(XSEL, [0]); Ew = draw1()
check(Ee != Ew, 'empty XT1 page drawn (differs from the WAH page)')
goto(8); e.w8(XSEL, [0]); tilt(6)
check(xsel() == 2 and e.r8(g18 + 4)[0] == 8, 'tilt RIGHT on RVB -> empty XT2 entry')
b = xv(1); e.w8(T.KEY_ARM + 1, [1]); e.w8(T.KEY_DOWN + 1, [0]); e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(1)
check(xv(1) == b, 'push on an empty entry: nothing')

def disp(): return bytes(e.r8(0x80000000 + (e.r32(0x20014a1c) & 1) * 0xbb800, 0xbb800))
def draw1f(): e.w32(0x2001478c, 1); draw1(); return disp()
goto(0); e.w8(XSEL, [1]); e.w8(XS + 33, [0]); draw1f(); draw1f(); goto(6); e.w8(XSEL, [0]); A = [draw1f(), draw1f()]
e.w8(0x80000000, bytes(2 * 0xbb800)); e.w8(0x20013a88, b'\xff' * 0xc00); Bc = [draw1f(), draw1f()]
check(A[0] == Bc[0] == A[1], 'empty XT1 page -> stock MOD page: both redraws == clean draw (no leftover pixels)')
put(0, [0, 0, 0, 4]); on_entry(0); e.w8(PAGE, [1]); e.w8(T.ENC + 0, [2]); e.call(T.ENC_DISPATCH, limit=50_000_000); a = xv(0); keyd(1); b = xv(0)
check(a[0] == 0 and b[0] == 3, 'big-knob turn: audio IRQ only counts (descriptor unchanged %s), main-loop pass walks the list (%s)' % (bytes(a[:2]).hex(), bytes(b[:2]).hex()))
put(0, [0, 0, 0, 4])
print('-- XT1 list: NONE -> EFX (WAH-memory models) -> MOD')
on_entry(0); enc(0, 1); x = xv(0)
tmp = S['ext'] + 12 + 2 * 110 + 50     # scratch inside the unused scene-2 payload tail (bytes 50..)
e.w8(tmp, [0] * 20); e.call(0x629a, 2, 1, tmp, 0); dflt = list(e.r8(tmp, 9))
check(x[:4] == [3, 1, 0, 4] and x[4:13] == dflt, 'cw on empty XT1: EFX 1, ON, anchor WAH, XF_POS, stock defaults (%s)' % bytes(x[:13]).hex())
enc(0, -1); x = xv(0); check(x[0] == 0 and x[2] == 0 and x[3] & 4, 'ccw: back to NONE (empty, keeps its place)')
def step_from(n, t, m, d):
    put(n, [t, m, xv(n)[2], 4]); on_entry(n); enc(0, d); x = xv(n); return x[0], x[1] & 0x3f
check(step_from(0, 3, 7, 1) == (3, 9), 'EFX 7 cw -> EFX 9 (8 does not fit WAH memory: skipped)')
check(step_from(0, 4, 3, 1) == (4, 5), 'MOD 3 cw -> MOD 5 (4 skipped)')
le = max(m for m in ok3[3] if m < cnt[3]); fm = min(m for m in ok3[4] if m >= 1)
check(step_from(0, 3, le, 1) == (4, fm), 'last fitting EFX %d cw -> MOD %d (type switch)' % (le, fm))
check(step_from(0, 4, fm, -1) == (3, le), 'MOD %d ccw -> EFX %d' % (fm, le))
lm = max(m for m in ok3[4] if m < cnt[4])
check(step_from(0, 4, lm, 1) == (4, lm), 'last MOD %d cw: stays (end of the list)' % lm)
put(0, [0, 0, 0, 4]); on_entry(0); seen = set()
for _ in range(80): enc(0, 1); x = xv(0); seen.add((x[0], x[1] & 0x3f))
bad = [v for v in seen if v[0] not in (3, 4) or v[1] not in ok3[v[0]]]
check(not bad and len(seen) == len([m for m in ok3[3] if m < cnt[3]]) + len([m for m in ok3[4] if m < cnt[4]]),
      'full cw walk: %d models visited, only WAH-memory EFX/MOD (%s)' % (len(seen), bad[:4]))

print('-- XT2 list: NONE -> DLY -> RVB')
put(1, [0, 0, 8, 4]); on_entry(1); enc(0, 1); x = xv(1)
check(x[0] == 1 and x[1] == 1 and x[2] == 8, 'cw on empty XT2: DLY 1, ON, after RVB')
check(step_from(1, 1, cnt[1] - 1, 1) == (2, 1), 'last DLY %d cw -> RVB 1' % (cnt[1] - 1))
check(step_from(1, 2, cnt[2] - 1, 1) == (2, cnt[2] - 1), 'last RVB %d cw: stays' % (cnt[2] - 1))
put(1, [0, 0, 8, 4]); on_entry(1); seen = set()
for _ in range(40): enc(0, 1); x = xv(1); seen.add(x[0])
check(seen == {1, 2}, 'XT2 never offers drive/mod (types seen %s)' % sorted(seen))

print('-- CPU filter')
put(0, [0, 0, 0, 4]); put(1, [0, 0, 8, 4])
ld = e.call(S['xslot_eval'] | 1, live(), PL, 0); ww = e.call(S['xslot_wah_w'] | 1)
cost = {m: e.call(S['xslot_cost'] | 1, 3, m) for m in ok3[3] if m < cnt[3]}
tgt = sorted(cost, key=lambda m: cost[m])[3]                              # 4th cheapest fitting EFX
e.call(S['xslot_set_budget'] | 1, ld + cost[tgt] - ww)
want = next(m for m in sorted(cost) if cost[m] <= cost[tgt])
on_entry(0); enc(0, 1); x = xv(0)
check(x[0] == 3 and (x[1] & 0x3f) == want, 'budget = load %d + cost(EFX %d) - WAH %d: cw from NONE -> EFX %d (first that fits; costlier skipped)' % (ld, tgt, ww, want))
seen = set()
for _ in range(60): enc(0, 1); x = xv(0); seen.add((x[0], x[1] & 0x3f))
over = [v for v in seen if v[0] == 3 and cost[v[1]] > cost[tgt]]
check(not over, 'walk under that budget: no EFX costing more than EFX %d offered (%d visited)' % (tgt, len(seen)))
e.call(S['xslot_set_budget'] | 1, 1 << 20)

e.w8(PL + 8, [0] * 48); e.w8(live(), L0); e.call(S['xslot_set_budget'] | 1, bud); flags(0)
print('xed7 tests:', 'ALL OK' if not fails else '%d FAILED' % fails); sys.exit(1 if fails else 0)
