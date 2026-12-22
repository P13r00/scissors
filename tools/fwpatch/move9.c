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
    rt_init();
    if (PAGE == 9) { if (feat_on(FEAT_MOVE9)) move9(); return STOCK_ENC9(a, b, c, d); }
    if (xip_gate(FEAT_EDIT, 1)) return hk_enc0(a, b, c, d);
    return STOCK_ENC0(a, b, c, d);
}
