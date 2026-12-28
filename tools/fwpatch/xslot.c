/* M6 / R2 extra block slots (X1 = slot 6, X2 = slot 7), types DLY, RVB, EFX, MOD (F6).
   Clones of the stock slot code (built by tools/fw_slot_clone.py emit, at ITCM 0x36000) run on their own ITCM/DTCM
   windows (0x3e000/0x3f000, 0x2002e000/0x2002f000) and SDRAM work RAM; the clone reads a fake live buffer (copy of the
   live chunk with the X model + params overlaid) through its own pointer table. When the X model changes, the model's
   code/coef pages are relocated into the staging area (aligned words inside the original slot ranges rebased); the
   clone's stock loader then copies them in (relocated model table: src = staging). [EMULATED] tools/fw_xslot_tests.py */
#include "fw.h"
#include "ext.h"
#include "xslot.h"
#include "xslot_assets.h"
#include "weights.h"
#include "feat.h"
#define G18P (*(u8 **)(0x20003688u + 0x18))   /* [1] preset, [0x36] scene (ext.c G18) */

/* NX = 3 physical slots (2026-12-27, issue #2 step 2): physical slot 2 = WAH's own windows (ITCM 0x38000, DTCM 0x20028000,
   OCRAM work 0x20204000 16 KiB). Not a user slot: X1 or X2 with EFX/MOD @WAH+replace and an allow-listed model (XS3_OK_*)
   is placed there automatically (owner 2026-12-27: "just X1, X2 using the WAH memory"); its own slot stays free (spill may
   use it). xslot_active/xslot_over/guard report logical X1/X2 bits; router/xslot_anchor/run use physical slots. */
#define NX 3
static const struct xs_type XT[NX][XS_NTYPES] = XS_TYPES_INIT;
static const struct xs_orig XO[XS_NTYPES] = XS_ORIG_INIT;
static const u32 STAGING[NX] = { XS0_STAGING, XS1_STAGING, XS2_STAGING }, FAKEPTR[NX] = { XS0_FAKEPTR, XS1_FAKEPTR, XS2_FAKEPTR },
                 FAKELIVE[NX] = { XS0_FAKELIVE, XS1_FAKELIVE, XS2_FAKELIVE }, OUT[NX] = { XS0_OUT, XS1_OUT, XS2_OUT },
                 ITCM[NX] = { XS0_ITCM, XS1_ITCM, XS2_ITCM }, DTCM[NX] = { XS0_DTCM, XS1_DTCM, XS2_DTCM },
                 WORK[NX] = { XS0_WORK, XS1_WORK, XS2_WORK }, AUX[NX] = { XS0_AUX, XS1_AUX, XS2_AUX };
typedef void (*blockfn)(float *, float *, float *, float *);

/* layout keeps the offsets the tests read: typ +4, active +10, over +11, load +12, model +16 */
static struct { u32 magic; u8 typ[NX], staged[NX], active, over; u32 load; u8 model[NX], anchor[NX], zk[NX]; u32 zoff[NX]; u8 sg[NX], sgm[NX], first[NX], spact, swarn, sref;
                u8 ldm, lstop, x3own; u16 stall[NX]; u32 dprev, ldprev, ldused, step_est, ldsteps, sg_est; u8 meas; } xs;   /* core7c: load timing (appended) */
#ifndef ZF_CHUNK
#define ZF_CHUNK 0x400u            /* first-load bytes (zero-fill or copy) per audio block: DLY work 0x60000 -> 384 blocks = 64 ms,
   extra muted meanwhile. Was 0x2000 (core6): ~2 160 uncached SDRAM stores/block on top of the chain = estimated block
   overrun on the unit (12-20 xslot hang suspect, tools/fw_xslot_memcost.py); 1 KB = ~270 stores/block. */
#endif
/* Cycle-bounded first load (2026-12-20): SDRAM is uncached/device on the unit, so the per-store cost is unknown and the
   emulator (instruction counts) cannot see it. The loader works in LD_STEP pieces and stops for this block once
   CYCCNT says the time left (period - chain weight (measured cycles) - margin) is used up; >= 1 step per block.
   CYCCNT runs (stock SDK delay FUN_3814 enables it [STATIC]); if it did not, the ZF_CHUNK cap still applies. */
#define LD_CYC     (*(volatile u32 *)0xE0001004u)
#define LD_MARGIN  4000u
#define LD_STEP    0x100u
/* core7c (2026-12-20 night [HW]: guard shed X1 at 85 001 on 22C; budget+guard raised to 92 000 over USB -> overload lock-up):
   W_BUDGET = 85 % of the measured block period [HW M5]; the other 15 % are the audio IRQ outside the executor + main loop + USB.
   (1) GUARD CAP: the guard threshold never exceeds W_BUDGET, whatever budget/guard USB sets (admission may still be tuned).
   (2) The guard also times blocks that only stage/load (prepare bit 0x40), and sheds after GUARD_NL blocks there.
   (3) Load/stage work per block is bounded by MEASURED time: room = W_BUDGET - margin - (previous executor time - its load
   work); the load chunk is scaled to the room left (step_est = cycles per 256 B, max with slow decay; >= 16 B or no step),
   a stage piece (64 B, rebased) starts only if its own estimate fits (sg_est); no forced minimum step.
   No progress for LD_STALL blocks -> the slot is refused (over bit, "CPU LIMIT") until the next preset/scene change. */
#define LD_STEP_EST0 6000u         /* first guess for one 256 B uncached step: 64 loads x 40 + 64 stores x 30 + loop (memcost model) */
#define LD_SG_EST0 2000u           /* first guess for one 64 B stage piece (16 loads + 16 stores uncached + rebase) */
#define LD_STALL   12000u          /* 2 s at 6000 blocks/s */
#define GUARD_NL   4
/* Issue #2 (2026-12-27): descriptor byte +3 flags. XF_REPLACE with anchor WAH (block 0): while the extra is active the router
   skips the stock WAH call (in -> out) and WAH's weight leaves the load (the extra takes WAH's place). XF_TOE: the extra's
   on/off bit follows the WAH on/off bit (live byte 0 bit 6 = off; the EXP toe switch / auto-engage write it), so the clone
   does its own stock off/run-out. Bit 0 clear = old behaviour (byte was reserved, always 0). [EMULATED fw_xwah_tests.py] */
#define XF_REPLACE 0x01u
#define XF_TOE     0x02u
static u32 w_model(int wt, int m);
static u8 xs_repl;                  /* bit n: active extra n replaces WAH this block */
static u32 rep_wah(const u8 *d, const u8 *live) { return (d[3] & XF_REPLACE) && d[2] == 0 ? w_model(0, live[0]) : 0; }
static u32 xs_budget;               /* 0 = W_BUDGET; set over SysEx (M5 tuning), outside xs (not reset) */
/* S2 runtime overrun guard: router hk_exec times the executor (CYCCNT) while extras/spill are armed -> xslot_guard().
   Over the threshold (xs_guard, 0 = budget) -> leaky counter +1, else -1; at GUARD_N the next level is shed:
   1 spill tails off, 2 X2 off, 3 X1 off (levels with nothing to drop are skipped). Reset on preset/scene change.
   Stock blocks are never touched. Events counted, reported in XINFO (op 0x5A sub 6). */
#define GUARD_N 64                  /* ~10 ms of sustained overrun (6000 blocks/s) */
static struct { u32 key, events; u16 ovc; u8 shed; } gd;
static u32 xs_guard;
static u32 ld_room;
/* core7d: first-load trace (HW instrumentation, read-only PEEK by dev.py xtrace). Armed when a slot gets a new type (fresh
   state = first load). Per timed block (xslot_guard): executor cycles d, this block's load/stage work cycles, the room
   prepare allowed, phase per slot (2 bits: 1 staging, 2 zero/copy load, 3 running), guard threshold. Stats per phase
   (blocks, max d, sum d, blocks over the threshold, max load work), the first XL_RAW blocks raw, the 8 blocks before
   the first guard shed. Recording stops XL_RUN running blocks after a slot first runs unless the guard is counting an
   overrun (or at the shed + 8 more). */
#define XL_RAW 96
#define XL_RUN 64
struct xl_ent { u32 d, ldu, room; u8 ph, shed; u16 prog; };
struct xl_ph { u32 n, max, sum, over, ldmax; };
struct { u32 magic, blk, thr, shed_blk; u8 on, shed_ph, nraw, nshed; u32 run_n; struct xl_ph ph[4]; struct xl_ent raw[XL_RAW], last[8], pre[8]; } xl;
static u8 xl_cur;                   /* phase bits of the block prepare just set up */
static void xl_arm(void) { memset(&xl, 0, (u32)((u8 *)xl.raw - (u8 *)&xl)); xl.magic = 0x584c4430u; xl.on = 1; }   /* header + stats only (uncached SDRAM, audio IRQ) */
static void xl_rec(u32 d, int shed) {
    if (xl.magic != 0x584c4430u || !xl.on) return;
    struct xl_ent e = { d, xs.ldused, ld_room, xl_cur, (u8)shed, (u16)xs.ldsteps };
    int p = (xl_cur & 3) ? (xl_cur & 3) : (xl_cur >> 2 & 3);       /* slot 0's phase, else slot 1's */
    struct xl_ph *h = &xl.ph[p];
    h->n++; h->sum += d; if (d > h->max) h->max = d; if (d > xl.thr) h->over++; if (xs.ldused > h->ldmax) h->ldmax = xs.ldused;
    if (xl.nraw < XL_RAW) xl.raw[xl.nraw++] = e;
    xl.last[xl.blk & 7] = e; xl.blk++;
    if (shed && !xl.nshed) { xl.nshed = 1; xl.shed_blk = xl.blk; xl.shed_ph = (u8)p; for (int i = 0; i < 8; i++) xl.pre[i] = xl.last[(xl.blk + i) & 7]; }
    if (p == 3 && ++xl.run_n >= XL_RUN && !gd.ovc) xl.on = 0;          /* keep going while the guard counts an overrun */
    if (xl.nshed && xl.blk >= xl.shed_blk + 8) xl.on = 0;
}
static u32 guard_thr(void) { u32 t = xs_guard ? xs_guard : xslot_budget(); return t < W_BUDGET ? t : W_BUDGET; }   /* core7c (1) cap */

/* weights (M6, PROVISIONAL emulated instr/block; M5 replaces the table with measured cycles) */
static const u16 WT[] = { W_TABLE_INIT };
static const u8 WOFF[W_NTYPES] = { W_OFF_INIT }, WCNT[W_NTYPES] = { W_CNT_INIT }, WBYTE[W_NTYPES] = { W_BYTE_INIT };
#define WT_DLY 4
static const u8 WTI[4] = { 4, 5, 2, 3 };    /* payload type t (0 DLY, 1 RVB, 2 EFX, 3 MOD) -> weights type index */
#define WX(t, m) w_model(WTI[(t) & 3], (m))
/* F6 data pack (tables + initial ctl/par images): flash gap -> SDRAM once per boot, from the preset-load hook (main
   context; the audio IRQ never reads XIP: the stock code programs flash). Until done/valid: no extra, no spill. */
static u8 xs_data_ok;
static u32 xs_crc32(const u8 *p, u32 n) {
    u32 c = 0xffffffffu;
    while (n--) { c ^= *p++; for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xedb88320u & -(c & 1u)); }
    return ~c;
}
extern volatile u32 flash_busy __attribute__((weak));
void xslot_data_init(void) {
    rt_init();
    if (xs_data_ok) return;
    if (&flash_busy && flash_busy) return;          /* core7b: pack is in XIP flash -> retry at the next preset load */
    const u32 *h = (const u32 *)XS_DATA_FLASH;
    if (h[0] != XS_DATA_MAGIC || h[1] != XS_DATA_LEN || xs_crc32((const u8 *)h + 16, XS_DATA_LEN - 16) != h[2]) { xs_data_ok = 2; return; }
    memcpy((void *)XS_DATA_HOME, h, XS_DATA_LEN);
    xs_data_ok = 1;
}
int xslot_data_state(void) { return xs_data_ok; }   /* 0 not yet, 1 ok, 2 bad pack */
static u32 w_model(int wt, int m) { m &= 0x3f; if ((u32)m >= WCNT[wt]) m = 0; return WT[WOFF[wt] + m]; }
/* chain load: every overlay slot counts with its model whether on or off (a footswitch may turn it on later) */
static u32 chain_load(const u8 *live) {
    u32 sum = W_RESIDENT;
    for (int t = 0; t < W_NTYPES; t++) sum += w_model(t, live[WBYTE[t]]);
    return sum;
}

static u32 rebase(u32 v, const struct xs_orig *o, int n) {
    if (v - o->itcm < 0x1000u) return ITCM[n] + (v - o->itcm);
    if (v - o->dtcm < 0x1000u) return DTCM[n] + (v - o->dtcm);
    if (v - o->work < o->work_len) return WORK[n] + (v - o->work);
    if (o->extra_len && v - o->extra < o->extra_len) return AUX[n] + (v - o->extra);
    return v;
}

static u32 ctl_model(const struct xs_type *T) { return ((const u8 *)T->ctl)[0] & 0x3f; }
/* Staging (model code/coef pages relocated for slot n) runs in SG_STEPS chunks of 0x200 B, one per audio block (was 2 x 4 KB
   copy + rebase in one block: +65k instr [EMULATED]; now ~+4k per block). The clone keeps seeing its old model byte until the staging is complete
   (prepare), and a new staging starts only while the clone's loader is idle -> the loader never reads half-staged pages. */
#define SG_STEPS 128                /* 2 pages x 64 pieces of 64 B (core7c: fits small rooms; was 32 x 256 B) */
#define SG_CH (0x2000 / SG_STEPS)
static void stage_step(int n, int t) {          /* xs.sg[n] = next step + 1 (0 = idle) */
    const struct xs_orig *o = &XO[t];
    int model = xs.sgm[n]; if ((u32)model >= o->n) model = 0;  /* stock loader clamps >= count to 0 (E10) */
    int i = xs.sg[n] - 1, page = i / (SG_STEPS / 2), q = i % (SG_STEPS / 2), pg = 0;
    const u32 *e = (const u32 *)(o->tab + model * o->stride);
    for (u32 k = 0; k + 3 <= o->stride / 4; k += 3) {
        u32 dst = e[k], src = e[k + 1], len = e[k + 2];
        if (!len || !src || (dst != o->itcm && dst != o->dtcm)) continue;
        if (pg++ != page) continue;
        u32 *p = (u32 *)(STAGING[n] + (dst == o->itcm ? 0 : 0x1000) + q * SG_CH);
        const u32 *sp = (const u32 *)(src + q * SG_CH);            /* fused copy + rebase: no read-back of uncached SDRAM */
        for (u32 w = 0; w < SG_CH / 4; w++) p[w] = rebase(sp[w], o, n);
    }
    if (++xs.sg[n] > SG_STEPS) { xs.sg[n] = 0; xs.staged[n] = (u8)model; }
}
static int loader_idle(const struct xs_type *T) { const u8 *c = (const u8 *)T->ctl; return c[0] == c[1] && c[1] == c[2]; }

/* ---- M8 spillover across models (FEAT_SPILL) ----------------------------------------------------------------------
   Per type k (0 DLY block 7 / X1, 1 RVB block 8 / X2): two instances, inst 0 = stock slot, inst 1 = clone (X slot k, only
   while the payload does not use that X slot: extras win). One instance is LIVE (live model + params + chain input), at
   most one is TAIL (held old model + params, input 0, wet output added at the same chain position). A model change
   (live model != LIVE's model) swaps roles: LIVE -> TAIL, the other instance -> LIVE (a running tail is cut, as stock).
   The stock slot as TAIL sees the held byte/params: they are swapped into the live buffer only around its call (the slot
   fn reads live+7/+8 each call [STATIC mg_slot_dly]). F3 (core7): tail ends below -70 dBFS for 0.5 s or after 10 s (was
   -100 dBFS / 12 s), both tunable (op 0x5A sub 11, RAM). Budget: a spill costs its TAIL model while a tail runs + OVH only
   (the live model is a chain block either way, counted by chain_load). [EMULATED] */
static float sp_thr;               /* .bss, 0 = default: sum of squares over 8 L + 8 R = 16 x mean square (-70 dBFS) */
static u32 sp_cap;                 /* samples, 0 = default 10 s (no initialised RW data in the ITCM blob) */
#define SP_THR_DEF (16 * 1e-7f)
#define SP_CAP_DEF (48000u * 10)
void xslot_spill_cfg(u32 db, u32 sec) {        /* db = -dBFS (40..120), sec = 1..60 */
    float t = 16.0f; for (u32 i = 0; i < db; i++) t *= 0.794328235f;      /* 10^(-1/10) per dB */
    sp_thr = t; sp_cap = 48000u * sec;
}
static struct { u8 init[2], live[2], cur[2], held[2], curp[2][9], heldp[2][9]; s8 tail[2]; u32 quiet[2], age[2]; } sp;
static u8 sdesc[2][24];
int spill_engaged(int k) { return sp.init[k] && (sp.live[k] == 1 || sp.tail[k] >= 0); }
static void spill_reset(int k) { sp.live[k] = 0; sp.tail[k] = -1; }
static const u8 *spill_prepare(int k, const u8 *live, const u8 *pd, int on) {
    const struct xs_orig *o = &XO[k]; int id = o->byte;
    u8 m = live[id];
    if (!on || (pd && pd[0])) {                                 /* flag off or X slot used by an extra: stock */
        sp.init[k] = 1; spill_reset(k); sp.cur[k] = m; memcpy(sp.curp[k], live + o->pcount, o->plen); return 0;
    }
    if (!sp.init[k]) { sp.init[k] = 1; spill_reset(k); sp.cur[k] = m; memcpy(sp.curp[k], live + o->pcount, o->plen); }
    if ((m & 0x3f) != (sp.cur[k] & 0x3f)) {                     /* model change: LIVE -> TAIL, other -> LIVE */
        sp.tail[k] = (s8)sp.live[k]; sp.held[k] = sp.cur[k]; memcpy(sp.heldp[k], sp.curp[k], o->plen);
        sp.quiet[k] = sp.age[k] = 0; sp.live[k] ^= 1;
    }
    sp.cur[k] = m; memcpy(sp.curp[k], live + o->pcount, o->plen);
    u8 *d = sdesc[k];
    if (sp.live[k] == 1) { d[1] = m; memcpy(d + 4, live + o->pcount, o->plen); }
    else if (sp.tail[k] == 1) { d[1] = sp.held[k]; memcpy(d + 4, sp.heldp[k], o->plen); }
    else return (const u8 *)1;                                  /* clone idle: keep its state, do not run / weigh it */
    d[0] = (u8)(k + 1); d[2] = (u8)id; d[3] = 0;
    return d;
}

                                    /* ld_room: cycles this block's load/stage work may still use (set in xslot_prepare) */
static u32 ld_left(void) { return ld_room > xs.ldused ? ld_room - xs.ldused : 0; }
static int ld_go_sg(void) { return xs.sg_est <= ld_left(); }
static u32 est_upd(u32 est, u32 c) { est = c > est ? c : est - est / 64; return est < 200 ? 200 : est; }   /* max, slow decay */
static void ld_done(u32 t0, u32 bytes) {        /* bytes = 0: one stage piece */
    u32 c = LD_CYC - t0; xs.ldused += c; xs.ldsteps++;
    if (!bytes) xs.sg_est = est_upd(xs.sg_est, c);
    else xs.step_est = est_upd(xs.step_est, (u32)((unsigned long long)c * LD_STEP / bytes));
}
static void ld_stall(int n, u32 prog) {          /* no load/stage step for slot n in this block */
    if (xs.ldsteps != prog) { xs.stall[n] = 0; return; }
    if (++xs.stall[n] >= LD_STALL) { xs.lstop |= 1u << n; xs.stall[n] = 0; }
}
/* ---- WAH-memory placement (issue #2 step 2, internally "X3" = physical slot 2) ------------------------------------------
   The first of X1/X2 that is EFX/MOD, anchor WAH, REPLACE, allow-listed model runs in WAH's windows (x3src = its logical
   slot). As soon as it is admitted (armed) the router executor runs and skips WAH; its first load writes WAH's windows only
   once the router executor is active (x3_exec_ok). Release (descriptor gone/changed, refused, shed, flags off): WAH ctl
   0x20002460 {wanted, loaded, requested, count, phase} gets loaded = 0xff + phase 0, its load progress 0 and its fade
   counter (state 0x200023e8 + 0x4c + 8) = 0x7f -> FUN_edac skips the fade-out (which would run the model code in the
   window) and reloads WAH's model muted (dry copy) before WAH's own code runs again [STATIC dec_t4_ldr.c]. */
#define WAH_CTL   ((volatile u8 *)0x20002460u)
#define WAH_ST    0x200023e8u
static int x3_allowed(const u8 *d) {
    if (d[0] != 3 && d[0] != 4) return 0;
    unsigned long long ok = d[0] == 3 ? XS3_OK_EFX : XS3_OK_MOD; int m = d[1] & 0x3f;
    return m && (ok >> m & 1) && XT[2][d[0] - 1].entry;
}
static s8 x3src = -1;                /* logical slot (0 X1, 1 X2) placed in WAH's windows this block, -1 none */
#ifndef WAH_MEM_SLOTS
#define WAH_MEM_SLOTS 1              /* owner 2026-12-27: one at a time -> only X1 may use WAH's memory until it is proven on HW;
                                        2 = X1 or X2 (the code handles both; tests needed first) */
#endif
/* xed7 (owner 2026-12-28, flag xed): XT1 = "the WAH-memory slot". X1 EFX/MOD with an allow-listed model ALWAYS runs in
   WAH's windows, at any anchor (independent position; WAH is skipped and its weight freed wherever XT1 sits). X1 EFX/MOD
   outside the allow-list is refused (own memory = the uncached overload case, xed3 [HW]). Flag off: step-2 rule (anchor
   WAH + REPLACE only). */
static int xed7_on(void) { return feat_on(FEAT_XED); }
static const u8 *x3_desc(const u8 *pl, s8 *src) {
    *src = -1;
    int anyp = pl && xed7_on();
    for (int k = 0; pl && k < WAH_MEM_SLOTS; k++) {
        const u8 *d = pl + (k ? PL_X2 : PL_X1);
        if (((anyp && d[2] <= 11) || (d[2] == 0 && (d[3] & XF_REPLACE))) && x3_allowed(d)) { *src = (s8)k; return d; }
    }
    return 0;
}
static int x1_own_refused(const u8 *d, int n) {      /* xed7: X1 EFX/MOD that cannot use WAH's memory is never run */
    return n == 0 && d && (d[0] == 3 || d[0] == 4) && xed7_on();
}
static u32 logical(u32 b) {          /* physical slot bits -> X1/X2 bits */
    u32 r = b & 3u;
    if ((b & 4u) && x3src >= 0) r |= 1u << x3src;
    return r;
}
int router_is_active(void) __attribute__((weak));
static int x3_exec_ok(void) { return router_is_active && router_is_active(); }
static void x3_release(void) {
    if (!xs.x3own) return;
    xs.x3own = 0; xs.typ[2] = 0; xs.sg[2] = 0; xs.zk[2] = 0; xs.staged[2] = 0xff;
    WAH_CTL[1] = 0xff; WAH_CTL[4] = 0;
    *(volatile u32 *)(WAH_ST + 0x2c) = 0; *(volatile u32 *)(WAH_ST + 0x30) = 0;
    *(volatile u32 *)(WAH_ST + 0x4c + 8) = 0x7f;
}
u32 xslot_prepare(void) {
    rt_init();
    if (xs.magic != 0x58534c54u) { memset(&xs, 0, sizeof xs); xs.magic = 0x58534c54u; xs.staged[0] = xs.staged[1] = xs.staged[2] = 0xff; xs.step_est = LD_STEP_EST0; xs.sg_est = LD_SG_EST0; }
    const u8 *pl = ext_payload_current();
    const u8 *live = FW_LIVE_PTR;
    xs.active = 0; xs.over = 0;
    u32 load = chain_load(live);
    int xon = feat_on(FEAT_XSLOT), son = feat_on(FEAT_SPILL);
    u32 key = 0x100u | (u32)(G18P[1] & 0x7f) << 2 | (G18P[0x36] & 3);
    if (gd.key != key) { gd.key = key; gd.shed = 0; gd.ovc = 0; xs.lstop = 0; xs.stall[0] = xs.stall[1] = xs.stall[2] = 0; xs.dprev = 0; xs.meas = 0; }   /* S2: new preset/scene -> full set again */
    {   /* (3) measured room for load/stage work in this block */
        u32 base = xs.dprev > xs.ldused ? xs.dprev - xs.ldused : 0;   /* ldused = previous block's load work (in dprev) */
        if (base < load) base = load;
        ld_room = xs.meas && W_BUDGET > LD_MARGIN + base ? W_BUDGET - LD_MARGIN - base : 0;   /* no measurement yet (first
           block after a preset/scene change, or cpum active): measure only, no load work */
        xs.ldprev = xs.ldused; xs.ldused = 0; xs.ldm = 0;
    }
    if (gd.shed >= 1) son = 0;
    xs.spact = 0; xl_cur = 0; xs_repl = 0;
    if (!xon && !son) { xs.swarn = xs.sref = 0; spill_reset(0); spill_reset(1); sp.init[0] = sp.init[1] = 0; xs.load = load; x3_release(); return 0; }   /* stock chain */
    int wah_free = 0, x3arm = 0;                                /* WAH weight already taken off / WAH's windows in use */
    s8 src; const u8 *dw = x3_desc(xon ? pl : 0, &src);
    if (src != x3src && xs.x3own) x3_release();                 /* a different X slot (or none) wants WAH's windows: fresh */
    x3src = src;
    for (int n = 0; n < NX; n++) {
        const u8 *d = n == 2 ? dw : n == x3src ? 0 : xon && pl ? pl + (n ? PL_X2 : PL_X1) : 0;   /* placed one: phys. slot 2 */
        if (d && !d[0]) d = 0;
        int is_sp = 0;
        if (n == 2) {
            if (!d) { xs.typ[2] = 0; continue; }
        } else if (!d) {                                        /* X slot n free -> spill of type n may use it */
            const u8 *s = spill_prepare(n, live, d, son);
            if (s == (const u8 *)1) continue;                   /* idle clone keeps its loaded state */
            if (s) { d = s; is_sp = 1; }
        } else if (n < 2) spill_prepare(n, live, d, 0);
        int t = d ? (int)d[0] - 1 : -1;
        if (t < 0 || t >= XS_NTYPES || d[2] > 11 || xs_data_ok != 1 || (t >= 2 && !(d[1] & 0x3f))) { xs.typ[n] = 0; continue; }   /* EFX/MOD model 0 = bypass (stock reloads 1) */
        if (!is_sp && x1_own_refused(d, n)) { xs.over |= 1u; continue; }   /* xed7 */
        if (!is_sp && gd.shed >= 3 - (n == 2 ? x3src : n)) { xs.over |= 1u << n; if (n == 2) xs.typ[2] = 0; continue; }   /* S2: shed (level 2 = X2, 3 = X1; logical) */
        if (xs.lstop >> n & 1) { if (!is_sp) xs.over |= 1u << n; if (n == 2) xs.typ[2] = 0; continue; }   /* core7c: load stalled -> refused */
        u32 wx = W_XS_OVH;                                      /* over budget -> stays bypassed (newest = X2 first) */
        if (!is_sp) wx += WX(t, d[1]);
        else if (sp.tail[n] >= 0) wx += WX(t, sp.held[n]);   /* F3: only the running tail costs extra */
        u32 rw = is_sp || wah_free ? 0 : n == 2 ? w_model(0, live[0]) : rep_wah(d, live);   /* #2: replacing WAH frees its weight once; WAH memory = WAH skipped (xed7: any anchor) */
        if (load + wx - rw > xslot_budget()) {                  /* spill: back to stock, own warning bit (F4) */
            if (is_sp) { spill_reset(n); xs.sref |= 1u << n; } else xs.over |= 1u << n;
            if (n == 2) xs.typ[2] = 0;
            continue;
        }
        if (rw) wah_free = 1;
        if (n == 2) { x3arm = 1; xs.x3own = 1; }               /* from here on WAH's windows belong to X3 (router skips WAH) */
        if (is_sp) xs.sref &= ~(1u << n);
        load += wx - rw;
        const struct xs_type *T = &XT[n][t];
        const struct xs_orig *o = &XO[t];
        if (xs.typ[n] != t + 1) {                                 /* new type in this slot: fresh state */
            memcpy((void *)T->ctl, (const void *)T->ctl0, T->ctl_len);
            memcpy((void *)T->par, (const void *)T->par0, T->par_len);
            xs.typ[n] = (u8)(t + 1); xs.staged[n] = 0xff; xs.sg[n] = 0; xs.zk[n] = 0; xs.first[n] = 1;
            xl_arm();                                             /* core7d: trace this first load */
        }
        u32 *fp = (u32 *)FAKEPTR[n];
        memcpy(fp, (const void *)0x20003688, 0x40); fp[0] = FAKELIVE[n];
        u8 *fl = (u8 *)FAKELIVE[n];
        memcpy(fl, live, 0x8e);
        memcpy(fl + o->pcount, d + 4, o->plen);
        int want = d[1] & 0x3f;
        if (!xs.sg[n] && !xs.zk[n] && want != xs.staged[n] && (xs.first[n] || loader_idle(T))) { xs.sgm[n] = (u8)want; xs.sg[n] = 1; }
        u32 prog = xs.ldsteps;
        if (xs.sg[n] && ld_go_sg()) { u32 t0 = LD_CYC; stage_step(n, t); ld_done(t0, 0); }
        u8 offb = !is_sp && (d[3] & XF_TOE) ? (live[0] & 0x40) : (d[1] & 0x40);   /* #2: toe switch = WAH on/off bit */
        fl[o->byte] = (u8)(offb | (xs.staged[n] == 0xff ? want : xs.staged[n]));   /* clone sees a fully staged model */
        if (xs.first[n]) {                   /* first use (windows empty): stage, then load the record, muted until done */
            if (xs.sg[n] || xs.staged[n] == 0xff || (n == 2 && !x3_exec_ok())) {   /* X3: no window write before the router owns the chain */ xs.anchor[n] = d[2]; xs.model[n] = (u8)want; xs.ldm |= 1u << n; ld_stall(n, prog); xl_cur |= (u8)(1u << 2 * n); continue; }
            int m = xs.staged[n];
            u8 *ctl = (u8 *)T->ctl; ctl[0] = ctl[1] = ctl[2] = (u8)m;   /* wanted/loaded/requested (as the boot load) */
            xs.zk[n] = 1; xs.zoff[n] = 0; xs.first[n] = 0;           /* record triple index + 1 */
        }
        if (xs.zk[n]) {      /* incremental first load: triples in table order, ZF_CHUNK bytes per block */
            const u32 *e = (const u32 *)(T->tab + (ctl_model(T) * o->stride));   /* (ctl = staged model) */
            u32 budget = ZF_CHUNK;
            while (budget && xs.zk[n] && xs.zk[n] - 1 + 3 <= o->stride / 4) {
                u32 k = xs.zk[n] - 1;
                if (!e[k + 2]) { xs.zk[n] += 3; xs.zoff[n] = 0; continue; }
                u32 fit = (u32)((unsigned long long)ld_left() * LD_STEP / xs.step_est) & ~3u;   /* bytes that fit the time left */
                u32 c = e[k + 2] - xs.zoff[n]; if (c > budget) c = budget; if (c > LD_STEP) c = LD_STEP;
                if (c > fit) { if (fit < 16) break; c = fit; }        /* measured time left in this block used up */
                u32 t0 = LD_CYC;
                if (e[k + 1]) memcpy((void *)(e[k] + xs.zoff[n]), (const void *)(e[k + 1] + xs.zoff[n]), c);   /* copies chunked too */
                else memset((void *)(e[k] + xs.zoff[n]), 0, c);
                ld_done(t0, c);
                xs.zoff[n] += c; budget -= c;
                if (xs.zoff[n] >= e[k + 2]) { xs.zk[n] += 3; xs.zoff[n] = 0; }
            }
            if (xs.zk[n] - 1 + 3 > o->stride / 4) xs.zk[n] = 0;         /* done */
            else { xs.anchor[n] = d[2]; xs.model[n] = d[1] & 0x3f; xs.ldm |= 1u << n; ld_stall(n, prog); xl_cur |= (u8)(2u << 2 * n); continue; }   /* still loading: muted (not run) */
        }
        xs.stall[n] = 0;
        if (xs.sg[n]) xs.ldm |= 1u << n;                       /* re-staging a new model while the old one runs */
        xs.anchor[n] = d[2]; xs.model[n] = xs.staged[n];          /* the model the clone actually runs (lane-B dry rule) */
        if (is_sp) xs.spact |= 1u << n; else { xs.active |= 1u << n; if ((d[3] & XF_REPLACE) && !d[2]) xs_repl |= (u8)(1u << n); }
        xl_cur |= (u8)(3u << 2 * n);
    }
    if (!x3arm) x3_release();                                   /* X3 gone (or refused): WAH reloads its own model */
    xs.load = load;
    /* F4 prediction: spill armed for type k, X slot k free, no tail running -> would the current model fit as a tail? */
    xs.swarn = 0;
    for (int k = 0; k < 2 && son; k++) {
        const u8 *d = xon && pl ? pl + (k ? PL_X2 : PL_X1) : 0;
        if ((d && d[0]) || (sp.init[k] && sp.tail[k] >= 0)) continue;
        if (load + WX(k, live[XO[k].byte]) + W_XS_OVH > xslot_budget()) xs.swarn |= 1u << k;
    }
    return xs.active | (son ? 0x80u : 0u) | (xs.ldm ? 0x40u : 0u) | (x3arm ? 0x20u : 0u);   /* bit 5: X3 armed -> router
       executor on (WAH must never run from the stock executor while X3 holds its windows) */   /* bit 7: M8 armed -> router executor always on (no stock
       handover at a change); bit 6: staging/loading only -> router times the block for the guard, executor stays stock */
}

/* admission for a candidate payload (editor / GUI): returns the load, *over = bits refused (same rule as prepare) */
u32 xslot_eval(const u8 *live, const u8 *pl, u32 *over) {
    u32 load = chain_load(live), o = 0; int wah_free = 0;
    s8 src; const u8 *dw = x3_desc(pl, &src);
    for (int n = 0; n < NX && pl; n++) {                        /* same order as prepare: placed slot last */
        const u8 *d = n == 2 ? dw : n == src ? 0 : pl + (n ? PL_X2 : PL_X1);
        if (!d) continue;
        int t = (int)d[0] - 1;
        if (t < 0 || t >= XS_NTYPES || d[2] > 11) continue;
        if (x1_own_refused(d, n)) { o |= 1u; continue; }   /* xed7 */
        u32 wx = WX(t, d[1]) + W_XS_OVH, rw = wah_free ? 0 : n == 2 ? w_model(0, live[0]) : rep_wah(d, live);
        if (load + wx - rw > xslot_budget()) o |= 1u << (n == 2 ? src : n); else { load += wx - rw; if (rw) wah_free = 1; }
    }
    if (over) *over = o;
    return load;
}
int xslot_model_count(int t) { return t >= 0 && t < XS_NTYPES ? (int)XO[t].n : 0; }
/* xed7 editors (xt7.c): code = descriptor type 1..4. Cost of that model as an extra (incl. overhead) and whether it may
   run in WAH's memory (XT1 rule); the WAH weight comes off when XT1 holds a WAH-memory model (as in prepare). */
u32 xslot_cost(int code, int m) { return code >= 1 && code <= 4 ? WX(code - 1, m) + W_XS_OVH : 0; }
int xslot_wahmem_ok(int code, int m) { u8 d[2] = { (u8)code, (u8)m }; return x3_allowed(d); }
u32 xslot_wah_w(void) { return w_model(0, FW_LIVE_PTR[0]); }

/* F4: bit k = a spill tail of type k (0 DLY, 1 RVB) would not fit now; bit k+2 = the last one was refused (latched until
   a tail of that type is admitted again) */
u32 xslot_spill_warn(void) { return xs.magic == 0x58534c54u ? (u32)(xs.swarn | xs.sref << 2) : 0; }
static int guard_level_has(int l) {
    if (l == 1) return xs.spact || spill_engaged(0) || spill_engaged(1);
    return (logical(xs.active | xs.ldm) >> (3 - l)) & 1;
}
void xslot_guard(u32 cycles) {
    if (cycles > 2000000u) return;                                /* CYCCNT reset inside the window (SDK delay) */
    xs.dprev = cycles; xs.meas = 1;    /* CYCCNT stopped (reads 0): base falls back to the weights, chunks to ZF_CHUNK */
    u32 thr = guard_thr(); xl.thr = thr;
    if (cycles <= thr) { if (gd.ovc) gd.ovc--; xl_rec(cycles, 0); return; }
    if (++gd.ovc < (xs.ldm ? GUARD_NL : GUARD_N) || gd.shed >= 3) { xl_rec(cycles, 0); return; }
    gd.ovc = 0; gd.events++;
    while (gd.shed < 3) { gd.shed++; if (guard_level_has(gd.shed)) break; }
    xl_rec(cycles, gd.shed);
}
u32 xslot_shed(void) { return gd.shed | (gd.events & 0xffffffu) << 8; }   /* S2 report: level | events << 8 */
void xslot_set_guard(u32 g) { xs_guard = g; }
u32 xslot_over(void) { return xs.magic == 0x58534c54u ? logical(xs.over) : 0; }     /* bit n: extra n refused (budget) -> M7 warning */
u32 xslot_load(void) { return xs.load; }     /* weight meter (instr/block) */
void xslot_set_budget(u32 b) { xs_budget = b; }
u32 xslot_budget(void) { return xs_budget ? xs_budget : W_BUDGET; }
u32 xslot_active(void) { return xs.magic == 0x58534c54u ? logical(xs.active) : 0; }

int xslot_replaced(int id) { return id == 0 && xs.magic == 0x58534c54u && ((xs_repl & xs.active) || xs.x3own) ? 1 : 0; }   /* #2 */
int xslot_anchor(int n) { return (xs.active >> n) & 1 ? xs.anchor[n] : -1; }

/* Lane B = wet only, same method as the router (click fix 2026-12-18): the model's internal dry target stays 1 (it glides
   that gain one-pole per block, so switching it 1<->0 on a lane change clicked); on lane B the input is subtracted
   afterwards. DLY 5 REVERSE ignores the dry target (100 % processed) -> used as is [EMULATED fw_router_click_models]. */
#define XS_NODRY_DLY (1u << 5)
#define XS_NODRY_MOD ((1u << 4) | (1u << 10) | (1u << 11) | (1u << 15))   /* same rule as router.c has_dry [EMULATED] */
static int xs_has_dry(int n) {
    int t = xs.typ[n], m = xs.model[n];
    return t == 2 || (t == 1 && !(XS_NODRY_DLY >> m & 1)) || (t == 4 && !(XS_NODRY_MOD >> m & 1));   /* EFX: 100 % processed */
}
#define DRYPAR(n) (xs.typ[n] != 3)            /* FUN_14a56 sets par+0x14 (dry gain) for MOD/DLY/RVB, not EFX [STATIC] */
static void clone_io(int n, const float *iL, const float *iR, float *oL, float *oR) {   /* clone, internal dry 1 */
    const struct xs_type *T = &XT[n][xs.typ[n] - 1];
    if (DRYPAR(n)) *(float *)(T->par + 0x14) = 1.0f;
    ((blockfn)(T->entry | 1))((float *)iL, (float *)iR, oL, oR);
}
/* router run(): stock DLY (k 0) / RVB (k 1) position while M8 is engaged -> out = LIVE(in) + TAIL(0). Returns 1 if handled. */
int spill_block(int k, float *iL, float *iR, float *oL, float *oR, blockfn stock) {
    if (!spill_engaged(k)) return 0;
    float tL[8], tR[8], cL[8], cR[8], zL[8], zR[8];
    for (int i = 0; i < 8; i++) zL[i] = zR[i] = 0.0f;       /* fresh zeros each call (slot fns may work in place) */
    const struct xs_orig *o = &XO[k]; u8 *lv = FW_LIVE_PTR; int id = o->byte, ready = xs.spact >> k & 1;
    if (sp.live[k] == 0) stock(iL, iR, oL, oR);
    else if (ready) { clone_io(k, iL, iR, cL, cR); for (int i = 0; i < 8; i++) { oL[i] = cL[i]; oR[i] = cR[i]; } }
    else for (int i = 0; i < 8; i++) { oL[i] = iL[i]; oR[i] = iR[i]; }          /* clone still loading: dry only */
    if (sp.tail[k] < 0) return 1;
    if (sp.tail[k] == 0) {                                      /* stock slot carries the tail: old byte/params around the call */
        u8 b = lv[id], pb[9]; memcpy(pb, lv + o->pcount, o->plen);
        lv[id] = sp.held[k]; memcpy(lv + o->pcount, sp.heldp[k], o->plen);
        stock(zL, zR, tL, tR);
        lv[id] = b; memcpy(lv + o->pcount, pb, o->plen);
    } else if (ready) clone_io(k, zL, zR, tL, tR);
    else return 1;
    float e = 0;
    for (int i = 0; i < 8; i++) { oL[i] += tL[i]; oR[i] += tR[i]; e += tL[i] * tL[i] + tR[i] * tR[i]; }
    sp.quiet[k] = e < (sp_thr > 0 ? sp_thr : SP_THR_DEF) ? sp.quiet[k] + 8 : 0; sp.age[k] += 8;
    if (sp.quiet[k] >= 24000 || sp.age[k] >= (sp_cap ? sp_cap : SP_CAP_DEF)) sp.tail[k] = -1;   /* F3: quiet 0.5 s, or the cap */
    return 1;
}

void xslot_run(int n, float **L, float **R, int lane_b) {
    const struct xs_type *T = &XT[n][xs.typ[n] - 1];
    float *iL = *L, *iR = *R, *oL = (float *)OUT[n], *oR = oL + 8;
    if (DRYPAR(n)) *(float *)(T->par + 0x14) = 1.0f;          /* internal dry gain (FUN_14a56 target): always 1 */
    ((blockfn)(T->entry | 1))(iL, iR, oL, oR);
    if (lane_b && xs_has_dry(n)) for (int i = 0; i < 8; i++) { oL[i] -= iL[i]; oR[i] -= iR[i]; }   /* wet only */
    *L = oL; *R = oR;
}
