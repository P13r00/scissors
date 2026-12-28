/* M7 on-unit UI, part 1: status overlay on the play page (page 0, draw FUN_23196) [EMULATED tools/fw_screen.py].
   UI model [STATIC] (notes/ui_map.md): element list 0x20013488 (128 x 12 B {u16 x, y, type, id, w, h}), renderer
   FUN_103b6(buf, n) redraws only elements that differ from the previous frame's copy (0x20013a88 + k*0x600), so when our
   content changes both previous copies of our slots are invalidated (background rect + text redrawn on both buffers).
   Text = stock FUN_1087a(x, y, maxw, str, first_slot): one type-4 element per char (font glyph id = ch + 0x22a).
   Page 0 uses slots 0..78 and renders n = 0x78; the overlay uses slots OV_FIRST..127 and renders all 128.
   Line (<= 29 chars): "EXT?" (M4 extension stale: QuickTone overwrote the scene) · "STOMP" (M3 stomp mode) · "A|B" (M2
   routing on) · "X1 DLY" / "X2 RVB" (M6 extras, '!' = refused by the CPU budget) · "nn%CPU" (M6 weight meter). */
#include "fw.h"
#include "ext.h"
#include "stomp.h"
#include "xslot.h"
#include "ui_gfx.h"
#include "feat.h"

#define ELEM        ((volatile u16 *)0x20013488u)
#define PREV(b)     ((volatile u16 *)(0x20013a88u + (b) * 0x600u))
#define FW_TEXT     FWFN(0x1087a, void, (u32 x, u32 y, int maxw, const char *s, u32 slot))
#define FW_SCENE    ((*(u8 **)(0x20003688u + 0x18))[0x36])
#define OV_FIRST    96
#define OV_X        16      /* screen x of the line */
#define OV_Y        236     /* screen y (black band between the preset name and the scene buttons) */
#define OV_H        34      /* band height (screen y extent) */
#define OV_W        560     /* band width (screen x extent) */
extern struct stomp_state stomp __attribute__((weak));
extern struct ext_live ext __attribute__((weak));
u32 xslot_active(void) __attribute__((weak)); u32 xslot_over(void) __attribute__((weak));
u32 xslot_load(void) __attribute__((weak)); u32 xslot_budget(void) __attribute__((weak));
u32 xslot_spill_warn(void) __attribute__((weak));
extern void stock_hk_render0(void);
#define STOCK(f) ((u32)&f | 1u)

static struct { u32 magic, hash, chash, feat; char line[48]; u8 pop; } ui;   /* pop: xed7 stock sub-mode open */

static char *put(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
static char *num(char *p, u32 v) { char t[10]; int n = 0; do t[n++] = (char)('0' + v % 10); while (v /= 10); while (n) *p++ = t[--n]; return p; }

/* builds the status line into ui.line; "" = nothing to show (stock look) */
void ui_status_line(void) {               /* max 29 chars (FUN_1087a limit); most important first */
    char *p = ui.line;
    const u8 *lv = FW_LIVE_PTR;
    if (&ext && ext.magic && ext.state[FW_SCENE & 3] == EXT_STALE) p = put(p, "EXT? ");
    if (&stomp && stomp.magic == 0x53544d50u && stomp.active) p = put(p, "STOMP ");
    if (lv[132] & 0x10) p = put(p, "A|B ");
    if (xslot_active) {
        u32 a = xslot_active(), o = xslot_over();
        static const char *const TN[3] = { "", "DLY", "RVB" };
        const u8 *pl = ext_payload_current();
        for (int n = 0; n < 2; n++) {
            if (!((a | o) >> n & 1) || !pl) continue;
            u8 t = pl[n ? PL_X2 : PL_X1];
            p = put(p, "+"); p = put(p, t < 3 ? TN[t] : "?");
            p = put(p, (o >> n & 1) ? "! " : " ");
        }
        u32 w = xslot_spill_warn ? xslot_spill_warn() : 0;             /* F4: spill tail won't fit / was refused */
        if (w) {                                                         /* "SPILL!D" / "SPILL!R" / "SPILL!DR" */
            p = put(p, "SPILL!");
            if ((w | w >> 2) & 1) p = put(p, "D");
            if ((w | w >> 2) & 2) p = put(p, "R");
            p = put(p, " ");
        }
        if (a | o | w) { u32 b = xslot_budget(); p = num(p, b ? xslot_load() * 100 / b : 0); p = put(p, "%CPU"); }
    }
    while (p > ui.line && p[-1] == ' ') p--;
    if (p - ui.line > 29) p = ui.line + 29;
    *p = 0;
}

static u32 hash(const char *s) { u32 h = 2166136261u; while (*s) h = (h ^ (u8)*s++) * 16777619u; return h; }

/* Chain row on the play page (icons: slot 17+p at x 3+67p, y 388, 56x84 incl. label, bank A id off/on = base/base+1
   [EMULATED element dump]; background image slot 16 = 800x122 from y 358). Extra slots are shown as real blocks: the stock
   DLY/RVB icon (DLY 848/849, RVB 866/867) in slots XI_FIRST.., placed right after their anchor, and the row is re-spaced
   to fit 13-14 icons. Lane B: pink line in the band above the icons, legs into the gaps at split/merge, pink bars over
   lane-B icons (runs merged); red bar under a refused (over-budget) extra. Nothing active = no changes = stock pixels.
   On any layout change slots 16..28 are invalidated so stock repaints the background first (lower slots draw first). */
#define XI_FIRST 79
#define XL_FIRST 81     /* 12-27: XT1/XT2 labels (rect + 3 glyphs each) over the extra icons' stock label */
#define CR_FIRST 89
#define CR_LAST  95
static int cr_n;
static void cr_rect(int x, int y, int w, int h, u16 c) {
    if (CR_FIRST + cr_n > CR_LAST || w <= 0 || h <= 0) return;
    volatile u16 *e = ELEM + 6 * (CR_FIRST + cr_n++);
    e[0] = (u16)x; e[1] = (u16)y; e[2] = 3; e[3] = c; e[4] = (u16)h; e[5] = (u16)w;
}
static const u16 XICON[5] = { 848, 848, 866, 850, 860 };   /* stock icon (off) per extra type: table 0x28e70 by block id [STATIC] */
static int rx(const struct row *R, int k) { return R->n == 12 ? 3 + 67 * k : g_row_x(R, k, 3, 794, 56); }
static u32 chain_row(void) {                       /* edits the row slots, returns a content hash */
    const u8 *lv = FW_LIVE_PTR, *pl = ext_payload_current(); struct lanes L; struct row R;
    g_lanes(lv, &L); g_row(lv, pl, &L, &R);
    for (int k = XI_FIRST; k <= CR_LAST; k++) ELEM[6 * k] = 0xffff, ELEM[6 * k + 1] = 0xffff, ELEM[6 * k + 2] = 0xffff, ELEM[6 * k + 3] = 0xffff;
    cr_n = 0;
    for (int k = 0; k < R.n; k++) {
        int x = rx(&R, k), it = R.item[k];
        if (it < 12) { volatile u16 *e = ELEM + 6 * (17 + R.pos[k]); if (e[1] == 388) e[0] = (u16)x; }
        else {
            int n = it - 12, t = g_extra_type(pl, n);
            volatile u16 *e = ELEM + 6 * (XI_FIRST + n);
            e[0] = (u16)x; e[1] = 388; e[2] = 0; e[3] = (u16)(XICON[t] + (R.on[k] ? 1 : 0)); e[4] = 0xffff; e[5] = 0xffff;
            g_xt_label(XL_FIRST + 4 * n, XL_FIRST + 4 * n + 1, x, 446, 56, 26, n, FONT_S, 447);
            if (xslot_over && (xslot_over() >> n & 1)) cr_rect(x + 4, 474, 48, 5, C_BAD);
        }
    }
    if (L.active && R.first_b >= 0) {
        int x0 = rx(&R, R.first_b) - 4, x1 = rx(&R, R.last_b) + 58;
        if (x0 < 0) x0 = 0;
        if (x1 > 797) x1 = 797;
        cr_rect(x0, 366, x1 - x0 + 3, 3, C_LANEB);
        cr_rect(x0, 366, 3, 48, C_LANEB); cr_rect(x1, 366, 3, 48, C_LANEB);
        for (int k = 0; k < R.n; k++) if (R.on_b[k]) {
            int q = k; while (q + 1 < R.n && R.on_b[q + 1]) q++;
            cr_rect(rx(&R, k), 377, rx(&R, q) + 56 - rx(&R, k), 6, C_LANEB); k = q;
        }
    }
    u32 h = 2166136261u;
    for (int k = 0; k < 6 * (CR_LAST + 1 - XI_FIRST); k++) h = (h ^ ELEM[6 * XI_FIRST + k]) * 16777619u;
    for (int k = 17; k <= 28; k++) h = (h ^ ELEM[6 * k]) * 16777619u;
    return h;
}

/* call site 0x232a2: FUN_103b6(buf, 0x78) at the end of the page-0 draw */
int ui_edit_open(void) __attribute__((weak));
void ui_edit_render(int buf, int n, void (*render)(int, int)) __attribute__((weak));

u32 ui_dbg_f, ui_dbg_ch;                 /* 12-22 HW diag: flag-change / chain-row invalidations */
void ui_home_prepare(int) __attribute__((weak)); void ui_home_after(int) __attribute__((weak));
void hk_render0(int buf, int n) {
    rt_init(); feat_boot();
    if (ui.magic != 0x55494f56u) { memset(&ui, 0, sizeof ui); ui.magic = 0x55494f56u; }
    u32 f = g_feat & (FEAT_UI | FEAT_EDIT | FEAT_HOME | FEAT_THEME);
    if (f != ui.feat) {                     /* USB flags changed: drop our elements, stock page repaints completely */
        for (int k = 79; k < 128; k++) ELEM[6 * k] = 0xffff, ELEM[6 * k + 2] = 0xffff, ELEM[6 * k + 3] = 0xffff;
        for (int b = 0; b < 2; b++) for (int k = 0; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe;
        ui.hash = 0; ui.chash = 0; ui.feat = f; ui_dbg_f++;
    }
    int ed_open = ui_edit_open && ui_edit_open();
    if (!(f & FEAT_UI) && !ed_open) {       /* flag off: stock draw */
        ((void (*)(int, int))STOCK(stock_hk_render0))(buf, n); return;
    }
    if (ed_open) {                 /* M7 part 2: chain editor owns the screen */
        ui_edit_render(buf, n > 128 ? n : 128, (void (*)(int, int))STOCK(stock_hk_render0)); ui.hash = 0; return;
    }
    int home = ui_home_prepare && (f & FEAT_HOME);                      /* themed main page (ui_home.c) replaces the status line */
    /* xed7 (owner 12-28): stock knob-click menu open (page-0 sub-mode G18[6] != 0, FUN_240c): its elements use our overlay
       slots -> the stock page is drawn untouched while it is open; full repaint of both buffers when it opens and closes */
    if ((*(u8 **)(0x20003688u + 0x18))[6]) {
        if (!ui.pop) { ui.pop = 1; for (int k = 79; k < 128; k++) ELEM[6 * k] = 0xffff, ELEM[6 * k + 2] = 0xffff, ELEM[6 * k + 3] = 0xffff;
                       for (int b = 0; b < 2; b++) for (int k = 0; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe; }
        if (home) ui_home_prepare(buf);                                    /* only notes the sub-mode (no drawing) */
        ((void (*)(int, int))STOCK(stock_hk_render0))(buf, n); return;
    }
    if (ui.pop) { ui.pop = 0; ui.hash = 0; ui.chash = 0; for (int b = 0; b < 2; b++) for (int k = 0; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe; }
    if (home) ui.line[0] = 0; else ui_status_line();
    u32 h = hash(ui.line) ^ (ui.line[0] ? 1u : 0u);
    for (int k = OV_FIRST; k < 128; k++) ELEM[6 * k] = 0xffff, ELEM[6 * k + 2] = 0xffff, ELEM[6 * k + 3] = 0xffff;
    /* band: always drawn while the overlay is in use (clears old text); type 3 = rect, w = y extent, h = x extent,
       id = colour (RGB565 black) */
    if (!home && (ui.line[0] || ui.hash != h)) {
        volatile u16 *e = ELEM + 6 * OV_FIRST;
        e[0] = OV_X - 8; e[1] = OV_Y; e[2] = 3; e[3] = 0; e[4] = OV_H; e[5] = OV_W;
    }
    if (ui.line[0]) FW_TEXT(OV_X, OV_Y + 2, OV_W - 16, ui.line, OV_FIRST + 1);
    u32 ch = chain_row();
    if (ch != ui.chash) {                     /* lanes changed: background + icons + our rects repaint on both buffers */
        for (int b = 0; b < 2; b++) for (int k = 16; k <= 28; k++) PREV(b)[6 * k + 3] = 0xfffe;
        for (int b = 0; b < 2; b++) for (int k = XI_FIRST; k <= CR_LAST; k++) PREV(b)[6 * k + 3] = 0xfffe;
        ui.chash = ch; ui_dbg_ch++;
    }
    if (home) ui_home_prepare(buf);
    if (h != ui.hash) {                       /* content changed: force a redraw of our slots on both buffers */
        for (int b = 0; b < 2; b++) for (int k = OV_FIRST; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe;
        ui.hash = h;
    }
    ((void (*)(int, int))STOCK(stock_hk_render0))(buf, n > 128 ? n : 128);
    if (home) ui_home_after(buf);
}
