/* M7 shared drawing helpers. Text: stock font glyphs (bank C, flash 0x604c0000, RLE format notes/ui_map.md) decoded here
   and tinted: each palette entry's brightness (the glyph is light-on-black anti-aliased) blends fg over bg. Pixels go
   straight into framebuffer buf (0x80000000 + buf*0xbb800, column-major x*0x3c0 + y*2) [STATIC ui_map.md]. */
#include "ui_gfx.h"
#define FONT_TAB  0x801b0000u           /* bank C table (runtime copy): {?, advance, offset} x 12 B */
#define FONT_BASE 0x604c0000u
#define FB(b)     ((u16 *)(0x80000000u + (u32)(b) * 0xbb800u))

const char *const BLK_NAME[12] = { "WAH", "CMP", "EFX", "AMP", "EQ", "GATE", "MOD", "DLY", "RVB", "IR", "S/R", "VOL" };
const char *const BLK_SHORT[12] = { "WAH", "CMP", "EFX", "AMP", "EQ", "GTE", "MOD", "DLY", "RVB", "IR", "S/R", "VOL" };
/* close to the stock icon colours where the play page shows them (GATE green, EFX orange, AMP red, IR blue, EQ white) */
const u16 PAL_STD[PAL_N] = PAL_STD_INIT, PAL_RW[PAL_N] = PAL_RW_INIT;
const u16 BLK_COL[12] = { 0xf59b, 0x6e7f, 0xfc60, 0xf8c3, 0xffff, 0xa7e6, 0x6fd4, 0x4e1f, 0xb4bf, 0x3d1f, 0xbdf7, 0xff96 };   /* both themes (owner: Red Wedge base, coloured blocks) */

/* ---- core7d: draw modes (direct / record / clipped), own fill ---- */
enum { G_DIRECT, G_REC, G_CLIP };
static struct { u32 mode; u32 h[G_NT]; u32 dirty[G_NTX]; } gs;
struct g_prof g_prof;
#define FNV(h, v) (((h) ^ (u32)(v)) * 16777619u)
/* 12-22 [HW]: the flash gap (XIP) and SDRAM are uncached (MPU, firmware.md I2) -> a full home paint from XIP took 0.4-1.2 s.
   The hot drawing path lives in ITCM (blob, section .itcm.gfx); callers in XIP reach it through linker long-branch stubs. */
#define HOT __attribute__((section(".itcm.gfx")))
HOT static int clamp(int *x, int *y, int *w, int *h) {
    if (*x < 0) { *w += *x; *x = 0; }
    if (*y < 0) { *h += *y; *y = 0; }
    if (*x + *w > 800) *w = 800 - *x;
    if (*y + *h > 480) *h = 480 - *y;
    return *w > 0 && *h > 0;
}
HOT static void rec(int x, int y, int w, int h, u32 oh) {      /* op hash into every tile its box covers (order-sensitive) */
    if (!clamp(&x, &y, &w, &h)) return;
    oh = FNV(FNV(FNV(FNV(oh, x), y), w), h);
    for (int tx = x >> 7; tx <= (x + w - 1) >> 7; tx++)
        for (int ty = y >> 4; ty <= (y + h - 1) >> 4; ty++) { u32 *p = &gs.h[tx * G_NTY + ty]; *p = FNV(*p, oh); }
}
HOT static int any_dirty(int x, int y, int w, int h) {
    if (gs.mode != G_CLIP) return 1;
    if (!clamp(&x, &y, &w, &h)) return 0;
    u32 rows = (0xffffffffu >> (31 - ((y + h - 1) >> 4))) & (0xffffffffu << (y >> 4));
    for (int tx = x >> 7; tx <= (x + w - 1) >> 7; tx++) if (gs.dirty[tx] & rows) return 1;
    return 0;
}
HOT static void fill(int x, int y, int w, int h, u16 c, int buf) {   /* clamped box; column-major FB, 32-bit stores */
    u32 c2 = c | (u32)c << 16;
    u16 *col = FB(buf) + x * 0x1e0 + y;
    for (; w > 0; w--, col += 0x1e0) {
        u16 *p = col; int n = h;
        if ((u32)p & 2) { *p++ = c; n--; }
        u32 *q = (u32 *)p;
        for (; n >= 8; n -= 8, q += 4) { q[0] = c2; q[1] = c2; q[2] = c2; q[3] = c2; }
        for (; n >= 2; n -= 2) *q++ = c2;
        if (n) *(u16 *)q = c;
    }
}
HOT void g_rect(int x, int y, int w, int h, u16 c, int buf) {
    if (gs.mode == G_REC) { rec(x, y, w, h, FNV(FNV(2166136261u, 1), c)); return; }
    if (!clamp(&x, &y, &w, &h)) return;
    if (gs.mode != G_CLIP) { fill(x, y, w, h, c, buf); return; }
    for (int tx = x >> 7; tx <= (x + w - 1) >> 7; tx++) {         /* clipped: runs of dirty tile rows per tile column */
        u32 m = gs.dirty[tx]; if (!m) continue;
        int cx0 = x > tx << 7 ? x : tx << 7, cx1 = x + w < (tx + 1) << 7 ? x + w : (tx + 1) << 7;
        int ty = y >> 4, ty1 = (y + h - 1) >> 4;
        while (ty <= ty1) {
            if (!(m >> ty & 1)) { ty++; continue; }
            int r0 = ty; while (ty <= ty1 && (m >> ty & 1)) ty++;
            int y0 = y > r0 << 4 ? y : r0 << 4, y1 = y + h < ty << 4 ? y + h : ty << 4;
            fill(cx0, y0, cx1 - cx0, y1 - y0, c, buf);
        }
    }
}
HOT int g_paint(void (*draw)(int), int buf, struct g_have *have, int prof) {
    volatile u32 *cyc = (volatile u32 *)0xE0001004u; u32 c0 = *cyc;
    for (int t = 0; t < G_NT; t++) gs.h[t] = 2166136261u;
    gs.mode = G_REC; draw(buf);
    int n = 0;
    for (int tx = 0; tx < G_NTX; tx++) gs.dirty[tx] = 0;
    for (int t = 0; t < G_NT; t++) if (gs.h[t] != have->t[t]) { gs.dirty[t / G_NTY] |= 1u << (t % G_NTY); have->t[t] = gs.h[t]; n++; }
    if (n) { gs.mode = G_CLIP; draw(buf); }
    gs.mode = G_DIRECT;
    if (n) {
        u32 d = *cyc - c0; prof &= 1;
        if (g_prof.magic != 0x50524f46u) { memset(&g_prof, 0, sizeof g_prof); g_prof.magic = 0x50524f46u; }
        g_prof.last[prof] = d; if (d > g_prof.max[prof]) g_prof.max[prof] = d; g_prof.n[prof]++; g_prof.tiles[prof] = (u32)n;
    }
    return n;
}
void g_frame(int x, int y, int w, int h, int t, u16 c, int buf) {
    g_rect(x, y, w, t, c, buf); g_rect(x, y + h - t, w, t, c, buf); g_rect(x, y, t, h, c, buf); g_rect(x + w - t, y, t, h, c, buf);
}

HOT static u32 rd16(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
HOT static u32 rd32(const u8 *p) { return rd16(p) | rd16(p + 2) << 16; }
HOT int g_font(int font) {                                  /* semantic font -> stock font (owner 2026-12-18: stock fonts only) */
    static const int FB[4] = { FONT_XL, FONT_ML, FONT_M, FONT_S };
    return font < FONT_BIG ? font : FB[(font - FONT_BIG) & 3];
}
HOT static const u8 *gimg(int font, char c, int *advance) {   /* glyph image + advance; 0 = no glyph */
    if (c == ' ') { *advance = font == FONT_XL ? 18 : font == FONT_S ? 7 : 12; return 0; }
    u32 id = (u32)((u8)c + font);
    *advance = (int)*(const u32 *)(FONT_TAB + id * 12 + 4) + (font == FONT_S ? 1 : 2);
    return (const u8 *)(FONT_BASE + *(const u32 *)(FONT_TAB + id * 12 + 8));
}
HOT static int adv(int font, char c) { int a; gimg(font, c, &a); return a; }
HOT int g_width(int font, const char *s) { int w = 0; font = g_font(font); for (; *s; s++) w += adv(font, *s); return w; }

HOT static u16 blend(u16 fg, u16 bg, u32 a) {          /* a 0..64 */
    u32 r = ((bg >> 11) * (64 - a) + (fg >> 11) * a) >> 6, g = (((bg >> 5) & 63) * (64 - a) + ((fg >> 5) & 63) * a) >> 6,
        b = ((bg & 31) * (64 - a) + (fg & 31) * a) >> 6;
    return (u16)(r << 11 | g << 5 | b);
}
HOT static u32 bright(u32 c) { u32 r = (c >> 11) * 2, g = (c >> 5) & 63, b = (c & 31) * 2; u32 m = r > g ? r : g; return m > b ? m : b; }

#define GC_N 64
static struct gc { const u8 *g; u16 fg, bg; u8 a[64]; u16 col[64]; } gcache[GC_N];   /* direct-mapped; .bss zero = empty */
/* core7d: palette -> final colour once per glyph (col[], 0 alpha = transparent), then runs are written without per-pixel
   maths; transparent runs skipped arithmetically; clip mode writes only inside dirty tiles. */
HOT __attribute__((optimize("O2"))) static void glyph(int x0, int y0, const u8 *g, u16 fg, u16 bg, int buf) {
    u32 mode = rd16(g), ni = rd16(g + 2), no = rd16(g + 4), np = rd16(g + 6), nw = rd32(g + 8);
    if (!ni || !no || ni > 160 || no > 160 || np > 64 || mode == 0) return;   /* fonts are RLE [STATIC bank C] */
    if (!any_dirty(x0, y0, (int)no, (int)ni)) return;
    const u8 *d = g + 12 + 2 * np; u16 *fb = FB(buf);
    u32 mask = (1u << mode) - 1;
    struct gc *ce = &gcache[((u32)g >> 2 ^ fg ^ (u32)bg << 3) & (GC_N - 1)];
    if (ce->g != g || ce->fg != fg || ce->bg != bg) {             /* palette -> colours, once per (glyph, fg, bg) */
        u32 peak = 1, i0 = rd16(d) & mask; u8 a[64];
        u32 b0 = i0 < np ? bright(rd16(g + 12 + 2 * i0)) : 0;   /* glyph box colour = first pixel (62 px font: dark box) */
        for (u32 i = 0; i < np; i++) { u32 v = bright(rd16(g + 12 + 2 * i)); v = v > b0 ? v - b0 : 0; a[i] = (u8)v; if (v > peak) peak = v; }
        for (u32 i = 0; i < np; i++) { u32 al = a[i] * 64 / peak; ce->col[i] = al ? blend(fg, bg, al) : 0; ce->a[i] = (u8)al; }
        ce->g = g; ce->fg = fg; ce->bg = bg;
    }
    u16 col[64]; u8 opq[64]; u32 dm[G_NTX];                   /* locals (stack): blob RAM is uncached SDRAM on the unit */
    for (u32 i = 0; i < np; i++) { col[i] = ce->col[i]; opq[i] = ce->a[i]; }
    int clip = gs.mode == G_CLIP;
    for (int i = 0; i < G_NTX; i++) dm[i] = clip ? gs.dirty[i] : 0xffffffffu;
    u32 xi = 0, yi = 0;
    for (u32 k = 0; k < nw && xi < no; k++) {
        u32 w = rd16(d + 2 * k), idx = w & mask, run = (w >> mode) + 1;
        if (idx >= np || !opq[idx]) {                        /* transparent */
            yi += run; while (yi >= ni && xi < no) { yi -= ni; xi++; }
            continue;
        }
        u16 c = col[idx];
        while (run && xi < no) {
            u32 n = ni - yi; if (n > run) n = run;
            int x = x0 + (int)xi, ys = y0 + (int)yi, ye = ys + (int)n;
            if (ys < 0) ys = 0;
            if (ye > 480) ye = 480;
            if ((u32)x < 800u && ys < ye) {
                u16 *p = fb + x * 0x1e0 + ys, *pe = fb + x * 0x1e0 + ye;
                u32 rows = (0xffffffffu >> (31 - ((ye - 1) >> 4))) & (0xffffffffu << (ys >> 4)), m = dm[x >> 7] & rows;
                if (m == rows) while (p < pe) *p++ = c;                 /* whole segment inside dirty tiles (or direct) */
                else if (m) for (int y = ys; y < ye; y++, p++) if (m >> (y >> 4) & 1) *p = c;
            }
            run -= n; yi += n; if (yi >= ni) { yi = 0; xi++; }
        }
    }
}
HOT int g_text(int x, int y, int font, const char *s, u16 fg, u16 bg, int buf) {
    font = g_font(font);
    if (gs.mode == G_REC) {                          /* box from the glyph headers (pixels may pass the advance) */
        int x1 = x, h = 0, xs = x; u32 oh = FNV(FNV(FNV(FNV(2166136261u, 2), font), fg), bg);
        for (; *s; s++) {
            int a; const u8 *g = gimg(font, *s, &a); oh = FNV(oh, (u8)*s);
            if (g) { int no = (int)rd16(g + 4), ni = (int)rd16(g + 2); if (x + no > x1) x1 = x + no; if (ni > h) h = ni; }
            x += a; if (x > x1) x1 = x;
        }
        rec(xs, y, x1 - xs, h, oh);
        return x;
    }
    for (; *s; s++) { int a; const u8 *g = gimg(font, *s, &a); if (g) glyph(x, y, g, fg, bg, buf); x += a; }
    return x;
}
int g_chip(int x, int y, int w, int h, const char *s, u16 fill, u16 fg, int buf) {
    g_rect(x, y, w, h, fill, buf);
    int tw = g_width(FONT_S, s);
    return g_text(x + (w - tw) / 2, y + (h - 21) / 2, FONT_S, s, fg, fill, buf);
}

void g_lanes(const u8 *l, struct lanes *L) {
    u32 mask = l[131] | ((l[132] & 0xfu) << 8);
    int S = l[133] & 0xf, M = l[133] >> 4, pos[12], fb = -1, lb = -1, p;
    for (p = 0; p < 12; p++) { pos[p] = -1; L->on_b[p] = 0; }
    for (p = 0; p < 12; p++) { L->order[p] = l[94 + p]; if (l[94 + p] < 12) pos[l[94 + p]] = p; }
    L->active = (l[132] & 0x10) != 0; L->sp = L->mp = -1;
    if (!L->active) return;
    for (p = 0; p < 12; p++) if (L->order[p] < 12 && (mask >> L->order[p]) & 1) { if (fb < 0) fb = p; lb = p; }
    L->sp = (s8)((S < 12 && pos[S] >= 0) ? pos[S] : fb);
    L->mp = (s8)((M < 12 && pos[M] >= 0) ? pos[M] : lb);
    if (L->sp >= 0 && (L->mp < 0 || L->mp < L->sp)) L->mp = 11;
    for (p = 0; p < 12; p++)
        L->on_b[p] = L->sp >= 0 && p >= L->sp && p <= L->mp && L->order[p] < 12 && ((mask >> L->order[p]) & 1);
}

static const char *const DLYN[9] = { "ANA-DLY", "ANA-DLY", "DIGI-DLY", "MOD-DLY", "TAPEECHO", "REVERSE", "PAN-DLY", "DUOTIME", "PHI-DLY" };
static const char *const RVBN[14] = { "ROOM", "ROOM", "HALL", "PLATE", "SPRING", "SHIMMER", "DAMP", "ANA-DLY", "DIGI-DLY",
                                      "MOD-DLY", "TAPEECHO", "REVERSE", "PAN-DLY", "PHI-DLY" };
/* The firmware's own display lists (SDRAM, filled at boot) [STATIC tools/fw_blocklists.py]: 6-B records {name idx, ..} at
   0x80186450, list order WAH 5, EFX 36, AMP 64, MOD 36, DLY 9, RVB 14; names 10 B each at 0x80186828. */
#define BL_REC  0x80186450u
#define BL_NAME 0x80186828u
static const u8 BL_ID[6] = { 0, 2, 3, 6, 7, 8 }, BL_N[6] = { 5, 36, 64, 36, 9, 14 };
static const char *bl_name(int id, int m) {
    int off = 0;
    for (int i = 0; i < 6; i++) {
        if (BL_ID[i] == id) {
            if (m < 0 || m >= BL_N[i]) return 0;
            u32 ni = *(const u8 *)(BL_REC + (u32)(off + m) * 6u);
            const char *s = (const char *)(BL_NAME + ni * 10u);
            for (int k = 0; k < 10 && s[k]; k++) if (s[k] < 32 || s[k] > 126) return 0;   /* not filled -> no name */
            return s[0] ? s : 0;
        }
        off += BL_N[i];
    }
    return 0;
}
const char *g_block_model(int id, int m) { return bl_name(id, m & 0x3f); }   /* 0 = no list for this block */
const char *g_model_name(int t, int m) {       /* extras: t 1 DLY, 2 RVB, 3 EFX, 4 MOD; firmware list first, built-in copy as fallback */
    static const u8 TB[5] = { 7, 7, 8, 2, 6 };
    const char *s = bl_name(TB[t >= 0 && t <= 4 ? t : 0], m);
    if (s) return s;
    if (t == 1 && m >= 0 && m < 9) return DLYN[m];
    if (t == 2 && m >= 0 && m < 14) return RVBN[m];
    return "?";
}

u32 xslot_prepare(void) __attribute__((weak));
int g_extra_type(const u8 *pl, int n) { if (!pl || !xslot_prepare) return 0;   /* beta: no xslot linked -> no extras shown */
    u8 t = pl[n ? 0x20 : 0x08]; return t >= 1 && t <= 4 ? t : 0; }   /* 1 DLY 2 RVB 3 EFX 4 MOD */
const u8 XT_BLK[5] = { 0, 7, 8, 2, 6 };          /* extra type -> stock block id (icon, colour, label) */
void g_row(const u8 *l, const u8 *pl, const struct lanes *L, struct row *R) {
    int k = 0;
    R->first_b = R->last_b = -1;
    for (int p = 0; p < 12; p++) {
        int id = L->order[p]; if (id > 11) continue;
        R->item[k] = (u8)id; R->pos[k] = (u8)p; R->on_b[k] = L->on_b[p]; R->on[k] = id == 11 || !(l[id] & 0x40); k++;
        for (int n = 0; n < 2; n++) if (g_extra_type(pl, n) && pl[(n ? 0x20 : 0x08) + 2] == id) {
            R->item[k] = (u8)ITEM_X(n); R->pos[k] = (u8)p; R->on_b[k] = L->on_b[p];
            R->on[k] = !(pl[(n ? 0x20 : 0x08) + 1] & 0x40); k++;
        }
    }
    R->n = (u8)k;
    for (int i = 0; i < k; i++) if (L->sp >= 0 && R->pos[i] >= L->sp && R->pos[i] <= L->mp) { if (R->first_b < 0) R->first_b = (s8)i; R->last_b = (s8)i; }
}
int g_row_x(const struct row *R, int k, int x0, int span, int w) {
    return R->n > 1 ? x0 + k * (span - w) / (R->n - 1) : x0;
}
