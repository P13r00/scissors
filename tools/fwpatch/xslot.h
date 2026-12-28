#ifndef XSLOT_H
#define XSLOT_H
#include "fw.h"
/* extension payload X descriptor (24 B at PL_X1 / PL_X2):
   +0 type (0 none, 1 DLY, 2 RVB) +1 block byte (model | 0x40 = off) +2 anchor block id (runs right after it, on its lane)
   +3 flags: bit0 REPLACE (anchor WAH only: WAH skipped, its weight freed; EFX/MOD allow-listed -> runs in WAH's own windows), bit1 TOE (on/off = WAH on/off bit) +4.. count byte + params as in the scene chunk (DLY 61..69 = 9 B, RVB 70..74 = 5 B) */
u32 xslot_prepare(void);  /* bit n = extra slot n active this block */
int xslot_anchor(int n);
int xslot_replaced(int id); /* #2: 1 = skip this stock block (an active extra replaces it) */
void xslot_run(int n, float **L, float **R, int lane_b); /* runs slot n on (L, R) and replaces them with its output */
u32 xslot_spill_warn(void); /* F4: bit k = spill tail type k won't fit now, bit k+2 = last one refused */
void xslot_guard(u32 cycles);   /* S2: executor cycles of the last block (router) */
u32 xslot_shed(void);          /* S2: shed level | events << 8 */
void xslot_set_guard(u32 g);   /* S2: threshold override (0 = budget) */
void xslot_spill_cfg(u32 db, u32 sec);   /* F3: tail end threshold -dBFS, cap seconds */
u32 xslot_over(void);      /* bit n = extra n refused: over the CPU budget */
u32 xslot_load(void);      /* chain + admitted extras, instr/block (provisional weights) */
void xslot_set_budget(u32 b);
u32 xslot_budget(void);
u32 xslot_active(void);
u32 xslot_eval(const u8 *live, const u8 *pl, u32 *over);
int xslot_model_count(int t);   /* t: 0 DLY, 1 RVB */
u32 xslot_cost(int code, int m);   /* xed7: extra cost incl. overhead */
int xslot_wahmem_ok(int code, int m);   /* xed7: EFX/MOD model fits WAH's memory */
u32 xslot_wah_w(void);   /* xed7: current WAH model's weight */
#endif
