#!/usr/bin/env python3
"""Unicorn harness for the MG-30 master (t4) image: load code @0 + init RAM dumps (work/fw_1.0.5/ram_t4),
map peripherals as plain RAM, stub I/O (USB/MIDI send, flash, display) and call firmware functions directly.
[EMULATED] evidence for Track A predictions. Run with .venv/bin/python.

Usage as library:  from fw_emu import Emu;  e = Emu();  e.call(0x146ee)
Self-run: fw_emu.py  -> runs the scenario tests (tools/fw_emu_tests.py)."""
import glob, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED, UC_HOOK_INSN_INVALID
import fw_vfpdp
from unicorn.arm_const import *
from unicorn.arm_const import UC_CPU_ARM_CORTEX_M7

W = _REPO + '/work/fw_1.0.5/'
RET = 0xFFF0
LIVE = 0x20003770          # live scene buffer (CC map live ptrs) [STATIC]
G18 = 0x20061000           # scratch for *(0x20003688+0x18) global state
G0C = 0x20060000           # scratch for *(0x20003688+0x0c)

# addr -> name; stubbed: return r0 = 0 (or value), call logged
STUBS = {
    0x12c70: 'midi_send', 0xd6f2: 'sysex_send', 0x6a16: 'reply_a', 0x6a66: 'reply_b', 0x6a10: 'reply_c',
    0xdd20: 'storage_write', 0xddbc: 'storage_read', 0xaf88: 'flash_erase', 0xb094: 'flash_prog',
    0x9424: 'storage_write2', 0x65e0: 'preset_persist',
    0x3f50: 'ui_page', 0x3cf8: 'ui_3cf8', 0x3f1c: 'ui_3f1c',
}


class Emu:
    def __init__(self, extra_stubs=None, image=None):
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M7)      # RT1052 = Cortex-M7 with double-precision FPU
        img = open(image or os.environ.get('MG30_T4_IMAGE') or W + 'master_t4_code.bin', 'rb').read()
        self.img = img
        uc.mem_map(0, 0x100000); uc.mem_write(0, img)
        for b, s in ((0x20000000, 0x80000), (0x20200000, 0x200000), (0x80000000, 0x4000000),
                     (0x40000000, 0x4000000), (0x60000000, 0x2000000), (0xE0000000, 0x100000)):
            uc.mem_map(b, s)
        for fn in glob.glob(W + 'ram_t4/ram_*.bin'):
            uc.mem_write(int(os.path.basename(fn)[4:12], 16), open(fn, 'rb').read())
        self.stubs = dict(STUBS); self.stubs.update(extra_stubs or {})
        self.log = []
        self._stub_hooks = {}
        for a in self.stubs: self._stub_hooks[a] = uc.hook_add(UC_HOOK_CODE, self._hook, begin=a, end=a)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        uc.hook_add(UC_HOOK_INSN_INVALID, fw_vfpdp.handler)     # double-precision VFP in Python
        # pointer struct 0x20003688: +0 live buffer, +0xc, +0x18
        self.w32(0x20003688, LIVE); self.w32(0x20003688 + 0xc, G0C); self.w32(0x20003688 + 0x18, G18)

    def load_flash(self):
        """stream_t4 at XIP 0x60040000 + the boot copies into SDRAM (firmware.md: FUN_c00a/FUN_bfe4/FUN_c1f6)."""
        st = open(os.environ.get('MG30_T4_STREAM') or W + 'unpacked/stream_t4.bin', 'rb').read()
        self.uc.mem_write(0x60040000, st[:0x2000000 - 0x40000])
        for src, dst, n in ((0x90000, 0x80260000, 0x150000), (0x52000, 0x803b0000, 0x8000),
                            (0x5a000, 0x803b8000, 0x36000), (0x200000, 0x8066e000, 0x200000)):
            self.uc.mem_write(dst, st[src:src + n])
        return self

    def stub(self, addr, name):
        self.stubs[addr] = name
        self._stub_hooks[addr] = self.uc.hook_add(UC_HOOK_CODE, self._hook, begin=addr, end=addr)

    def unstub(self, addr):
        self.uc.hook_del(self._stub_hooks.pop(addr)); del self.stubs[addr]

    def _hook(self, uc, addr, size, ud):
        if addr in self.stubs:
            r = [uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            self.log.append((self.stubs[addr], r))
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _unmapped(self, uc, access, addr, size, value, ud):
        print(f'  UNMAPPED {access} {addr:#x} pc={uc.reg_read(UC_ARM_REG_PC):#x}')
        return False

    def r8(self, a, n=1): return bytes(self.uc.mem_read(a, n))
    def r32(self, a): return struct.unpack('<I', self.r8(a, 4))[0]
    def w8(self, a, b): self.uc.mem_write(a, bytes(b))
    def w32(self, a, v): self.uc.mem_write(a, struct.pack('<I', v))

    def call(self, fn, *args, limit=5_000_000):
        uc = self.uc
        for reg, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            uc.reg_write(reg, v)
        uc.reg_write(UC_ARM_REG_SP, 0x2007f000)
        uc.reg_write(UC_ARM_REG_LR, RET | 1)
        try:
            uc.emu_start(fn | 1, RET, count=limit)
        except UcError as e:
            raise RuntimeError(f'emu error {e} at pc={uc.reg_read(UC_ARM_REG_PC):#x}')
        pc = uc.reg_read(UC_ARM_REG_PC)
        if pc != RET:
            raise RuntimeError(f'did not return (pc={pc:#x}, limit {limit})')
        return uc.reg_read(UC_ARM_REG_R0)


if __name__ == '__main__':
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(__file__), 'fw_emu_tests.py'), run_name='__main__')
