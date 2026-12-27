#!/usr/bin/env python3
"""[EMULATED] run the stock MPU init (FUN_f020) and decode the regions it programs (RBAR/RASR writes).
Usage: fw_mpu_dump.py"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from unicorn import UC_HOOK_MEM_WRITE, UC_HOOK_MEM_READ, UC_PROT_ALL
from fw_audio import AudioEmu
a = AudioEmu()
try: a.uc.mem_map(0xE000E000, 0x1000, UC_PROT_ALL)
except Exception: pass
a.w32(0xE000ED90, 16 << 8)                                  # MPU_TYPE: 16 regions
regs, cur = [], {}
def hk(uc, acc, addr, size, val, ud):
    if addr == 0xE000ED98: cur['rnr'] = val
    elif addr == 0xE000ED9C: cur['rbar'] = val
    elif addr == 0xE000EDA0: regs.append((cur.get('rbar', 0), val)); cur.clear()
    elif addr == 0xE000ED94: print('MPU_CTRL = %#x' % val)
a.uc.hook_add(UC_HOOK_MEM_WRITE, hk, begin=0xE000ED90, end=0xE000EDA8)
try: a.call(0xf020, limit=5_000_000)
except Exception as e: print('stopped:', e)
TEX = {(0, 0, 0): 'strongly-ordered', (0, 0, 1): 'device', (0, 1, 0): 'normal WT', (0, 1, 1): 'normal WB',
       (1, 0, 0): 'normal NC', (1, 1, 1): 'normal WBWA', (2, 0, 0): 'device (non-shareable)'}
for rbar, rasr in regs:
    en = rasr & 1; sz = 1 << (((rasr >> 1) & 0x1f) + 1); srd = (rasr >> 8) & 0xff
    tex, s, c, b = (rasr >> 19) & 7, (rasr >> 18) & 1, (rasr >> 17) & 1, (rasr >> 16) & 1
    base = rbar & ~0x1f
    print('region %2d base %#010x size %#010x %s %-22s S%d XN%d AP%d srd %#04x' % (
        rbar & 0xf, base, sz, 'on ' if en else 'off', TEX.get((tex, c, b), 'TEX%d C%d B%d' % (tex, c, b)), s, rasr >> 28 & 1, rasr >> 24 & 7, srd))
