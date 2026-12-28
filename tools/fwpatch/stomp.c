/* M3 stomp mode (page-0 play page, FUN_240c). Keys [STATIC]: 0x1a = DOWN (left), 0x19 = UP (middle), 0x18 = CTRL.
   Event helpers return bit0 = key1 press (latched and >100 ms or released), bit1 = key1 held >1 s (repeats),
   bit2/bit3 = same for key2, 0x10 = two-key combo.
   - hold CTRL >1 s toggles stomp mode (only if the preset has stomp lists); the short CTRL action is delayed to the
     release so a hold never fires it.
   - stomp mode: DOWN = toggle list L, UP = toggle list M (bit6 of each listed block byte, ids 0..10, XOR), DOWN/UP holds
     swallowed (no preset change by footswitch; MIDI PC still works); CTRL short = list C (mode 1), scene rotation
     1->2->3 (mode 2, stock action index 10) or stock CTRL action (mode 0). Combos stay stock.
   Lists: extension payload scene 0 (ext.h PL_STOMP). Stomp mode survives preset loads (RAM only). */
#include "fw.h"
#include "ext.h"
#include "stomp.h"
#include "feat.h"

#define KEY_DOWN(k)     (*(volatile u8 *)(0x2000354cu + (k)))
#define FW_CTRL_ACTION  FWFN(0x325c, u32, (u32))
extern void stock_hk_fs_pair(void), stock_hk_fs_ctrl(void), stock_hk_led(void);
#define STOCK(f) ((u32)&f | 1u)

struct stomp_state stomp;

static void init(void) { rt_init(); if (stomp.magic != 0x53544d50u) { memset(&stomp, 0, sizeof stomp); stomp.magic = 0x53544d50u; } }
static u16 mask(const u8 *pl, int i) { return pl ? (u16)(pl[PL_STOMP + 2 * i] | pl[PL_STOMP + 2 * i + 1] << 8) : 0; }
static u16 lmask(const u8 *pl, int i) { return pl ? (u16)(pl[PL_LONG + 2 * i] | pl[PL_LONG + 2 * i + 1] << 8) : 0; }
static int has_lists(const u8 *p) {
    if (!p) return 0;
    for (int i = 0; i < 8; i++) if (p[PL_STOMP + i]) return 1;
    for (int i = 0; i < 5; i++) if (p[PL_LONG + i]) return 1;
    return 0;
}
/* F5: with FEAT_STOMP2 the current scene's lists, or scene 0's when the scene has none; without: scene 0 (M3) */
static const u8 *lists(void) {
    if (feat_on(FEAT_STOMP2)) { const u8 *p = ext_payload_current(); if (has_lists(p)) return p; }
    return ext_payload_scene(0);
}
/* extras a list may switch: DLY/RVB (M6); xed7 (owner 12-28, flag xed): EFX/MOD too (XT1 in WAH memory; off bit = d[1] bit 6
   is generic for all four types in xslot.c) */
static int xtype_ok(const u8 *d) { return d[0] == 1 || d[0] == 2 || ((d[0] == 3 || d[0] == 4) && feat_on(FEAT_XED)); }
static void toggle(u16 m) {
    u8 *lv = FW_LIVE_PTR;
    for (int id = 0; id <= 10; id++) if ((m >> id) & 1) lv[id] ^= 0x40;
    u8 *pl = (u8 *)ext_payload_current();               /* bits 12/13 = extra slot 1/2 (M6): byte +1 bit6 = off */
    for (int n = 0; n < 2 && pl; n++) {
        u8 *d = pl + (n ? PL_X2 : PL_X1);
        if ((m >> (12 + n)) & 1 && xtype_ok(d)) d[1] ^= 0x40;
    }
    stomp.presses++;
}
int stomp_led(int sw) {                  /* 1 = first block of that list is on (for LEDs/UI, M7) */
    const u8 *pl = lists(); u16 m = mask(pl, sw); const u8 *lv = FW_LIVE_PTR;
    for (int id = 0; id <= 10; id++) if ((m >> id) & 1) return !(lv[id] & 0x40);
    const u8 *pc = ext_payload_current();
    for (int n = 0; n < 2 && pc; n++) if ((m >> (12 + n)) & 1) return !(pc[(n ? PL_X2 : PL_X1) + 1] & 0x40);
    return 0;
}

/* ---- F2 (FEAT_STOMP2): own edge machine on the raw key state (pressed 0x2000354c+k, held ms 0x20014d38+4k [STATIC]) ----
   toggle mode: short press = list at release; held >= threshold = long list at the threshold (then no short action).
   momentary: press = listed blocks ON (previous on/off saved), release = previous state restored; long list ignored.
   tap+hold (mode 2, owner 12-27): short press = short list toggled at release (as toggle mode); held >= threshold = LONG
   list momentary (ON while held, previous state restored at release); the two are independent.
   Combo (both pressed / stock 0x10): no list actions, momentary restored. Scene/preset change while held: no restore. */
#define HELD_MS(k) (*(volatile u32 *)(0x20014d38u + 4u * (k)))
#define G18K (*(u8 **)(0x20003688u + 0x18))
static struct { u32 magic, key[2]; u16 mom[2], momx[2]; u8 prev[2], longdone[2], combo[2], armed; } f2;
static u32 cur_key(void) { return (u32)(G18K[1] & 0x7f) << 2 | (G18K[0x36] & 3); }
static void mom_on(int sw, u16 m) {          /* force ON, remember which were off */
    u8 *lv = FW_LIVE_PTR; u16 off = 0, xo = 0;
    for (int id = 0; id <= 10; id++) if ((m >> id) & 1) { if (lv[id] & 0x40) off |= 1u << id; lv[id] &= (u8)~0x40; }
    u8 *pl = (u8 *)ext_payload_current();
    for (int n = 0; n < 2 && pl; n++) {
        u8 *d = pl + (n ? PL_X2 : PL_X1);
        if ((m >> (12 + n)) & 1 && xtype_ok(d)) { if (d[1] & 0x40) xo |= 1u << n; d[1] &= (u8)~0x40; }
    }
    f2.mom[sw] = m; f2.momx[sw] = (u16)(off | xo << 12); f2.key[sw] = cur_key(); stomp.presses++;
}
static void mom_restore(int sw) {
    u16 m = f2.mom[sw]; f2.mom[sw] = 0;
    if (!m || f2.key[sw] != cur_key()) return;
    u8 *lv = FW_LIVE_PTR; u16 off = f2.momx[sw];
    for (int id = 0; id <= 10; id++) if ((m >> id) & 1 && (off >> id) & 1) lv[id] |= 0x40;
    u8 *pl = (u8 *)ext_payload_current();
    for (int n = 0; n < 2 && pl; n++) {
        u8 *d = pl + (n ? PL_X2 : PL_X1);
        if ((m >> (12 + n)) & 1 && (off >> (12 + n)) & 1 && xtype_ok(d)) d[1] |= 0x40;
    }
}
static u32 pair_stomp2(u32 r) {
    if (f2.magic != 0x46325354u) { memset(&f2, 0, sizeof f2); f2.magic = 0x46325354u; }
    static const u8 K[2] = { 0x1a, 0x19 };
    u8 dn[2] = { KEY_DOWN(K[0]) != 0, KEY_DOWN(K[1]) != 0 };
    if (!f2.armed) { f2.prev[0] = dn[0]; f2.prev[1] = dn[1]; f2.combo[0] = dn[0]; f2.combo[1] = dn[1]; f2.armed = 1; }  /* held on entry: ignored */
    if ((r & 0x10) || (dn[0] && dn[1])) {
        for (int sw = 0; sw < 2; sw++) { if (dn[sw] || f2.prev[sw]) f2.combo[sw] = 1; mom_restore(sw); }
        f2.prev[0] = dn[0]; f2.prev[1] = dn[1];
        return r & 0x10;                                         /* stock combo passes through */
    }
    const u8 *pl = lists();
    u32 t = pl && pl[PL_LONGT] ? pl[PL_LONGT] * 10u : 600u;
    for (int sw = 0; sw < 2; sw++) {
        int mode = pl ? (pl[PL_SWMODE] >> (2 * sw)) & 3 : 0;
        if (dn[sw] && !f2.prev[sw]) {                            /* press */
            f2.longdone[sw] = 0; f2.combo[sw] = 0;
            if (mode == 1) mom_on(sw, mask(pl, sw));
        } else if (dn[sw]) {                                     /* held */
            u16 lm = lmask(pl, sw);
            if (mode != 1 && lm && !f2.longdone[sw] && !f2.combo[sw] && HELD_MS(K[sw]) >= t) {
                if (mode == 2) mom_on(sw, lm); else toggle(lm);       /* 12-27 mode 2: hold = long list momentary */
                f2.longdone[sw] = 1;
            }
        } else if (f2.prev[sw]) {                                /* release */
            if (f2.mom[sw]) mom_restore(sw);
            else if (mode != 1 && !f2.longdone[sw] && !f2.combo[sw]) toggle(mask(pl, sw));
            f2.combo[sw] = 0;
        }
        f2.prev[sw] = dn[sw];
    }
    return 0;
}

/* call site 0x241a: FUN_ad6(0x1a DOWN, 0x19 UP, 0) */
u32 hk_fs_pair(u32 k1, u32 k2, u32 p3) {
    u32 r = ((u32 (*)(u32, u32, u32))STOCK(stock_hk_fs_pair))(k1, k2, p3);
    init();
    if (!stomp.active) { if (f2.magic == 0x46325354u) { mom_restore(0); mom_restore(1); f2.armed = 0; } return r; }
    if (feat_on(FEAT_STOMP2)) return pair_stomp2(r);
    if (r & 0x10) return r;
    const u8 *pl = ext_payload_scene(0);
    if (r & 1) toggle(mask(pl, 0));
    if (r & 4) toggle(mask(pl, 1));
    return 0;
}

/* call site 0x24b8: FUN_952(0x19 UP, 0x18 CTRL) */
u32 hk_fs_ctrl(u32 k1, u32 k2) {
    u32 r = ((u32 (*)(u32, u32))STOCK(stock_hk_fs_ctrl))(k1, k2);
    init();
    if (r & 0x10) { stomp.pending = 0; return r; }
    {   /* dormant (2026-12-18): no stomp lists in this preset and stomp mode off -> stock behaviour, untouched */
        const u8 *pl0 = lists();
        if (!stomp.active && !stomp.pending && !(pl0 && (mask(pl0, 0) | mask(pl0, 1) | mask(pl0, 2) | pl0[PL_STOMP + 6] |
                                                         (feat_on(FEAT_STOMP2) ? lmask(pl0, 0) | lmask(pl0, 1) | pl0[PL_SWMODE] : 0))))
            return r;
    }
    if (r & 4) { stomp.pending = 1; r &= ~4u; }
    if (r & 8) {
        r &= ~8u;
        if (stomp.pending) {
            stomp.pending = 0;
            const u8 *pl = lists();
            if (stomp.active || (pl && (mask(pl, 0) | mask(pl, 1) | mask(pl, 2) | pl[PL_STOMP + 6] |
                                        (feat_on(FEAT_STOMP2) ? lmask(pl, 0) | lmask(pl, 1) | pl[PL_SWMODE] : 0)))) {
                stomp.active ^= 1; stomp.changes++;
            }
        }
    }
    if (stomp.pending && !KEY_DOWN(0x18)) {
        stomp.pending = 0;
        const u8 *pl = lists();
        int mode = pl ? pl[PL_STOMP + 6] : 0;
        if (!stomp.active || mode == 0) r |= 4;           /* stock CTRL action, fired at release */
        else if (mode == 1) toggle(mask(pl, 2));
        else if (mode == 2) FW_CTRL_ACTION(10);           /* stock scene step: save scene, next (wrap 3 -> 1), load */
    }
    return r;
}

/* call site 0x4442 in the LED refresh FUN_4420: bl FUN_44ac (block/GLOBAL/SAVE/DOWN.G + CTRL LEDs, every tick) [STATIC].
   FUN_444e(idx, on) sets/clears bits in the 8-B shadow 0x2000a950; FUN_4420 then pushes changes over I2C.
   Stomp mode on page 0: DOWN = list L (byte 3), UP = list M (byte 4), CTRL = list C (ctrl mode 1 only), lit with mask 0x15
   (= the stock "CTRL block on" look, orange [HW]) when the first block of the list is on, dark otherwise.
   Stock rewrites byte 3 (FUN_4628) and CTRL every tick; byte 4 mask 0x15 (idx 0x12) has no stock writer -> cleared once
   on leaving (stomp.led). Dormant: stomp off and nothing to clear -> stock only. */
#define FW_LED      FWFN(0x444e, void, (u32, u32))
#define UI_PAGE     (*(volatile u8 *)0x20003680u)
void hk_led(void) {
    ((void (*)(void))STOCK(stock_hk_led))();
    init();
    if (!stomp.active || UI_PAGE != 0) {
        if (stomp.led) { FW_LED(0x12, 0); stomp.led = 0; }
        return;
    }
    stomp.led = 1;
    /* [HW] 2026-12-18: shadow byte 3 (idx 0x0f/0x11) = DOWN LED, byte 4 (idx 0x12/0x14) = UP LED (labels were swapped) */
    FW_LED(0x11, 0); FW_LED(0x0f, stomp_led(0));            /* DOWN = list L: all off, then mask 0x15 */
    FW_LED(0x14, 0); FW_LED(0x12, stomp_led(1));            /* UP = list M */
    const u8 *pl = lists();
    if (pl && pl[PL_STOMP + 6] == 1) { FW_LED(0x16, 0); FW_LED(0x15, stomp_led(2)); }   /* CTRL = list C */
}
