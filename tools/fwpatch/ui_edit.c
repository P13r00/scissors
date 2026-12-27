/* M7 on-unit UI, part 2: editor pages inside the play page 0 [EMULATED tools/fw_ui_tests.py, review shots fw_ui_shots.py].
   Open: turn knob 4 on the play page (event k2; unused there in stock). Inside (core7d, owner 12-21): big knob TURN =
   value, tilt UP/DOWN = cursor, tilt LEFT/RIGHT = page, PUSH = close (see hk_enc0); knobs 2-4 stock. Footswitches keep their play behaviour (stock page-0 key handler always runs). Changes act at once (edit buffer); the stock SAVE stores them: routing bytes + CTRL/EXT actions live in the
   scene chunk (131/132/133/135, 122/123/124), extras + stomp lists in the extension payload (ext_payload_edit; stomp
   lists = scene 0). An extra-slot edit that the CPU budget refuses is reverted and "CPU LIMIT" is shown.
   Extra slots are drawn as full blocks in the chain (chips "DLY2"/"RVB2" right after their anchor, on its lane).
   CHAIN page fields: 0 ROUTING, 1 SPLIT, 2 MERGE, 3 LEVEL A, 4 LEVEL B, 5..16 lane of the block at chain position 0..11
   (diagram), 17..20 EXTRA 1 type/model/anchor/on-off, 21..24 EXTRA 2.
   BUTTONS page fields: 0 CTRL, 1 EXT KEY A, 2 EXT KEY B (stock action index, low 5 bits of bytes 122..124, firmware.md
   B5), 3/4 EXP1 target/param, 5/6 EXP2 (bytes 125/126: low nibble target 0 none 1 WAH 2 EFX 3 AMP 4 MOD 5 DLY 6 RVB,
   high nibble param 0/1), 7..48 stomp grid (DOWN, UP, CTRL x 14 row items; bit 12/13 = extra slot 1/2), 49 CTRL MODE.
   Input [STATIC]: encoder events u8 at 0x20014a98 + 8 + k (k = ENC1..4; 2 = clockwise, 1 = counter-clockwise), the
   page handler clears them (mg_encoder_step). Page-0 encoder handler FUN_8e78 (pointer hook) is replaced while open.
   Drawing: while open the element list is emptied and the page is drawn directly into both framebuffers (ui_gfx.c:
   tinted stock-font text + rects), only when the content changes. Closing invalidates the previous-frame element copies
   so the stock renderer repaints the whole play page. */
#include "fw.h"
#include "ext.h"
#include "router.h"
#include "xslot.h"
#include "ui_gfx.h"
#include "feat.h"

#define ENC_EV(k)   (*(volatile u8 *)(0x20014a98u + 8 + (k)))
#define ELEM        ((volatile u16 *)0x20013488u)
#define PREV(b)     ((volatile u16 *)(0x20013a88u + (b) * 0x600u))
#define FW_SCENE    ((*(u8 **)(0x20003688u + 0x18))[0x36] & 3)
#define STOCK_ENC0 FWFN(0x8e78, u32, (u32, u32, u32, u32))   /* stock page-0 encoder handler (core7d: hook fn = move9.c hk_encx) */
#define STOCK(f) ((u32)&f | 1u)
u32 xslot_eval(const u8 *, const u8 *, u32 *) __attribute__((weak));
int xslot_model_count(int) __attribute__((weak));
u32 xslot_budget(void) __attribute__((weak)); u32 xslot_spill_warn(void) __attribute__((weak));

static const s8 LVL[16] = { 0, -1, -2, -3, -4, -5, -6, -8, -10, -12, -15, -18, -24, -30, -40, -128 };
static const char *const ACT[15] = { "NONE", "TAP", "CMP", "GATE", "EFX", "EQ", "S/R", "MOD", "DLY", "RVB", "SCENE UP",
                                     "MODE", "WAH", "SCENE UP", "SCENE DOWN" };
static const u8 ACT_STEP[13] = { 0, 1, 12, 2, 3, 4, 5, 6, 7, 8, 9, 13, 14 };     /* encoder order (10/11 shown, skipped) */

enum { P_CHAIN, P_BUTTONS, P_STOMP2, P_EXP, NPAGES };
#define NF_CHAIN 26                    /* + F_SR (F7 S/R mode, row 7) */
#define NF_BTN   50
#define NF_ST2   31                    /* F2: 0 DOWN mode, 1 UP mode, 2 long threshold, 3..16 DOWN-long grid, 17..30 UP-long grid */
#define NF_EXP   18                    /* F1: pedal r, entry e, {target, min, max} -> 9r + 3e + k */
#define F_SR     25
#define F_LANE0  5
#define F_X1     17
#define F_EXP    3
#define F_GRID0  7
#define F_CMODE  49
static struct { u32 magic, hash; u8 open, cur, msg, drawn, page, kdown; u16 pad; u32 ndraw, nrender; u32 hh[2]; struct g_have have[2]; } ed;   /* ndraw/nrender: dev.py edprobe; hh/have per framebuffer (core7d) */

/* ---- small text helpers ---- */
static char *put(char *p, const char *s) { while (*s) *p++ = *s++; *p = 0; return p; }
static char *num(char *p, int v) { char t[12]; int n = 0; if (v < 0) { *p++ = '-'; v = -v; } do t[n++] = (char)('0' + v % 10); while (v /= 10); while (n) *p++ = t[--n]; *p = 0; return p; }

/* ---- state access ---- */
static u8 *live(void) { return FW_LIVE_PTR; }
static u16 lane_mask(void) { const u8 *l = live(); return (u16)(l[131] | (l[132] & 0xf) << 8); }
/* F5: with FEAT_STOMP2 the stomp lists are per scene (empty scene -> scene 0's, as stomp.c); the first edit of a scene
   without its own lists starts from a copy of scene 0's (lists, ctrl mode, F2 modes + long lists). Flag off: scene 0 only. */
static int edit_scene(void) { return feat_on(FEAT_STOMP2) ? FW_SCENE : 0; }
static int has_lists(const u8 *p) {
    if (!p) return 0;
    for (int i = 0; i < 8; i++) if (p[PL_STOMP + i]) return 1;
    for (int i = 0; i < 5; i++) if (p[PL_LONG + i]) return 1;
    return 0;
}
static const u8 *list_src(void) {
    int s = edit_scene(); const u8 *p = ext_payload_scene(s);
    return s && !has_lists(p) ? ext_payload_scene(0) : p;
}
static u8 *list_edit(void) {
    int s = edit_scene();
    if (!s) return ext_payload_edit(0);
    u8 t[13] = { 0 }; const u8 *p0 = ext_payload_scene(0);
    if (p0) { memcpy(t, p0 + PL_STOMP, 8); memcpy(t + 8, p0 + PL_LONG, 5); }
    const u8 *cur = ext_payload_scene(s); int own = has_lists(cur);
    u8 *p = ext_payload_edit(s);
    if (!own) { memcpy(p + PL_STOMP, t, 8); memcpy(p + PL_LONG, t + 8, 5); }
    return p;
}
static u16 list_mask(int i) { const u8 *pl = list_src(); return pl ? (u16)(pl[PL_STOMP + 2 * i] | pl[PL_STOMP + 2 * i + 1] << 8) : 0; }
static u16 long_mask(int i) { const u8 *pl = list_src(); return pl ? (u16)(pl[PL_LONG + 2 * i] | pl[PL_LONG + 2 * i + 1] << 8) : 0; }
static const u8 *xdesc(int n) { const u8 *pl = ext_payload_current(); return pl ? pl + (n ? PL_X2 : PL_X1) : 0; }
static int nfields(void) { static const u8 NF[NPAGES] = { NF_CHAIN, NF_BTN, NF_ST2, NF_EXP }; return NF[ed.page < NPAGES ? ed.page : 0]; }
static u32 cpu_pct(void) {
    if (!xslot_eval || !xslot_budget || !xslot_budget()) return 0;
    u32 o; return xslot_eval(live(), ext_payload_current(), &o) * 100 / xslot_budget();
}

/* ---- common frame: header with tabs, scene, CPU meter; footer with the encoder hints ---- */
#define HDR_H 46
#define FTR_Y 446
static void frame(int buf) {
    char t[24];
    g_rect(0, 0, 800, 480, C_BLACK, buf);
    g_rect(0, 0, 800, HDR_H, C_PANEL, buf);
    static const char *const TAB[NPAGES] = { "CHAIN", "BUTTONS", "STOMP+", "EXP" };
    for (int i = 0; i < NPAGES; i++) {
        int x = 8 + i * 112, on = ed.page == i;
        g_rect(x, 9, 106, 28, on ? C_CYAN : C_LINE, buf);
        int w = g_width(FONT_S, TAB[i]);
        g_text(x + (106 - w) / 2, 13, FONT_S, TAB[i], on ? C_BLACK : C_DIM, on ? C_CYAN : C_LINE, buf);
    }
    put(t, "S"); num(t + 1, FW_SCENE + 1);
    g_chip(462, 11, 44, 24, t, C_GOLD, C_BLACK, buf);
    if (ext_stale_current()) g_chip(512, 11, 56, 24, "STALE", C_WARN, C_BLACK, buf);   /* edits start a fresh extension */
    if (xslot_budget) {
        u32 p = cpu_pct(); u16 c = p < 70 ? C_ON : p < 90 ? C_WARN : C_BAD;
        char *q = put(t, "CPU "); q = num(q, (int)p); put(q, "%");
        g_text(640 - g_width(FONT_S, t), 13, FONT_S, t, C_DIM, C_PANEL, buf);
        g_rect(650, 16, 140, 14, C_LINE, buf);
        g_rect(650, 16, (int)(p > 100 ? 140 : p * 140 / 100), 14, c, buf);
    }
    g_rect(0, FTR_Y, 800, 480 - FTR_Y, C_PANEL, buf);
    int x = g_text(14, FTR_Y + 6, FONT_S, "UP/DOWN", C_CYAN, C_PANEL, buf);            /* big knob (core7d) */
    x = g_text(x + 6, FTR_Y + 6, FONT_S, "select", C_DIM, C_PANEL, buf);
    x = g_text(x + 20, FTR_Y + 6, FONT_S, "TURN", C_CYAN, C_PANEL, buf);
    x = g_text(x + 6, FTR_Y + 6, FONT_S, "change", C_DIM, C_PANEL, buf);
    x = g_text(x + 20, FTR_Y + 6, FONT_S, "L/R", C_CYAN, C_PANEL, buf);
    x = g_text(x + 6, FTR_Y + 6, FONT_S, "page", C_DIM, C_PANEL, buf);
    x = g_text(x + 20, FTR_Y + 6, FONT_S, "PUSH", C_CYAN, C_PANEL, buf);
    g_text(x + 6, FTR_Y + 6, FONT_S, "exit", C_DIM, C_PANEL, buf);
    if (ed.msg) g_chip(600, FTR_Y + 4, 190, 26, "CPU LIMIT", C_BAD, C_TEXT, buf);
    else if (xslot_spill_warn && xslot_spill_warn())                    /* F4: a spill tail would not fit (or was refused) */
        g_chip(600, FTR_Y + 4, 190, 26, "NO SPILL ROOM", C_WARN, C_BLACK, buf);
}

/* ---- CHAIN page ---- */
#define DX0     10
#define DSPAN   773
#define YB      62                     /* lane B chip row */
#define YA      140                    /* lane A chip row */
#define CH      38
static int cw(const struct row *R) { return R->n > 12 ? 50 : 58; }
static int dx(const struct row *R, int k) { return g_row_x(R, k, DX0, DSPAN, cw(R)); }
static void item_label_w(const u8 *pl, int it, char *t, int narrow) {
    if (it < 12) { put(t, BLK_SHORT[it]); return; }
    int n = it - 12, t0 = g_extra_type(pl, n), same = 2;           /* DLY2 / RVB2 (DLY3 if both extras are DLY) */
    if (n == 1 && g_extra_type(pl, 0) == t0) same = 3;
    static const char *const XN[5] = { "DLY", "DLY", "RVB", "EFX", "MOD" }, *const XNN[5] = { "DL", "DL", "RV", "EF", "MD" };
    char *q = put(t, narrow ? XNN[t0] : XN[t0]); num(q, same);
}
static void item_label(const u8 *pl, int it, char *t) { item_label_w(pl, it, t, 0); }
static u16 item_col(int it, const u8 *pl) { return it < 12 ? BLK_COL[it] : BLK_COL[XT_BLK[g_extra_type(pl, it - 12)] ? XT_BLK[g_extra_type(pl, it - 12)] : 7]; }
static void chain_diagram(int buf, const struct lanes *L, const struct row *R) {
    const u8 *pl = ext_payload_current(); char t[8];
    int ya = YA + CH / 2, yb = YB + CH / 2, w = cw(R);
    g_rect(0, ya - 1, 800, 3, C_LANEA, buf);                                   /* lane A line */
    if (L->active && R->first_b >= 0) {
        int x0 = dx(R, R->first_b) - 4, x1 = dx(R, R->last_b) + w + 2;
        g_rect(x0, yb - 1, x1 - x0 + 3, 3, C_LANEB, buf);                       /* lane B line + split/merge legs */
        g_rect(x0, yb - 1, 3, ya - yb + 2, C_LANEB, buf);
        g_rect(x1, yb - 1, 3, ya - yb + 2, C_LANEB, buf);
    } else {
        g_text(DX0, YB + 8, FONT_S, ed.cur >= F_LANE0 && ed.cur < F_X1 ? "lane B: turn ROUTING on first" : "lane B (routing off)",
               C_MUTED, C_BLACK, buf);
    }
    for (int k = 0; k < R->n; k++) {
        int it = R->item[k], y = R->on_b[k] ? YB : YA, x = dx(R, k);
        u16 fill = R->on[k] ? item_col(it, pl) : C_LINE, fg = R->on[k] ? C_BLACK : C_DIM;
        if (it < 12 && !R->on_b[k] && L->active && (lane_mask() >> it & 1)) fill = C_LINE, fg = C_LANEB;   /* marked B, outside window */
        item_label(pl, it, t);
        g_chip(x, y, w, CH, t, fill, fg, buf);
        if (it >= 12) g_rect(x, y + CH - 4, w, 4, C_WARN, buf);                 /* extra slot: orange foot */
        int sel = ed.page == P_CHAIN && ((it < 12 && ed.cur == F_LANE0 + R->pos[k]) ||
                                         (it >= 12 && ed.cur >= F_X1 + 4 * (it - 12) && ed.cur < F_X1 + 4 * (it - 11)));
        if (sel) g_frame(x - 4, y - 4, w + 8, CH + 8, 3, C_CYAN, buf);
    }
}

#define ROW0   196
#define ROWH   30
#define XLAB   24
#define XVAL   250
static void row_bg(int r, int sel, int buf) {
    int y = ROW0 + r * ROWH;
    if (sel) { g_rect(0, y, 800, ROWH, C_ROW, buf); g_rect(6, y + 4, 5, ROWH - 8, C_CYAN, buf); }
}
static void label(int r, const char *s, u16 c, int sel, int buf) { g_text(XLAB, ROW0 + r * ROWH + 3, FONT_L, s, c, sel ? C_ROW : C_BLACK, buf); }
static int value(int r, int x, const char *s, u16 c, int sel, int buf) { return g_text(x, ROW0 + r * ROWH + 3, FONT_L, s, c, sel ? C_ROW : C_BLACK, buf); }

static void chain_page(int buf) {
    const u8 *l = live(); struct lanes L; struct row R; char t[32]; g_lanes(l, &L); g_row(l, ext_payload_current(), &L, &R);
    chain_diagram(buf, &L, &R);
    int c = ed.cur, route = (l[132] & 0x10) != 0;
    /* ROUTING */
    row_bg(0, c == 0, buf); label(0, "ROUTING", C_DIM, c == 0, buf);
    value(0, XVAL, route ? "ON" : "OFF", route ? C_ON : C_MUTED, c == 0, buf);
    /* SPLIT / MERGE */
    for (int k = 0; k < 2; k++) {
        int r = 1 + k, sel = c == r, v = k ? l[133] >> 4 : l[133] & 15;
        row_bg(r, sel, buf); label(r, k ? "MERGE after" : "SPLIT before", C_DIM, sel, buf);
        int unset = !route && l[133] == 0;
        const char *s = (v > 11 || unset) ? "AUTO" : BLK_NAME[v];
        u16 col = !route ? C_MUTED : v > 11 ? C_TEXT : BLK_COL[v];
        int x = value(r, XVAL, s, col, sel, buf), bid = -1;
        if (route && v > 11 && L.sp >= 0) {
            bid = L.order[k ? L.mp : L.sp];
            put(t, "("); put(t + 1, BLK_NAME[bid]); char *q = t; while (*q) q++; put(q, ")");
            x = g_text(x + 12, ROW0 + r * ROWH + 8, FONT_S, t, C_DIM, sel ? C_ROW : C_BLACK, buf);
        } else if (route && v <= 11) bid = v;
        const char *mn = bid >= 0 && bid < 12 ? g_block_model(bid, l[bid]) : 0;      /* model of that block */
        if (mn) g_text(x + 12, ROW0 + r * ROWH + 8, FONT_S, mn, C_TEXT, sel ? C_ROW : C_BLACK, buf);
    }
    /* LEVEL A / B with a gain bar */
    for (int k = 0; k < 2; k++) {
        int r = 3 + k, sel = c == r, v = k ? l[135] >> 4 : l[135] & 15;
        row_bg(r, sel, buf); label(r, k ? "LEVEL B" : "LEVEL A", k ? C_LANEB : C_LANEA, sel, buf);
        if (v == 15) put(t, "MUTE"); else { char *q = num(t, LVL[v]); put(q, " dB"); }
        value(r, XVAL, t, v == 15 ? C_BAD : C_TEXT, sel, buf);
        int w = v == 15 ? 0 : 200 - (v * 200) / 15;
        g_rect(XVAL + 150, ROW0 + r * ROWH + 13, 200, 8, C_LINE, buf);
        g_rect(XVAL + 150, ROW0 + r * ROWH + 13, w, 8, k ? C_LANEB : C_LANEA, buf);
    }
    /* EXTRA 1 / 2: type chip (block colour, name as in the diagram), model, anchor, ON/OFF */
    const u8 *pl = ext_payload_current();
    for (int n = 0; n < 2; n++) {
        if (!xslot_eval) break;                         /* beta: xslot not linked -> no EXTRA rows, S/R MODE moves up */
        int r = 5 + n, f0 = F_X1 + 4 * n, sel = c >= f0 && c < f0 + 4; const u8 *d = xdesc(n);
        row_bg(r, sel, buf); put(t, "EXTRA "); num(t + 6, n + 1); label(r, t, C_DIM, sel, buf);
        int y = ROW0 + r * ROWH, x = XVAL, xs[4] = { 0 }, xe[4] = { 0 };
        if (!g_extra_type(pl, n)) {
            xs[0] = x; xe[0] = value(r, x, "OFF", C_MUTED, sel, buf);
        } else {
            int on = !(d[1] & 0x40);
            item_label(pl, 12 + n, t);
            xs[0] = x; g_chip(x, y + 5, 62, 24, t, on ? item_col(12 + n, pl) : C_LINE, on ? C_BLACK : C_DIM, buf); xe[0] = x + 62;
            xs[1] = x + 74; xe[1] = value(r, xs[1], g_model_name(d[0], d[1] & 0x3f), C_TEXT, sel, buf);
            int xa = g_text(xe[1] + 14, y + 8, FONT_S, "after", C_DIM, sel ? C_ROW : C_BLACK, buf);
            xs[2] = xa + 8; xe[2] = value(r, xs[2], d[2] < 12 ? BLK_NAME[d[2]] : "?", d[2] < 12 ? BLK_COL[d[2]] : C_BAD, sel, buf);
            xs[3] = xe[2] + 18; xe[3] = g_chip(xs[3], y + 5, 50, 24, on ? "ON" : "OFF", on ? C_ON : C_LINE, on ? C_BLACK : C_DIM, buf);
            xe[3] = xs[3] + 50;
        }
        if (sel && xe[c - f0] > xs[c - f0]) g_rect(xs[c - f0], y + ROWH - 4, xe[c - f0] - xs[c - f0], 3, C_CYAN, buf);
    }
    /* F7 S/R MODE (per scene): LOOP = stock, MIX = chain passes dry, RETURN added */
    int sm = pl && (pl[PL_SRMIX] & 1), son = feat_on(FEAT_SRMIX), sel7 = c == F_SR, r7 = xslot_eval ? 7 : 5;
    row_bg(r7, sel7, buf); label(r7, "S/R MODE", C_DIM, sel7, buf);
    int x7 = value(r7, XVAL, sm ? "MIX" : "LOOP", sm ? (son ? C_ON : C_WARN) : C_MUTED, sel7, buf);
    g_text(x7 + 14, ROW0 + r7 * ROWH + 8, FONT_S, !son ? "flag srmix off: stock loop" : sm ? "dry passes, RETURN added" : "stock send/return loop",
           C_MUTED, sel7 ? C_ROW : C_BLACK, buf);
}

/* ---- BUTTONS page ---- */
#define GX0    112
#define GSPAN  680
static int gw(const struct row *R) { return R->n > 12 ? 44 : 52; }
static int gx(const struct row *R, int k) { return g_row_x(R, k, GX0, GSPAN, gw(R)); }
static const char *const EXPT[7] = { "NONE", "WAH", "EFX", "AMP", "MOD", "DLY", "RVB" };
static void prow(int y, int sel, const char *lab, int buf) {
    if (sel) { g_rect(0, y, 800, 30, C_ROW, buf); g_rect(6, y + 3, 5, 24, C_CYAN, buf); }
    g_text(XLAB, y + 1, FONT_L, lab, C_DIM, sel ? C_ROW : C_BLACK, buf);
}
static void buttons_page(int buf) {
    const u8 *l = live(), *pl = ext_payload_current(); struct lanes L; struct row R; char t[32];
    g_lanes(l, &L); g_row(l, pl, &L, &R);
    int c = ed.cur;
    int hx = g_text(14, 50, FONT_S, "PLAY MODE", C_GOLD, C_BLACK, buf);
    g_text(hx + 14, 50, FONT_S, "one action per switch / pedal (stock)", C_MUTED, C_BLACK, buf);
    static const char *const PL[3] = { "CTRL", "EXT KEY A", "EXT KEY B" };
    for (int r = 0; r < 3; r++) {
        int y = 74 + r * 30, sel = c == r, v = l[122 + r] & 0x1f;
        prow(y, sel, PL[r], buf);
        if (v < 15) put(t, ACT[v]); else { char *q = put(t, "#"); num(q, v); }
        g_text(XVAL, y + 1, FONT_L, t, v ? C_GOLD : C_MUTED, sel ? C_ROW : C_BLACK, buf);
    }
    for (int r = 0; r < 2; r++) {                                    /* EXP 1/2: target + param */
        int y = 164 + r * 30, f = F_EXP + 2 * r, sel = c == f || c == f + 1, v = l[125 + r], tg = v & 15, pa = v >> 4 & 1;
        prow(y, sel, r ? "EXP 2" : "EXP 1", buf);
        u16 bg = sel ? C_ROW : C_BLACK;
        int x1 = g_text(XVAL, y + 1, FONT_L, tg <= 6 ? EXPT[tg] : "NONE", tg && tg <= 6 ? C_GOLD : C_MUTED, bg, buf);
        int x2 = x1;
        if (tg && tg <= 6) { put(t, "PARAM "); num(t + 6, pa + 1); x2 = g_text(x1 + 30, y + 1, FONT_L, t, C_TEXT, bg, buf); }
        if (c == f) g_rect(XVAL, y + 27, x1 - XVAL, 3, C_CYAN, buf);
        if (c == f + 1 && x2 > x1) g_rect(x1 + 30, y + 27, x2 - x1 - 30, 3, C_CYAN, buf);
    }
    g_rect(14, 228, 772, 2, C_LINE, buf);
    hx = g_text(14, 234, FONT_S, "STOMP MODE", C_GOLD, C_BLACK, buf);
    g_text(hx + 14, 234, FONT_S, edit_scene() ? (has_lists(ext_payload_scene(edit_scene())) ? "lists of THIS scene" : "this scene uses scene 1's lists - edit to copy")
                                              : "hold CTRL to enter - lists for all scenes", C_MUTED, C_BLACK, buf);
    int w = gw(&R);
    for (int k = 0; k < R.n; k++) {                                   /* column heads = row items in signal order */
        item_label_w(pl, R.item[k], t, w < 50);
        g_chip(gx(&R, k), 260, w, 22, t, R.on[k] ? item_col(R.item[k], pl) : C_LINE, R.on[k] ? C_BLACK : C_DIM, buf);
        if (R.item[k] >= 12) g_rect(gx(&R, k), 279, w, 3, C_WARN, buf);
    }
    static const char *const SW[3] = { "DOWN", "UP", "CTRL" };
    const u16 SC[3] = { C_DN, C_UP, C_CT };
    for (int s = 0; s < 3; s++) {
        int y = 290 + s * 38; u16 m = list_mask(s);
        g_chip(10, y, 92, 32, SW[s], SC[s], C_BLACK, buf);
        for (int k = 0; k < R.n; k++) {
            int on = m >> R.item[k] & 1, x = gx(&R, k);
            if (on) g_rect(x, y, w, 32, SC[s], buf);
            else { g_rect(x, y, w, 32, C_PANEL, buf); g_rect(x + w / 2 - 3, y + 13, 6, 6, C_LINE, buf); }
            if (c == F_GRID0 + 14 * s + k) g_frame(x - 4, y - 4, w + 8, 40, 3, C_CYAN, buf);
        }
    }
    int y = 406, sel = c == F_CMODE; const u8 *p0 = list_src(); int m = p0 ? p0[PL_STOMP + 6] : 0;
    if (sel) { g_rect(0, y, 800, 34, C_ROW, buf); g_rect(6, y + 4, 5, 26, C_CYAN, buf); }
    g_text(XLAB, y + 3, FONT_L, "CTRL MODE", C_DIM, sel ? C_ROW : C_BLACK, buf);
    g_text(XVAL, y + 3, FONT_L, m == 1 ? "TOGGLE LIST" : m == 2 ? "SCENE 1-2-3" : "STOCK", m ? C_CT : C_MUTED, sel ? C_ROW : C_BLACK, buf);
    g_text(XVAL + 250, y + 8, FONT_S, m == 1 ? "CTRL toggles its row" : m == 2 ? "CTRL steps scenes" : "CTRL keeps its play action",
           C_MUTED, sel ? C_ROW : C_BLACK, buf);
}

/* ---- STOMP+ page (F2): switch modes, long-press threshold + lists ---- */
static void stomp2_page(int buf) {
    const u8 *l = live(), *pl = ext_payload_current(), *ls = list_src(); struct lanes L; struct row R; char t[32];
    g_lanes(l, &L); g_row(l, pl, &L, &R);
    int c = ed.cur, on = feat_on(FEAT_STOMP2), md = ls ? ls[PL_STOMP + 7] : 0, lt = ls ? ls[PL_LONGT] : 0;
    int hx = g_text(14, 54, FONT_S, "STOMP MODE EXTRAS", C_GOLD, C_BLACK, buf);
    g_text(hx + 14, 54, FONT_S, !on ? "flag stomp2 off: stock stomp mode" : edit_scene() && !has_lists(ext_payload_scene(edit_scene()))
           ? "this scene uses scene 1's lists - edit to copy" : "per scene", on ? C_MUTED : C_WARN, C_BLACK, buf);
    static const char *const SWN[2] = { "DOWN", "UP" };
    for (int r = 0; r < 2; r++) {
        int y = 80 + r * 32, m = md >> (2 * r) & 3;
        prow(y, c == r, SWN[r], buf);
        g_text(XVAL, y + 1, FONT_L, m == 1 ? "MOMENTARY" : m == 2 ? "TAP+HOLD" : "TOGGLE", m ? C_GOLD : C_TEXT, c == r ? C_ROW : C_BLACK, buf);
        g_text(XVAL + 230, y + 6, FONT_S, m == 1 ? "blocks on while held" : m == 2 ? "tap toggles, hold = long list on" : "press toggles the list", C_MUTED, c == r ? C_ROW : C_BLACK, buf);
    }
    prow(144, c == 2, "LONG PRESS", buf);
    char *q = num(t, lt ? lt * 10 : 600); put(q, " ms");
    g_text(XVAL, 145, FONT_L, t, C_TEXT, c == 2 ? C_ROW : C_BLACK, buf);
    g_text(XVAL + 230, 150, FONT_S, "hold = run the long list", C_MUTED, c == 2 ? C_ROW : C_BLACK, buf);
    g_rect(14, 186, 772, 2, C_LINE, buf);
    int w = gw(&R);
    for (int k = 0; k < R.n; k++) {
        item_label_w(pl, R.item[k], t, w < 50);
        g_chip(gx(&R, k), 200, w, 22, t, R.on[k] ? item_col(R.item[k], pl) : C_LINE, R.on[k] ? C_BLACK : C_DIM, buf);
    }
    static const char *const LW[2] = { "DOWN L", "UP L" };
    const u16 SC[2] = { C_DN, C_UP };
    for (int s = 0; s < 2; s++) {
        int y = 232 + s * 40; u16 m = long_mask(s);
        g_chip(10, y, 92, 32, LW[s], SC[s], C_BLACK, buf);
        for (int k = 0; k < R.n; k++) {
            int x = gx(&R, k);
            if (m >> R.item[k] & 1) g_rect(x, y, w, 32, SC[s], buf);
            else { g_rect(x, y, w, 32, C_PANEL, buf); g_rect(x + w / 2 - 3, y + 13, 6, 6, C_LINE, buf); }
            if (c == 3 + 14 * s + k) g_frame(x - 4, y - 4, w + 8, 40, 3, C_CYAN, buf);
        }
    }
}

/* ---- EXP page (F1): per pedal up to 3 targets {scene param | router}, min -> max ---- */
static const u8 CNTB[12] = { 12, 15, 20, 27, 36, 49, 54, 61, 70, 75, 82, 86 }, NPB[12] = { 2, 4, 6, 8, 12, 4, 6, 8, 4, 6, 3, 2 };
#define NTGT (1 + 3 + 65)                  /* none, router blend/A/B, 65 block params in block order */
static int tgt_index(const u8 *e) {
    if (e[0] == 2 && e[1] <= 2) return 1 + e[1];
    if (e[0] == 1) for (int b = 0, i = 4; b < 12; i += NPB[b], b++) if (e[1] > CNTB[b] && e[1] <= CNTB[b] + NPB[b]) return i + e[1] - CNTB[b] - 1;
    return 0;
}
static void tgt_set(u8 *e, int i) {
    if (i <= 0) { e[0] = e[1] = 0; return; }
    if (i <= 3) { e[0] = 2; e[1] = (u8)(i - 1); return; }
    i -= 4; for (int b = 0; b < 12; i -= NPB[b], b++) if (i < NPB[b]) { e[0] = 1; e[1] = (u8)(CNTB[b] + 1 + i); return; }
}
static void tgt_name(const u8 *e, char *t) {
    int i = tgt_index(e);
    if (!i) { put(t, "NONE"); return; }
    if (i <= 3) { put(t, i == 1 ? "A/B BLEND" : i == 2 ? "LANE A" : "LANE B"); return; }
    for (int b = 0; b < 12; b++) if (e[1] > CNTB[b] && e[1] <= CNTB[b] + NPB[b]) { char *q = put(t, BLK_SHORT[b]); q = put(q, " P"); num(q, e[1] - CNTB[b]); return; }
}
static void exp_page(int buf) {
    const u8 *l = live(), *pl = ext_payload_current(); char t[32]; int c = ed.cur, on = feat_on(FEAT_EXP);
    for (int r = 0; r < 2; r++) {
        int y0 = 54 + r * 192, empty = 1;
        for (int e = 0; e < 3; e++) if (pl && pl[PL_EXP + 12 * r + 4 * e]) empty = 0;
        int hx = g_text(14, y0, FONT_S, r ? "EXP 2" : "EXP 1", C_GOLD, C_BLACK, buf);
        int tg = l[125 + r] & 15;
        char *q = put(t, !on ? "flag exp off: stock target " : empty ? "empty: stock target " : "replaces the stock target ");
        put(q, tg && tg <= 6 ? EXPT[tg] : "NONE");
        g_text(hx + 14, y0, FONT_S, t, on ? C_MUTED : C_WARN, C_BLACK, buf);
        for (int e = 0; e < 3; e++) {
            const u8 *d = pl ? pl + PL_EXP + 12 * r + 4 * e : (const u8 *)"\0\0\0";
            int y = y0 + 26 + e * 52, f0 = 9 * r + 3 * e, sel = c >= f0 && c < f0 + 3; u16 bg = sel ? C_ROW : C_BLACK;
            if (sel) { g_rect(0, y, 800, 46, C_ROW, buf); g_rect(6, y + 4, 5, 38, C_CYAN, buf); }
            put(t, "TARGET "); num(t + 7, e + 1); g_text(XLAB, y + 8, FONT_L, t, C_DIM, bg, buf);
            int xs[3], xe[3];
            tgt_name(d, t); xs[0] = XVAL; xe[0] = g_text(XVAL, y + 8, FONT_L, t, d[0] ? C_GOLD : C_MUTED, bg, buf);
            xs[1] = xe[1] = xs[2] = xe[2] = 0;
            if (d[0]) {
                int x = g_text(xe[0] + 24, y + 13, FONT_S, "min", C_DIM, bg, buf);
                num(t, d[2]); xs[1] = x + 8; xe[1] = g_text(xs[1], y + 8, FONT_L, t, C_TEXT, bg, buf);
                x = g_text(xe[1] + 24, y + 13, FONT_S, "max", C_DIM, bg, buf);
                num(t, d[3]); xs[2] = x + 8; xe[2] = g_text(xs[2], y + 8, FONT_L, t, C_TEXT, bg, buf);
                g_rect(600, y + 18, 160, 8, C_LINE, buf);                       /* range bar (0..127) */
                int a = d[2] < d[3] ? d[2] : d[3], b = d[2] < d[3] ? d[3] : d[2];
                g_rect(600 + a * 160 / 127, y + 18, (b - a) * 160 / 127 + 1, 8, d[2] > d[3] ? C_WARN : C_ON, buf);
            }
            if (sel && xe[c - f0] > xs[c - f0]) g_rect(xs[c - f0], y + 40, xe[c - f0] - xs[c - f0], 3, C_CYAN, buf);
        }
    }
}

static void draw(int buf) {
    frame(buf);
    if (ed.page == P_CHAIN) chain_page(buf); else if (ed.page == P_BUTTONS) buttons_page(buf);
    else if (ed.page == P_STOMP2) stomp2_page(buf); else exp_page(buf);
}

static u32 hash_state(void) {
    const u8 *l = live(); u32 h = 2166136261u;
    for (int i = 0; i < 12; i++) h = (h ^ l[i]) * 16777619u;          /* on/off + model (names shown) */
    for (int i = 94; i <= 105; i++) h = (h ^ l[i]) * 16777619u;
    for (int i = 122; i <= 126; i++) h = (h ^ l[i]) * 16777619u;
    for (int i = 131; i <= 135; i++) h = (h ^ l[i]) * 16777619u;
    const u8 *pl = ext_payload_current(), *p0 = ext_payload_scene(0);
    for (int i = 0; i < 0x5a; i++) h = (h ^ (pl ? pl[i] : 0)) * 16777619u;        /* incl. F2 long lists, F1 maps, F7 mode */
    for (int i = 0; i < 0x3d; i++) h = (h ^ (p0 ? p0[i] : 0)) * 16777619u;
    h = (h ^ g_feat) * 16777619u;
    h = (h ^ ed.cur) * 16777619u; h = (h ^ ed.msg) * 16777619u; h = (h ^ ed.page) * 16777619u; h = (h ^ FW_SCENE) * 16777619u;
    h = (h ^ (xslot_budget ? xslot_budget() : 0)) * 16777619u;
    h = (h ^ (u32)ext_stale_current()) * 16777619u;
    h = (h ^ (xslot_spill_warn ? xslot_spill_warn() : 0)) * 16777619u;
    return h;
}

/* ---- editing ---- */
static int wrap(int v, int d, int lo, int hi) { v += d; if (v < lo) v = hi; if (v > hi) v = lo; return v; }
static void change_chain(int d) {
    int c = ed.cur; u8 *l = live();
    if (c == F_SR) { u8 *pl = ext_payload_edit(FW_SCENE); pl[PL_SRMIX] ^= 1; (void)d; return; }
    if (c == 0) {
        l[132] ^= 0x10;
        if ((l[132] & 0x10) && !l[131] && !(l[132] & 0xf) && !l[133]) l[133] = 0xff;   /* fresh scene: split/merge AUTO */
    } else if (c == 1 || c == 2) {                                     /* AUTO (15), WAH..VOL (0..11) */
        int sh = c == 1 ? 0 : 4, v = l[133] >> sh & 15; if (v > 11) v = 12;
        v = wrap(v, d, 0, 12); l[133] = (u8)((l[133] & ~(15 << sh)) | (v == 12 ? 15 : v) << sh);
    } else if (c == 3 || c == 4) {
        int sh = c == 3 ? 0 : 4, v = l[135] >> sh & 15;
        v -= d; if (v < 0) v = 0; if (v > 15) v = 15;                  /* clockwise = louder */
        l[135] = (u8)((l[135] & ~(15 << sh)) | v << sh);
    } else if (c >= F_LANE0 && c < F_X1) {
        int id = l[94 + (c - F_LANE0)]; if (id > 11 || !(l[132] & 0x10)) return;
        u16 m = lane_mask() ^ (u16)(1u << id);
        l[131] = (u8)m; l[132] = (u8)((l[132] & 0xf0) | (m >> 8));
    } else {
        int n = c >= F_X1 + 4, sub = (c - F_X1) % 4, s = FW_SCENE;
        u8 *pl = ext_payload_edit(s), *x = pl + (n ? PL_X2 : PL_X1), old[24];
        memcpy(old, x, 24);
        if (sub == 0) {                                                /* OFF -> DLY -> RVB -> EFX -> MOD (F6) */
            int t = wrap(x[0] > 4 ? 0 : x[0], d, 0, 4);
            memset(x, 0, 24);
            if (t) {                                                   /* start from this scene's own params */
                static const u8 PO[5] = { 0, 61, 70, 20, 54 }, PL[5] = { 0, 9, 5, 7, 7 };   /* count byte + params in the scene */
                x[1] = t >= 3 ? 1 : 0; x[2] = 11;                         /* EFX/MOD model 0 = bypass -> start at 1 */
                memcpy(x + 4, l + PO[t], PL[t]);
                x[0] = (u8)t;                                          /* type last: audio side sees a full desc */
            }
        } else if (x[0] && x[0] <= 4) {
            if (sub == 1) { int cn = xslot_model_count ? xslot_model_count(x[0] - 1) : 1, lo = x[0] >= 3; x[1] = (u8)wrap(x[1] & 0x3f, d, lo, cn - 1); }
            else if (sub == 2) x[2] = (u8)wrap(x[2], d, 0, 11);
            else x[1] ^= 0x40;                                         /* on / off (xslot honours bit6) */
        }
        if (xslot_eval) { u32 o; xslot_eval(l, pl, &o); if (o >> n & 1) { memcpy(x, old, 24); ed.msg = 1; } }
    }
}
static void change_buttons(int d) {
    int c = ed.cur; u8 *l = live();
    if (c < 3) {
        int v = l[122 + c] & 0x1f, k = 0;
        for (int i = 0; i < 13; i++) if (ACT_STEP[i] == v) k = i;
        k = wrap(k, d, 0, 12);
        l[122 + c] = (u8)((l[122 + c] & ~0x1f) | ACT_STEP[k]);
    } else if (c < F_GRID0) {
        int r = (c - F_EXP) / 2, b = l[125 + r], tg = b & 15;
        if ((c - F_EXP) % 2 == 0) { tg = wrap(tg > 6 ? 0 : tg, d, 0, 6); l[125 + r] = (u8)((b & 0xf0) | tg); }
        else if (tg && tg <= 6) l[125 + r] = (u8)(b ^ 0x10);
    } else if (c < F_CMODE) {
        struct lanes L; struct row R; g_lanes(l, &L); g_row(l, ext_payload_current(), &L, &R);
        int s = (c - F_GRID0) / 14, k = (c - F_GRID0) % 14; if (k >= R.n) return;
        u8 *pl = list_edit();
        u16 m = (u16)(pl[PL_STOMP + 2 * s] | pl[PL_STOMP + 2 * s + 1] << 8) ^ (u16)(1u << R.item[k]);
        pl[PL_STOMP + 2 * s] = (u8)m; pl[PL_STOMP + 2 * s + 1] = (u8)(m >> 8);
    } else { u8 *pl = list_edit(); pl[PL_STOMP + 6] = (u8)wrap(pl[PL_STOMP + 6] > 2 ? 0 : pl[PL_STOMP + 6], d, 0, 2); }
}
static void change_stomp2(int d) {
    int c = ed.cur; u8 *pl = list_edit();
    if (c < 2) {                                                               /* toggle -> momentary -> tap+hold */
        int sh = 2 * c, m = pl[PL_STOMP + 7] >> sh & 3; m = wrap(m > 2 ? 0 : m, d, 0, 2);
        pl[PL_STOMP + 7] = (u8)((pl[PL_STOMP + 7] & ~(3 << sh)) | m << sh); return;
    }
    if (c == 2) { int v = pl[PL_LONGT] ? pl[PL_LONGT] : 60; v = wrap(v / 10 * 10, d * 10, 20, 250); pl[PL_LONGT] = (u8)(v == 60 ? 0 : v); return; }
    const u8 *l = live(); struct lanes L; struct row R; g_lanes(l, &L); g_row(l, ext_payload_current(), &L, &R);
    int s = (c - 3) / 14, k = (c - 3) % 14; if (k >= R.n) return;
    u16 m = (u16)(pl[PL_LONG + 2 * s] | pl[PL_LONG + 2 * s + 1] << 8) ^ (u16)(1u << R.item[k]);
    pl[PL_LONG + 2 * s] = (u8)m; pl[PL_LONG + 2 * s + 1] = (u8)(m >> 8);
}
static void change_exp(int d) {
    int c = ed.cur, r = c / 9, e = c % 9 / 3, k = c % 3;
    u8 *pl = ext_payload_edit(FW_SCENE), *x = pl + PL_EXP + 12 * r + 4 * e;
    if (k == 0) {                                   /* new target; full range whenever the kind (param / router) changes */
        u8 t0 = x[0]; tgt_set(x, wrap(tgt_index(x), d, 0, NTGT - 1));
        if (!x[0]) x[2] = x[3] = 0; else if (x[0] != t0) { x[2] = 0; x[3] = (u8)(x[0] == 2 ? 100 : 127); }
        return;
    }
    if (!x[0]) return;
    int hi = x[0] == 2 ? 100 : 127, v = x[1 + k] + d; if (v < 0) v = 0; if (v > hi) v = hi;
    x[1 + k] = (u8)v;
}

/* cursor stops: grid cells beyond the row's item count are skipped */
static int field_ok(int c) {
    if (ed.page == P_CHAIN && !xslot_eval && c >= F_X1 && c < F_X1 + 8) return 0;   /* beta: extra slots not linked */
    if (ed.page == P_EXP) { const u8 *pl = ext_payload_current(); return c % 3 == 0 || (pl && pl[PL_EXP + 4 * (c / 3)]); }   /* min/max only with a target */
    int g0 = ed.page == P_BUTTONS ? F_GRID0 : ed.page == P_STOMP2 ? 3 : -1, g1 = ed.page == P_BUTTONS ? F_CMODE : NF_ST2;
    if (g0 < 0 || c < g0 || c >= g1) return 1;
    const u8 *l = live(); struct lanes L; struct row R; g_lanes(l, &L); g_row(l, ext_payload_current(), &L, &R);
    return (c - g0) % 14 < R.n;
}

static void init(void) {
    rt_init();
    if (ed.magic != 0x45444954u) { memset(&ed, 0, sizeof ed); ed.magic = 0x45444954u; }
}
int ui_edit_open(void) { init(); return ed.open && feat_on(FEAT_EDIT); }

static void close_editor(void) {
    ed.open = 0;
    for (int b = 0; b < 2; b++) for (int k = 0; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe;   /* stock page repaints */
}

/* knob 4 click = key 7 [HW inputmap]. Stock key state [STATIC FUN_4ea]: down u8 0x2000354c+k, pending-press u8 0x2000356c+k
   (set on the press edge, consumed by the main-loop event helpers FUN_8b4/952). FUN_4ea (via FUN_4a2) and FUN_8408 -> this
   handler run back to back in the audio IRQ (FUN_1b370), so clearing the pending flag here hides the click from the stock
   main-loop handlers; the release closes the editor. Veneer area full -> no separate keys hook. */
#define KEY_DOWN(k) (*(volatile u8 *)(0x2000354cu + (k)))
#define KEY_ARM(k)  (*(volatile u8 *)(0x2000356cu + (k)))
/* core7d input (owner 12-21, ui_map.md "Big knob"): open = knob 4 turn (unchanged); inside: big knob TURN (event k0, [HW] 12-22) =
   value, tilt UP/DOWN (keys 21/18) = cursor, tilt LEFT/RIGHT (keys 9/6) = page, PUSH (key 1) = close (on release, as the
   core7c knob-4 click). Their pending flags are cleared on every pass while open, so the stock page-0 key handler
   (FUN_240c: tilt DOWN/UP long = pages 8/9, push = block page) never acts. Knobs 2-4 (k3/k0/k2) and the knob-4 click go
   to the stock handler again (BPM etc.). */
#define K_PUSH  1
#define K_UP    21
#define K_DN    18
#define K_LEFT  9
#define K_RIGHT 6
int ed_take_key(int k) __attribute__((noinline));     /* global symbol = marker for the tests (big-knob map, core7d) */
int ed_take_key(int k) { int p = KEY_ARM(k) != 0; KEY_ARM(k) = 0; return p; }
/* page-0 encoder handler FUN_8e78, entered from move9.c hk_encx (pointer hook + XIP gate FEAT_EDIT) */
u32 hk_enc0(u32 a, u32 b, u32 c, u32 d) {
    init();
    if (!feat_on(FEAT_EDIT)) {                        /* USB flag off: stock encoder handling (editor closed if it was open) */
        if (ed.open) close_editor();
        return STOCK_ENC0(a, b, c, d);
    }
    if (!ed.open) {
        if (ENC_EV(2)) { ENC_EV(2) = 0; ed.open = 1; ed.cur = 0; ed.msg = 0; ed.hash = 0; ed.drawn = 0; ed.kdown = KEY_DOWN(K_PUSH) ? 2 : 0; return 0; }
        return STOCK_ENC0(a, b, c, d);
    }
    if (KEY_DOWN(K_PUSH)) { if (!ed.kdown) ed.kdown = 1; }      /* kdown 2 = held since opening: its release is ignored */
    else if (ed.kdown) { int cl = ed.kdown == 1; ed.kdown = 0; KEY_ARM(K_PUSH) = 0; if (cl) { close_editor(); return 0; } }
    KEY_ARM(K_PUSH) = 0;
    int up = ed_take_key(K_UP), dn = ed_take_key(K_DN), lf = ed_take_key(K_LEFT), rt = ed_take_key(K_RIGHT);
    u8 val = ENC_EV(0); ENC_EV(0) = 0;               /* big-knob TURN = event k0 [HW] 12-22 (raw +0x00; stock k0 = preset selector) */
    if (lf || rt) { ed.page = (u8)((ed.page + (rt ? 1 : NPAGES - 1)) % NPAGES); ed.cur = 0; ed.msg = 0; }
    else {
        int n = nfields();
        if (dn) do ed.cur = (u8)(ed.cur + 1 < n ? ed.cur + 1 : 0); while (!field_ok(ed.cur));
        if (up) do ed.cur = (u8)(ed.cur ? ed.cur - 1 : n - 1); while (!field_ok(ed.cur));
        if (val) {
            int dd = val == 2 ? 1 : -1; ed.msg = 0;
            if (ed.page == P_CHAIN) change_chain(dd); else if (ed.page == P_BUTTONS) change_buttons(dd);
            else if (ed.page == P_STOMP2) change_stomp2(dd); else change_exp(dd);
        }
    }
    if (ENC_EV(1) | ENC_EV(2) | ENC_EV(3)) return STOCK_ENC0(a, b, c, d);   /* small knobs: stock */
    return 0;
}

/* called from hk_render0 (ui.c) instead of the overlay while the editor is open. core7d: draws only the BACK buffer
   (1-buf), only the changed tiles, then requests the stock flip (render counter) -> a change appears at once; the stock
   sync copy (front -> back on the next idle frame) is mirrored into the per-buffer tile state. */
void ui_edit_render(int buf, int n, void (*render)(int, int)) {
    for (int k = 0; k < 6 * 128; k++) ELEM[k] = 0xffff;   /* all fields: a stable list -> the renderer stays idle (no stray flips) */
    render(buf, n);                                   /* stock bookkeeping; draws nothing (list empty) */
    u32 h = hash_state() | 1u; ed.nrender++;
    int bk = 1 - (buf & 1);
    if (!ed.drawn) { g_invalidate(&ed.have[0]); g_invalidate(&ed.have[1]); ed.hh[0] = ed.hh[1] = 0; ed.drawn = 1; }
    int sync = !G_FLIPCNT && G_SYNCF == 1;            /* stock copies front -> back after this frame unless we flip */
    if (h != ed.hh[bk] && !(sync && h == ed.hh[1 - bk])) {           /* front already current: let the stock copy do it */
        ed.hh[bk] = h;
        if (g_paint(draw, bk, &ed.have[bk], 1)) { ed.ndraw++; G_FLIPCNT++; g_prof.flips++; }
    }
    if (!G_FLIPCNT && G_SYNCF == 1) { ed.have[bk] = ed.have[1 - bk]; ed.hh[bk] = ed.hh[1 - bk]; }
    ed.hash = h;
}
