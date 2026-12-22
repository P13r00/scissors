/* F7 S/R return-mix (core7, FEAT_SRMIX). Stock S/R block mg_block_sr 0xeaa0 [STATIC decompile, fw_spec.md F7]:
   state S = 0x20000404: [0] on; {cur, target} gain pairs: send +0x14/+0x18, return +0x1c/+0x20, dry +0x24/+0x28, smoothed
   per sample (cur = tgt (1 - c) + cur c, c = 0.99902 = literal 0xed78). Return input = mono buffer 0x2000a59c.
   Stock sets dry target 0 only in serial-loop mode (block on, mode bit 0x55.0 clear, RETURN jack plugged) -> output =
   return only. Mix mode (scene payload PL_SRMIX bit0): the chain signal passes too, i.e. out += g * in with g -> 1 while
   the stock dry target is 0, g -> 0 otherwise, same per-sample smoothing as stock -> stock dry + g == 1 at any time when
   both start from the same state (plugging the return jack in mix mode: no dip). Send jack unused -> return = extra input;
   send used -> parallel FX loop. Mode off / flag off / dry target 1 -> output bit-exact stock.
   Hook: the executor record of block 10 holds fn 0xeaa1 (copied from the DTCM block table 0x2000004c at each build) ->
   router hk_exec swaps it for sr_wrap around each executor call and restores it after (cpum.c method). */
#include "fw.h"
#include "ext.h"
#include "feat.h"
#define REC(i)    ((volatile u32 *)(0x200000dcu + (i) * 0x1cu))
#define REC_ID(i) (*(volatile u8 *)(0x200000dcu + (i) * 0x1cu + 8))
#define SR_FN     0xeaa1u
#define SR_S      ((volatile float *)0x20000404u)
#define SR_C      (*(const volatile float *)0xed78u)   /* stock smoothing coefficient literal 0x3f7fbe77 = 0.999 */
typedef void (*blockfn)(float *, float *, float *, float *);
static struct { float g; u32 runs; s8 pos; u8 tgt; } sm;
#define TABLE_FN (*(volatile u32 *)(0x2000004cu + 10u * 12u + 4u))   /* DTCM block table {id, fn, io} x 12, entry 10 [STATIC] */
/* total dry = stock d + g (1 - d): the stock dry d is reproduced per sample from its state (start value S+0x24, target
   S+0x28 set by the stock call, same recurrence) -> with g = 1 the chain signal passes at exactly 1 whatever the stock fade
   does (return jack plugged/unplugged in MIX: no dip); g itself fades 0 <-> 1 when MIX is switched (no click). */
void sr_wrap(float *iL, float *iR, float *oL, float *oR) {
    float dL[8], dR[8];
    for (int i = 0; i < 8; i++) { dL[i] = iL[i]; dR[i] = iR[i]; }   /* in may alias out */
    float d = SR_S[9];
    ((blockfn)SR_FN)(iL, iR, oL, oR);
    const u8 *pl = ext_payload_current();
    int want = feat_on(FEAT_SRMIX) && pl && (pl[PL_SRMIX] & 1);
    float t = want ? 1.0f : 0.0f, g = sm.g, c = SR_C, td = SR_S[10];
    sm.tgt = (u8)want; sm.runs++;
    if (g == 0.0f && !want) return;                                  /* bit-exact stock */
    for (int i = 0; i < 8; i++) {
        float x = g * (1.0f - d);
        oL[i] += x * dL[i]; oR[i] += x * dR[i];
        d = td * (1.0f - c) + d * c; g = t * (1.0f - c) + g * c;
    }
    if (!want && g < 1e-6f) g = 0.0f;
    sm.g = g;
}
static int active(void) { return feat_on(FEAT_SRMIX) || sm.g != 0.0f; }
void srmix_begin(void) {
    sm.pos = -1;
    int on = active();
    if (on && TABLE_FN == SR_FN) TABLE_FN = (u32)sr_wrap;           /* rebuilds inside the executor copy the wrapper */
    if (!on && TABLE_FN == (u32)sr_wrap) TABLE_FN = SR_FN;
    for (int p = 0; p < 12; p++) {
        if (REC_ID(p) != 10) continue;
        if (on && REC(p)[3] == SR_FN) { REC(p)[3] = (u32)sr_wrap; sm.pos = (s8)p; }
        else if (!on && REC(p)[3] == (u32)sr_wrap) REC(p)[3] = SR_FN;   /* dormant again: stock pointer */
        break;
    }
}
void srmix_end(void) { sm.pos = -1; }      /* while active the wrapper stays in the record (table patched too) */
