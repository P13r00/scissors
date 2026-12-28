#!/usr/bin/env python3
"""[EMULATED] 2026-12-27 page 9 (chain move) with the extras XT1/XT2 + lanes (tools/fwpatch/xp9.c, flag xed).
Oracles: flag off / nothing active = stock page-9 elements and pixels; inputs checked on the bytes they own (extension
payload X1/X2, live 131..133), stock move still the stock code. Screenshots work/p9/ui/p9_{tags,replace,lanes}.png.
Usage: fw_p9_tests.py BUILD"""
import sys, os, struct
B = sys.argv[1]; sys.argv = [sys.argv[0], B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ui_tests as T
SCR, X = T.SCR, T.X
from unicorn.arm_const import UC_ARM_REG_SP
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
e = SCR.setup(B); T.frames(e)
S = T.SYM
G = 0x20003688
g18 = e.r32(G + 0x18); live = lambda: e.r32(G)
PAGE, ELEM, ORDER = 0x20003680, 0x20013488, 0x20003bfc
FEAT_EDIT, FEAT_XSLOT, FEAT_XED = 0x02, 0x04, 0x400
P9 = S['p9']; P9SEL = P9 + 36
def flags(v):
    X.send(e, X.op5a(1, 10, [v & 127, v >> 7 & 127])); r = X.last_reply(e)
    return (r[2][1] | r[2][4] << 7, r[2][2] | r[2][5] << 7) if r else None
def els(n=90): return [tuple(struct.unpack_from('<6H', e.r8(ELEM + 12 * k, 12))) for k in range(n)]
def draw9():
    """page-9 draw through the stock dispatcher FUN_10d4c from 0x10d94 -> returns at 0x10db0."""
    e.w8(PAGE, [9]); e.w32(0x2001478c, 1)              # vsync counter (LCD IRQ on HW): render + flip
    uc = e.uc; uc.reg_write(UC_ARM_REG_SP, 0x2007f000)
    uc.emu_start(0x10d94 | 1, 0x10db0, count=400_000_000)
    return els()
def disp(): return bytes(e.r8(0x80000000 + (e.r32(0x20014a1c) & 1) * 0xbb800, 0xbb800))   # buffer on the LCD after the flip
def fbs():
    """what the LCD shows after each of two redraws (draw + flip, as on HW)"""
    a = disp(); draw9(); return [a, disp()]
def clean():
    e.w8(0x80000000, bytes(2 * 0xbb800)); e.w8(0x20013a88, b'\xff' * 0xc00); e.w32(P9 + 32, 0)
def keyd(page):
    """main-loop key dispatcher FUN_eb8 from 0xeca (page table + 4, blx at 0xee8) -> returns at 0xeea"""
    e.w8(PAGE, [page]); e.uc.reg_write(UC_ARM_REG_SP, 0x2007f000); e.uc.emu_start(0xeca | 1, 0xeea, count=100_000_000)
def enc(k, d, n=1):
    e.w8(PAGE, [9])
    for _ in range(n): e.w8(T.ENC + k, [2 if d > 0 else 1]); e.call(T.ENC_DISPATCH, limit=50_000_000)
def key(k):
    """press: scan sets down + pending -> our IRQ pass -> stock page-9 key handler (main loop) -> release."""
    e.w8(PAGE, [9]); e.w8(T.KEY_DOWN + k, [1]); e.w8(T.KEY_ARM + k, [1])
    keyd(9); e.call(T.ENC_DISPATCH, limit=50_000_000)        # main loop first (stock page 9 acts on pending at once)
    e.w8(T.KEY_DOWN + k, [0]); e.w8(T.KEY_ARM + k, [0]); e.call(T.ENC_DISPATCH, limit=50_000_000)
order = lambda: list(e.r8(ORDER, 12))
sel = lambda: (e.r8(P9SEL)[0], e.r8(g18 + 0x18)[0])
e.call(S['ext_payload_current'] | 1)
sc = e.r8(g18 + 0x36)[0] & 3
PL = S['ext'] + 12 + sc * 110
def set_x(n, t, m, anchor, fl=0):
    po = {1: 61, 2: 70, 3: 20, 4: 54}[t]
    e.w8(PL + (0x20 if n else 0x08), [t, m, anchor, fl] + list(e.r8(live() + po, 20))); e.w8(S['ext'] + 8 + sc, [1])
xb = lambda n: list(e.r8(PL + (0x20 if n else 0x08), 24))
ICON = lambda bid, on: struct.unpack('<H', e.r8(0x200024c0 + 2 * (0x5a + 2 * bid + on), 2))[0]
L0 = bytes(e.r8(live(), 0x8e)); O0 = bytes(e.r8(ORDER, 12)); G0 = e.r8(g18 + 0x18)[0]
def reset():
    e.w8(live(), L0); e.w8(ORDER, O0); e.w8(live() + 94, O0); e.w8(PL + 8, [0] * 48); e.w8(g18 + 0x18, [G0]); e.w8(P9SEL, [0])
X7 = 'xt_step' in S                            # xed7 (12-28): both XT entries always shown, no knob-2 replace
def lanes_off():
    lv = bytearray(e.r8(live(), 0x8e)); lv[131] = lv[132] = lv[133] = lv[135] = 0; e.w8(live(), bytes(lv))

print('== page 9 with extras + lanes (build %s), order %s' % (B, order()))
st = [struct.unpack_from('<I', open(T.P + 'stream_t4.bin', 'rb').read(), a)[0] for a in (0x276a8, 0x27614)]
check(st[0] == st[1], 'page-9 draw pointer aliases the hk_encx stub (%s)' % [hex(x) for x in st])
fl = flags(FEAT_EDIT | FEAT_XSLOT)
check(fl and fl[1] & FEAT_XED, 'xed linked (flags %s)' % (fl and [hex(x) for x in fl]))
e.call(S['xslot_set_budget'] | 1, 1 << 20)
reset(); lanes_off()

# ---- stock look ----
clean(); E0 = draw9(); F0 = fbs()
e.w8(ELEM, b'\xff' * 0x600); e.call(0x28cbe, limit=400_000_000); Es = els()
check(E0 == Es, 'flag off: page-9 draw == stock FUN_28cbe elements')
set_x(0, 3, 2, 3); set_x(1, 2, 1, 7)
clean(); E1 = draw9()
F1 = fbs(); check(E1 == Es and F1[0] == F0[0], 'flag off with extras set: stock elements + pixels (extras not shown) %s %s' % (E1 == Es, [F1[i] == F0[i] for i in (0, 1)]))
flags(FEAT_EDIT | FEAT_XSLOT | FEAT_XED); e.w8(PL + 8, [0] * 48)
clean(); E2 = draw9()
if not X7:
    check([x for k, x in enumerate(E2) if k > 1] == [x for k, x in enumerate(Es) if k > 1] and fbs()[0] == F0[0],
          'flag on, nothing active: stock elements (+ black top rect) and identical pixels')
else:
    o_ = order(); it_ = []
    for b in o_:
        it_.append(b)
        if b == 0: it_.append('X1')
        if b == 8: it_.append('X2')
    p_ = lambda k: (22 + (k % 7) * 108, 66 if k < 7 else 309)
    lab_ = lambda r, n: E2[r][2] == 3 and [E2[r + 1 + i][3] for i in range(3)] == [ord(c) + 0x22a for c in 'XT%d' % n]
    check(E2[32][:2] == p_(it_.index('X1')) and E2[32][3] == ICON(2, 0) and E2[33][:2] == p_(it_.index('X2')) and E2[33][3] == ICON(7, 0)
          and lab_(50, 1) and lab_(54, 2), 'xed7, nothing set: empty XT1 after WAH (EFX icon off), empty XT2 after RVB (DLY icon off), labels XT1/XT2')
    draw9(); SCR.fb_png(e, T._REPO + '/work/p9/ui/p9_xt7_empty.png')

# ---- extras XT1 EFX @AMP, XT2 RVB @DLY: 14 items, 7 per row ----
print('-- XT1 EFX after AMP, XT2 RVB after DLY')
set_x(0, 3, 2, 3); set_x(1, 2, 1, 7)
o = order(); items = []
for b in o:
    items.append(b)
    if b == 3: items.append('X1')
    if b == 7: items.append('X2')
pos = lambda k: (22 + (k % 7) * 108, 66 if k < 7 else 309)
clean(); E = draw9()
okp = all(E[17 + o.index(b)][:2] == pos(k) for k, b in enumerate(items) if b in o)
check(okp, 'block icons re-placed 7 per row (pitch 108, x0 22)')
k1, k2 = items.index('X1'), items.index('X2')
check(E[32][:2] == pos(k1) and E[32][3] == ICON(2, 1) and E[33][:2] == pos(k2) and E[33][3] == ICON(8, 1),
      'XT1 = EFX icon after AMP, XT2 = RVB icon after DLY (slots 32/33 %s %s)' % (E[32][:4], E[33][:4]))
lab = lambda r, n: E[r][2] == 3 and E[r][3] == 0 and [E[r + 1 + i][3] for i in range(3)] == [ord(c) + 0x22a for c in 'XT%d' % n]
check(lab(50, 1) and lab(54, 2) and E[50][:2] == (E[32][0], E[32][1] + 108) and E[54][:2] == (E[33][0], E[33][1] + 108),
      'labels XT1 / XT2 replace the type name under the extra icons (black rect + glyphs)')
check(E[0] == (0, 0, 3, 0, 117, 800) and E[1] == (0, 363, 3, 0, 117, 800), 'slots 0/1 = black rects over y 0..116 / 363..479')
draw9(); SCR.fb_png(e, T._REPO + '/work/p9/ui/p9_tags.png')
# selection walk with the big knob
e.w8(g18 + 0x18, [o[0]]); e.w8(P9SEL, [0]); seq = []
for _ in range(len(items) + 1): seq.append(sel()); enc(0, +1)
exp = [((1, 3) if b == 'X1' else (2, 7) if b == 'X2' else (0, b)) for b in items]
check(seq[:len(items)] == exp and seq[-1] == exp[-1], 'big-knob turn walks blocks and extras in order, clamps at the end')
E = draw9(); check(E[31][:2] == (pos(len(items) - 1)[0], pos(len(items) - 1)[1] + 150), 'marker under the last item')
for _ in range(len(items) - k1 - 1): enc(0, -1)
check(sel() == (1, 3), 'ccw back to XT1 (anchor AMP)')
E = draw9(); check(E[31][:2] == (pos(k1)[0], pos(k1)[1] + 150), 'marker under XT1 (re-spaced position)')
# move XT1 with tilts
L1 = bytes(e.r8(live(), 0x8e)); oa = order(); ia = oa.index(3)
key(6); check(xb(0)[2] == oa[ia + 1] and sel() == (1, oa[ia + 1]) and order() == oa and bytes(e.r8(live(), 0x8e)) == L1,
              'tilt RIGHT on XT1: anchor AMP -> %d (next block), chain order + live untouched, stock move not taken' % oa[ia + 1])
key(9); key(9); check(xb(0)[2] == oa[ia - 1] and order() == oa, 'tilt LEFT x2: anchor -> %d (block before AMP)' % oa[ia - 1])
for _ in range(12): key(9)
check(xb(0)[2] == oa[0] and order() == oa, 'tilt LEFT clamps at the first block (%d)' % oa[0])
set_x(0, 3, 2, 3); e.w8(P9SEL, [0]); e.w8(g18 + 0x18, [3])
key(6); o2 = order()
if not X7: check(o2 != oa and xb(0)[2] == 3, 'tilt on a block (AMP): stock move (order %s -> %s), XT1 stays on AMP' % (oa, o2))
else:
    va = [b for b in oa if b <= 11]; vn = [b for b in o2 if b <= 11]; grp = {3}
    for d in (-1, 1):                              # group = AMP + neighbours still glued on the same side (AMP + IR pair)
        c = 3
        while True:
            i, j = va.index(c) + d, vn.index(c) + d
            if not (0 <= i < len(va) and 0 <= j < len(vn)) or va[i] != vn[j] or va[i] in grp: break
            grp.add(va[i]); c = va[i]
    before = [b for b in va[:va.index(3)] if b not in grp]; want = before[-1] if before else [b for b in vn if b not in grp][0]
    check(o2 != oa and xb(0)[2] == want and xb(0)[3] & 4, 'xed7 tilt on AMP: stock move (moved %s, order %s -> %s), XT1 keeps its place: anchor -> %d' % (sorted(grp), va, vn, want))
    set_x(0, 3, 2, 6); e.w8(P9SEL, [0]); e.w8(g18 + 0x18, [3]); a6 = xb(0)[2]; key(9)
    check(xb(0)[2] == 6, 'xed7: block move elsewhere (AMP back) leaves XT1 on MOD untouched')
e.w8(ORDER, O0); e.w8(live() + 94, O0)

# ---- replace WAH ----
if not X7:
    print('-- replace WAH (knob-2 click)')
    set_x(0, 3, 2, 0); set_x(1, 2, 1, 7); e.w8(g18 + 0x18, [0]); e.w8(P9SEL, [0]); enc(0, +1)
    check(sel() == (1, 0), 'XT1 after WAH selected')
    key(4); check(xb(0)[3] & 1 and sel() == (0, 0), 'knob-2 click: XT1 replaces WAH (XF_REPLACE), selection = WAH place')
    clean(); E = draw9(); wp = o.index(0)
    check(E[17 + wp][3] == ICON(2, 1) and E[32][0] == 0xffff and E[33][0] != 0xffff, 'WAH place shows the EFX icon, XT2 still its own entry')
    check(lab(50, 1) and E[50][0] == E[17 + wp][0], 'label XT1 under the WAH place')
    draw9(); SCR.fb_png(e, T._REPO + '/work/p9/ui/p9_replace.png')
    set_x(1, 2, 1, 0); e.w8(P9SEL, [2]); key(4)
    check(not xb(1)[3] & 1, 'second extra cannot replace WAH while XT1 does')
    e.w8(P9SEL, [0]); e.w8(g18 + 0x18, [0]); key(4)
    check(not xb(0)[3] & 1 and sel() == (1, 0), 'knob-2 click on the WAH place: XT1 back after WAH, stays selected')
    set_x(1, 2, 1, 7); e.w8(P9SEL, [1]); b0 = e.call(S['xslot_budget'] | 1); e.call(S['xslot_set_budget'] | 1, 1000)
    x0 = xb(0); key(4); check(xb(0) == x0, 'over the CPU budget: replace refused, descriptor unchanged')
    e.call(S['xslot_set_budget'] | 1, 1 << 20)
    e.w8(P9SEL, [1]); key(6); check(xb(0)[2] == o[o.index(0) + 1] and not xb(0)[3] & 1, 'tilt moves the extra off WAH, replace flag dropped')
else:
    print('-- xed7: legacy replace payload shown in the WAH place; knob-2 click does nothing; WAH off while XT1 holds its memory')
    set_x(0, 3, 2, 0, 1); set_x(1, 2, 1, 7); e.w8(g18 + 0x18, [0]); e.w8(P9SEL, [0])
    clean(); E = draw9(); wp = o.index(0)
    check(E[17 + wp][3] == ICON(2, 1) and E[32][0] == 0xffff and E[33][0] != 0xffff, 'legacy XT1 @WAH+replace: WAH place shows the EFX icon, XT2 its own entry')
    x0 = xb(0); key(4); check(xb(0) == x0, 'knob-2 click: no change (replace toggle removed)')
    lw = bytearray(e.r8(live(), 0x8e)); lw[0] &= ~0x40; e.w8(live(), bytes(lw))       # WAH on
    set_x(0, 3, 2, 3); clean(); E = draw9(); check(E[17 + wp][3] == ICON(0, 0), 'XT1 EFX after AMP (WAH memory): WAH icon shown off although WAH is on')
    e.w8(PL + 8, [0] * 24); clean(); E = draw9(); check(E[17 + wp][3] == ICON(0, 1), 'XT1 empty: WAH icon on again')
    e.w8(live(), L0)
    reset(); e.w8(P9SEL, [2]); e.w8(g18 + 0x18, [8]); key(9); oo = order()
    check(xb(1)[0] == 0 and xb(1)[2] == oo[oo.index(8) - 1] and xb(1)[3] & 4, 'empty XT2 moved with tilt LEFT: anchor RVB -> %d, XF_POS set, still empty' % oo[oo.index(8) - 1])
    reset()

# ---- lanes ----
print('-- lanes (knob-1 click, knob 1 / knob 2 turns)')
reset(); lanes_off(); set_x(0, 3, 2, 3)
e.w8(g18 + 0x18, [6]); e.w8(P9SEL, [0]); key(13)
lv = e.r8(live(), 0x8e)
check(lv[132] & 0x10 and lv[131] == 0x40 and lv[133] == 0xff, 'knob-1 click on MOD: routing on, MOD on lane B, split/merge AUTO')
e.w8(g18 + 0x18, [7]); key(13); lv = e.r8(live(), 0x8e)
check(lv[131] == 0xc0, 'DLY added to lane B (mask %#x)' % lv[131])
enc(1, +1); enc(1, +1); lv = e.r8(live(), 0x8e)
check(lv[133] & 15 == order()[1], 'knob 1 cw x2: split AUTO -> %d (2nd block in the chain)' % order()[1])
enc(3, -1); lv0 = lv[133]; enc(3, +1); lv = e.r8(live(), 0x8e)
check(lv0 >> 4 == 15 and lv[133] >> 4 == order()[0], 'knob 2: ccw at AUTO stays, cw -> merge %d' % order()[0])
for _ in range(11): enc(3, +1)
lv = e.r8(live(), 0x8e); check(lv[133] >> 4 == order()[11], 'merge clamps at the last block')
lv2 = bytearray(lv); lv2[133] = (8 << 4) | 3; e.w8(live(), bytes(lv2))        # split AMP, merge RVB
e.w8(g18 + 0x18, [3]); e.w8(P9SEL, [1])
clean(); E = draw9(); draw9()
it = []
for b in order():
    it.append(b)
    if b == 3: it.append('X1')
bars = [E[k] for k in range(34, 48) if E[k][0] != 0xffff]
bx = sorted(b[0] - 4 for b in bars); ex = sorted(pos(it.index(b))[0] for b in (6, 7))
check(len(bars) == 2 and bx == ex and all(b[2] == 3 and b[4] == 6 for b in bars), 'pink bars under MOD + DLY only')
check(E[48][0] < pos(it.index(3))[0] and E[49][0] > pos(it.index(8))[0], 'split mark before AMP, merge mark after RVB (router: split before sp, merge after mp)')
head = ''.join(chr(E[k][3] - 0x22a) for k in range(60, 90) if E[k][0] != 0xffff)
check(head == 'A|B  SPLIT AMP  MERGE RVB', 'header text "%s"' % head)
draw9(); SCR.fb_png(e, T._REPO + '/work/p9/ui/p9_lanes.png')
# clean redraw: lanes+extras -> nothing active, previous pixels must vanish
FA = None
e.w8(P9SEL, [0]); e.w8(g18 + 0x18, [7]); key(13); e.w8(g18 + 0x18, [6]); key(13); lv = e.r8(live(), 0x8e)
check(not lv[132] & 0x10 and lv[131] == 0 and not lv[132] & 15, 'last lane-B block removed: routing off (serial chain)')
e.w8(PL + 8, [0] * 48); e.w8(P9SEL, [0]); e.w8(g18 + 0x18, [G0])
draw9(); FB = fbs()
clean(); draw9()
FC = fbs()
def diffbox(a, b):
    xs = [i // 960 for i in range(0, len(a), 2) if a[i:i + 2] != b[i:i + 2]]
    ys = [(i % 960) // 2 for i in range(0, len(a), 2) if a[i:i + 2] != b[i:i + 2]]
    return (len(xs), min(xs), max(xs), min(ys), max(ys)) if xs else 0
if FB != FC or FC[0] != F0[0]: print('     diff', [diffbox(FB[i], FC[i]) for i in (0, 1)], [diffbox(FC[i], F0[i]) for i in (0, 1)])
check(FB == FC and (X7 or FC[0] == F0[0]), 'after a full layout (lanes + extras + header), back to nothing active = clean %s pixels' % ('redraw' if X7 else 'stock'))

# ---- leave + flag off ----
set_x(0, 3, 2, 3); e.w8(g18 + 0x18, [3]); e.w8(P9SEL, [1])
e.w8(PAGE, [0]); e.call(T.ENC_DISPATCH, limit=50_000_000)
check(e.r8(P9SEL)[0] == 0, 'page 9 left: extra selection cleared')
flags(FEAT_EDIT | FEAT_XSLOT | 0x200); e.w8(g18 + 0x18, [o[0]]); enc(0, +1)
check(sel() == (0, o[1]), 'flag xed off, move9 on: core7d turn (blocks only)')
e.w8(T.KEY_ARM + 13, [1]); e.w8(PAGE, [9]); e.call(T.ENC_DISPATCH, limit=50_000_000); keyd(9)
check(e.r8(live(), 0x8e)[131] == 0 and e.r8(P9SEL)[0] == 0, 'flag off: knob-1 click left alone (no lane change)')
e.w8(T.KEY_ARM + 13, [0])
reset(); flags(0)
print('p9 tests:', 'ALL OK' if not fails else '%d FAILED' % fails); sys.exit(1 if fails else 0)
