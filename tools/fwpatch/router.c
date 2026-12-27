/* M2 / R1 two-lane router. Replaces the chain executor call (FUN_14924 at 0xed4e) when the scene enables routing.
   Scene bytes (live chunk, all 0 in every factory scene, no stock code access [STATIC] I1):
     131      lane-B block-id mask bits 0..7
     132      bits 0..3 = lane-B mask bits 8..11, bit 4 = ROUTING ENABLE, bits 5..7 reserved (0)
     133      low nibble = split anchor block id (B taps the signal entering that block), 0xF = auto (first B block)
              high nibble = merge anchor block id (B summed in after that block), 0xF = auto (last B block)
     135      low nibble = lane A level, high nibble = lane B level (index into LEVEL_DB; 0 = 0 dB, 15 = mute)
   Lanes are keyed by block id -> survive QuickTone/0x0d reorders. Only blocks between split and merge (chain order)
   run on B; B blocks outside that window run on A. Empty B (mask 0, anchors set) = dry/clean blend.
   Stock records [STATIC] (firmware.md I4): rec i @0x200000dc+i*0x1c: w0/w1 = out of rec i-1, b8 = block id, w3 = fn,
   b0x10 io, b0x11 dry flag, w5/w6 = in ptrs; out of rec i = rec i+1 w0/w1 (rec 12 w0/w1 = chain output buffers).
   Route changes reuse the stock fade: invalidate the builder's 13-byte compare copy -> FUN_146ee fades out, rebuilds,
   fades in; the new lane data is adopted at the rebuild. Routing off -> stock executor untouched.
   Click fix 2026-12-18 [EMULATED]: the stock fade does not run on a route change (fade gain stays 1) and the MOD/DLY/RVB
   overlays glide their internal dry gain (one-pole 0.9227/block, model-specific state) -> setting dry 0 on lane B at the
   switch gave ~8 ms of doubled (on) / missing (off) dry = click on HW. Now the internal dry stays 1 always and the router
   takes the wet part as out - in (exact <= 4e-6 for every model that honours the dry target; models that ignore it =
   100 % processed: MOD VIBRATOR/U-VIBE/TREMOLO/SUB OCTAVE, DLY REVERSE -> output used as is). No dry gain change = no glide. */
#include "fw.h"
#include "router.h"
#include "xslot.h"
u32 xslot_prepare(void) __attribute__((weak));
int xslot_anchor(int) __attribute__((weak));
int xslot_replaced(int) __attribute__((weak));
void xslot_run(int, float **, float **, int) __attribute__((weak));
int spill_block(int, float *, float *, float *, float *, void (*)(float *, float *, float *, float *)) __attribute__((weak));

#define REC(i)      ((volatile u32 *)(0x200000dcu + (i) * 0x1cu))
#define REC_ID(i)   (*(volatile u8 *)(0x200000dcu + (i) * 0x1cu + 8))
#define BUILT       ((volatile u8 *)0x2000002cu)
#define FADE_G      ((const float *)0x20000238u)
#define FW_EXEC     FWFN(0x14924, void, (void))
#define FW_BUILD    FWFN(0x146ee, void, (void))
#define FW_FADEMUL  FWFN(0x148e8, void, (float *, float *, const float *, float *, float *, int))
#define FW_DRYGAIN  FWFN(0x14a56, void, (int, u32))
typedef void (*blockfn)(float *, float *, float *, float *);
#define ID_AMP 3
#define N 8

static const float LEVEL_GAIN[16] = { LEVEL_GAIN_INIT };   /* generated in Python (fwpatch/gen_tables.py) */

struct rstate {
    u32 magic;
    u8 applied[4], want_prev[4], built[13], pending, active, replan;
    s8 sp, mp;                     /* split before position sp, merge after position mp (-1 = none) */
    u8 lane[12];                   /* 1 = runs on B */
    u8 comp;                       /* 0 none, 1 delay lane A, 2 delay lane B */
    u8 xa;                         /* extra slots active (M6) */
    float ga, gb;
    u16 lat, wp;
    float dl[2][LAT_MAX];          /* compensation delay line L/R */
} __attribute__((aligned(4)));
static struct rstate rs;
/* F1 router EXP targets (core7): multipliers on the merge gains, set by exp.c, one-pole smoothed per block (no rebuild, no
   fade: byte 135 is untouched). blend b: A x min(1, 2(1-b)), B x min(1, 2b) (centre = both full); levels: (v/100)^2.
   Dropped (back to 1) on a preset/scene change. */
static struct { float tgt[3], cur[3]; u32 key; u8 on; } rx;
#define G18R (*(u8 **)(0x20003688u + 0x18))
static u32 rx_key(void) { return 0x100u | (u32)(G18R[1] & 0x7f) << 2 | (G18R[0x36] & 3); }
void router_exp_set(int which, u32 v) {
    if (which < 0 || which > 2) return;
    if (!rx.on || rx.key != rx_key()) { rx.tgt[0] = rx.cur[0] = 0.5f; rx.tgt[1] = rx.cur[1] = rx.tgt[2] = rx.cur[2] = 1.0f; rx.key = rx_key(); rx.on = 1; }
    float f = (float)(v > 100 ? 100 : v) / 100.0f;
    rx.tgt[which] = which == 0 ? f : f * f;
}
static void rx_gains(float *ma, float *mb) {
    *ma = *mb = 1.0f;
    if (!rx.on) return;
    if (rx.key != rx_key()) { rx.on = 0; return; }
    for (int i = 0; i < 3; i++) rx.cur[i] += (rx.tgt[i] - rx.cur[i]) * 0.05f;      /* ~3 ms time constant at 6000 blocks/s */
    float b = rx.cur[0], a = 2.0f * (1.0f - b), c = 2.0f * b;
    *ma = (a > 1.0f ? 1.0f : a) * rx.cur[1]; *mb = (c > 1.0f ? 1.0f : c) * rx.cur[2];
}
u16 router_amp_lat;                /* samples; set from T-lat (placeholder AMP_LAT_DEFAULT) */

static void plan(void) {
    const u8 *a = rs.applied;
    if (!(a[1] & 0x10)) {                 /* executor forced only for extra slots (bit 5): no split, all on A */
        rs.sp = rs.mp = -1; rs.comp = 0; rs.ga = rs.gb = 1.0f;
        for (int p = 0; p < 12; p++) { rs.lane[p] = 0; int id = REC_ID(p); if (id == 6 || id == 7 || id == 8) FW_DRYGAIN(id, 1); }
        return;
    }
    u32 mask = a[0] | ((a[1] & 0xfu) << 8);
    int S = a[2] & 0xf, M = a[2] >> 4, pos[12], fb = -1, lb = -1, p;
    for (p = 0; p < 12; p++) pos[p] = -1;
    for (p = 0; p < 12; p++) { int id = REC_ID(p); if (id < 12) pos[id] = p; }
    for (p = 0; p < 12; p++) if ((mask >> REC_ID(p)) & 1 && REC_ID(p) < 12) { if (fb < 0) fb = p; lb = p; }
    rs.sp = (S < 12 && pos[S] >= 0) ? pos[S] : fb;
    rs.mp = (M < 12 && pos[M] >= 0) ? pos[M] : lb;
    if (rs.sp >= 0 && rs.mp < 0) rs.mp = 11;
    if (rs.sp < 0 || rs.mp < rs.sp) { if (rs.sp >= 0) rs.mp = 11; }
    int aamp = 0, bamp = 0;
    for (p = 0; p < 12; p++) {
        int id = REC_ID(p);
        rs.lane[p] = rs.sp >= 0 && p >= rs.sp && p <= rs.mp && id < 12 && ((mask >> id) & 1);
        if (rs.sp >= 0 && p >= rs.sp && p <= rs.mp && id == ID_AMP) { if (rs.lane[p]) bamp = 1; else aamp = 1; }
        if (id == 6 || id == 7 || id == 8) FW_DRYGAIN(id, 1);   /* internal dry stays 1; B lane subtracts its input in run() */
    }
    rs.comp = aamp == bamp ? 0 : (aamp ? 2 : 1);   /* delay the lane WITHOUT the amp */
    rs.ga = LEVEL_GAIN[a[3] & 0xf]; rs.gb = LEVEL_GAIN[a[3] >> 4];
    rs.lat = router_amp_lat < LAT_MAX ? router_amp_lat : LAT_MAX - 1;
    for (p = 0; p < LAT_MAX; p++) rs.dl[0][p] = rs.dl[1][p] = 0.0f;
    rs.wp = 0;
}

/* MOD/DLY/RVB model honours the dry target (FUN_14a56 -> state+0x14)? [EMULATED] tools/fw_router_click.py --models */
#define NODRY_MOD ((1u << 4) | (1u << 10) | (1u << 11) | (1u << 15))
#define NODRY_DLY (1u << 5)
static int has_dry(int id) {
    if (id < 6 || id > 8) return 0;
    unsigned m = FW_LIVE_PTR[id] & 0x3f;
    if (id == 6) return !(NODRY_MOD >> m & 1);
    if (id == 7) return !(NODRY_DLY >> m & 1);
    return 1;
}

static void run(void) {
    const float *G = FADE_G;
    float ma, mb; rx_gains(&ma, &mb); ma *= rs.ga; mb *= rs.gb;
    float *aL = (float *)REC(0)[5], *aR = (float *)REC(0)[6], *bL = 0, *bR = 0;
    for (int p = 0; p < 12; p++) {
        if (p == rs.sp) { bL = aL; bR = aR; }
        int onb = rs.lane[p];
        float *iL = onb ? bL : aL, *iR = onb ? bR : aR;
        float *oL = (float *)REC(p + 1)[0], *oR = (float *)REC(p + 1)[1];
        REC(p)[5] = (u32)iL; REC(p)[6] = (u32)iR;
        FW_FADEMUL(iL, iR, G, iL, iR, N);
        int sub = onb && has_dry(REC_ID(p));
        float dL[N], dR[N];
        if (sub) for (int i = 0; i < N; i++) { dL[i] = iL[i]; dR[i] = iR[i]; }
        int sk = REC_ID(p) == 7 ? 0 : REC_ID(p) == 8 ? 1 : -1;      /* M8: DLY/RVB position may carry a spillover tail */
        if (REC_ID(p) == 0 && xslot_replaced && xslot_replaced(0)) for (int i = 0; i < N; i++) { oL[i] = iL[i]; oR[i] = iR[i]; }   /* #2 */
        else if (!(sk >= 0 && (rs.xa & 0x80) && spill_block && spill_block(sk, iL, iR, oL, oR, (blockfn)REC(p)[3])))
            ((blockfn)REC(p)[3])(iL, iR, oL, oR);
        FW_FADEMUL(oL, oR, G, oL, oR, N);
        if (sub) for (int i = 0; i < N; i++) { oL[i] -= G[i] * dL[i]; oR[i] -= G[i] * dR[i]; }   /* wet only */
        if (onb) { bL = oL; bR = oR; } else { aL = oL; aR = oR; }
        for (int n = 0; n < 3; n++)                     /* M6 extra blocks anchored after this block, same lane (n 2 = X3) */
            if (rs.xa >> n & 1 && xslot_anchor(n) == REC_ID(p)) { if (onb) xslot_run(n, &bL, &bR, 1); else xslot_run(n, &aL, &aR, 0); }
        oL = onb ? bL : aL; oR = onb ? bR : aR;
        if (p == rs.mp && bL) {
            float *xa[2] = { aL, aR }, *xb[2] = { bL, bR };
            for (int c = 0; c < 2; c++) {
                float *dly = rs.comp == 1 ? xa[c] : rs.comp == 2 ? xb[c] : 0;
                for (int i = 0; i < N; i++) {
                    float va = xa[c][i], vb = xb[c][i];
                    if (dly) {
                        unsigned w = (rs.wp + i) % LAT_MAX, r = (rs.wp + i + LAT_MAX - rs.lat) % LAT_MAX;
                        rs.dl[c][w] = dly[i]; float d = rs.dl[c][r];
                        if (rs.comp == 1) va = d; else vb = d;
                    }
                    (c ? oR : oL)[i] = ma * va + mb * vb;
                }
            }
            rs.wp = (rs.wp + N) % LAT_MAX;
            aL = oL; aR = oR; bL = bR = 0;
        }
    }
    float *fL = (float *)REC(12)[0], *fR = (float *)REC(12)[1];
    if (aL != fL) for (int i = 0; i < N; i++) { fL[i] = aL[i]; fR[i] = aR[i]; }
}

void router_force_replan(void) { rs.replan = 1; }
int router_is_active(void) { return rs.magic == 0x52545231u && rs.active && !rs.pending; }   /* X3: router executor owns the chain */

u32 cpum_begin(void) __attribute__((weak));
void cpum_end(void) __attribute__((weak));
static void exec_body(void);
void xslot_guard(u32) __attribute__((weak));
void srmix_begin(void) __attribute__((weak)); void srmix_end(void) __attribute__((weak));
static void exec_guarded(void);
void hk_exec(void) {                        /* F7: S/R record swapped for sr_wrap around the executor (srmix.c) */
    rt_init();
    if (srmix_begin) { srmix_begin(); exec_guarded(); srmix_end(); }
    else exec_guarded();
}
static void exec_guarded(void) {            /* M5: optional cycle measurement around the whole executor (cpum.c) */
    if (cpum_begin && cpum_begin()) { exec_body(); cpum_end(); }
    else if (xslot_guard) {                 /* S2: time the executor while extras / spill are armed (rs.xa) */
        u32 t = REG32(0xE0001004u); exec_body(); u32 d = REG32(0xE0001004u) - t;
        if (rs.xa) xslot_guard(d);                  /* incl. bit 6: blocks that only stage/load an extra (core7c) */
    } else exec_body();
}

static void exec_body(void) {
    if (rs.magic != 0x52545231u) { memset(&rs, 0, sizeof rs); rs.magic = 0x52545231u; router_amp_lat = AMP_LAT_DEFAULT; }
    const u8 *lv = FW_LIVE_PTR;
    u8 want[4] = { lv[131], lv[132], lv[133], lv[135] };
    rs.xa = xslot_prepare ? (u8)xslot_prepare() : 0;
    want[1] &= 0x1f;                                    /* bits 5..7 reserved in the scene; bit 5 = internal */
    if (rs.xa & 0xbf) want[1] |= 0x20;                  /* extra blocks need this executor (stock b93 parallel ignored); bit 6 = load only */
    if (!rs.active && !(want[1] & 0x30) && !rs.pending) { memcpy(rs.applied, want, 4); FW_EXEC(); return; }
    if (memcmp(want, rs.applied, 4) && !rs.pending) { BUILT[0] = 0xff; rs.pending = 1; }
    if (!rs.active) {                       /* stock running, routing about to start */
        FW_EXEC();
        if (rs.pending && BUILT[0] != 0xff) { memcpy(rs.applied, want, 4); rs.pending = 0; rs.active = (want[1] & 0x30) != 0; rs.replan = 1; }
        return;
    }
    FW_BUILD();
    if (rs.pending && BUILT[0] != 0xff) { memcpy(rs.applied, want, 4); rs.pending = 0; rs.active = (want[1] & 0x30) != 0; rs.replan = 1; }
    if (!rs.active) { FW_EXEC(); return; }   /* routing switched off: stock rebuild just ran; stock loop */
    if (memcmp((const void *)rs.built, (const void *)BUILT, 13)) { memcpy(rs.built, (const void *)BUILT, 13); rs.replan = 1; }
    if (rs.replan) { plan(); rs.replan = 0; }
    run();
}
