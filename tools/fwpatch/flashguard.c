/* core7b flash guard (NOT flagged = safety net, like featesc). 2026-12-20 [HW] lock-up: the stock flash erase/program
   (FUN_af88 sector erase, FUN_afd0 erase, FUN_b018 page program; FlexSPI IP commands, each waits for the chip, NO cpsid)
   keeps IRQs running. The audio IRQ (IRQ1 -> FUN_12758 -> FUN_8288 -> FUN_8408) calls page[cur].encoder fn every block,
   = xg_hk_enc0 -> XIP code: an I-cache miss during an erase fetches from busy flash -> lock-up (1A sector erased, not
   programmed). Here: flash_busy > 0 while any of the three runs; XIP thunks (xip_gate) and other XIP readers check it. */
#include "fw.h"
volatile u32 flash_busy;
extern void stock_hk_fl_af88(void), stock_hk_fl_afd0(void), stock_hk_fl_b018(void);
#define STOCK(f) ((u32)&f | 1u)
typedef u32 (*fn4)(u32, u32, u32, u32);
static u32 guarded(u32 stock, u32 a, u32 b, u32 c, u32 d) {
    rt_init();
    flash_busy++; __asm__ volatile("dsb" ::: "memory");
    u32 r = ((fn4)stock)(a, b, c, d);
    __asm__ volatile("dsb" ::: "memory"); flash_busy--;
    return r;
}
u32 hk_fl_af88(u32 a, u32 b, u32 c, u32 d) { return guarded(STOCK(stock_hk_fl_af88), a, b, c, d); }
u32 hk_fl_afd0(u32 a, u32 b, u32 c, u32 d) { return guarded(STOCK(stock_hk_fl_afd0), a, b, c, d); }
u32 hk_fl_b018(u32 a, u32 b, u32 c, u32 d) { return guarded(STOCK(stock_hk_fl_b018), a, b, c, d); }
