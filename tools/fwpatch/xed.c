/* 2026-12-27 (owner): edit the extras X1/X2 on the stock BLOCK PAGE (page 1). FEAT_XED (USB flag, stock until set).
   Entries (owner option 1, 12-27): each extra gets its own entry right after its anchor block in the page-1 tilt order
   (WAH .. DLY -> X1 -> X2 -> RVB ..); an extra @WAH+replace is shown in WAH's own entry instead (WAH is not running).
   Needs FEAT_XED + FEAT_XSLOT; types DLY/RVB/EFX/MOD (descriptor type 1..4).
   Hooks: page 1's encoder (table 0x2760c + 16 + 8 = 0x27624, stock FUN_8d68) and draw (0x27628, stock 0x205d4) pointers are
   fw_build aliases of the hk_encx stub (veneer area full); move9.c hk_encx tells draw from encoder by the return address
   (draw dispatcher FUN_10d4c blx at 0x10dae -> LR 0x10db1; encoder dispatcher FUN_8408 blx at 0x842a -> LR 0x842d).
   Draw [STATIC 2026-12-27]: stock page 1 = clear the element list, FUN_2133c(&G) (params of the selected block: FUN_20a92(
   T + off + model*0x60, live + po, G18[3]); T = 0x80180000; EFX off 0x1800 po 0x14, MOD 0x2580/0x36, DLY 0x3ba0/0x3d (+ a
   TIME text line, not drawn for an extra), RVB 0x3f00/0x46), FUN_21300(), FUN_214f4(&G) (block row, marker on G18[4]),
   then the shared tail at 0x2068a (dirty compare, render FUN_103b6, flip). Here: the same calls with the extra's
   descriptor bytes as the param block, then a jump into the stock tail with the stock register state -> the page looks
   like the stock page of that type (title image + knobs from the stock model descriptor); row marker = anchor block.
   Encoders (audio IRQ, as stock): big-knob turn (k0) = model through stock FUN_91ec on the extra's model byte, then the
   stock defaults copy (mg_model_defaults_copy mode 0) into the extra's params; knobs = FUN_9252 logic on the extra's
   param bytes (FUN_3ffc start + FUN_9004 per knob, encoder order {1,3,4,2}, max per param from the stock table). No write
   to the live chunk or the stock per-model memory (mode 1). CPU budget refused -> descriptor restored.
   Keys (pending 0x2000356c+k, down 0x2000354c+k, hold ms u32 0x20014d38+4k; stock page-1 handler FUN_148c acts on tilt
   L/R (keys 9/6) once held > 80 ms, on the push (key 1) at release = block on/off): handled here first, in the IRQ
   right after the key scan, only where an extra entry is involved; otherwise left to the stock handler.
     tilt RIGHT on a block with extras -> first extra; on an extra -> next extra of that anchor, after the last one the
     stock step to the next block. tilt LEFT on an extra -> previous extra / the anchor; on a block whose previous block
     has extras -> stock step, then (next IRQ, selection = that block) its last extra. Push on an extra = its on/off bit.
     Knob-2 click (key 4) = param page 2 when the model has > 4 params (stock decides from the selected block).
   Selection on an extra: xe.sel = 1/2, anchor xe.anc (block id). Any other selection change (footswitches, page left)
   -> back to the stock block.
   Code in XIP (flash gap; ITCM blob full): entered from move9.c hk_encx through xip_gate(FEAT_XED, 2) (flash-write guard). */
#include "fw.h"
#include "ext.h"
#include "xslot.h"
#include "feat.h"
#include "ui_gfx.h"

#define G18         (*(u8 **)(0x20003688u + 0x18))
#define ELEM        ((u8 *)0x20013488u)
#define DESC(id)    ((const u8 *)(0x2000aa74u + (id) * 0x28u))
#define PDESC_T     0x80180000u
#define ENC_EV(k)   (*(volatile u8 *)(0x20014a98u + 8 + (k)))
#define KEY_DOWN(k) (*(volatile u8 *)(0x2000354cu + (k)))
#define KEY_ARM(k)  (*(volatile u8 *)(0x2000356cu + (k)))
#define KEY_MS(k)   (*(volatile u32 *)(0x20014d38u + 4u * (k)))
#define SELPOS      (*(volatile u8 *)0x20003c0cu)      /* page-1 position in the chain order */
#define ORDER       ((volatile u8 *)0x20003bfcu)
#define K_PUSH 1
#define K_RIGHT 6
#define K_LEFT 9
#define K_PG1  4                                        /* knob-2 click [HW ui_map] */
#define XF_REPLACE  0x01u
#define FW_91EC     FWFN(0x91ec, int, (int, u8 *, u32, u32))
#define FW_DEFCOPY  FWFN(0x629a, void, (int, int, u8 *, int))
#define FW_3FFC     FWFN(0x3ffc, int, (int, int))
#define FW_9004     FWFN(0x9004, void, (int, u8 *, u32, u32))
#define FW_20A92    FWFN(0x20a92, void, (u32, const u8 *, u32))
#define FW_21300    FWFN(0x21300, void, (void))
#define FW_214F4    FWFN(0x214f4, void, (u32))
#define FW_2133C    FWFN(0x2133c, void, (u32))
#define PREV16(b)   ((volatile u16 *)(0x20013a88u + (b) * 0x600u))
#define STOCK_ENC1  FWFN(0x8d68, u32, (u32, u32, u32, u32))
u32 xslot_eval(const u8 *, const u8 *, u32 *) __attribute__((weak));
int xslot_model_count(int) __attribute__((weak));

#define MXT(m) (*(const u8 *const *)(D + 0x20) + ((m) & 0x3f) * *(const u32 *)(D + 0x24))   /* [0] & 0xf = param count, [j] = max */
/* type 1 DLY, 2 RVB, 3 EFX, 4 MOD -> stock block id, model descriptor offset */
static const u8 BID[5] = { 0, 7, 8, 2, 6 };
static const u16 DOFF[5] = { 0, 0x3ba0, 0x3f00, 0x1800, 0x2580 };

struct { u32 n_draw, n_enc, n_model, n_par, n_refused, n_page, n_nav, n_onoff; u8 sel, anc, land, land_n, cur, dirty; u32 rhash; } xed;   /* sel 0 = stock block; sel/land reset by move9.c (ITCM) when page 1 is left */

static const u8 *xd(int n) { const u8 *pl = ext_payload_current(); return pl ? pl + (n ? PL_X2 : PL_X1) : 0; }
static int xok(const u8 *x) { return x && x[0] >= 1 && x[0] <= 4 && x[2] <= 11; }
static int repl(const u8 *x) { return x[2] == 0 && (x[3] & XF_REPLACE); }
/* extras with an entry after block b, in order (bit 0 = X1, bit 1 = X2) */
static u32 after(int b) { u32 m = 0; for (int n = 0; n < 2; n++) { const u8 *x = xd(n); if (xok(x) && x[2] == b && !repl(x)) m |= 1u << n; } return m; }
static int on(void) { return feat_on(FEAT_XED | FEAT_XSLOT); }

/* extra shown on page 1 now: 1/2, 0 = stock block */
int xed_shown(void) {
    if (!on()) return 0;
    int b = G18[4];
    if (xed.sel) {
        if (b != xed.anc || !(after(b) >> (xed.sel - 1) & 1)) xed.sel = 0;
        else return xed.sel;
    }
    if (b == 0) for (int n = 0; n < 2; n++) { const u8 *x = xd(n); if (xok(x) && repl(x)) return n + 1; }
    return 0;
}
static int row_extras(void) { for (int n = 0; n < 2; n++) if (xok(xd(n))) return 1; return 0; }
/* 1 = page 1 drawn here: an extra's page, or (12-27, owner: XT icon in the strip) the stock block's page when the strip
   holds extras. Only the plain stock path is taken over (0x205d4: memset, FUN_2133c, FUN_21300, FUN_214f4, tail);
   IR selected (no strip) and EQ model 4 (copy-buffer special case) stay stock. */
int xed_on(void) {
    int s = xed_shown(); xed.cur = (u8)s;
    if (s) return 1;
    if (!on() || (!row_extras() && !xed.rhash && !xed.dirty)) return 0;
    int b = G18[4];
    if (b == 9 || (b == 4 && (FW_LIVE_PTR[4] & 0x3f) == 4)) return 0;
    return 1;
}
static void xed_leave(void) { xed.sel = 0; xed.land = 0; }

/* ---- draw (main loop) ---- */
/* strip (stock row slots 16..29: bg, icons 17+pos at x 3+67p y 388, marker 29 = bank-B 268 at icon x+21, y 373): extras
   after their anchor as the stock small icon of their type with an XT1/XT2 label (slots: see below), an extra
   @WAH+replace in WAH's icon slot; > 12 items re-spaced like the home row (ui.c). Marker on the item being edited. */
static void row_fix(void) {
    volatile u16 *E = (volatile u16 *)ELEM;
    u8 it[14], ps[14]; int n = 0, rn = -1;
    for (int k = 0; k < 2; k++) { const u8 *x = xd(k); if (xok(x) && repl(x)) { rn = k; break; } }
    for (int p = 0; p < 12; p++) {
        int id = ORDER[p]; if (id > 11) continue;
        it[n] = (u8)(id == 0 && rn >= 0 ? 16 + rn : id); ps[n++] = (u8)p;
        for (int k = 0; k < 2; k++) { const u8 *x = xd(k); if (xok(x) && x[2] == id && !repl(x)) { it[n] = (u8)(12 + k); ps[n++] = (u8)p; } }
    }
    int cur = -1, b = G18[4], lab = 0;
    /* slots: the stock block-page tail renders only slots 0..63 (movs r0, #0x40 at 0x2068c; 64-entry dirty array), and
       after the strip bg (16) only 30, 31, 60..63 are never drawn by any block's page [EMULATED scan 12-27]. -> the first
       extra in the strip: icon 30, label rect 31 + glyphs 60..62; a second one: icon 63 only (stock type label). */
    for (int k = 0; k < n; k++) {
        int x = n > 12 ? 3 + k * (794 - 56) / (n - 1) : 3 + 67 * k, t = it[k];
        if (t < 12 || t >= 16) {
            volatile u16 *e = E + 6 * (17 + ps[k]);
            if (e[1] == 388) e[0] = (u16)x;
            if (t >= 16) { const u8 *xx = xd(t - 16); e[3] = XT_ROW_ICON(xx[0], !(xx[1] & 0x40)); if (!lab++) g_xt_label(31, 60, x, 446, 56, 26, t - 16, FONT_S, 447); }
        } else {
            const u8 *xx = xd(t - 12); volatile u16 *e = E + 6 * (lab ? 63 : 30);
            e[0] = (u16)x; e[1] = 388; e[2] = 0; e[3] = XT_ROW_ICON(xx[0], !(xx[1] & 0x40)); e[4] = 0xffff; e[5] = 0xffff;
            if (!lab++) g_xt_label(31, 60, x, 446, 56, 26, t - 12, FONT_S, 447);
        }
        if (xed.cur ? (t == 11 + xed.cur || t == 15 + xed.cur) : (t == b || (b == 0 && t >= 16))) cur = k;
    }
    volatile u16 *m = E + 6 * 29;
    if (cur >= 0 && m[3] != 0xffff) m[0] = (u16)((n > 12 ? 3 + cur * (794 - 56) / (n - 1) : 3 + 67 * cur) + 21);
}
/* layout change -> strip slots repainted on both buffers, on two draws (draw + flip each). rhash != 0 = our strip is on
   screen: when the extras go away we keep drawing until the stock strip has been repainted twice. */
static void strip_sync(void) {
    volatile u16 *E = (volatile u16 *)ELEM;
    u32 h = 2166136261u;
    for (int k = 16 * 6; k < 32 * 6; k++) h = (h ^ E[k]) * 16777619u;
    for (int k = 60 * 6; k < 64 * 6; k++) h = (h ^ E[k]) * 16777619u;
    if (!row_extras()) h = 0;
    if (h != xed.rhash) { xed.rhash = h; xed.dirty = 2; }
    if (xed.dirty) {
        xed.dirty--;
        for (int bb = 0; bb < 2; bb++) { for (int k = 16; k < 32; k++) PREV16(bb)[6 * k + 3] = 0xfffe; for (int k = 60; k < 64; k++) PREV16(bb)[6 * k + 3] = 0xfffe; }
    }
}
void xed_build(void) {
    memset(ELEM, 0xff, 0x600);
    if (xed.cur) {
        const u8 *x = xd(xed.cur - 1);
        FW_20A92(PDESC_T + DOFF[x[0]] + (x[1] & 0x3f) * 0x60u, x + 4, G18[3]);
    } else FW_2133C(0x20003688u);
    FW_21300();
    FW_214F4(0x20003688u);
    if (row_extras()) row_fix();
    strip_sync();
    xed.n_draw++;
}
/* same frame as stock 0x205d4 (push {r3-r9, lr}); the stock tail pops it and returns to FUN_10d4c */
__attribute__((naked)) void xed_draw_x1(void) {
    __asm volatile(
        "push.w {r3, r4, r5, r6, r7, r8, r9, lr}\n"
        "bl xed_build\n"
        "movs r4, #0\n"
        "mov.w r5, #0x600\n"
        "ldr r6, =0x20014a1c\n"
        "ldr ip, =0x2068b\n"
        "bx ip\n"
        ".ltorg\n");
}

/* ---- keys: MAIN LOOP, right before / after the stock page-1 key handler FUN_148c (12-27 [HW] video: from the audio IRQ
   the tilt raced the stock handler: the key tick FUN_4a2 (hold ms, pending) and the encoder dispatcher run on separate
   1 ms counters in FUN_1b370, so the main loop often saw 'held > 80 ms' first -> the extra entry was skipped both ways).
   Page 1's key pointer (0x27620) aliases the hk_encx stub; key calls return to 0xeea (FUN_eb8 blx at 0xee8). ---- */
static int tilt(int k) { return KEY_ARM(k) == 1 && KEY_DOWN(k) && KEY_MS(k) > 80; }   /* the moment the stock step acts */
static void nav(void) {
    int b = G18[4];
    if (xed.sel && (b != xed.anc || !(after(b) >> (xed.sel - 1) & 1))) xed.sel = 0;
    if (tilt(K_RIGHT)) {
        u32 a = after(b);
        int nx = xed.sel == 0 ? (a & 1 ? 1 : a & 2 ? 2 : 0) : xed.sel == 1 && (a & 2) ? 2 : 0;
        if (nx) { xed.sel = (u8)nx; xed.anc = (u8)b; KEY_ARM(K_RIGHT) = 0; G18[3] = 0; xed.n_nav++; }
        else if (xed.sel) { xed.sel = 0; xed.n_nav++; }   /* last extra: stock steps to the next block */
    }
    if (tilt(K_LEFT)) {
        if (xed.sel) {
            u32 a = after(b);
            xed.sel = (u8)(xed.sel == 2 && (a & 1) ? 1 : 0); KEY_ARM(K_LEFT) = 0; G18[3] = 0; xed.n_nav++;
        } else {
            int pb = ORDER[SELPOS ? SELPOS - 1 : 11];
            if (pb <= 11 && after(pb)) xed.land = (u8)(pb + 1);
        }
    }
    if (xed.sel && KEY_ARM(K_PUSH)) {                     /* push on an extra = its on/off (stock: at release) */
        if (!KEY_DOWN(K_PUSH)) {
            u8 *x = ext_payload_edit(G18[0x36] & 3) + (xed.sel == 2 ? PL_X2 : PL_X1);
            x[1] ^= 0x40; xed.n_onoff++;
        }
        if (!KEY_DOWN(K_PUSH) || KEY_MS(K_PUSH) > 500) KEY_ARM(K_PUSH) = 0;   /* long press: nothing for an extra */
    }
}

/* main loop: pre = before the stock handler (tilts onto / between extras, push on/off, knob-2 page click), post = after
   it (LEFT stepped onto a block with extras -> land on its last extra, same main-loop pass: no frame with the block) */
void xed_keys(int post) {
    if (!on()) { xed_leave(); return; }
    if (post) {
        int b = G18[4];
        if (xed.land) {
            if (b == xed.land - 1) { u32 a = after(b); if (a) { xed.sel = (u8)(a & 2 ? 2 : 1); xed.anc = (u8)b; xed.n_nav++; } }
            if (b == xed.land - 1 || !KEY_ARM(K_LEFT)) xed.land = 0;   /* stepped, or released before the stock step */
        }
        return;
    }
    nav();
    int s = xed_shown();
    if (s && KEY_ARM(K_PG1)) {                            /* knob-2 click: param page 2 of the extra's model */
        KEY_ARM(K_PG1) = 0;
        const u8 *x = xd(s - 1); const u8 *D = DESC(BID[x[0]]);
        if ((MXT(x[1])[0] & 0xf) > 4) { G18[3] = 1; xed.n_page++; }
    }
}

/* ---- encoders (audio IRQ) ---- */
u32 xed_enc(u32 a, u32 b, u32 c, u32 d) {
    if (!on()) { xed_leave(); return STOCK_ENC1(a, b, c, d); }
    int s = xed_shown();
    if (!s) return STOCK_ENC1(a, b, c, d);
    int n = s - 1;
    xed.n_enc++;
    if (!(ENC_EV(0) | ENC_EV(1) | ENC_EV(2) | ENC_EV(3) | ENC_EV(4))) return 0;
    u8 *pl = ext_payload_edit(G18[0x36] & 3), *x = pl + (n ? PL_X2 : PL_X1), old[24];
    memcpy(old, x, 24);
    int id = BID[x[0]]; const u8 *D = DESC(id);
    if (FW_91EC(0, &x[1], *(const u32 *)(D + 8) & 0xff, *(const u32 *)(D + 4) & 0xff)) {
        if (xslot_model_count && (x[1] & 0x3f) >= xslot_model_count(x[0] - 1)) x[1] = old[1];   /* no clone for it */
        else {
            u32 stride = *(const u32 *)(D + 0x1c);
            if (stride <= 20) FW_DEFCOPY(id, x[1] & 0xbf, x + 4, 0);
            xed.n_model++;
        }
    }
    if (x[0] >= 3 && !(x[1] & 0x3f)) x[1] |= 1;                       /* EFX/MOD model 0 = bypass: never (stock keeps >= 1) */
    {   /* FUN_9252 on the extra's bytes */
        static const u8 ORD[4] = { 1, 3, 4, 2 };
        const u8 *mx = MXT(x[1]);
        u32 cnt = mx[0] & 0xf; u8 k = (u8)FW_3FFC(id, G18[3]);
        for (int i = 0; i < 4; i++) {
            u32 j = ++k;
            if (j > cnt || 4 + j >= 24) continue;
            u8 v = x[4 + j];
            FW_9004(ORD[i], &v, 0, mx[j]);
            if (v != x[4 + j]) { x[4 + j] = v; xed.n_par++; }
        }
    }
    if (xslot_eval) { u32 o; xslot_eval(FW_LIVE_PTR, pl, &o); if (o >> n & 1) { memcpy(x, old, 24); xed.n_refused++; } }
    for (int k = 0; k < 5; k++) ENC_EV(k) = 0;
    return 0;
}
