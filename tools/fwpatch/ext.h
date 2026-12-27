/* M4 extension tail interface (see ext.c). Payload layout v1 (offsets inside the 110-B payload):
   0x00 stomp (scene 0 only): u16 maskL, u16 maskM, u16 maskC (block-id masks, 12 bit), u8 ctrl_mode (0 stock,
        1 CTRL = toggle maskC, 2 CTRL = scene rotation 1->2->3), u8 reserved
   0x08 extra slot X1 (24 B, M6)   0x20 extra slot X2 (24 B, M6)   0x38..0x3c F2 long lists + threshold, 0x40..0x57 F1 EXP maps, 0x58 F7 S/R mode (core7)
   0x6a..0x6d PL_GLOBAL; other bytes reserved (0). F5 (FEAT_STOMP2): stomp bytes per scene, empty scene -> scene 0's. */
#ifndef EXT_H
#define EXT_H
#include "fw.h"
#define EXT_MAGIC 0xE7
#define EXT_VERSION 1
#define EXT_PAYLOAD 110
#define EXT_NONE 0
#define EXT_VALID 1
#define EXT_STALE 2
#define EXT_BLOB_VER 1
#define EXT_FEATURES 0
#define PL_STOMP 0x00
#define PL_X1 0x08
#define PL_X2 0x20
#define PL_SWMODE 0x07      /* F2: bits 0-1 DOWN, 2-3 UP: 0 toggle, 1 momentary (hold = on, release = restore), 2 tap+hold (tap = toggle, hold = long list momentary) */
#define PL_LONG 0x38        /* F2: u16 DOWN long-press list, u16 UP long-press list (block-id masks as PL_STOMP) */
#define PL_LONGT 0x3c       /* F2: long-press threshold, 10 ms units (0 = 600 ms) */
#define PL_EXP 0x40         /* F1: EXP1 3 x {type, p, min, max}, EXP2 at +12 (0x40..0x57) */
#define PL_SRMIX 0x58       /* F7: bit0 = S/R return-mix mode (per scene) */
#define PL_GLOBAL 0x6a      /* 0x6a..0x6d device-global bytes (feature flags, preset 127 scene 0; 0x6b = flags hi) */
#define PL_GLOBAL_N 4
struct ext_live { u32 magic, preset; u8 state[3], dirty; u8 payload[3][EXT_PAYLOAD]; };
extern struct ext_live ext;
const u8 *ext_payload_current(void);
const u8 *ext_payload_scene(int s);
int ext_stale_current(void);   /* current scene's tail no longer matches its chunk (QuickTone overwrote it) */
u8 *ext_payload_edit(int s);
int ext_check(const u8 *chunk, const u8 *tail);
void ext_load(u32 n);
#endif
