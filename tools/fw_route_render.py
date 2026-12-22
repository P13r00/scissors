#!/usr/bin/env python3
"""Render routing scenarios through the real chain executor FUN_14924 (all master blocks real; AMP proxy = passthrough
because the slave CPU is not emulated; IR record = its own gain-1 copy). [EMULATED] audio."""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_audio import AudioEmu, SLOTS, write_wav, LIVE
from fw_render import pluck, energy, SR, OUT
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR
REC = open(_REPO + '/backups/presets/20261213_gen2_v105_1A_CT-RectoBeast.mg30patch', 'rb').read()
CHAIN_IN = (0x20011324, 0x20011344)

def amp_pass(uc, addr, size, ud):
    for s, d in ((UC_ARM_REG_R0, UC_ARM_REG_R2), (UC_ARM_REG_R1, UC_ARM_REG_R3)):
        uc.mem_write(uc.reg_read(d), bytes(uc.mem_read(uc.reg_read(s), 32)))
    uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

def make(order, b93, blocks):
    a = AudioEmu(REC[4:146])
    for k, v in blocks.items(): a.w8(LIVE + k, [v])
    for name, (blk, *_r) in SLOTS.items():
        a.preload(name, a.r8(LIVE + blk)[0] & 0x3f or 1); a.w8(LIVE + blk, [blocks.get(blk, REC[4 + blk])])
    a.uc.hook_add(UC_HOOK_CODE, amp_pass, begin=0xea10, end=0xea10)
    m = bytes([0xF0, 0x43, 0x58, 0x70, 0x0D, 0x01] + order + [b93, 0xF7]); a.w8(0x20065000, m); a.call(0x7264, 0x20065000)
    import fw_emu_tests; fw_emu_tests.sync_slots(a)          # slots report their models loaded -> routing builds
    return a

def run(a, secs=2.5, pre=1.2):
    x = pluck(int((secs + pre) * SR), t0=pre + 0.1)
    L = []; R = []
    for b in range(len(x) // 8):
        s = struct.pack('<8f', *x[b * 8:b * 8 + 8]); a.w8(CHAIN_IN[0], s); a.w8(CHAIN_IN[1], s)
        a.call(0x14924, limit=20_000_000)
        # tap = input of the PATCH LEVEL block (id 11; its level table is boot-filled -> 0 in emulation)
        k = next(k for k in range(12) if a.r8(0x200000e4 + k * 0x1c)[0] == 11); Rk = 0x200000e4 + k * 0x1c
        L += struct.unpack('<8f', a.r8(a.r32(Rk + 0xc), 32)); R += struct.unpack('<8f', a.r8(a.r32(Rk + 0x10), 32))
    n0 = int(pre * SR); return L[n0:], R[n0:]

if __name__ == '__main__':
    STOCK = [5, 0, 1, 2, 3, 9, 4, 10, 6, 7, 8, 11]
    DLY_EFX = [5, 0, 1, 6, 2, 7, 3, 9, 4, 10, 8, 11]
    RVB_AMP = [5, 0, 1, 2, 6, 7, 3, 8, 9, 4, 10, 11]
    on = {6: 0x01, 7: 0x02, 8: 0x02}            # MOD CE-1, DLY DIGITAL, RVB HALL on; EFX T SCREAM stays on
    for name, order, b93 in (('serial_stock', STOCK, 0), ('dly_par_efx', DLY_EFX, 1), ('rvb_par_amp', RVB_AMP, 2),
                             ('serial_dly_after_efx', DLY_EFX, 0)):
        a = make(order, b93, on)
        L, R = run(a)
        write_wav(OUT + 'route_%s.wav' % name, L, R)
        print('%-22s peak %.3f  energy 0-0.5 s %.3f  0.5-2.5 s %.3f' % (name, max(abs(v) for v in L), energy(L, 0, .5), energy(L, .5, 2.5)))
