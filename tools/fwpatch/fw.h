/* MG-30 master (t4) V1.0.5 firmware interface for patch code. Addresses [STATIC] (notes/firmware.md).
   Only this exact image. Calls use thumb addresses (|1). */
#ifndef FW_H
#define FW_H
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned int u32;
typedef signed char s8; typedef short s16; typedef int s32;
#define FWFN(addr, ret, args) ((ret (*) args)((addr) | 1))
#define REG32(a) (*(volatile u32 *)(a))
#define FW_CRC32            FWFN(0x15e4c, u32, (const void *, u32))
#define FW_MEMCPY           FWFN(0x3900, void, (void *, const void *, u32))   /* FUN_3900(dst,src,n) */
#define FW_LIVE_PTR         (*(u8 **)0x20003688)       /* live scene buffer (0x8e B) */
#define BLOB_MAGIC 0x4D473358u                         /* 'X3GM' */
#define RAM_MAGIC  0x52414D58u
/* blob RW state (.bss) lives in free DTCM 0x20037000..0x2003ffff (2026-12-27, extra-cost fix; was SDRAM 0x81fb0000):
   outside every stock init range, no literal loads [STATIC]; [HW] check: mg30_winscan.py --dtcm */
void rt_init(void);
void *memcpy(void *, const void *, unsigned);
void *memset(void *, int, unsigned);
int memcmp(const void *, const void *, unsigned);
#endif
