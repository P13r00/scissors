#!/usr/bin/env python3
"""Emulate the ARM-Compiler init-table walker of an MG-30 image (Unicorn) and dump the RAM
regions it initialises.  [EMULATED] evidence for the memory map.

Usage: fw_initemu.py <image.bin> <init_walker_addr_hex> <outdir>
  image is mapped at 0 (ITCM link address).  Writes <outdir>/ram_<addr>.bin for each
  contiguous written run (>= 64 B) and prints a SUMMARY.
"""
import sys, os
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_MEM_WRITE, UC_HOOK_MEM_UNMAPPED, UcError
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R9

img = open(sys.argv[1], 'rb').read()
entry = int(sys.argv[2], 16)
out = sys.argv[3]
os.makedirs(out, exist_ok=True)

uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
def mapr(base, size):
    uc.mem_map(base, (size + 0xfff) & ~0xfff)
code_sz = (len(img) + 0xfffff) & ~0xfffff
mapr(0, code_sz)
uc.mem_write(0, img)
regions = [(0x20000000, 0x80000),      # DTCM
           (0x20200000, 0x200000),     # OCRAM
           (0x80000000, 0x4000000)]    # SDRAM (SEMC) 64 MiB
for b, s in regions:
    if b >= code_sz: mapr(b, s)
mapr(0xE0000000, 0x100000)             # PPB
STACK = 0x2007f000
written = set()
def on_write(uc, access, addr, size, value, ud):
    if addr >= 0x20000000:
        for i in range(size): written.add(addr + i)
def on_unmapped(uc, access, addr, size, value, ud):
    print(f'UNMAPPED access {access} at {addr:#x} pc={uc.reg_read(UC_ARM_REG_PC):#x}')
    return False
uc.hook_add(UC_HOOK_MEM_WRITE, on_write)
uc.hook_add(UC_HOOK_MEM_UNMAPPED, on_unmapped)
RET = 0xFFF0  # return trap inside image region: place a bkpt-free stop
uc.reg_write(UC_ARM_REG_SP, STACK)
uc.reg_write(UC_ARM_REG_LR, RET | 1)
uc.reg_write(UC_ARM_REG_R9, 0)
try:
    uc.emu_start(entry | 1, RET, count=200_000_000)
except UcError as e:
    print('emu error', e, hex(uc.reg_read(UC_ARM_REG_PC)))
pc = uc.reg_read(UC_ARM_REG_PC)
print('stopped at', hex(pc), 'bytes written', len(written))
runs = []
for a in sorted(written):
    if runs and a <= runs[-1][1] + 16: runs[-1][1] = a
    else: runs.append([a, a])
for a, b in runs:
    if b - a + 1 < 64: continue
    data = bytes(uc.mem_read(a, b - a + 1))
    nz = sum(1 for x in data if x)
    fn = os.path.join(out, f'ram_{a:08x}.bin'); open(fn, 'wb').write(data)
    # find source in image (first 32 nonzero-ish bytes)
    src = img.find(data[:64]) if nz else -1
    print(f'  {a:#010x}-{b:#010x} len {b-a+1:#x} nonzero {nz} src_in_image {src:#x}' if src >= 0 else
          f'  {a:#010x}-{b:#010x} len {b-a+1:#x} nonzero {nz}')
