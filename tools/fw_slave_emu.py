#!/usr/bin/env python3
"""[EMULATED] slave (t3, RT1176) harness, first slice: cab/IR stage. Code @0 (slave_t3_code.bin), init RAM dumps
(work/fw_1.0.5/ram_t3), stream_t3 at XIP 0x30040000. Usage: fw_slave_emu.py  -> IR stage impulse response summary."""
import os, struct, glob, math, sys
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_INSN_INVALID, UC_HOOK_MEM_UNMAPPED
from unicorn.arm_const import *
from unicorn.arm_const import UC_CPU_ARM_CORTEX_M7
sys.path.insert(0, os.path.dirname(__file__)); import fw_vfpdp
W = _REPO + '/work/fw_1.0.5/'
RET = 0xFFF0
class Slave:
    def __init__(self):
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M7)
        img = open(W + 'slave_t3_code.bin', 'rb').read()
        uc.mem_map(0, 0x100000); uc.mem_write(0, img[:0x100000])
        for b, s in ((0x20000000, 0x80000), (0x20200000, 0x200000), (0x80000000, 0x4000000), (0x40000000, 0x4000000),
                     (0x30000000, 0x2000000), (0xE0000000, 0x100000)):
            uc.mem_map(b, s)
        st = open(W + 'unpacked/stream_t3.bin', 'rb').read(); uc.mem_write(0x30040000, st[:0x2000000 - 0x40000])
        for fn in glob.glob(W + 'ram_t3/ram_*.bin'): uc.mem_write(int(os.path.basename(fn)[4:12], 16), open(fn, 'rb').read())
        uc.hook_add(UC_HOOK_INSN_INVALID, fw_vfpdp.handler)
        uc.mem_write(RET, b'\xfe\xe7')
    def r8(self, a, n=1): return bytes(self.uc.mem_read(a, n))
    def r32(self, a): return struct.unpack('<I', self.r8(a, 4))[0]
    def w8(self, a, b): self.uc.mem_write(a, bytes(b))
    def w32(self, a, v): self.w8(a, struct.pack('<I', v))
    def call(self, fn, *args, limit=20_000_000):
        uc = self.uc
        for r, v in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), args): uc.reg_write(r, v)
        uc.reg_write(UC_ARM_REG_SP, 0x2007f000); uc.reg_write(UC_ARM_REG_LR, RET | 1)
        try: uc.emu_start(fn | 1, RET, count=limit)
        except UcError as e: raise RuntimeError('slave emu error %s at pc=%#x' % (e, uc.reg_read(UC_ARM_REG_PC)))
        return uc.reg_read(UC_ARM_REG_R0)
ALL = _REPO + '/backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch'
IRS = 0x20002bb4          # IR stage struct [STATIC]: +2 load state, +4 requested / +6 loaded IR index, +0x4c IR (0x2000 B)
def ir_setup(s, preset=0, scene=0, ir_byte=None):
    """boot IR bank copy (FUN_2d23c: flash 0x30080000 -> SDRAM 0x80000000, 0x320000 B), preset chunk as the slave mirror,
    IR index (FUN_2a40e) loaded through FUN_2a3ea; link state 0x2000c932 = 2 (running)."""
    st = open(W + 'unpacked/stream_t3.bin', 'rb').read(); s.w8(0x80000000, st[0x40000:0x40000 + 0x320000])
    r = open(ALL, 'rb').read()[preset * 9902:(preset + 1) * 9902]; ch = bytearray(r[4 + scene * 142:4 + (scene + 1) * 142])
    if ir_byte is not None: ch[9] = ir_byte
    s.w8(0x20070000, ch); s.w32(0x20006274, 0x20070000); s.w8(0x2000c932, [2])
    # crossfade table (FUN_455e state at IRS+0x20 = {ptr, len, pos}: out = a*T[pos] + b*T[len/2+pos]) is filled at boot
    # (not in the init RAM dump) -> ASSUMED equal-power fade-out/fade-in; only transitions depend on its shape
    tp, tl = s.r32(IRS + 0x20), s.r32(IRS + 0x24); h = tl // 2
    # orientation (2026-12-20 trace, tools/fw_slave_trace.py): after a finished fade pos sits at the end of the first half
    # and that value weights the ACTIVE signal -> first half rises 0->1, second half falls (was reversed = output * 6e-17)
    s.w8(tp, struct.pack('<%df' % tl, *([math.sin(math.pi / 2 * i / (h - 1)) for i in range(h)] +
                                       [math.cos(math.pi / 2 * i / (h - 1)) for i in range(h)])))
    # IR-stage output gate {g, target} at 0x20005c74 (= IRS+0x30c0, smoother FUN_44e6): target is set to 1.0 by the AMP
    # main-loop path (FUN_13cc0 @0x13ef0, after its warm-up counter) and to 0 in its other states [STATIC]; the amp path is
    # not emulated here -> opened as the running amp does.
    s.w8(0x20005c74 + 4, struct.pack('<f', 1.0))
    idx = s.call(0x2a40e) & 0xffff
    s.w8(IRS + 6, struct.pack('<H', 0xffff)); s.w8(IRS + 4, struct.pack('<H', 0xffff)); s.w8(IRS + 2, [0])
    for k in range(400):                         # firmware's own handshake: request, fade-out, main-loop load, fade-in
        s.w8(0x20071000, bytes(32)); s.call(0x2a11c, 0x20071000, 0x20071100)
        if s.r8(IRS + 2)[0] == 1: s.call(0x2a3ea)              # main loop part (FUN_2a3ea)
    ok = struct.unpack('<HH', s.r8(IRS + 4, 4)) == (idx, idx)
    return idx if ok else -1, ch
def ir_run(s, x):
    IN, OUT = 0x20071000, 0x20071100; y = []
    for k in range(len(x) // 8):
        s.w8(IN, struct.pack('<8f', *x[k * 8:k * 8 + 8])); s.call(0x2a11c, IN, OUT)
        y += struct.unpack('<8f', s.r8(OUT, 32))
    return y
if __name__ == '__main__':
    s = Slave()
    lit = lambda a: s.r32(a)
    print('chunk ptr var %#x, state var %#x, IR struct %#x' % (lit(0x2a478), lit(0x2a484), lit(0x2a480)))
    x = [1.0] + [0.0] * 2047
    res = {}
    for irb in (1, 9, 0x41):
        s = Slave(); idx, ch = ir_setup(s, 0, 0, irb); y = ir_run(s, x)
        e = [sum(v * v for v in y[i:i + 256]) for i in range(0, 2048, 256)]
        res[irb] = y
        print('IR byte %#04x (id %d, off %d) -> index %d: peak %.4f at %d, energy per 256 smp %s, finite %s' % (
            irb, irb & 0x3f, irb >> 6 & 1, idx, max(map(abs, y)), max(range(len(y)), key=lambda i: abs(y[i])),
            ' '.join('%.2e' % v for v in e), all(math.isfinite(v) for v in y)))
    print('IR 1 vs IR 9 differ: %s; IR off (bit6) == input passthrough: %s' % (res[1] != res[9], max(abs(a - b) for a, b in zip(res[0x41], x)) < 1e-6))
