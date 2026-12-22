/* M5 CPU measurement (dormant until enabled over USB: op 0x5A sub 8). Needs 'router' (owns the executor hook 0xed4e)
   and 'ext' (op 0x5A). Cycle source = DWT CYCCNT (0xE0001004). Stock SDK delay FUN_3814 sets DEMCR.TRCENA + DWT_CTRL
   CYCCNTENA without the LAR unlock and writes CYCCNT = 0 [STATIC] -> usable on this part; a reset inside a measured
   interval gives a huge/negative delta -> such samples are dropped (counted), never accumulated.
   While enabled, around every executor call (stock FUN_14924 or router run()):
     - each chain record's block fn pointer (rec i w3) is swapped for a timing thunk, restored right after the executor
       (only if it still holds the thunk: a rebuild inside the executor rewrites it -> no sample for that block);
     - per record position p: block id, samples n, cycle sum (u64), max;
     - executor total (hk_exec incl. stock builder/fades/router) n/sum/max; period between executor entries n/sum/min/max.
   Thunk overhead (call + 2 CYCCNT reads) is included in every block sample; 'cal' = cycles of an empty thunk call. */
#include "fw.h"
#define DEMCR     REG32(0xE000EDFCu)
#define DWT_CTRL  REG32(0xE0001000u)
#define CYC       REG32(0xE0001004u)
#define REC(i)    ((volatile u32 *)(0x200000dcu + (i) * 0x1cu))
#define REC_ID(i) (*(volatile u8 *)(0x200000dcu + (i) * 0x1cu + 8))
#define DROP_ABOVE 2000000u                     /* 20 blocks of budget: only a CYCCNT reset can produce this */
typedef void (*blockfn)(float *, float *, float *, float *);

struct acc { u32 n, max; unsigned long long sum; };
static struct cstate {
    u32 on, dropped, cal, t_in, t_prev, have_prev, pmin;
    u8 id[12];
    struct acc blk[12], exe, per;
    blockfn orig[12];
} cs;

static void add(struct acc *a, u32 v) {
    if (v > DROP_ABOVE) { cs.dropped++; return; }
    if (a->n == 0xffffffffu) return;
    a->n++; a->sum += v; if (v > a->max) a->max = v;
}
static void tm(blockfn f, struct acc *a, float *w, float *x, float *y, float *z) {
    u32 t = CYC; f(w, x, y, z); add(a, CYC - t);
}
#define TH(p) static void th##p(float *a, float *b, float *c, float *d) { tm(cs.orig[p], &cs.blk[p], a, b, c, d); }
TH(0) TH(1) TH(2) TH(3) TH(4) TH(5) TH(6) TH(7) TH(8) TH(9) TH(10) TH(11)
static const blockfn TH[12] = { th0, th1, th2, th3, th4, th5, th6, th7, th8, th9, th10, th11 };
static void nop4(float *a, float *b, float *c, float *d) { (void)a; (void)b; (void)c; (void)d; }
static struct acc calacc;
static void thc(void) { tm(nop4, &calacc, 0, 0, 0, 0); }

/* called by router hk_exec; returns 1 when measuring (then cpum_end() must follow the executor) */
u32 cpum_begin(void) {
    if (!cs.on) return 0;
    u32 t = CYC;
    if (cs.have_prev) {
        u32 d = t - cs.t_prev; add(&cs.per, d);
        if (d <= DROP_ABOVE && d < cs.pmin) cs.pmin = d;
    }
    cs.t_prev = t; cs.have_prev = 1;
    for (int p = 0; p < 12; p++) {
        blockfn f = (blockfn)REC(p)[3];
        cs.id[p] = REC_ID(p);
        if (f != TH[p]) { cs.orig[p] = f; REC(p)[3] = (u32)TH[p]; }
    }
    cs.t_in = CYC;
    return 1;
}
void cpum_end(void) {
    u32 t = CYC;
    for (int p = 0; p < 12; p++) if ((blockfn)REC(p)[3] == TH[p]) REC(p)[3] = (u32)cs.orig[p];
    add(&cs.exe, t - cs.t_in);
}

/* flags bit0 = measure on, bit1 = reset statistics. Runs in the SysEx context: never touches orig[] or the records
   (the executor side restores its own thunks in cpum_end even if 'on' drops in between). */
void cpum_ctl(u32 flags) {
    if (flags & 2) {
        cs.on = 0;
        memset(cs.blk, 0, sizeof cs.blk); memset(&cs.exe, 0, sizeof cs.exe); memset(&cs.per, 0, sizeof cs.per);
        cs.dropped = 0; cs.have_prev = 0; cs.pmin = 0xffffffffu;
    }
    if (flags & 1) {
        DEMCR |= 1u << 24; DWT_CTRL |= 1u;
        memset(&calacc, 0, sizeof calacc);
        for (int i = 0; i < 8; i++) thc();
        cs.cal = calacc.n ? (u32)(calacc.sum / calacc.n) : 0;
        if (!(flags & 2) && cs.pmin == 0) cs.pmin = 0xffffffffu;
    }
    cs.on = flags & 1;
}
u32 cpum_is_on(void) { return cs.on; }

static int put(u8 *o, unsigned long long v, int k) {          /* k 7-bit groups, MSB first */
    for (int i = 0; i < k; i++) o[i] = (u8)(v >> (7 * (k - 1 - i)) & 0x7f);
    return k;
}
static int put_acc(u8 *o, const struct acc *a) {
    int n = put(o, a->n, 4); n += put(o + n, a->sum, 7); n += put(o + n, a->max, 4); return n;   /* 15 B */
}
/* page 0/1: records 6p..6p+5 = id + acc (16 B each); page 2: on, dropped, cal, exe acc, per acc, per min */
int cpum_page(int page, u8 *o) {
    int n = 0;
    if (page < 2) {
        for (int p = 6 * page; p < 6 * page + 6; p++) { o[n++] = cs.id[p] & 0x7f; n += put_acc(o + n, &cs.blk[p]); }
        return n;
    }
    if (page == 2) {
        o[n++] = (u8)cs.on; n += put(o + n, cs.dropped, 4); n += put(o + n, cs.cal, 4);
        n += put_acc(o + n, &cs.exe); n += put_acc(o + n, &cs.per);
        n += put(o + n, cs.pmin == 0xffffffffu ? 0 : cs.pmin, 4);
        return n;
    }
    return -1;
}
