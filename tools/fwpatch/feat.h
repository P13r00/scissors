/* USB enable flags (owner build convention 2026-12-18): every feature here is stock until its bit is set over USB
   (op 0x5A sub 10). RAM only: power-on = all off = stock. Defined in ext.c (linked by every flagged feature). */
#ifndef FEAT_H
#define FEAT_H
#include "fw.h"
#define FEAT_UI    0x01u    /* M7 status line + lanes on the play-page chain row */
#define FEAT_EDIT  0x02u    /* M7 chain editor on ENC3 */
#define FEAT_XSLOT 0x04u    /* M6 extra slots X1/X2 run (descriptors in the extension payload) */
#define FEAT_HOME  0x08u    /* M7 themed main page (needs FEAT_UI) */
#define FEAT_THEME 0x10u    /* Red Wedge palette for the editor/overlay (default palette = stock-like) */
#define FEAT_SPILL 0x20u    /* M8 spillover across DLY/RVB models (uses the free X slot of that type) */
#define FEAT_STOMP2 0x40u   /* F2 momentary + long-press, F5 per-scene stomp lists (core7) */
#define FEAT_EXP   0x80u    /* F1 free EXP mapping (core7) */
#define FEAT_SRMIX 0x100u   /* F7 S/R return-mix (core7) */
#define FEAT_MOVE9 0x200u   /* core7d: page 9 (chain move): big-knob turn selects the block */
#define FEAT_XED   0x400u   /* 12-27: X1 (EFX/MOD @WAH+replace) edited on the stock block page in WAH's place (xed.c) */
#ifndef FEAT_DEFAULT
#define FEAT_DEFAULT 0u          /* image default when no flags are saved (beta: -DFEAT_DEFAULT=...) */
#endif
#define FEAT_ALL   0x7ffu
/* Persistent default (owner 2026-12-18): payload bytes FEAT_PL_MARK/FEAT_PL_FLAGS of preset FEAT_PRESET scene 0's extension
   tail = {'F', flags}, written by the host (dev.py feat ... --save = op 0x5A sub 2 + sub 3, after a backup). Read once the
   RAM preset image is valid; a stale/absent tail (e.g. QuickTone overwrote that preset) = all off. */
#define FEAT_PRESET   127
#define FEAT_PL_MARK  0x6c
#define FEAT_PL_FLAGS 0x6d     /* flags bits 0..6 */
#define FEAT_PL_FLAGS_HI 0x6b  /* flags bits 7.. (core7; 0 in older saves) */
extern volatile u32 g_feat;
void feat_boot(void);
static inline int feat_on(u32 f) { rt_init(); feat_boot(); return (g_feat & f) == f; }   /* rt_init first: bss is random SDRAM before it */
#endif
