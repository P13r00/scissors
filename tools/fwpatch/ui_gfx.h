/* M7 shared drawing helpers (ui_gfx.c): tinted text from the stock fonts, rects, palette, chain/lane geometry. */
#ifndef UI_GFX_H
#define UI_GFX_H
#include "fw.h"
#define FONT_L   0x22a          /* glyph id = ch + FONT_L: 28 px font (editor values) */
#define FONT_XL  0x3f           /* 62 px bold (bank C block 111.., offset 16 vs. the table) [EMULATED render] */
#define FONT_M   0x1cb          /* 38 px (base 459) */
#define FONT_ML  0x289          /* 47 px (base 649) */
#define FONT_BIG 0x10000        /* semantic roles -> stock fonts XL / ML / M / S (g_font) */
#define FONT_NUM 0x10001
#define FONT_VAL 0x10002
#define FONT_LAB 0x10003
int g_font(int font);
#define FONT_S   0x2e8          /* glyph id = ch + FONT_S: 21 px font (labels, chips) [STATIC bank C: '0' = 792] */
/* RGB565 palette, chosen at run time: FEAT_THEME (USB flag) = Red Wedge (~/Documents/red_wedge_theme: ink, cream, wedge
   red; generated in Python), else the stock-like default. Index order = PAL_* below; tables in ui_gfx.c. */
#include "feat.h"
enum { PAL_BLACK, PAL_PANEL, PAL_ROW, PAL_LINE, PAL_TEXT, PAL_DIM, PAL_MUTED, PAL_CYAN, PAL_RED, PAL_LANEA, PAL_LANEB, PAL_ON, PAL_WARN, PAL_BAD, PAL_GOLD, PAL_DN, PAL_UP, PAL_CT, PAL_N };
extern const u16 PAL_STD[PAL_N], PAL_RW[PAL_N];
static inline const u16 *g_pal(void) { return (g_feat & FEAT_THEME) ? PAL_RW : PAL_STD; }
#define C_BLACK  (g_pal()[PAL_BLACK])
#define C_PANEL  (g_pal()[PAL_PANEL])
#define C_ROW    (g_pal()[PAL_ROW])
#define C_LINE   (g_pal()[PAL_LINE])
#define C_TEXT   (g_pal()[PAL_TEXT])
#define C_DIM    (g_pal()[PAL_DIM])
#define C_MUTED  (g_pal()[PAL_MUTED])
#define C_CYAN   (g_pal()[PAL_CYAN])
#define C_RED    (g_pal()[PAL_RED])
#define C_LANEA  (g_pal()[PAL_LANEA])
#define C_LANEB  (g_pal()[PAL_LANEB])
#define C_ON     (g_pal()[PAL_ON])
#define C_WARN   (g_pal()[PAL_WARN])
#define C_BAD    (g_pal()[PAL_BAD])
#define C_GOLD   (g_pal()[PAL_GOLD])
#define C_DN     (g_pal()[PAL_DN])
#define C_UP     (g_pal()[PAL_UP])
#define C_CT     (g_pal()[PAL_CT])
#define PAL_STD_INIT { 0x0000u, 0x10a3u, 0x18e4u, 0x2945u, 0xffffu, 0x8c71u, 0x528au, 0x07ffu, 0xf8c3u, 0x07ffu, 0xf99fu, 0x5fe9u, 0xfd20u, 0xf9a6u, 0xfea0u, 0x5d7fu, 0xfd20u, 0xbc1fu }
#define PAL_RW_INIT { 0x0861u, 0x18c2u, 0x2124u, 0x3185u, 0xf79cu, 0x9490u, 0x5acau, 0xf1a4u, 0xd143u, 0xe6fau, 0xd143u, 0x860eu, 0xdd08u, 0xf1a4u, 0xf79cu, 0xf79cu, 0xd143u, 0x9490u }
extern const char *const BLK_NAME[12];    /* by block id */
extern const char *const BLK_SHORT[12];
extern const u16 BLK_COL[12];
void g_rect(int x, int y, int w, int h, u16 c, int buf);
/* core7d dirty tiles: a page draw fn runs twice per frame: RECORD (no pixels; every op hashes its parameters into the
   128x16 px tiles it covers) and, if any tile hash differs from what that framebuffer holds, CLIP (ops drawn only inside
   the changed tiles, in the same order -> same pixels as a full draw). Tiles nobody draws into keep their pixels. */
#define G_NTX 7
#define G_NTY 30
#define G_NT  (G_NTX * G_NTY)
struct g_have { u32 t[G_NT]; };                  /* per framebuffer: tile hashes of what it shows; all 0 = unknown */
int g_paint(void (*draw)(int), int buf, struct g_have *have, int prof);   /* returns tiles repainted; prof 0 home 1 editor */
static inline void g_invalidate(struct g_have *h) { memset(h, 0, sizeof *h); }
/* step 1: DWT cycles of g_paint (record + clipped draw), read by dev.py uiprof (op 0x5A PEEK) */
struct g_prof { u32 magic, last[2], max[2], n[2], tiles[2], flips; };
extern struct g_prof g_prof;
/* stock page-0 double buffer [STATIC FUN_23196]: hk_render0(buf) -> stock renderer draws into FB 1-buf; counter != 0 after
   it -> buf = 1-buf + LCDIF flip; else SYNCF == 1 -> FB buf copied to 1-buf (+ element copy) and SYNCF = 0 */
#define G_FLIPCNT (*(volatile u32 *)0x2001478cu)
#define G_SYNCF   (*(volatile u8 *)0x200026f8u)
int g_text(int x, int y, int font, const char *s, u16 fg, u16 bg, int buf);   /* returns end x */
int g_width(int font, const char *s);
int g_chip(int x, int y, int w, int h, const char *s, u16 fill, u16 fg, int buf);  /* centred small-font label */
void g_frame(int x, int y, int w, int h, int t, u16 c, int buf);
/* chain order (block ids by position) + router lanes exactly as router.c plan() computes them */
struct lanes { u8 order[12], on_b[12]; s8 sp, mp; u8 active; };
void g_lanes(const u8 *live, struct lanes *L);
const char *g_model_name(int type, int model);   /* type 1 DLY, 2 RVB */
const char *g_block_model(int id, int model);    /* live model name of a stock block (WAH/EFX/AMP/MOD/DLY/RVB) or 0 */
/* chain row items in signal order: the 12 stock blocks (chain order) with each extra slot right after its anchor, on the
   anchor's lane. item = block id 0..11, or 12 + n for extra slot n. */
#define ITEM_X(n) (12 + (n))
struct row { u8 n, item[14], pos[14], on_b[14], on[14]; s8 first_b, last_b; };   /* pos = chain position of the item/anchor */
void g_row(const u8 *live, const u8 *pl, const struct lanes *L, struct row *R);
int g_row_x(const struct row *R, int k, int x0, int span, int w);   /* left x of item k: n items of width w over span */
int g_extra_type(const u8 *pl, int n);           /* 0 none, 1 DLY, 2 RVB, 3 EFX, 4 MOD */
extern const u8 XT_BLK[5];
/* 12-27 (owner): an extra's icon carries "XT1"/"XT2" instead of the stock label: black rect over the label band, then the
   glyph elements (type 4, id = ch + font base; advance = u32 at 0x801b0000 + id*12 + 4, the bank C table FUN_1087a uses),
   centred in w. Element slots: rect at slot sr, glyphs at sg..sg+2 (draw order: rect first). */
static inline void g_xt_label(int sr, int sg, int x, int y, int w, int h, int n, int base, int ty) {
    volatile u16 *E = (volatile u16 *)0x20013488u, *e = E + 6 * sr;
    e[0] = (u16)x; e[1] = (u16)y; e[2] = 3; e[3] = 0; e[4] = (u16)h; e[5] = (u16)w;
    const char t[3] = { 'X', 'T', (char)('1' + n) };
    int tw = -1;
    for (int i = 0; i < 3; i++) tw += (int)*(const volatile u32 *)(0x801b0000u + (u32)(t[i] + base) * 12u + 4u) + 1;
    int cx = x + (w - tw) / 2;
    for (int i = 0; i < 3; i++) {
        e = E + 6 * (sg + i); u16 id = (u16)(t[i] + base);
        e[0] = (u16)cx; e[1] = (u16)ty; e[2] = 4; e[3] = id; e[4] = 0xffff; e[5] = 0xffff;
        cx += (int)*(const volatile u32 *)(0x801b0000u + (u32)id * 12u + 4u) + 1;
    }
}
/* xed7: same label with the three glyphs in arbitrary slots sg[0..2] (block-page strip: free slots found per draw) */
static inline void g_xt_label3(int sr, const int *sg, int x, int y, int w, int h, int n, int base, int ty) {
    volatile u16 *E = (volatile u16 *)0x20013488u, *e = E + 6 * sr;
    e[0] = (u16)x; e[1] = (u16)y; e[2] = 3; e[3] = 0; e[4] = (u16)h; e[5] = (u16)w;
    const char t[3] = { 'X', 'T', (char)('1' + n) };
    int tw = -1;
    for (int i = 0; i < 3; i++) tw += (int)*(const volatile u32 *)(0x801b0000u + (u32)(t[i] + base) * 12u + 4u) + 1;
    int cx = x + (w - tw) / 2;
    for (int i = 0; i < 3; i++) {
        e = E + 6 * sg[i]; u16 id = (u16)(t[i] + base);
        e[0] = (u16)cx; e[1] = (u16)ty; e[2] = 4; e[3] = id; e[4] = 0xffff; e[5] = 0xffff;
        cx += (int)*(const volatile u32 *)(0x801b0000u + (u32)id * 12u + 4u) + 1;
    }
}
#define XT_ROW_ICON(t, on) ((u16)((t) == 1 ? 848 : (t) == 2 ? 866 : (t) == 3 ? 850 : 860) + ((on) ? 1 : 0))   /* small row icons [STATIC 0x28e70] */
#endif
