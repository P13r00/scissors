/* M4 extension tail + custom SysEx op 0x5A.
   Tail = bytes 0x8e..0xff of each scene slot in the preset RAM image (0x80190000 + n*0x300 + s*0x100), persisted by the
   stock store (0x300 B per preset -> flash 0x61f00000 + n*0x1000) but never sent/written by QuickTone (0x0b: 0x8e only).
     +0 u8 magic 0xE7, +1 u8 version 1, +2 u16 LE CRC16-CCITT(0xFFFF) over (normalised scene chunk 0x8e || payload 110 B), +4 payload.
   Boot: FUN_9a78 copies 0x300 B/preset flash 0x61f00000+n*0x1000 -> RAM image (tails included) [STATIC].
   QuickTone overwrite -> chunk changes -> CRC mismatch -> "stale": features ignore it (stock behaviour) + warning flag.
   Hooks: preset load FUN_647a (entry) -> ext_live[3] from the RAM image; on-unit save (bl FUN_6508 in FUN_6566) ->
   ext_live re-signed against the new chunks before the stock code programs flash; SysEx dispatch 0xd556 (entry) -> op 0x5A.
   SysEx op 0x5A (data nibble-encoded: each byte -> hi, lo; max 64 data bytes per message):
     f0 43 58 70 5a 00 00 f7                      INFO  -> 5a 00 00 <ver> <feat lo,hi> <ext ver> <lat hi7,lo7> <preset> <scene>
     f0 43 58 70 5a 00 01 n s off len f7          READ  -> 5a 00 01 n s off len <state> <nibbles>   (off/len within 0x72 tail)
     f0 43 58 70 5a 01 02 n s off len <nib> f7    WRITE payload bytes [off, off+len) of preset n scene s (RAM), re-sign
     f0 43 58 70 5a 01 03 n f7                    COMMIT preset n RAM image -> flash (stock mg_preset_persist)
     f0 43 58 70 5a 01 04 hi7 lo7 f7              AMP latency (samples, RAM only; router)
     f0 43 58 70 5a 00 05 a0..a4 len f7           PEEK len<=64 bytes at addr (5×7-bit, LSB first; RAM/flash ranges only)
     f0 43 58 70 5a 00 06 f7                      XINFO -> 5a 02 06 <active> <over> (as of the last audio block) <load 3×7 MSB first> <budget 3×7>  (M6)
     f0 43 58 70 5a 01 07 b2 b1 b0 f7             BUDGET instr/block (3×7 MSB first, RAM only; M5 tuning)
     f0 43 58 70 5a 01 08 fl f7                   CPU measure (M5, cpum.c): fl bit0 on, bit1 reset -> 5a 02 08 <on>
     f0 43 58 70 5a 00 09 pg f7                   CPU read page 0/1 (records 6pg..6pg+5) or 2 (totals), see cpum.c
     f0 43 58 70 5a 01 0a lo [hi] f7              feature flags (feat.h; no data / 0x7f = read) -> lo, linked lo, escaped, hi, linked hi
     f0 43 58 70 5a 01 0b db s f7                 F3 spill tail end: below -db dBFS for 0.5 s, or after s seconds (RAM)
   Replies: op 5a, mode 02 (= stock ack mode), first byte = sub, error -> 5a 02 7f <sub> <code>. */
#include "fw.h"
#include "ext.h"
#include "feat.h"

#define IMG(n, s)     ((u8 *)(0x80190000u + (n) * 0x300u + (s) * 0x100u))
#define SCENEBUF(s)   ((const u8 *)(0x200152e0u + (s) * 0x8eu))
#define G18           (*(u8 **)(0x20003688u + 0x18))
#define FW_REPLY      FWFN(0x6a16, void, (int op, int mode, const u8 *data, int len))
#define FW_PERSIST    FWFN(0x65e0, void, (u32 n))
#define OP 0x5a
extern u16 router_amp_lat __attribute__((weak));
u32 xslot_over(void) __attribute__((weak)); u32 xslot_load(void) __attribute__((weak));
u32 xslot_active(void) __attribute__((weak)); void xslot_set_budget(u32) __attribute__((weak));
void cpum_ctl(u32) __attribute__((weak)); u32 cpum_is_on(void) __attribute__((weak)); int cpum_page(int, u8 *) __attribute__((weak));
u32 xslot_budget(void) __attribute__((weak)); void xslot_data_init(void) __attribute__((weak)); u32 xslot_shed(void) __attribute__((weak)); void xslot_spill_cfg(u32, u32) __attribute__((weak));
extern void stock_hk_load(void), stock_hk_sysex(void), stock_hk_save(void);
#define STOCK(f) ((u32)&f | 1u)

struct ext_live ext;
volatile u32 g_feat;            /* USB enable flags (feat.h); bss = 0 at power-on = stock */
static u16 feat_tries;          /* bss: persistent default not read yet (retries while the RAM image is still empty) */
volatile u32 feat_escaped;      /* S1: CTRL held at power-on -> persistent flags skipped this boot (stock) */
/* S1 power-on escape (not behind a flag: it is the safety net). Hook: bl FUN_d8e at 0xc2f6 in the boot sequence FUN_c2b0.
   FUN_d8e = stock power-on key sampling: 256 scans 1 ms apart into the debounce table 0x20014d00 (u16 shift register per
   key, sample bit 0 = pressed; FUN_4ea: low nibble 0 = pressed) [STATIC]; it also runs the stock power-on combo check.
   CTRL = key 0x18 -> u16 at 0x20014d30. All 16 last samples pressed -> escape. DFU (UP+DOWN) is the bootloader's, untouched. */
#define KEYDEB(k) (*(volatile u16 *)(0x20014d00u + 2u * (k)))
extern void stock_hk_bootkeys(void) __attribute__((weak));   /* defined only when feature featesc is built */
u32 hk_bootkeys(u32 a, u32 b, u32 c, u32 d) {
    u32 r = ((u32 (*)(u32, u32, u32, u32))STOCK(stock_hk_bootkeys))(a, b, c, d);
    rt_init();
    if (KEYDEB(0x18) == 0) feat_escaped = 1;
    return r;
}
static u32 feat_linked(void);
void feat_boot(void) {
    if (feat_tries >= 2000) return;
    if (feat_escaped) { feat_tries = 2000; return; }            /* S1: stored flags ignored, g_feat stays 0 */
    const u8 *ch = IMG(FEAT_PRESET, 0), *t = ch + 0x8e;
    int empty = 1; for (int i = 0; i < 16; i++) if (ch[i]) { empty = 0; break; }
    if (empty) { feat_tries++; return; }                       /* preset image not loaded yet: try again later */
    feat_tries = 2000;
    if (ext_check(ch, t) == EXT_VALID && t[4 + FEAT_PL_MARK] == 'F')
        g_feat = ((u32)(t[4 + FEAT_PL_FLAGS] & 0x7f) | (u32)(t[4 + FEAT_PL_FLAGS_HI] & 0x7f) << 7) & FEAT_ALL;
    else g_feat = FEAT_DEFAULT & feat_linked();                 /* beta: built-in defaults when nothing is saved */
}            /* current preset: state + payloads (scene 0..2) */

static u16 crc16(u16 c, const u8 *p, unsigned n) {
    while (n--) { c ^= (u16)(*p++) << 8; for (int i = 0; i < 8; i++) c = c & 0x8000 ? (u16)(c << 1) ^ 0x1021 : (u16)(c << 1); }
    return c;
}
/* CRC over a normalised chunk: stock code rewrites byte 93 bit2 (FUN_68fa at boot load / 0x0b / 0x0c) and byte 9
   0x19 -> 0x14 (persist / on-unit save) after we may have signed -> exclude both effects [STATIC]. */
static u16 tail_crc(const u8 *chunk, const u8 *payload) {
    u8 t[0x8e];
    memcpy(t, chunk, 0x8e); t[93] &= (u8)~4u;
    if ((t[9] & 0x3f) == 0x19) t[9] = (t[9] & 0x40) | 0x14;
    return crc16(crc16(0xffff, t, 0x8e), payload, EXT_PAYLOAD);
}

int ext_check(const u8 *chunk, const u8 *tail) {
    if (tail[0] != EXT_MAGIC || tail[1] != EXT_VERSION) return EXT_NONE;
    return (tail[2] | tail[3] << 8) == tail_crc(chunk, tail + 4) ? EXT_VALID : EXT_STALE;
}
static void sign(u8 *tail, const u8 *chunk) {
    u16 c = tail_crc(chunk, tail + 4); tail[0] = EXT_MAGIC; tail[1] = EXT_VERSION; tail[2] = c & 0xff; tail[3] = c >> 8;
}

void ext_load(u32 n) {
    ext.preset = n; ext.dirty = 0;
    for (int s = 0; s < 3; s++) {
        const u8 *t = IMG(n, s) + 0x8e;
        ext.state[s] = n < 128 ? ext_check(IMG(n, s), t) : EXT_NONE;
        if (ext.state[s] == EXT_VALID) memcpy(ext.payload[s], t + 4, EXT_PAYLOAD); else memset(ext.payload[s], 0, EXT_PAYLOAD);
    }
}
static void ext_init(void) {
    rt_init();
    if (ext.magic != 0x45585431u) { memset(&ext, 0, sizeof ext); ext.magic = 0x45585431u; ext_load(G18[1] & 0x7f); }
}
const u8 *ext_payload_current(void) {          /* NULL unless the current preset's scene has a valid extension */
    ext_init();
    if (ext.preset != (u32)(G18[1] & 0x7f)) ext_load(G18[1] & 0x7f);
    int s = G18[0x36] & 3;
    return ext.state[s] == EXT_VALID ? ext.payload[s] : 0;
}
u8 *ext_payload_edit(int s) {               /* editor: writable payload of scene s; NONE/STALE -> fresh VALID (saved by SAVE) */
    ext_payload_current();
    if (ext.state[s] != EXT_VALID) { memset(ext.payload[s], 0, EXT_PAYLOAD); ext.state[s] = EXT_VALID; }
    ext.dirty = 1;
    return ext.payload[s];
}
int ext_stale_current(void) { ext_payload_current(); return ext.state[G18[0x36] & 3] == EXT_STALE; }   /* M7 warning */
const u8 *ext_payload_scene(int s) { ext_payload_current(); return ext.state[s] == EXT_VALID ? ext.payload[s] : 0; }

/* hook: preset load FUN_647a(n) */
u32 hk_load(u32 n, u32 b, u32 c, u32 d) {
    u32 r = ((u32 (*)(u32, u32, u32, u32))STOCK(stock_hk_load))(n, b, c, d);
    ext_init(); ext_load(n & 0x7f);
    if (xslot_data_init) xslot_data_init();      /* F6: xslot tables flash gap -> SDRAM, once per boot (main context) */
    return r;
}

/* S3 hook: scene copy in the save dialog, bl FUN_6354(src, dst) at 0x2afc in FUN_292c (stock copies only the 0x8e-B chunk in
   the scene buffer) [STATIC]. The target scene's extension follows the source ("copied scene behaves like the source"):
   source payload (zeros if none/stale) + scene 0's stomp lists when the source has none (effective lists) + the target's
   device-global bytes (PL_GLOBAL: feature flags) kept. Both without extension -> untouched. RAM ext_live only; the stock
   save that follows (hk_save) signs it. */
extern void stock_hk_scenecopy(void) __attribute__((weak));
u32 hk_scenecopy(u32 src, u32 dst, u32 c, u32 d) {
    u32 r = ((u32 (*)(u32, u32, u32, u32))STOCK(stock_hk_scenecopy))(src, dst, c, d);
    if (src > 2 || dst > 2 || src == dst) return r;
    ext_payload_current();
    u8 t[EXT_PAYLOAD]; int any = 0;
    if (ext.state[src] == EXT_VALID) memcpy(t, ext.payload[src], EXT_PAYLOAD); else memset(t, 0, EXT_PAYLOAD);
    int nolist = 1; for (int i = 0; i < 6; i++) if (t[PL_STOMP + i]) nolist = 0;
    if (nolist && src != 0 && ext.state[0] == EXT_VALID) memcpy(t + PL_STOMP, ext.payload[0] + PL_STOMP, 8);
    if (ext.state[dst] == EXT_VALID) memcpy(t + PL_GLOBAL, ext.payload[dst] + PL_GLOBAL, PL_GLOBAL_N);
    else memset(t + PL_GLOBAL, 0, PL_GLOBAL_N);
    for (int i = 0; i < EXT_PAYLOAD; i++) if (t[i]) { any = 1; break; }
    if (!any && ext.state[dst] != EXT_VALID) return r;
    memcpy(ext.payload[dst], t, EXT_PAYLOAD); ext.state[dst] = EXT_VALID; ext.dirty = 1;
    return r;
}

/* hook: on-unit save, call FUN_6508(n) inside FUN_6566: scene buffer -> RAM image -> flash */
void hk_save(u32 n) {
    ext_init();
    u32 cur = G18[1] & 0x7f;
    if (n < 128) for (int s = 0; s < 3; s++) {
        u8 *t = IMG(n, s) + 0x8e;
        if (ext.preset == cur && ext.state[s] == EXT_VALID) {       /* carry the current preset's extension */
            memcpy(t + 4, ext.payload[s], EXT_PAYLOAD); sign(t, SCENEBUF(s));
        } else if (n != cur || ext.state[s] == EXT_NONE) {
            t[0] = 0;                                                 /* saved over another slot: no extension */
        }                                                             /* stale on itself: left stale (owner decision) */
    }
    ((void (*)(u32))STOCK(stock_hk_save))(n);
    if (n == cur) ext_load(n);
}

/* ---- SysEx op 0x5A ---- */
static u8 rbuf[2 + 8 + 2 * 64];
static void reply(const u8 *d, int len) { FW_REPLY(OP, 2, d, len); }
static void err(int sub, int code) { u8 d[3] = { 0x7f, (u8)sub, (u8)code }; reply(d, 3); }
static int unnib(const u8 *src, u8 *dst, int n) {
    for (int i = 0; i < n; i++) { if ((src[2 * i] | src[2 * i + 1]) & 0xf0) return -1; dst[i] = src[2 * i] << 4 | src[2 * i + 1]; }
    return 0;
}
static int peek_ok(u32 a, u32 n) {
    static const u32 R[][2] = { { 0x0, 0x40000 }, { 0x20000000, 0x20040000 }, { 0x20200000, 0x20240000 },
                                { 0x60000000, 0x62000000 }, { 0x80000000, 0x82000000 } };
    for (unsigned i = 0; i < sizeof R / sizeof R[0]; i++) if (a >= R[i][0] && a + n <= R[i][1] && a + n >= a) return 1;
    return 0;
}

void hk_render0(int, int) __attribute__((weak)); u32 hk_enc0(u32, u32, u32, u32) __attribute__((weak)); u32 hk_encx(u32, u32, u32, u32) __attribute__((weak));
u32 xed_enc(u32, u32, u32, u32) __attribute__((weak));
u32 xslot_prepare(void) __attribute__((weak)); void ui_home_prepare(void) __attribute__((weak));
u32 hk_fs_pair(u32, u32, u32) __attribute__((weak)); u32 hk_exp1(u32, u32, u32, u32) __attribute__((weak)); void sr_wrap(float *, float *, float *, float *) __attribute__((weak));
static u32 feat_linked(void) {                       /* which flagged features are in this image */
    return (hk_render0 ? FEAT_UI | FEAT_THEME : 0) | (hk_enc0 ? FEAT_EDIT | FEAT_THEME : 0) | (xslot_prepare ? FEAT_XSLOT | FEAT_SPILL : 0) |
           (ui_home_prepare ? FEAT_HOME : 0) | (hk_fs_pair ? FEAT_STOMP2 : 0) | (hk_exp1 ? FEAT_EXP : 0) | (sr_wrap ? FEAT_SRMIX : 0) | (hk_encx ? FEAT_MOVE9 : 0) | (xed_enc ? FEAT_XED : 0);
}
static void op5a(const u8 *m) {
    int sub = m[6];
    u8 *o = rbuf;
    o[0] = (u8)sub;
    if (sub == 0) {
        u32 lat = &router_amp_lat ? router_amp_lat : 0;
        o[1] = EXT_BLOB_VER; o[2] = EXT_FEATURES & 0x7f; o[3] = (EXT_FEATURES >> 7) & 0x7f; o[4] = EXT_VERSION;
        o[5] = (lat >> 7) & 0x7f; o[6] = lat & 0x7f; o[7] = G18[1] & 0x7f; o[8] = G18[0x36] & 3;
        reply(o, 9); return;
    }
    if (sub == 1 || sub == 2) {
        u32 n = m[7], s = m[8], off = m[9], len = m[10];
        if (n > 127 || s > 2 || len > 64 || off + len > 0x72) { err(sub, 1); return; }
        u8 *t = IMG(n, s) + 0x8e;
        if (sub == 1) {
            o[1] = n; o[2] = s; o[3] = off; o[4] = len; o[5] = (u8)ext_check(IMG(n, s), t);
            for (u32 i = 0; i < len; i++) { o[6 + 2 * i] = t[off + i] >> 4; o[7 + 2 * i] = t[off + i] & 0xf; }
            reply(o, 6 + 2 * len); return;
        }
        if (off < 4) { err(sub, 2); return; }                          /* header is firmware-owned */
        u8 tmp[64];
        if (unnib(m + 11, tmp, len) || m[11 + 2 * len] != 0xf7) { err(sub, 3); return; }
        if (ext_check(IMG(n, s), t) != EXT_VALID) memset(t + 4, 0, EXT_PAYLOAD);   /* start a fresh extension */
        memcpy(t + off, tmp, len);
        sign(t, IMG(n, s));
        ext_init();
        if (n == (u32)(G18[1] & 0x7f)) ext_load(n);
        o[1] = n; o[2] = s; o[3] = off; o[4] = len; reply(o, 5); return;
    }
    if (sub == 3) {
        u32 n = m[7];
        if (n > 127) { err(sub, 1); return; }
        FW_PERSIST(n); o[1] = n; reply(o, 2); return;
    }
    if (sub == 4) {
        if (!&router_amp_lat) { err(sub, 4); return; }
        u32 v = (m[7] << 7) | m[8];
        if (v >= 512) { err(sub, 1); return; }
        router_amp_lat = v; extern void router_force_replan(void) __attribute__((weak));
        if (router_force_replan) router_force_replan();
        o[1] = m[7]; o[2] = m[8]; reply(o, 3); return;
    }
    if (sub == 5) {
        u32 a = m[7] | m[8] << 7 | m[9] << 14 | m[10] << 21 | (u32)m[11] << 28, len = m[12];
        if (len > 64 || !peek_ok(a, len)) { err(sub, 1); return; }
        for (u32 i = 0; i < len; i++) { u8 v = *(volatile u8 *)(a + i); o[1 + 2 * i] = v >> 4; o[2 + 2 * i] = v & 0xf; }
        reply(o, 1 + 2 * len); return;
    }
    if (sub == 6 || sub == 7) {
        if (!xslot_load) { err(sub, 4); return; }
        if (sub == 7) {
            u32 b = (u32)m[7] << 14 | m[8] << 7 | m[9];
            if (b < 1000) { err(sub, 1); return; }
            xslot_set_budget(b);
        }
        u32 act = xslot_active(), ld = xslot_load(), bu = xslot_budget();
        o[1] = (u8)act; o[2] = (u8)xslot_over();
        o[3] = ld >> 14 & 0x7f; o[4] = ld >> 7 & 0x7f; o[5] = ld & 0x7f;
        o[6] = bu >> 14 & 0x7f; o[7] = bu >> 7 & 0x7f; o[8] = bu & 0x7f;
        u32 sh = xslot_shed ? xslot_shed() : 0;                       /* S2: shed level, events (7-bit, saturating) */
        o[9] = sh & 3; o[10] = (sh >> 8) > 127 ? 127 : (u8)(sh >> 8);
        reply(o, 11); return;
    }
    if (sub == 8 || sub == 9) {
        if (!cpum_ctl) { err(sub, 4); return; }
        if (sub == 8) { if (m[7] > 3) { err(sub, 1); return; } cpum_ctl(m[7]); o[1] = (u8)cpum_is_on(); reply(o, 2); return; }
        o[1] = m[7]; int n = cpum_page(m[7], o + 2);
        if (n < 0) { err(sub, 1); return; }
        reply(o, 2 + n); return;
    }
    if (sub == 11) {                                  /* F3 spill tail end: m[7] = -dBFS (40..120), m[8] = cap s (1..60) */
        if (!xslot_spill_cfg) { err(sub, 4); return; }
        if (m[7] < 40 || m[7] > 120 || m[8] < 1 || m[8] > 60) { err(sub, 1); return; }
        xslot_spill_cfg(m[7], m[8]); o[1] = m[7]; o[2] = m[8]; reply(o, 3); return;
    }
    if (sub == 10) {                                  /* feature enable flags: m[7] = new flags, 0x7f = read only */
        /* write: m[7] = bits 0..6 [, m[8] = bits 7..13]; read: no data, or the old 1-byte form 0x7f */
        rt_init(); feat_boot();
        int rd = m[7] == 0xf7 || (m[7] == 0x7f && m[8] == 0xf7);
        if (!rd) {
            u32 v = m[7] | (m[8] != 0xf7 ? (u32)m[8] << 7 : 0u);
            if ((m[7] | (m[8] != 0xf7 ? m[8] : 0)) & 0x80 || (v & ~FEAT_ALL)) { err(sub, 1); return; }
            g_feat = v & feat_linked();                   /* flags of features not in this image stay off */
        }
        u32 lk = feat_linked();
        o[1] = (u8)(g_feat & 0x7f); o[2] = (u8)(lk & 0x7f); o[3] = (u8)(feat_escaped & 1);
        o[4] = (u8)(g_feat >> 7 & 0x7f); o[5] = (u8)(lk >> 7 & 0x7f); reply(o, 6); return;
    }
    err(sub, 0x7f);
}

/* hook: SysEx dispatch entry 0xd556 (r0 = message f0 43 58 70 op mode ...) */
u32 hk_sysex(const u8 *m, u32 r1) {
    if (m[4] == OP) { op5a(m); return 0; }
    return ((u32 (*)(const u8 *, u32))STOCK(stock_hk_sysex))(m, r1);
}
