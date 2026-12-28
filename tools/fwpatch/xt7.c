/* xed7 (owner 2026-12-28): rules shared by the two on-pedal editors (block page xed.c, page 9 xp9.c). Flag xed + xslot.
     XT1 = the WAH-memory slot: drive (EFX) / modulation (MOD) models that fit WAH's memory (xslot_wahmem_ok); WAH is off
           while XT1 holds one (xslot.c x3_desc runs it in WAH's windows at any anchor).
     XT2 = the spare slot: delay (DLY) / reverb (RVB), own memory.
     Both entries are ALWAYS present in the editors, also when empty (descriptor type 0). An empty entry keeps its place in
     the descriptor's anchor byte once moved (XF_POS); untouched empty entries sit at XT1 = WAH's spot, XT2 = after RVB.
     Model scrolling (big-knob turn) walks NONE -> type A models -> type B models and offers only models that fit:
       XT1: WAH-memory allow-list + free CPU (its cost minus the WAH weight it frees), XT2: free CPU.
     Free CPU = budget - load of the chain with this entry empty (xslot_eval, one call per step; the walk itself only
     reads the weight table: the block-page encoder runs in the audio IRQ).
   XIP (flash gap), only called from xed.c / xp9.c. */
#include "fw.h"
#include "ext.h"
#include "feat.h"
#include "xslot.h"
#include "xt7.h"

#define G18  (*(u8 **)(0x20003688u + 0x18))
#define FW_DEFCOPY FWFN(0x629a, void, (int, int, u8 *, int))
#define DESC(id)   ((const u8 *)(0x2000aa74u + (id) * 0x28u))
u32 xslot_prepare(void) __attribute__((weak));
u32 xslot_eval(const u8 *, const u8 *, u32 *) __attribute__((weak));
int xslot_model_count(int) __attribute__((weak));
u32 xslot_cost(int, int) __attribute__((weak));
int xslot_wahmem_ok(int, int) __attribute__((weak));
u32 xslot_wah_w(void) __attribute__((weak));
u32 xslot_budget(void) __attribute__((weak));

static const u8 XT_BID[5] = { 0, 7, 8, 2, 6 };          /* descriptor type -> stock block id */
static const u8 TYPES[2][2] = { { 3, 4 }, { 1, 2 } };   /* XT1: EFX, MOD; XT2: DLY, RVB */

struct xt7_state xt7;

int xt_on(void) { return xslot_prepare && xslot_eval && xslot_cost && feat_on(FEAT_XED | FEAT_XSLOT); }
const u8 *xt_cur(int n) { const u8 *pl = ext_payload_current(); return pl ? pl + (n ? PL_X2 : PL_X1) : 0; }
u8 *xt_ed(int n) { return ext_payload_edit(G18[0x36] & 3) + (n ? PL_X2 : PL_X1); }
int xt_used(const u8 *x) { return x && x[0] >= 1 && x[0] <= 4 && x[2] <= 11; }
int xt_type(int n) { const u8 *x = xt_cur(n); return xt_used(x) ? x[0] : TYPES[n][0]; }   /* empty: icon type */
int xt_lit(int n) { const u8 *x = xt_cur(n); return xt_used(x) && !(x[1] & 0x40); }
int xt_anchor(int n) {
    const u8 *x = xt_cur(n);
    if (x && (xt_used(x) || (x[3] & XF_POS)) && x[2] <= 11) return x[2];
    return n ? 8 : 0;
}
int xt_legacy_repl(int n) { const u8 *x = xt_cur(n); return xt_used(x) && x[2] == 0 && (x[3] & XF_REPLACE); }
int xt_wahmem(void) {
    const u8 *x = xt_cur(0);
    return xt_on() && xt_used(x) && (x[0] == 3 || x[0] == 4) && xslot_wahmem_ok && xslot_wahmem_ok(x[0], x[1] & 0x3f);
}
void xt_set_anchor(int n, int id) {
    u8 *x = xt_ed(n);
    if (!xt_used(x)) { memset(x, 0, 24); }
    x[2] = (u8)id; x[3] = (u8)((x[3] & ~XF_REPLACE) | XF_POS);
}

/* free CPU for entry n: budget - load with entry n empty (the other entry as it is) */
static u32 room(int n) {
    u8 tmp[EXT_PAYLOAD]; const u8 *pl = ext_payload_current();
    if (!pl) return 0;
    memcpy(tmp, pl, EXT_PAYLOAD); memset(tmp + (n ? PL_X2 : PL_X1), 0, 24);
    u32 o, ld = xslot_eval(FW_LIVE_PTR, tmp, &o), b = xslot_budget ? xslot_budget() : 85001u;
    return ld < b ? b - ld : 0;
}
static int fits(int n, int t, int m, u32 rm) {
    if (xslot_model_count && m >= xslot_model_count(t - 1)) return 0;   /* no clone for it */
    if (n == 0) {
        if (!xslot_wahmem_ok || !xslot_wahmem_ok(t, m)) return 0;
        u32 c = xslot_cost(t, m), w = xslot_wah_w ? xslot_wah_w() : 0;
        return c <= rm + w;
    }
    return xslot_cost(t, m) <= rm;
}
/* list position: 0 = NONE, then (type, model 1..count-1) in TYPES order */
static int cnt(int t) { return xslot_model_count ? xslot_model_count(t - 1) : 0; }
static int pos_of(int n, const u8 *x) {
    if (!xt_used(x)) return 0;
    int p = 1;
    for (int i = 0; i < 2; i++) {
        int t = TYPES[n][i], c = cnt(t);
        if (x[0] == t) return p + (x[1] & 0x3f) - 1;
        p += c > 1 ? c - 1 : 0;
    }
    return 0;
}
static int at(int n, int p, int *t, int *m) {          /* list position -> type/model; 0 = NONE, -1 = past the end */
    if (p == 0) { *t = 0; *m = 0; return 0; }
    int q = p - 1;
    for (int i = 0; i < 2; i++) {
        int tt = TYPES[n][i], c = cnt(tt) - 1;
        if (c < 0) c = 0;
        if (q < c) { *t = tt; *m = q + 1; return 0; }
        q -= c;
    }
    return -1;
}
/* big-knob step dir (+1 / -1): next model that fits; NONE is always offered (removes the extra). 1 = changed. */
int xt_step(int n, int dir) {
    u8 *x = xt_ed(n);
    int p = pos_of(n, x), t, m;
    u32 rm = room(n);
    for (int q = p + dir; q >= 0; q += dir) {
        if (at(n, q, &t, &m) < 0) break;                    /* end of the list: stays */
        if (t && !fits(n, t, m, rm)) { xt7.n_skip++; continue; }
        int anc = xt_anchor(n); u8 off = (u8)(x[1] & 0x40);
        if (!t) { memset(x, 0, 24); x[2] = (u8)anc; x[3] = XF_POS; xt7.n_step++; return 1; }
        int was = x[0];
        x[0] = (u8)t; x[1] = (u8)(off | m); x[2] = (u8)anc; x[3] = (u8)(x[3] | XF_POS);   /* flags kept (legacy replace stays in WAH's place) */
        if (!was) x[1] = (u8)m;                             /* a new extra starts ON */
        const u8 *D = DESC(XT_BID[t]);
        if (*(const u32 *)(D + 0x1c) <= 20) FW_DEFCOPY(XT_BID[t], m, x + 4, 0);   /* stock defaults of that model */
        xt7.n_step++;
        return 1;
    }
    return 0;
}

/* page-9 block move (stock FUN_12ec) -> extras keep their place in the chain. old/new = chain order (12 ids, > 11 = none),
   sel = the block that was selected. Moved group = sel plus its old neighbours that are still glued to it on the same side
   in the new order (stock moves AMP + IR as a pair). An entry anchored on a block of the group re-anchors on the nearest
   block before it in the OLD order that is outside the group (the block it now follows); none (it was at the front) ->
   the first block of the new order outside the group. */
static int idx(const u8 *o, int id) { for (int p = 0; p < 12; p++) if (o[p] == id) return p; return -1; }
static int nb(const u8 *o, int p, int d) { for (int q = p + d; q >= 0 && q < 12; q += d) if (o[q] <= 11) return o[q]; return -1; }
void xt_reanchor(const u8 *old, const u8 *nw, int sel) {
    if (sel > 11 || idx(old, sel) < 0 || idx(nw, sel) < 0) return;
    u32 grp = 1u << sel;
    for (int d = -1; d <= 1; d += 2) {                   /* grow the group left / right while the neighbours stay glued */
        int c = sel;
        for (;;) {
            int a = nb(old, idx(old, c), d), b = nb(nw, idx(nw, c), d);
            if (a < 0 || a != b || (grp >> a & 1)) break;
            grp |= 1u << a; c = a;
        }
    }
    for (int n = 0; n < 2; n++) {
        if (xt_legacy_repl(n)) continue;
        int a = xt_anchor(n);
        if (!(grp >> a & 1)) continue;
        int na = -1;
        for (int c = a; ; ) { c = nb(old, idx(old, c), -1); if (c < 0) break; if (!(grp >> c & 1)) { na = c; break; } }
        if (na < 0) for (int p = 0; p < 12; p++) if (nw[p] <= 11 && !(grp >> nw[p] & 1)) { na = nw[p]; break; }
        if (na < 0 || na == a) continue;
        xt_set_anchor(n, na); xt7.n_reanchor++;
    }
}
