/* core7d: page-0/page-9 encoder dispatcher (ITCM) + page-9 chain-move selection (FEAT_MOVE9, owner 12-21).
   The veneer area is full, so page 9's encoder pointer (table 0x2760c + 9*16 + 8 = 0x276a4, stock FUN_8e66, shared with
   pages 6/11 via their own entries) points at the SAME stub as page 0's (0x27614, stock FUN_8e78): fw_build 'alias'.
   Dispatch on the page byte 0x20003680 (the dispatcher FUN_8408 indexes the table with it):
     page 9: FEAT_MOVE9 -> big-knob TURN (event k0; k1 until 12-22 = wrong, see ui_map.md) selects the previous/next block in the page-9 chain order (0x20003bfc,
             the working copy the stock move edits); the selection is the block id G18[0x18] (page-9 draw puts the marker
             at its position [EMULATED fw_move9_tests]); tilt LEFT/RIGHT stay the stock move (owner: "either mapping is
             fine -> pick the simpler one"). Then always the stock page-9 handler.
     page 0: the editor (XIP, ui_edit.c hk_enc0) through the same gate as before (FEAT_EDIT), else stock FUN_8e78.
   Blob missing (veneer fallback): the stub's stock target is FUN_8e78 for both pages [STATIC risk, never seen: the
   bootloader loads the blob, tboot2 [HW]]. */
#include "fw.h"
#include "feat.h"
#define PAGE       (*(volatile u8 *)0x20003680u)
#define ENC_EV(k)  (*(volatile u8 *)(0x20014a98u + 8 + (k)))
#define G18        (*(u8 **)(0x20003688u + 0x18))
#define ORDER9     ((volatile u8 *)0x20003bfcu)
#define STOCK_ENC0 FWFN(0x8e78, u32, (u32, u32, u32, u32))
#define STOCK_ENC9 FWFN(0x8e66, u32, (u32, u32, u32, u32))
u32 hk_enc0(u32, u32, u32, u32) __attribute__((long_call));
/* 2026-12-27 FEAT_XED (xed.c): page 1's encoder (0x27624) and draw (0x27628) pointers also alias this stub when the 'xed'
   feature is built. Draw calls come from FUN_10d4c's blx at 0x10dae (LR 0x10db1), encoder calls from FUN_8408 (0x842d). */
u32 xed_enc(u32, u32, u32, u32) __attribute__((weak, long_call));      /* XIP (xed.c), only through xip_gate */
int xed_on(void) __attribute__((weak, long_call));
void xed_draw_x1(void) __attribute__((weak, long_call));
extern struct { u32 n[8]; u8 sel, anc, land; } xed __attribute__((weak));   /* xed.c state (RAM) */
#define STOCK_ENC1  FWFN(0x8d68, u32, (u32, u32, u32, u32))
#define STOCK_DRAW1 FWFN(0x205d4, u32, (u32, u32, u32, u32))
/* 12-27 page 9 with extras + lanes (xp9.c, XIP): page 9's draw pointer (0x276a8, stock FUN_28cbe) aliases this stub too. */
int xp9_enc(void) __attribute__((weak, long_call));
int xp9_draw(void) __attribute__((weak, long_call));
void xp9_keys(void) __attribute__((weak, long_call));
void xp9_post(void) __attribute__((weak, long_call));
void xed_keys(int) __attribute__((weak, long_call));
/* 12-27 (race fix): page 1's and page 9's KEY pointers (0x27620 / 0x276a0) alias the stub as well; the main-loop key
   dispatcher FUN_eb8 calls them with blx at 0xee8 (LR 0xeeb). Our key handling runs there, next to the stock handler. */
#define STOCK_KEY1 FWFN(0x148c, u32, (u32, u32, u32, u32))
#define STOCK_KEY9 FWFN(0x12ec, u32, (u32, u32, u32, u32))
extern struct { u32 n[9]; u8 sel; } p9 __attribute__((weak));
#define STOCK_DRAW9 FWFN(0x28cbe, u32, (u32, u32, u32, u32))
int xip_gate(u32 mask, u32 slot);
struct { u32 n; u8 last_from, last_to, pad[2]; } m9;          /* test/probe counters */

static void move9(void) {
    u8 ev = ENC_EV(0);                                          /* big-knob turn = event k0 [HW] 12-22 */
    if (ev != 1 && ev != 2) return;
    ENC_EV(0) = 0;
    u8 *g = G18; int sel = g[0x18], p = -1;
    for (int i = 0; i < 12; i++) if (ORDER9[i] == sel) p = i;
    if (p < 0) return;
    int q = p + (ev == 2 ? 1 : -1);
    if (q < 0 || q > 11 || ORDER9[q] > 11) return;
    g[0x18] = ORDER9[q]; m9.n++; m9.last_from = (u8)sel; m9.last_to = ORDER9[q];
}
u32 hk_encx(u32 a, u32 b, u32 c, u32 d) {
    u32 ra = (u32)__builtin_return_address(0) & ~1u;
    rt_init();
    if (ra == 0xeeau) {                                        /* page-1 / page-9 keys (main loop) */
        if (PAGE == 9) {                                       /* xed7: xp9_post after the stock move (extras keep their place) */
            int g9 = xp9_keys && xip_gate(FEAT_XED, 2);
            if (g9) xp9_keys();
            u32 r9 = STOCK_KEY9(a, b, c, d);
            if (g9 && xp9_post && xip_gate(FEAT_XED, 2)) xp9_post();
            return r9;
        }
        int g = xed_keys && xip_gate(FEAT_XED, 2);
        if (g) xed_keys(0);
        u32 r = STOCK_KEY1(a, b, c, d);
        if (g && xip_gate(FEAT_XED, 2)) xed_keys(1);
        return r;
    }
    if (ra == 0x10db0u) {                                      /* page-1 / page-9 draw (main loop) */
        if (PAGE == 9) return xp9_draw && xip_gate(FEAT_XED, 2) && xp9_draw() ? 0 : STOCK_DRAW9(a, b, c, d);
        if (xed_on && xip_gate(FEAT_XED, 2) && xed_on()) { xed_draw_x1(); return 0; }
        return STOCK_DRAW1(a, b, c, d);
    }
    if (PAGE == 1) return xed_enc && xip_gate(FEAT_XED, 2) ? xed_enc(a, b, c, d) : STOCK_ENC1(a, b, c, d);
    if (&xed) xed.sel = xed.land = 0;                           /* left page 1: next visit starts on the stock block */
    if (PAGE == 9) {
        if (!(xp9_enc && xip_gate(FEAT_XED, 2) && xp9_enc()) && feat_on(FEAT_MOVE9)) move9();
        return STOCK_ENC9(a, b, c, d);
    }
    if (&p9) p9.sel = 0;                                        /* left page 9: next visit starts on the stock block */
    if (xip_gate(FEAT_EDIT, 1)) return hk_enc0(a, b, c, d);
    return STOCK_ENC0(a, b, c, d);
}
