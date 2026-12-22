/* F1 free EXP mapping (core7, FEAT_EXP). Hooks the stock EXP write calls in mg_exp_switch_handler FUN_11348 [STATIC]:
     0x117ee  bl mg_exp1_assign(target nibble, A/B nibble, G18[0x12])   EXP1
     0x11830  bl FUN_11a8c(target, A/B, G18[0x26])                         EXP2 (global +0x26 == 2), value changed
   core7c (owner 12-20: EXP1 mapping works ALWAYS and REPLACES the stock EXP1 target while the scene has an entry):
   the two guards in front of 0x117ee are NOPed (features.py raw: 0x117d8 `bne` toe switch G18[0x11] != 1 -> 0x11808,
   0x117de `bne` value-unchanged -> 0x1180c), so hk_exp1 runs on EVERY pass of FUN_11348 (main loop) in both toe states.
   Unmapped (or flag off) hk_exp1 replays exactly what the stock branches did: toe off -> EXPS[0x15] = 1 (stock 0x11808);
   toe on + changed (EXPS[4] == 1) -> stock mg_exp1_assign; else nothing. Mapped: the map gets the pedal POSITION 0..100
   (EXPS[0xe], computed by FUN_11348 before the stock preset EXP range), the stock target is not written (toe on: no WAH
   sweep), and with the toe off the stock volume G18[0x12] is pinned to its full-travel value (volume pedal replaced).
   Writes are idempotent per pass (live byte written only when it differs; router target re-set every pass).
   Stock state [STATIC FUN_11348, r4 = 0x20000000]: EXPS[4] EXP1 changed, [6] EXP2 changed, [0xe] position, [0x15] flags.
   Payload (current scene, ext.h PL_EXP): EXP1 3 x {type, p, min, max} at PL_EXP, EXP2 at PL_EXP + 12. type 0 = unused,
   1 = live chunk byte p (block params 0x0c..0x5a only: no block/model bytes, no routing/assignment bytes), 2 = router
   (p 0 = lane blend A<->B, 1 = lane A level, 2 = lane B level; smoothed in router.c). value = min + (max - min) * pos / 100
   (min > max = reversed), clamped 0..127. No entry for that pedal in this scene -> stock behaviour. EXP2 unchanged (stock
   guard: only when its value changed, stock value G18[0x26]). Toe switch press / WAH auto-engage: untouched. */
#include "fw.h"
#include "ext.h"
#include "feat.h"
extern void stock_hk_exp1(void), stock_hk_exp2(void);
#define STOCK(f) ((u32)&f | 1u)
void router_exp_set(int which, u32 v) __attribute__((weak));
static struct { u32 writes; u8 last[2]; } ex;
#define EXPS ((volatile u8 *)0x20000000u)
#define G18P (*(u8 **)(0x20003688u + 0x18))

static int apply(int pedal, u32 pos) {
    if (!feat_on(FEAT_EXP)) return 0;
    const u8 *pl = ext_payload_current();
    if (!pl) return 0;
    const u8 *m = pl + PL_EXP + 12 * pedal;
    int any = 0;
    if (pos > 100) pos = 100;
    for (int i = 0; i < 3; i++, m += 4) {
        if (m[0] != 1 && m[0] != 2) continue;
        int v = (int)m[2] + ((int)m[3] - (int)m[2]) * (int)pos / 100;
        if (v < 0) v = 0;
        if (v > 127) v = 127;
        if (m[0] == 1 && m[1] >= 0x0c && m[1] <= 0x5a) {
            any = 1;
            if (FW_LIVE_PTR[m[1]] != (u8)v) { FW_LIVE_PTR[m[1]] = (u8)v; ex.writes++; }
        } else if (m[0] == 2 && m[1] <= 2 && router_exp_set) { router_exp_set(m[1], (u32)v); any = 1; }
    }
    if (any) ex.last[pedal] = (u8)pos;
    return any;
}
/* stock volume at full travel (FUN_11348 toe-off branch, pos = 100): live[0x0b] bit 6 -> 100, else 51 + 0.49 * live[0x58],
   clamped at 100 (float math there; integer form equal for 0..255, fractional part >= 0.01 except at exact multiples) */
static u8 vol_full(void) {
    const u8 *l = FW_LIVE_PTR;
    if (l[0x0b] & 0x40) return 100;
    u32 v = 51 + (u32)l[0x58] * 49 / 100;
    return (u8)(v > 100 ? 100 : v);
}
u32 hk_exp1(u32 t, u32 ab, u32 val, u32 d) {
    u8 *g = G18P; int toe = g[0x11] == 1;
    if (apply(0, EXPS[0x0e])) {                      /* mapped: replaces the stock target in both toe states */
        if (!toe) { EXPS[0x15] = 1; g[0x12] = vol_full(); }
        return d;
    }
    if (!toe) { EXPS[0x15] = 1; return d; }          /* = stock 0x11808 */
    if (EXPS[4] != 1) return d;                       /* = stock bne 0x1180c */
    return ((u32 (*)(u32, u32, u32, u32))STOCK(stock_hk_exp1))(t, ab, val, d);
}
u32 hk_exp2(u32 t, u32 ab, u32 val, u32 d) {
    if (apply(1, val & 0xff)) return d;
    return ((u32 (*)(u32, u32, u32, u32))STOCK(stock_hk_exp2))(t, ab, val, d);
}
