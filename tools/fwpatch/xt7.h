/* xed7 editor rules (xt7.c): XT1 = WAH-memory drive/mod slot, XT2 = delay/reverb slot; both entries always present. */
#ifndef XT7_H
#define XT7_H
#include "fw.h"
#define XF_REPLACE 0x01u   /* legacy: extra @WAH replaces WAH (step-2 rule) */
#define XF_POS     0x04u   /* xed7: anchor byte chosen by the owner (also for an empty entry) */
struct xt7_state { u32 n_step, n_skip, n_reanchor; };
extern struct xt7_state xt7;
int xt_on(void);                      /* flags xed + xslot and the xslot code linked */
const u8 *xt_cur(int n);              /* descriptor of entry n in the current scene (RAM image) */
u8 *xt_ed(int n);                     /* same, for editing (marks the scene's tail dirty) */
int xt_used(const u8 *x);             /* descriptor holds a model */
int xt_type(int n);                   /* descriptor type, or the icon type of an empty entry (XT1 EFX, XT2 DLY) */
int xt_lit(int n);                    /* holds a model and is on */
int xt_anchor(int n);                 /* block id it sits after (empty + untouched: XT1 WAH, XT2 RVB) */
int xt_legacy_repl(int n);            /* old payload: @WAH + XF_REPLACE (shown in WAH's place) */
int xt_wahmem(void);                  /* XT1 holds a WAH-memory model -> WAH is off */
void xt_set_anchor(int n, int id);
int xt_step(int n, int dir);          /* model scroll with the fit filter; 1 = changed */
void xt_reanchor(const u8 *old, const u8 *nw, int sel);
#endif
