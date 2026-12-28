/* 2026-12-27 (owner): page 9 (chain move, big knob tilt UP) with the extras X1/X2 ("XT1"/"XT2") and the two-lane router.
   FEAT_XED (USB flag, stock until set); extras shown only with FEAT_XSLOT too. Mockups approved 12-27 (work/p9/ui/p9_mock_*).
   Stock page 9 [STATIC 2026-12-27]: draw FUN_28cbe = FUN_10e12 (clear list + one previous copy), FUN_28c9c (bg slot 16 =
   image 155 at 0,117), FUN_216a4(&G) (icons slots 17..28 by chain POSITION p: x 36+124*(p%6), y 66/309, image =
   u16 table 0x200024c0[0x5a + 2*id + on]; parallel-join marks slots 29/30 = image 150 at the gap after the MOD / DLY
   position (struct 0x20014f04 = positions of MOD, DLY, RVB, bit4 = join shown, from FUN_114c); marker slot 31 = image 149
   at icon x, icon y + 150), FUN_10de2(0x21) = render + flip. Keys FUN_12ec (main loop): tilt LEFT/RIGHT (9/6) = stock move
   of block G18[0x18] (AMP+IR as a pair), push (1) / key 15 / key 3 = leave, knob-3 click (16) / knob-4 click (7) = b93
   bit0/bit1 (parallel joins). Encoders FUN_8e66 = clear events only. Redraw request = u8 0x20014a18 (FUN_10d4c).
   This page, flag on:
     items = the 12 blocks in page-9 order, each followed by its extras (anchor = block id x[2]); an extra @WAH+replace is
       shown in WAH's place (WAH is not running). > 12 items -> 7 per row (pitch 108, x0 22), else the stock 6 (124, 36).
     big-knob turn (k0) = select previous/next item (blocks AND extras; replaces FEAT_MOVE9's turn on this page).
     tilt L/R on an extra = move it: anchor = previous/next block in the chain (XF_REPLACE dropped); on a block = stock move
       (its extras follow, they hang on the block id).
     knob-2 click (key 4) = replace toggle: extra after WAH -> takes WAH's place (XF_REPLACE); extra in WAH's place -> back
       after WAH. Only one extra may replace WAH; CPU budget refused -> unchanged.
     knob-1 click (key 13) = selected block (an extra: its anchor) to lane B / back (live 131/132 mask); first lane-B block
       turns routing on (split/merge AUTO if unset), the last one removed turns it off (serial chain again).
     knob-1 turn (k1) = split anchor, knob-2 turn (k3) = merge anchor: AUTO, then blocks in chain order (routing on only).
   Draw: stock FUN_216a4 first, then slots re-placed / added (no stock pixels change while nothing is active); slots 0/1 =
   black rects over y 0..116 / 363..479 (above / below the bg image 155) so tags/header/moved icon tops never leave pixels; layout change ->
   both previous copies invalidated for the next TWO draws (each draw renders into the back buffer + flips; without the
   second one the other buffer kept the old layout [EMULATED fw_p9_tests]). Lane look as the mockup: pink bar under lane-B icons, pink vertical
   marks before the split position / after the merge position (router.c: B taps the signal entering sp, merges after mp),
   header "A|B SPLIT x MERGE y". Extra icons carry the label "XT1"/"XT2" in place of the type name (owner 12-27,
   mockup work/p9/ui/xt_mock_p9_label.png; was a tag above the icon).
   xed7 (owner 12-28, xt7.c): XT1 and XT2 are ALWAYS listed (empty = dim icon of XT1 EFX / XT2 DLY + label); WAH's icon
   shows OFF while XT1 holds a WAH-memory drive/mod; knob-2 click (replace) removed (legacy replace payloads still shown in
   WAH's place); a stock block move re-anchors the extras on it (xp9_post: they keep their place in the chain).
   XIP (flash gap), entered from move9.c hk_encx through xip_gate(FEAT_XED, 2). Encoder part runs in the audio IRQ. */
#include "fw.h"
#include "ext.h"
#include "feat.h"
#include "ui_gfx.h"
#include "xt7.h"

#define G18         (*(u8 **)(0x20003688u + 0x18))
#define ELEM        ((volatile u16 *)0x20013488u)
#define PREV(b)     ((volatile u16 *)(0x20013a88u + (b) * 0x600u))
#define ICONS       ((const volatile u16 *)0x200024c0u)
#define JOIN        ((const volatile u8 *)0x20014f04u)
#define REDRAW      (*(volatile u8 *)0x20014a18u)
#define ORDER9      ((volatile u8 *)0x20003bfcu)
#define ENC_EV(k)   (*(volatile u8 *)(0x20014a98u + 8 + (k)))
#define KEY_ARM(k)  (*(volatile u8 *)(0x2000356cu + (k)))
#define K_LEFT 9
#define K_RIGHT 6
#define K_REPL 4        /* knob-2 click */
#define K_LANE 13       /* knob-1 click */
#define EV_SPLIT 1      /* knob 1 turn */
#define EV_MERGE 3      /* knob 2 turn */
#define FW_TEXT     FWFN(0x1087a, void, (u32, u32, int, const char *, u32))
#define FW_10E12    FWFN(0x10e12, void, (void))
#define FW_28C9C    FWFN(0x28c9c, void, (u32))
#define FW_216A4    FWFN(0x216a4, void, (u32))
#define FW_10DE2    FWFN(0x10de2, void, (u32, u32, u32, u32))
#define S_ICON(p)   (17 + (p))
#define S_JOIN      29
#define S_MARK      31
#define S_XT        32  /* +n */
#define S_BAR       34  /* .. 47 */
#define S_SPLIT     48
#define S_MERGE     49
#define S_TAG       50  /* label: rect + 3 glyphs per extra, .. 57 */
#define S_HEAD      60  /* .. 89 */
u32 xslot_eval(const u8 *, const u8 *, u32 *) __attribute__((weak));
u32 xslot_prepare(void) __attribute__((weak));

struct { u32 n_draw, n_nav, n_move, n_repl, n_lane, n_split, n_merge, n_refused, hash; u8 sel, dirty, mv, msel; u8 old[12]; } p9;   /* sel n+1 = extra n (not in WAH's place) */

/* xed7 (12-28): both entries always present (xt7.c); legacy @WAH+replace payloads still shown in WAH's place */
static int repl_n(void) { for (int n = 0; n < 2; n++) if (xt_on() && xt_legacy_repl(n)) return n; return -1; }
static u8 *xe(int n) { return xt_ed(n); }
static int bpos(int id) { for (int p = 0; p < 12; p++) if (ORDER9[p] == id) return p; return -1; }

/* items: 0..11 block id, 12+n extra n after its anchor, 16+n extra n in WAH's place */
struct p9row { u8 n, item[14], pos[14]; };
static void rows(struct p9row *R) {
    int k = 0, rn = repl_n();
    for (int p = 0; p < 12; p++) {
        int id = ORDER9[p]; if (id > 11) continue;
        R->item[k] = (u8)(id == 0 && rn >= 0 ? 16 + rn : id); R->pos[k++] = (u8)p;
        for (int n = 0; n < 2; n++) if (xt_on() && xt_anchor(n) == id && !xt_legacy_repl(n)) { R->item[k] = (u8)(12 + n); R->pos[k++] = (u8)p; }
    }
    R->n = (u8)k;
}
static int cur_item(const struct p9row *R) {
    int s = G18[0x18], rn = repl_n();
    for (int k = 0; k < R->n; k++) {
        int it = R->item[k];
        if (p9.sel ? it == 11 + p9.sel : (it == s || (s == 0 && rn >= 0 && it == 16 + rn))) return k;
    }
    return -1;
}
static void validate(void) {          /* the selected extra vanished / moved elsewhere -> back to the block */
    if (!p9.sel) return;
    if (!xt_on() || xt_legacy_repl(p9.sel - 1)) { p9.sel = 0; return; }
    G18[0x18] = (u8)xt_anchor(p9.sel - 1);
}
static int ok_budget(int n, const u8 *old) {
    if (!xslot_eval) return 1;
    u32 o; xslot_eval(FW_LIVE_PTR, ext_payload_edit(G18[0x36] & 3), &o);
    if (o >> n & 1) { memcpy(xe(n), old, 24); p9.n_refused++; return 0; }
    return 1;
}

/* ---- keys: MAIN LOOP, right before the stock page-9 key handler FUN_12ec (page 9's key pointer 0x276a0 aliases the
   hk_encx stub, return address 0xeea). Stock acts on a pending tilt at once, so from the audio IRQ it raced the stock
   move ([HW] 12-27 video: the anchor block moved instead of the XT). ---- */
void xp9_keys(void) {
    if (!feat_on(FEAT_XED)) { p9.sel = 0; return; }
    validate();
    int ch = 0;
    u8 *l = FW_LIVE_PTR;
    if (p9.sel && (KEY_ARM(K_LEFT) || KEY_ARM(K_RIGHT))) {    /* move the extra: anchor = neighbour block */
        int n = p9.sel - 1, d = KEY_ARM(K_RIGHT) ? 1 : -1;
        KEY_ARM(K_LEFT) = 0; KEY_ARM(K_RIGHT) = 0;
        u8 *x = xe(n), old[24]; memcpy(old, x, 24);
        int p = bpos(xt_anchor(n)), q = p + d;
        if (p >= 0 && q >= 0 && q < 12 && ORDER9[q] <= 11) {
            xt_set_anchor(n, ORDER9[q]);
            if (ok_budget(n, old)) { G18[0x18] = x[2]; p9.n_move++; }
            ch = 1;
        }
    } else if (!p9.sel && (KEY_ARM(K_LEFT) || KEY_ARM(K_RIGHT)) && xt_on()) {   /* stock block move follows: snapshot */
        for (int i = 0; i < 12; i++) p9.old[i] = ORDER9[i];
        p9.mv = 1; p9.msel = G18[0x18];
    }
    /* xed7: knob-2 click (replace WAH) removed: XT1 holds WAH's memory whenever it has a drive/mod, at any position */
    if (KEY_ARM(K_LANE)) {                                     /* lane B toggle of the selected block / the extra's anchor */
        KEY_ARM(K_LANE) = 0;
        int id = G18[0x18];
        if (id <= 11) {
            u16 m0 = (u16)(l[131] | (l[132] & 0xf) << 8), m = (u16)(m0 ^ (1u << id));
            if (!(l[132] & 0x10)) { l[132] |= 0x10; if (!l[133]) l[133] = 0xff; }
            if (!m) l[132] &= (u8)~0x10;                           /* last lane-B block removed: serial chain again */
            l[131] = (u8)m; l[132] = (u8)((l[132] & 0xf0) | (m >> 8));
            p9.n_lane++; ch = 1;
        }
    }
    if (ch) REDRAW = 1;
}

/* main loop, right after the stock page-9 key handler: a stock block move happened -> extras keep their place (xed7) */
void xp9_post(void) {
    if (!p9.mv) return;
    p9.mv = 0;
    int ch = 0; for (int i = 0; i < 12; i++) if (p9.old[i] != ORDER9[i]) ch = 1;
    if (!ch || !xt_on()) return;
    u8 nw[12]; for (int i = 0; i < 12; i++) nw[i] = ORDER9[i];
    xt_reanchor(p9.old, nw, p9.msel);
    REDRAW = 1;
}

/* ---- encoders (audio IRQ, page 9). Returns 1 when the big-knob turn was consumed here. ---- */
int xp9_enc(void) {
    if (!feat_on(FEAT_XED)) { p9.sel = 0; return 0; }
    validate();
    int done = 0, ch = 0;
    u8 ev = ENC_EV(0);
    if (ev == 1 || ev == 2) {                                   /* select previous / next item */
        struct p9row R; rows(&R);
        int k = cur_item(&R), q = k + (ev == 2 ? 1 : -1);
        if (k >= 0 && q >= 0 && q < R.n) {
            int it = R.item[q];
            if (it >= 12 && it < 16) { p9.sel = (u8)(it - 11); G18[0x18] = (u8)xt_anchor(it - 12); }
            else { p9.sel = 0; G18[0x18] = (u8)(it >= 16 ? 0 : it); }
            p9.n_nav++; ch = 1;
        }
        ENC_EV(0) = 0; done = 1;
    }
    u8 *l = FW_LIVE_PTR;
    for (int w = 0; w < 2; w++) {                              /* split / merge anchor: AUTO, chain order */
        int k = w ? EV_MERGE : EV_SPLIT; u8 e = ENC_EV(k);
        if (e != 1 && e != 2) continue;
        ENC_EV(k) = 0;
        if (!(l[132] & 0x10)) continue;
        int sh = w ? 4 : 0, v = l[133] >> sh & 15, i = v > 11 ? 0 : bpos(v) + 1;
        i += e == 2 ? 1 : -1;
        if (i < 0 || i > 12) continue;
        v = i == 0 ? 15 : ORDER9[i - 1];
        if (v > 11) continue;
        l[133] = (u8)((l[133] & ~(15 << sh)) | v << sh);
        if (w) p9.n_merge++; else p9.n_split++;
        ch = 1;
    }
    if (ch) REDRAW = 1;
    return done;
}

/* ---- draw (main loop) ---- */
static void el(int k, int x, int y, int t, int id, int w, int h) {
    volatile u16 *e = ELEM + 6 * k; e[0] = (u16)x; e[1] = (u16)y; e[2] = (u16)t; e[3] = (u16)id; e[4] = (u16)w; e[5] = (u16)h;
}
static void rect(int k, int x, int y, int w, int h, u16 c) { el(k, x, y, 3, c, h, w); }   /* type 3: w field = y extent */
static int px(int k, int per, int pitch, int x0) { return x0 + (k % per) * pitch; }
static int py(int k, int per) { return k / per ? 309 : 66; }
static char *put(char *p, const char *s) { while (*s) *p++ = *s++; return p; }

/* flag on: always drawn here (nothing active = the stock elements + the black top rect = stock pixels), so a change
   back to 'nothing active' still clears the header/tags */
int xp9_draw(void) {
    if (!feat_on(FEAT_XED)) return 0;
    validate();
    const u8 *l = FW_LIVE_PTR;
    struct p9row R; rows(&R);
    int route = (l[132] & 0x10) != 0;
    FW_10E12();
    FW_28C9C(0x20003688u);
    FW_216A4(0x20003688u);
    int big = R.n > 12, per = big ? (R.n + 1) / 2 : 6, pitch = big ? 108 : 124, x0 = big ? 22 : 36;
    rect(0, 0, 0, 800, 117, 0);                                /* above the bg image (y 117..362) */
    rect(1, 0, 363, 800, 117, 0);                              /* below it: moved row-2 icons / labels */
    for (int k = 0; k < R.n; k++) {
        int it = R.item[k], x = px(k, per, pitch, x0), y = py(k, per);
        if (it < 12 || it >= 16) {
            volatile u16 *e = ELEM + 6 * S_ICON(R.pos[k]); e[0] = (u16)x; e[1] = (u16)y;
            if (it >= 16) e[3] = ICONS[0x5a + 2 * XT_BLK[xt_type(it - 16)] + xt_lit(it - 16)];
            else if (it == 0 && xt_wahmem()) e[3] = ICONS[0x5a + 0];          /* xed7: WAH off while XT1 holds its memory */
        } else {
            el(S_XT + it - 12, x, y, 0, ICONS[0x5a + 2 * XT_BLK[xt_type(it - 12)] + xt_lit(it - 12)], 0xffff, 0xffff);
        }
        if (it >= 12) g_xt_label(S_TAG + 4 * (it & 3), S_TAG + 4 * (it & 3) + 1, x, y + 108, 105, 34, it & 3, 0x22a, y + 114);   /* owner 12-27: label 'XT1' replaces the type name */
    }
    int k = cur_item(&R);
    if (k >= 0) el(S_MARK, px(k, per, pitch, x0), py(k, per) + 150, 0, 149, 0xffff, 0xffff);
    for (int j = 0; j < 2; j++) {                              /* parallel-join marks: after the last item of that position */
        volatile u16 *e = ELEM + 6 * (S_JOIN + j);
        if (e[0] == 0xffff) continue;
        int u = JOIN[j] & 0xf, q = -1;
        for (int i = 0; i < R.n; i++) if (R.pos[i] == u) q = i;
        if (q < 0) continue;
        if (q % per == per - 1 || q == R.n - 1) { e[0] = 16; e[1] = 343; }
        else { e[0] = (u16)(px(q, per, pitch, x0) + pitch - 20); e[1] = (u16)(py(q, per) + 34); }
    }
    if (route) {
        struct lanes L; g_lanes(l, &L);
        int b = S_BAR, f = -1, la = -1;
        for (int i = 0; i < R.n; i++) {
            if (L.sp >= 0 && R.pos[i] >= L.sp && R.pos[i] <= L.mp) { if (f < 0) f = i; la = i; }
            if (L.on_b[R.pos[i]] && b < S_SPLIT) rect(b++, px(i, per, pitch, x0) + 4, py(i, per) + 108, 97, 6, C_LANEB);
        }
        int g = pitch - 105;                                   /* gap between icons */
        if (f >= 0) rect(S_SPLIT, px(f, per, pitch, x0) - g / 2 - 2, py(f, per) - 6, 4, 118, C_LANEB);
        if (la >= 0) rect(S_MERGE, px(la, per, pitch, x0) + 105 + g / 2 - 2, py(la, per) - 6, 4, 118, C_LANEB);
        char h[32], *p = h; int S = l[133] & 15, M = l[133] >> 4;
        p = put(p, "A|B  SPLIT "); p = put(p, S > 11 ? "AUTO" : BLK_SHORT[S]);
        p = put(p, "  MERGE "); p = put(p, M > 11 ? "AUTO" : BLK_SHORT[M]); *p = 0;
        FW_TEXT(20, 2, 760, h, S_HEAD);
    }
    u32 hs = 2166136261u;                                       /* layout hash: change -> full redraw on both buffers */
    for (int i = 0; i < 6 * 90; i++) hs = (hs ^ ELEM[i]) * 16777619u;
    if (hs != p9.hash) { p9.hash = hs; p9.dirty = 2; }          /* one full repaint per framebuffer (draw + flip each) */
    if (p9.dirty) { p9.dirty--; for (int bb = 0; bb < 2; bb++) for (int i = 0; i < 128; i++) PREV(bb)[6 * i + 3] = 0xfffe; }
    FW_10DE2(90, 0, 0, 0);
    p9.n_draw++;
    return 1;
}
