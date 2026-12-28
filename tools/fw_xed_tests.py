#!/usr/bin/env python3
"""[EMULATED] 2026-12-27 FEAT_XED (tools/fwpatch/xed.c): X1 = EFX/MOD @WAH+replace edited on the stock block page (page 1)
in WAH's place. Oracle = the stock page 1 with the EFX (MOD) block selected holding the same model + params:
elements (outside the block row) and encoder results must match, the live chunk must stay untouched.
Usage: fw_xed_tests.py BUILD"""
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

print('== FEAT_XED: X1 on the stock block page in WAH\'s place (build %s)' % B)
st = [struct.unpack_from('<I', open(T.P + 'stream_t4.bin', 'rb').read(), a)[0] for a in (0x27624, 0x27628, 0x27614)]
check(st[0] == st[1] == st[2], 'page-1 encoder + draw pointers alias the hk_encx stub (%s)' % [hex(x) for x in st])
fl = flags(FEAT_EDIT | FEAT_XSLOT)
check(fl and fl[1] & FEAT_XED, 'xed linked (flags %s)' % (fl and [hex(x) for x in fl]))

for t, bid, po in ((3, 2, 20), (4, 6, 54)):
    tn = 'EFX' if t == 3 else 'MOD'
    print('-- %s' % tn)
    m0 = 7 if X7 and t == 4 else 3                   # xed7: MOD 4 not in the WAH-memory list -> neighbours of 7 all fit
    L0 = bytes(e.r8(live(), 0x8e))
    lv = bytearray(L0); lv[bid] = (lv[bid] & 0x40) | m0; e.w8(live(), bytes(lv))
    D = 0x2000aa74 + bid * 0x28
    stride, mxb, mxs = e.r32(D + 0x1c), e.r32(D + 0x20), e.r32(D + 0x24)
    print('     stock desc: param ptr %#x (live+%d), defaults stride %d' % (e.r32(D + 0xc), e.r32(D + 0xc) - live(), stride))
    check(e.r32(D + 0xc) - live() == po and stride <= 20, '%s param block = live+%d (X1 +4 layout), defaults copy %d B fits' % (tn, po, stride))
    # find a model with > 4 params (page 2 test)
    cnt = lambda m: e.r8(mxb + m * mxs, 1)[0] & 0xf
    mbig = next((m for m in range(1, e.r32(D + 8) + 1) if cnt(m) > 4), None)
    set_x1(t, m0)
    bud = e.call(S['xslot_budget'] | 1); e.call(S['xslot_set_budget'] | 1, 1 << 20)   # comparisons: budget out of the way
    # flag off: stock WAH page
    flags(FEAT_EDIT | FEAT_XSLOT); sel(0); Ew = draw1()
    sel(bid); Ef = draw1()
    flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); sel(0); Ex = draw1()
    n0 = e.r32(S['xed']) if 'xed' in S else 0
    # block row slots = what FUN_214f4 writes on an empty list
    e.w8(ELEM, b'\xff' * 0x600); e.call(0x214f4, G); row = {k for k in range(64) if e.r8(ELEM + 12 * k, 2) != b'\xff\xff'}
    STRIPX = {30, 31, 60, 61, 62, 63}                              # 12-27: XT icon 30 (+63) + label 31, 60..62 in the strip
    out = [k for k in range(96) if k not in row and k not in STRIPX]
    XTI = {3: 850, 4: 860}[t]; FS = 0x2e8; wp = list(e.r8(ORDER9, 12)).index(0)
    check(e.r32(S['xed']) > n0 - 1 and Ex != Ew, 'flag on, WAH selected: X1 page drawn (differs from the WAH page)')
    dif = [k for k in out if Ex[k] != Ef[k] and k not in x2lab(Ex)]
    check(not dif, '%s: X1 page == stock %s page outside the block row (%d slots, row %d slots) %s' % (tn, tn, len(out), len(row), dif[:6]))
    rs_ = (lambda a: a[1:]) if X7 else (lambda a: a)  # xed7: XT2 always in the strip -> re-spaced (x differs)
    check(all(rs_(Ex[k]) == rs_(Ew[k]) for k in row if k != 17 + wp and k not in STRIPX) and Ex[17 + wp][3] in (XTI, XTI + 1) and rs_(Ex[17 + wp][:2]) == rs_(Ew[17 + wp][:2]),
          'strip = stock strip, WAH icon slot shows the %s icon (XT1 in WAH\'s place)' % tn)
    check(Ex[31][2] == 3 and Ex[31][0] == Ex[17 + wp][0] and [Ex[k][3] for k in (60, 61, 62)] == [ord(c) + FS for c in 'XT1'],
          'strip: label XT1 (black rect + 21 px glyphs) over the icon label')
    # encoders: stock EFX page on live vs X1 page on the descriptor, same events
    def stock_run(evs):
        e.w8(live(), bytes(lv)); sel(bid)
        for k, d, n in evs: enc(k, d, n)
        r = bytes(e.r8(live(), 0x8e)); e.w8(live(), bytes(lv)); return r
    def x1_run(evs):
        set_x1(t, m0, src=list(lv[po:po + 20])); sel(0)
        for k, d, n in evs: enc(k, d, n)
        return bytes(x1()), bytes(e.r8(live(), 0x8e))
    for name, evs in (('big knob cw (model)', [(0, 1, 1)]), ('big knob ccw x2', [(0, -1, 2)]), ('knob 1 cw x5', [(1, 1, 5)]),
                      ('knob 2 ccw x3', [(3, -1, 3)]), ('knob 3 cw x2 + knob 4 cw', [(4, 1, 2), (2, 1, 1)]),
                      ('model cw then knob 1 cw x4', [(0, 1, 1), (1, 1, 4)])):
        rs = stock_run(evs); rx, lx = x1_run(evs)
        okm = (rx[1] & 0x3f) == (rs[bid] & 0x3f)
        okp = rx[4:4 + 9] == rs[po:po + 9]
        check(okm and okp and lx == bytes(lv), '%s: X1 model/params == stock %s (model %d, params %s), live chunk untouched'
              % (name, tn, rx[1] & 0x3f, rx[4:4 + 9].hex()))
    # model changes keep X1's off bit / flags / anchor
    set_x1(t, m0 | 0x40, src=list(lv[po:po + 20])); sel(0); enc(0, 1)
    r = x1(); check(r[1] == (m0 + 1) | 0x40 and r[0] == t and r[2] == 0 and r[3] & 1, 'model change keeps off bit, type, anchor, flags (%s)' % bytes(r[:4]).hex())
    # page 2 (knob-2 click) for a model with > 4 params
    if mbig:
        set_x1(t, mbig); e.call(0x629a, bid, mbig, PL + 8 + 4, 0)          # stock defaults into X1
        sel(0); e.w8(T.KEY_ARM + 4, [1]); keyd(1)
        check(e.r8(g18 + 3)[0] == 1 and e.r8(T.KEY_ARM + 4)[0] == 0, 'knob-2 click: param page 2 (model %d, %d params)' % (mbig, cnt(mbig)))
        Ex2 = draw1()
        lv2 = bytearray(lv); lv2[bid] = (lv2[bid] & 0x40) | mbig; lv2[po:po + 20] = bytes(e.r8(PL + 12, 20)); e.w8(live(), bytes(lv2))
        e.w8(g18 + 4, [bid]); Ef2 = draw1(); e.w8(live(), bytes(lv)); e.w8(g18 + 4, [0])
        dif = [k for k in out if Ex2[k] != Ef2[k] and k not in x2lab(Ex2)]
        check(not dif, 'page 2 drawn == stock %s page 2 %s' % (tn, dif[:6]))
        e.w8(g18 + 3, [1]); b = x1(); enc(1, 1, 3); a = x1()
        e.w8(live(), bytes(lv2)); e.w8(g18 + 4, [bid]); e.w8(g18 + 3, [1]); enc(1, 1, 3); s2 = bytes(e.r8(live() + po, 9)); e.w8(live(), bytes(lv)); e.w8(g18 + 4, [0])
        check(bytes(a[4:13]) == s2 and a != b, 'page 2 knob 1 cw x3 == stock (%s)' % bytes(a[4:13]).hex())
    else: print('     (no %s model with > 4 params: page-2 test skipped)' % tn)
    # CPU budget refusal -> descriptor restored
    set_x1(t, m0, src=list(lv[po:po + 20])); sel(0)
    e.call(S['xslot_set_budget'] | 1, 1000)
    b = x1(); nr = e.r32(S['xed'] + 16); enc(0, 1); a = x1()
    check(a == b and e.r32(S['xed'] + 16) == nr + 1, 'over the CPU budget: model change refused, descriptor unchanged')
    e.call(S['xslot_set_budget'] | 1, bud)
    # stock cases
    set_x1(t, m0, anchor=5); sel(0); Eo = draw1()
    check(all(Eo[k] == Ew[k] for k in out if k not in x2lab(Eo)) and Eo[30][3] in (XTI, XTI + 1) and Eo[30][1] == 388,
          'X1 not @WAH: WAH entry = stock WAH page (outside the strip), strip has the XT1 icon')
    set_x1(t, m0, fl=0); sel(0); Eo = draw1()
    check(all(Eo[k] == Ew[k] for k in out if k not in x2lab(Eo)) and Eo[30][3] in (XTI, XTI + 1), 'X1 @WAH without +replace: stock WAH page, XT1 icon after WAH in the strip')
    set_x1(t, m0); sel(0)
    flags(FEAT_EDIT | FEAT_XED); Eo = draw1()
    check(Eo == Ew, 'xslot flag off: stock WAH page')
    w0 = e.r8(live(), 1)[0]; b = x1(); enc(0, 1); w1 = e.r8(live(), 1)[0]
    check(x1() == b and w1 != w0, 'xslot flag off: big knob = stock WAH model (%d -> %d), X1 untouched' % (w0 & 0x3f, w1 & 0x3f))
    e.w8(live(), bytes(lv))
    flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); sel(bid)
    b = x1(); enc(0, 1)
    check(x1() == b and e.r8(live() + bid, 1)[0] & 0x3f == m0 + 1, 'other block selected (%s): stock edit of the real block' % tn)
    e.w8(live(), L0); e.w8(PL + 8, [0] * 24); sel(0)

# ---- entries after the anchor (owner option 1) ----
print('-- entries after their anchor (tilt order)')
XS = S['xed']; XSEL = XS + 32
KEYMS = 0x20014d38; SELPOS, ORDER = 0x20003c0c, 0x20003bfc
order = list(e.r8(ORDER, 12))
def pos_of(b): return order.index(b)
def goto(b): e.w8(SELPOS, [pos_of(b)]); e.w8(g18 + 4, [b]); e.w8(g18 + 3, [0])
def tilt(k):
    """key k held > 80 ms: our IRQ pass first, then the stock page-1 key handler (main loop), release."""
    e.w8(PAGE, [1]); e.w8(T.KEY_DOWN + k, [1]); e.w8(T.KEY_ARM + k, [1]); e.w32(KEYMS + 4 * k, 100)
    e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(1)
    e.w8(T.KEY_DOWN + k, [0]); e.w8(T.KEY_ARM + k, [0]); e.w32(KEYMS + 4 * k, 0)
    e.call(T.ENC_DISPATCH, limit=50_000_000)
xsel = lambda: e.r8(XSEL)[0]
def set_x(n, t, m, anchor, src):
    e.w8(PL + (0x20 if n else 0x08), [t, m, anchor, 0] + list(src)); e.w8(S['ext'] + 8 + sc, [1])
flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); e.call(S['xslot_set_budget'] | 1, 1 << 20)
L0 = bytes(e.r8(live(), 0x8e))
anc = order[4]; nxt = order[5]
for t, bid, po in ((1, 7, 61), (2, 8, 70), (3, 2, 20), (4, 6, 54)):
    tn = ['', 'DLY', 'RVB', 'EFX', 'MOD'][t]
    lv = bytearray(L0); m0 = 2; lv[bid] = (lv[bid] & 0x40) | m0; e.w8(live(), bytes(lv))
    xn = 1 if X7 and t <= 2 else 0                   # xed7: delay/reverb belong to XT2
    xv = (lambda: list(e.r8(PL + 0x20, 24))) if xn else x1
    e.w8(PL + 8, [0] * 48); set_x(xn, t, m0, anc, lv[po:po + 20])
    if X7: set_x(1 - xn, 0, 0, 11, [0] * 20); e.w8(PL + (0x08 if xn else 0x20) + 3, [4])   # other entry parked after the last block
    goto(anc); e.w8(XSEL, [0])
    tilt(6)
    check(xsel() == xn + 1 and e.r8(g18 + 4)[0] == anc, '%s XT%d after block %d: tilt RIGHT on the anchor -> its entry (stock step not taken)' % (tn, xn + 1, anc))
    Ex = draw1(); goto(bid); Ef = draw1(); goto(anc); e.w8(XSEL, [xn + 1]); e.w8(XS + 33, [anc])
    e.w8(ELEM, b'\xff' * 0x600); e.call(0x214f4, G); row = {k for k in range(64) if e.r8(ELEM + 12 * k, 2) != b'\xff\xff'}
    dif = [k for k in range(64) if k not in row and Ex[k] != Ef[k] and k not in x2lab(Ex)]
    extra = [k for k in dif if Ex[k][0] == 0xffff]        # stock-only elements (DLY TIME text line)
    check(not [k for k in dif if k not in extra] and (t == 1 or not extra), '%s entry page == stock %s page outside the row %s%s' % (tn, tn, dif[:6], ' (stock-only: %d slots, TIME line)' % len(extra) if extra else ''))
    for name, evs in (('big knob cw', [(0, 1, 1)]), ('knob 1 cw x5', [(1, 1, 5)]), ('knob 2 ccw x3 + knob 4 cw', [(3, -1, 3), (2, 1, 1)])):
        e.w8(live(), bytes(lv)); goto(bid)
        for k, d, nn in evs: enc(k, d, nn)
        rs = bytes(e.r8(live(), 0x8e)); e.w8(live(), bytes(lv))
        set_x(xn, t, m0, anc, lv[po:po + 20]); goto(anc); e.w8(XSEL, [xn + 1]); e.w8(XS + 33, [anc])
        for k, d, nn in evs: enc(k, d, nn)
        rx = bytes(xv()); lx = bytes(e.r8(live(), 0x8e))
        check((rx[1] & 0x3f) == (rs[bid] & 0x3f) and rx[4:13] == rs[po:po + 9] and lx == bytes(lv) and xsel() == xn + 1,
              '%s entry %s == stock (model %d, %s), live untouched' % (tn, name, rx[1] & 0x3f, rx[4:13].hex()))
    b = xv()[1]; e.w8(T.KEY_ARM + 1, [1]); e.w8(T.KEY_DOWN + 1, [0]); e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(1)
    check(xv()[1] == b ^ 0x40 and bytes(e.r8(live(), 0x8e)) == bytes(lv), '%s entry: push = extra on/off, live untouched' % tn)
    e.w8(live(), L0)
# navigation with X1 + X2 on one anchor (types MOD, DLY)
lv = bytearray(L0); e.w8(PL + 8, [0] * 48); set_x(0, 4, 3, anc, lv[54:74]); set_x(1, 1, 2, anc, lv[61:81])
goto(anc); e.w8(XSEL, [0])
tilt(6); a1 = xsel(); tilt(6); a2 = xsel(); tilt(6); a3 = (xsel(), e.r8(g18 + 4)[0])
check((a1, a2, a3) == (1, 2, (0, nxt)), 'RIGHT: anchor -> X1 -> X2 -> next block %d (%s)' % (nxt, (a1, a2, a3)))
tilt(9); b1 = (xsel(), e.r8(g18 + 4)[0]); tilt(9); b2 = xsel(); tilt(9); b3 = (xsel(), e.r8(g18 + 4)[0]); tilt(9); b4 = e.r8(g18 + 4)[0]
check(b1 == (2, anc) and b2 == 1 and b3 == (0, anc) and b4 == order[3], 'LEFT: next block -> X2 -> X1 -> anchor -> previous block (%s %s %s %s)' % (b1, b2, b3, b4))
goto(anc); e.w8(XSEL, [0]); tilt(6); e.w8(T.KEY_ARM + 6, [1]); e.w8(T.KEY_DOWN + 6, [0]); e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(1)
check(xsel() == 1 and e.r8(g18 + 4)[0] == anc, 'short tilt (released before 80 ms): no step, stays on X1')
e.w8(g18 + 4, [nxt]); e.call(T.ENC_DISPATCH, limit=50_000_000)
check(xsel() == 0, 'selection changed elsewhere (footswitch): back to the stock block')
goto(anc); tilt(6); e.w8(PAGE, [0]); e.call(T.ENC_DISPATCH, limit=50_000_000)
check(xsel() == 0, 'page 1 left: extra selection cleared')
flags(FEAT_EDIT | FEAT_XSLOT); goto(anc); tilt(6)
check(xsel() == 0 and e.r8(g18 + 4)[0] == nxt, 'flag xed off: stock tilt (anchor -> next block)')
e.w8(PL + 8, [0] * 48); e.w8(live(), L0)

# ---- 12-27 strip: XT icon + label in the block page's bottom row (owner) ----
print('-- strip: XT1 icon in the block-page row')
flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); lv = bytearray(L0); e.w8(live(), L0); e.w8(PL + 8, [0] * 48)
o9 = list(e.r8(ORDER9, 12)); goto(6); e.w8(XSEL, [0])
flags(FEAT_EDIT | FEAT_XSLOT); Es6 = draw1()
flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); set_x(0, 4, 7, 6, lv[54:74]); E6 = draw1()
items = []
for b in o9:
    items.append(b)
    if b == 6: items.append('X1')
    if X7 and b == 8: items.append('X2')              # xed7: empty XT2 after RVB
xs = [3 + k * (794 - 56) // (len(items) - 1) for k in range(len(items))]
STR = set(range(16, 32)) | set(range(60, 64)) | x2lab(E6)
check(all(E6[k] == Es6[k] for k in range(96) if k not in STR), 'stock MOD page with XT1 in the strip: page == stock outside the strip')
if X7:
    L2 = sorted(x2lab(E6)); k2 = items.index('X2')
    check(len(L2) == 5 and E6[L2[0]][:4] == (xs[k2], 388, 0, 848) and E6[L2[1]][:3] == (xs[k2], 446, 3) and [E6[k][3] for k in L2[2:]] == [ord(c) + 0x2e8 for c in 'XT2'],
          'xed7: empty XT2 after RVB = small DLY icon (off) + label XT2 in free slots %s' % L2)
check(all(E6[17 + o9.index(b)][0] == xs[k] for k, b in enumerate(items) if b not in ('X1', 'X2')), 'strip re-spaced for %d items' % len(items))
kx = items.index('X1')
check(E6[30][:4] == (xs[kx], 388, 0, 861) and E6[31][:2] == (xs[kx], 446) and [E6[k][3] for k in (60, 61, 62)] == [ord(c) + 0x2e8 for c in 'XT1'],
      'XT1 = small MOD icon (on) + label XT1 after MOD')
check(E6[29][0] == xs[items.index(6)] + 21, 'marker over the stock MOD (being edited)')
e.w8(XSEL, [1]); e.w8(XS + 33, [6]); E7 = draw1()
check(E7[29][0] == xs[kx] + 21, 'XT1 entry: marker over the XT1 icon')
draw1(); SCR.fb_png(e, T._REPO + '/work/p9/ui/xt_blockpage.png')
e.w8(XSEL, [0]); goto(9); flags(FEAT_EDIT | FEAT_XSLOT); Ei = draw1(); flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); Ej = draw1()
check(Ei == Ej, 'IR selected (no strip on the stock IR page): stock page unchanged')
# no leftover pixels: strip with XT1 -> extra removed, both redraws == clean draw
def disp(): return bytes(e.r8(0x80000000 + (e.r32(0x20014a1c) & 1) * 0xbb800, 0xbb800))
def draw1f(): e.w32(0x2001478c, 1); draw1(); return disp()
goto(6); draw1f(); draw1f(); e.w8(PL + 8, [0] * 48); A = [draw1f(), draw1f()]
e.w8(0x80000000, bytes(2 * 0xbb800)); e.w8(0x20013a88, b'\xff' * 0xc00); Bc = [draw1f(), draw1f()]
def diffbox(a, b):
    d = [i for i in range(0, len(a), 2) if a[i:i + 2] != b[i:i + 2]]
    return (len(d), min(i // 960 for i in d), max(i // 960 for i in d), min((i % 960) // 2 for i in d), max((i % 960) // 2 for i in d)) if d else 0
if not (A[0] == Bc[0] == A[1]): print('     diff', [diffbox(A[i], Bc[0]) for i in (0, 1)])
check(A[0] == Bc[0] == A[1], 'XT1 removed: both redraws == clean stock strip (no leftover icon/label pixels)')
e.w8(PL + 8, [0] * 48); e.w8(live(), L0)

# 12-27 [HW] race: the main loop handles the held tilt BEFORE the next encoder-dispatcher pass
lv = bytearray(L0); e.w8(PL + 8, [0] * 48); set_x(0, 4, 3, anc, lv[54:74]); flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED)
goto(anc); e.w8(XSEL, [0])
for k in (6,):
    e.w8(T.KEY_DOWN + k, [1]); e.w8(T.KEY_ARM + k, [1]); e.w32(KEYMS + 4 * k, 81); keyd(1)
    e.w8(T.KEY_DOWN + k, [0]); e.w8(T.KEY_ARM + k, [0]); e.w32(KEYMS + 4 * k, 0); e.call(T.ENC_DISPATCH, limit=50_000_000)
check(xsel() == 1 and e.r8(g18 + 4)[0] == anc, 'race: RIGHT handled by the main loop first -> X1 entry, no stock step')
e.w8(g18 + 4, [nxt]); e.w8(SELPOS, [pos_of(nxt)]); e.w8(XSEL, [0])
e.w8(T.KEY_DOWN + 9, [1]); e.w8(T.KEY_ARM + 9, [1]); e.w32(KEYMS + 36, 81); keyd(1)
check(xsel() == 1 and e.r8(g18 + 4)[0] == anc, 'race: LEFT from the next block lands on X1 in the same main-loop pass (sel %d, block %d)' % (xsel(), e.r8(g18 + 4)[0]))
e.w8(T.KEY_DOWN + 9, [0]); e.w8(T.KEY_ARM + 9, [0]); e.w32(KEYMS + 36, 0)
e.w8(PL + 8, [0] * 48); e.w8(live(), L0)

# page 0 / page 9 still reach their handlers
flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); e.w8(PAGE, [0]); e.w8(T.KEY_DOWN, [0, 0, 0, 0])
T.ev(e, 2, +1); check(e.r8(S['ed'] + 8)[0] == 1, 'page 0: knob 4 still opens the chain editor through the dispatcher')
T.click(e, 1)
flags(0)
print('xed tests:', 'ALL OK' if not fails else '%d FAILED' % fails); sys.exit(1 if fails else 0)
