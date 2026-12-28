/* M7 themed main page (Red Wedge "A · Ink", owner 2026-12-18): replaces the stock play-page area above the chain row
   (y 0..357) with a direct framebuffer drawing; the stock chain row (icons, slot 16..28), the lane overlay (ui.c) and
   any stock popup elements keep being drawn by the stock renderer on top. Data is read from the stock page's own
   element list each frame (so it follows every stock rule) [EMULATED element dump, notes/ui_map.md]:
     slots 35.. type 4 y 122 = preset name glyphs (font base 269, id 0xffff = space); 8..10 = BPM digits (base 554);
     11 = scene image 384 + scene; G18[1] = preset index -> bank n/4+1, letter A + n%4 (stock digit images 890+, 884+).
   Hidden stock slots: 0 (bg), 2 (body rect), 3..5 (number), 7..11 (BPM box/digits, scene buttons), 35..47 (name),
   64/78 (header bar). Kept and moved: 6 (lock), 12 (star = edit marker). Redraw when the content hash changes or the
   stock renderer was reset (copy of slot 16 differs = page entry / editor closed / chain-row invalidation). */
#include "fw.h"
#include "ui_gfx.h"
#include "stomp.h"
#include "ext.h"
/* run time: FEAT_HOME (USB flag, checked in ui.c hk_render0) */

#define ELEM        ((volatile u16 *)0x20013488u)
#define PREV(b)     ((volatile u16 *)(0x20013a88u + (b) * 0x600u))
#define HOME_BG     0x0000u     /* pure black: stock icons, chain row image and lock/star have black boxes */
#define G18         (*(u8 **)(0x20003688u + 0x18))
extern struct stomp_state stomp __attribute__((weak));

static const char *const ACT[15] = { "NONE", "TAP", "CMP", "GATE", "EFX", "EQ", "S/R", "MOD", "DLY", "RVB", "SCENE+",
                                     "MODE", "WAH", "SCENE+", "SCENE-" };
static const char *const EXPT[7] = { "NONE", "WAH", "EFX", "AMP", "MOD", "DLY", "RVB" };
static const u8 HIDE[] = { 0, 2, 3, 4, 5, 7, 8, 9, 10, 11, 64, 78 };

static struct { u32 magic, hash; char name[20]; char bpm[4]; u8 scene, preset, pad[2]; u32 hh[2]; struct g_have have[2]; u8 pop; } hm;   /* pop: xed7 stock sub-mode shown */   /* hh/have: per framebuffer (core7d) */

static char up(char c) { return c >= 'a' && c <= 'z' ? (char)(c - 32) : c; }
static void collect(void) {
    int n = 0;
    for (int k = 32; k < 64 && n < 19; k++) {
        volatile u16 *e = ELEM + 6 * k;
        if (e[2] != 4 || e[1] != 122) continue;
        hm.name[n++] = e[3] == 0xffff ? ' ' : up((char)(e[3] - 269));
    }
    while (n && hm.name[n - 1] == ' ') n--;
    hm.name[n] = 0;
    n = 0;
    for (int k = 8; k <= 10; k++) { volatile u16 *e = ELEM + 6 * k; if (e[2] == 4 && e[3] != 0xffff) hm.bpm[n++] = (char)(e[3] - 554); }
    hm.bpm[n] = 0;
    /* 2026-12-27 [HW xcost1]: the scene came from element slot 11 (image 384 + scene), but HIDE overwrites that slot with 0xffff
       every frame and the stock UI does not rewrite it on a scene change -> hm.scene fell back to 0, the display never showed
       the new scene. Read the firmware's scene state instead (G18[0x36], 0..2: same source as ui.c FW_SCENE / ext.c). */
    hm.scene = G18[0x36] & 3; if (hm.scene > 2) hm.scene = 0;
    hm.preset = G18[1] & 0x7f;
}

static void tab(int x, int y, int w, int h, int sk, u16 fill, u16 line, int buf) {   /* outline variant leaves the inside as is */     /* parallelogram, skew sk px */
    for (int j = 0; j < h; j++) {
        int xo = x + sk - (sk * j) / h;
        if (fill != 0xffffu) g_rect(xo, y + j, w - sk, 1, fill, buf);
        else if (j < 3 || j >= h - 3) g_rect(xo, y + j, w - sk, 1, line, buf);
        else { g_rect(xo, y + j, 3, 1, line, buf); g_rect(xo + w - sk - 3, y + j, 3, 1, line, buf); }
    }
}

static int text_r(int xr, int y, int font, const char *s, u16 fg, u16 bg, int buf) { return g_text(xr - g_width(font, s), y, font, s, fg, bg, buf); }

/* y = top of the glyph box (stock fonts) */
struct lay { s16 num, rule, name, name2, bpml, bpm, lab, val, scn; };
static const struct lay LS = { 10, 62, 84, 92, 10, 32, 196, 218, 202 };
static void draw(int buf) {
    const u8 *l = FW_LIVE_PTR; char t[8];
    const struct lay *L = &LS;
    g_rect(0, 0, 800, 358, HOME_BG, buf);
    t[0] = (char)('0' + (hm.preset / 4 + 1) / 10); t[1] = (char)('0' + (hm.preset / 4 + 1) % 10); t[2] = (char)('A' + hm.preset % 4); t[3] = 0;
    g_text(24, L->num, FONT_NUM, t, C_RED, HOME_BG, buf);
    g_rect(24, L->rule, 60, 5, C_RED, buf);
    if (ext_stale_current()) g_chip(200, 14, 150, 30, "EXT STALE", C_WARN, C_BLACK, buf);   /* M4 tail stale (QuickTone) */
    int big = g_width(FONT_BIG, hm.name) <= 752;
    g_text(22, big ? L->name : L->name2, big ? FONT_BIG : FONT_NUM, hm.name, C_TEXT, HOME_BG, buf);
    text_r(776, L->bpml, FONT_LAB, "BPM", C_DIM, HOME_BG, buf);
    text_r(776, L->bpm, FONT_NUM, hm.bpm, C_TEXT, HOME_BG, buf);
    /* info line: CTRL / EXP / ROUTING / STOMP */
    int v = l[122] & 0x1f, xt = l[125] & 15, rt = (l[132] & 0x10) != 0;
    int st = &stomp && stomp.magic == 0x53544d50u && stomp.active;
    const char *lab[4] = { "CTRL", "EXP", "ROUTING", "STOMP" };
    const char *val[4] = { v < 15 ? ACT[v] : "?", xt <= 6 ? EXPT[xt] : "NONE", rt ? "A|B" : "OFF", st ? "ON" : "OFF" };
    u16 col[4] = { C_TEXT, C_TEXT, rt ? C_RED : C_DIM, st ? C_RED : C_DIM };
    for (int i = 0; i < 4; i++) {
        int x = 24 + i * 124;
        g_text(x, L->lab, FONT_LAB, lab[i], C_DIM, HOME_BG, buf);
        g_text(x, L->val, FONT_VAL, val[i], col[i], HOME_BG, buf);
    }
    for (int i = 0; i < 3; i++) {                                       /* scenes */
        int x = 528 + i * 86, act = i == hm.scene;
        tab(x, 196, 80, 60, 14, act ? C_RED : 0xffffu, C_LINE, buf);
        t[0] = (char)('1' + i); t[1] = 0;
        int w = g_width(FONT_NUM, t);
        g_text(x + 7 + (66 - w) / 2, L->scn, FONT_NUM, t, act ? C_TEXT : C_DIM, act ? C_RED : HOME_BG, buf);
    }
    g_rect(24, 290, 752, 2, C_LINE, buf);
}

static u32 hash(void) {
    const u8 *l = FW_LIVE_PTR; u32 h = 2166136261u;
    for (const char *p = hm.name; *p; p++) h = (h ^ (u8)*p) * 16777619u;
    for (const char *p = hm.bpm; *p; p++) h = (h ^ (u8)*p) * 16777619u;
    h = (h ^ hm.scene) * 16777619u; h = (h ^ hm.preset) * 16777619u;
    h = (h ^ l[122]) * 16777619u; h = (h ^ l[125]) * 16777619u; h = (h ^ (l[132] & 0x10)) * 16777619u;
    h = (h ^ (u32)(&stomp && stomp.magic == 0x53544d50u && stomp.active)) * 16777619u;
    h = (h ^ (u32)ext_stale_current() << 1) * 16777619u;
    h = (h ^ (g_feat & FEAT_THEME)) * 16777619u;
    return h | 1u;                                                      /* 0 = nothing painted */
}

/* called by hk_render0 after the stock page draw filled the list, before the stock render. core7d: paints only the BACK
   buffer (1-buf, the one the stock renderer draws into), only the changed tiles; then makes the renderer run (kept stock
   elements repaint on top) so the stock code flips -> the change appears at once. The stock sync (front -> back copy on
   the next idle frame) is mirrored in ui_home_after. Old: both buffers incl. the shown one, full area = visible paint. */
/* 12-22 HW diag (read-only, dev.py homedbg): why does home repaint all 210 tiles every frame on the unit? */
struct hdbg { u32 magic, calls, mis, hchg, paints, fchg, chchg, last_i; u16 prevv, elemv; u32 h, hh, nmis_i[6]; } hdbg;
void ui_home_prepare(int buf) {
    if (hdbg.magic != 0x48444247u) { memset(&hdbg, 0, sizeof hdbg); hdbg.magic = 0x48444247u; }
    hdbg.calls++;
    if (hm.magic != 0x484f4d45u) { memset(&hm, 0, sizeof hm); hm.magic = 0x484f4d45u; }
    /* xed7 (owner 12-28): the stock knob-click menus (page-0 sub-mode G18[6]: 1 = knob-1 click, 2 = knob-2 click (BPM / tap),
       3 = knob-3 click [STATIC FUN_240c]; FUN_23196 draws them instead of the name) were invisible under this page. While a
       sub-mode is open the stock page is shown untouched (all stock slots repainted once); when it closes, home repaints. */
    if (G18[6]) {
        if (!hm.pop) { hm.pop = 1; for (int b = 0; b < 2; b++) for (int k = 0; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe; }
        return;
    }
    if (hm.pop) { hm.pop = 0; for (int b = 0; b < 2; b++) { g_invalidate(&hm.have[b]); hm.hh[b] = 0; for (int k = 0; k < 128; k++) PREV(b)[6 * k + 3] = 0xfffe; } }
    collect();
    for (unsigned i = 0; i < sizeof HIDE; i++) { volatile u16 *e = ELEM + 6 * HIDE[i]; e[0] = e[1] = e[2] = e[3] = 0xffff; }
    for (int k = 32; k < 64; k++) { volatile u16 *e = ELEM + 6 * k; if (e[1] == 122 && e[2] == 4) e[0] = e[1] = e[2] = e[3] = 0xffff; }
    ELEM[6 * 6] = 116; ELEM[6 * 6 + 1] = 14;                            /* lock next to the number */
    ELEM[6 * 12] = 160; ELEM[6 * 12 + 1] = 18;                          /* star (edit marker) */
    int bk = 1 - (buf & 1);
    int mis = 0; for (int i = 0; i < 6; i++) if (PREV(bk)[6 * 16 + i] != ELEM[6 * 16 + i]) {
        if (!mis) { hdbg.last_i = (u32)i; hdbg.prevv = PREV(bk)[6 * 16 + i]; hdbg.elemv = ELEM[6 * 16 + i]; hdbg.nmis_i[i]++; }
        mis = 1;
    }
    hdbg.mis += mis;
    if (mis) { g_invalidate(&hm.have[bk]); hm.hh[bk] = 0; }            /* stock copy reset (page entry, editor closed, ...) */
    u32 h = hash(); hm.hash = h;
    if (h == hm.hh[bk]) return;
    if (!mis) { hdbg.hchg++; hdbg.h = h; hdbg.hh = hm.hh[bk]; }
    hm.hh[bk] = h;
    if (!g_paint(draw, bk, &hm.have[bk], 0)) return;
    hdbg.paints++;
    PREV(bk)[6 * 6 + 3] = 0xfffe; PREV(bk)[6 * 12 + 3] = 0xfffe;       /* kept stock elements repaint on top */
    for (int k = 48; k < 78; k++) PREV(bk)[6 * k + 3] = 0xfffe;
    PREV(1 - bk)[6 * 6 + 3] = 0xfffe;                                   /* list != front copy -> renderer runs + flips */
    g_prof.flips++;
}
/* after the stock render: no flip pending + sync flag -> stock copies FB buf -> 1-buf: the back now shows what the front does */
void ui_home_after(int buf) {
    if (hm.magic != 0x484f4d45u || hm.pop || G_FLIPCNT || G_SYNCF != 1) return;
    buf &= 1; hm.have[1 - buf] = hm.have[buf]; hm.hh[1 - buf] = hm.hh[buf];
}
