/* Blob runtime: RAM self-init (no boot-time data init exists for the blob), libc minimum. */
#include "fw.h"
extern u32 __bss_start__, __bss_end__;
static volatile u32 ram_magic __attribute__((section(".rammagic")));
/* Boot token in ITCM (.data -> blob image): the bootloader copies the image into ITCM on every reset [HW C0DE0002], so it
   is 0 at each boot. SDRAM is NOT re-initialised by stock code at 0x81fb0000 and can keep ram_magic across a reset or a
   short power-off (DFU, quick power cycle) -> old g_feat / router / xslot state would survive into the next boot
   (core6 12-20 boot hang, tools/fw_warmboot_tests.py). Both must match, else bss is zeroed once per boot. */
static volatile u32 itcm_boot __attribute__((section(".data.itcm_boot"))) = 0;
void rt_init(void) {
    if (ram_magic == RAM_MAGIC && itcm_boot == RAM_MAGIC) return;
    for (u32 *p = &__bss_start__; p < &__bss_end__; p++) *p = 0;
    ram_magic = RAM_MAGIC; itcm_boot = RAM_MAGIC;
}
/* word loops when aligned (xslot loads 4-8 KB pages inside the audio IRQ; byte loops cost ~4x) */
void *memcpy(void *d, const void *s, unsigned n) {
    u8 *a = d; const u8 *b = s;
    if (!(((u32)a | (u32)b) & 3)) { u32 *wa = (u32 *)a; const u32 *wb = (const u32 *)b; for (; n >= 4; n -= 4) *wa++ = *wb++; a = (u8 *)wa; b = (const u8 *)wb; }
    while (n--) *a++ = *b++;
    return d;
}
void *memset(void *d, int c, unsigned n) {
    u8 *a = d;
    if (!((u32)a & 3)) { u32 v = (u8)c * 0x01010101u, *w = (u32 *)a; for (; n >= 4; n -= 4) *w++ = v; a = (u8 *)w; }
    while (n--) *a++ = (u8)c;
    return d;
}
int memcmp(const void *x, const void *y, unsigned n) {
    const u8 *a = x, *b = y; for (; n; n--, a++, b++) if (*a != *b) return *a - *b; return 0; }
