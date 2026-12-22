/* T-boot2: proves that the ITCM padding (blob) is loaded and executed. Hook: call site 0xff1c (bl crc32) in FUN_ff10.
   Loaded -> info page shows C0DE0002 instead of the image CRC. Not loaded -> veneer copies the blob from XIP flash (C0DE0003); no blob anywhere -> stock CRC. */
#include "fw.h"
/* C0DE0002 = padding loaded by the bootloader; C0DE0003 = veneer had to self-copy the blob from flash. */
u32 hk_boot2_crc(const void *p, u32 n) { (void)p; (void)n; return (*(volatile u32 *)0x30404 & 0x80000000u) ? 0xC0DE0003u : 0xC0DE0002u; }
