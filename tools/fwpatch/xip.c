/* XIP code guard (fw_build.py 'xip' sources live in the flash gap, stream 0x500000 = flash 0x60540000).
   Every hook whose function is in XIP goes through an ITCM thunk (hdr.S xg_*) that calls xip_ok() first: header magic +
   length + CRC32 of the XIP image, checked once per power-on. Missing/erased/partial gap -> stock path, never a jump into
   garbage. CRC = zlib crc32 (Python fills the header after linking). */
#include "fw.h"
#include "feat.h"
#define XIP_MAGIC 0x5049584du      /* 'MXIP' */
struct xiphdr { u32 magic, ver, len, crc; };
extern const struct xiphdr xip_hdr;
static u8 xip_state;               /* bss: 0 unchecked, 1 ok, 2 bad */
static u32 crc32(const u8 *p, u32 n) {
    u32 c = 0xffffffffu;
    while (n--) { c ^= *p++; for (int k = 0; k < 8; k++) c = (c >> 1) ^ (0xedb88320u & -(c & 1u)); }
    return ~c;
}
int xip_ok(void) {
    rt_init();
    if (!xip_state) {
        const struct xiphdr *h = &xip_hdr;
        int ok = h->magic == XIP_MAGIC && h->len >= sizeof *h && h->len <= 0x28000u &&
                 crc32((const u8 *)h + sizeof *h, h->len - sizeof *h) == h->crc;
        xip_state = ok ? 1 : 2;
    }
    return xip_state == 1;
}

/* core7b: every XIP thunk asks here first (ITCM). XIP is entered only if (1) no flash erase/program is running
   (flashguard.c), (2) the XIP image is verified, (3) one of the hook's USB flags is on - or was on at the previous call
   (one more entry so the XIP code can clean up after a flag went off: close the editor, drop overlay elements).
   Flags off = this hook never executes from flash (the dormant-by-default rule now holds for fetches too). */
extern volatile u32 flash_busy __attribute__((weak));
static u32 gate_seen[4];
int xip_gate(u32 mask, u32 slot) {
    if (&flash_busy && flash_busy) return 0;
    if (!xip_ok()) return 0;
    feat_boot();
    u32 f = g_feat & mask;
    if (!f && !gate_seen[slot & 3]) return 0;
    gate_seen[slot & 3] = f;
    return 1;
}
