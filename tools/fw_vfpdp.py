#!/usr/bin/env python3
"""Double-precision VFP emulation for Unicorn's Cortex-M7 (which lacks FPv5-DP): UC_HOOK_INSN_INVALID handler that decodes
the trapping instruction with capstone and performs it in Python on the D/S registers. Covers what the MG-30 effect
modules use: vldr/vstr d, vmov(.f64), vcvt f32<->f64 / s32,u32<->f64, vadd/vsub/vmul/vdiv/vmla/vmls/vnmul/vneg/vabs/vsqrt
.f64, vcmp(e).f64."""
import struct, math
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import ARM_OP_REG, ARM_OP_IMM, ARM_OP_FP, ARM_OP_MEM
from unicorn import arm_const as A

_md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS); _md.detail = True
ALIAS = {'sb': 'r9', 'sl': 'r10', 'fp': 'r11', 'ip': 'r12'}
STATS = {}

def _rid(name):
    return getattr(A, 'UC_ARM_REG_' + ALIAS.get(name, name).upper())

def _getd(uc, n): return struct.unpack('<d', struct.pack('<Q', uc.reg_read(_rid(n)) & (2**64 - 1)))[0]
def _setd(uc, n, v): uc.reg_write(_rid(n), struct.unpack('<Q', struct.pack('<d', v))[0])
def _gets(uc, n): return struct.unpack('<f', struct.pack('<I', uc.reg_read(_rid(n)) & 0xffffffff))[0]
def _sets(uc, n, v): uc.reg_write(_rid(n), struct.unpack('<I', struct.pack('<f', v))[0])
def _f32(v):
    try: return struct.unpack('<f', struct.pack('<f', v))[0]
    except OverflowError: return math.copysign(math.inf, v)

def _addr(uc, insn, op):
    m = op.mem; base = insn.reg_name(m.base)
    b = (insn.address + 4) & ~3 if base == 'pc' else uc.reg_read(_rid(base))
    return (b + m.disp) & 0xffffffff

def handler(uc, ud=None):
    pc = uc.reg_read(A.UC_ARM_REG_PC)
    try:
        insn = next(_md.disasm(bytes(uc.mem_read(pc, 4)), pc))
    except StopIteration:
        return False
    mn = insn.mnemonic.split('.')[0]; full = insn.mnemonic; ops = insn.operands
    names = [insn.reg_name(o.reg) if o.type == ARM_OP_REG else None for o in ops]
    STATS[full] = STATS.get(full, 0) + 1
    try:
        if mn in ('vldr', 'vstr'):
            ad = _addr(uc, insn, ops[1])
            if mn == 'vldr': _setd(uc, names[0], struct.unpack('<d', bytes(uc.mem_read(ad, 8)))[0])
            else: uc.mem_write(ad, struct.pack('<d', _getd(uc, names[0])))
        elif full == 'vcvt.f64.f32': _setd(uc, names[0], _gets(uc, names[1]))
        elif full == 'vcvt.f32.f64': _sets(uc, names[0], _f32(_getd(uc, names[1])))
        elif full in ('vcvt.f64.s32', 'vcvt.f64.u32'):
            r = uc.reg_read(_rid(names[1])) & 0xffffffff
            if full.endswith('s32') and r & 0x80000000: r -= 1 << 32
            _setd(uc, names[0], float(r))
        elif full in ('vcvt.s32.f64', 'vcvt.u32.f64', 'vcvtr.s32.f64'):
            v = _getd(uc, names[1]); v = 0 if math.isnan(v) else v
            i = int(v) if full.startswith('vcvt.') else int(round(v))
            i = max(-2**31, min(2**31 - 1, i)) if 's32' in full else max(0, min(2**32 - 1, i))
            uc.reg_write(_rid(names[0]), i & 0xffffffff)
        elif mn == 'vmov':
            if len(ops) == 2 and ops[1].type == ARM_OP_FP: _setd(uc, names[0], ops[1].fp)
            elif len(ops) == 2 and ops[1].type == ARM_OP_IMM: _setd(uc, names[0], float(ops[1].imm))
            elif len(ops) == 2: _setd(uc, names[0], _getd(uc, names[1]))
            elif len(ops) == 3 and names[0].startswith('d'):
                lo = uc.reg_read(_rid(names[1])) & 0xffffffff; hi = uc.reg_read(_rid(names[2])) & 0xffffffff
                uc.reg_write(_rid(names[0]), hi << 32 | lo)
            elif len(ops) == 3:
                q = uc.reg_read(_rid(names[2])) & (2**64 - 1)
                uc.reg_write(_rid(names[0]), q & 0xffffffff); uc.reg_write(_rid(names[1]), q >> 32)
            else: return False
        elif full in ('vadd.f64', 'vsub.f64', 'vmul.f64', 'vdiv.f64', 'vnmul.f64'):
            a = _getd(uc, names[-2]); b = _getd(uc, names[-1])
            r = {'vadd': a + b, 'vsub': a - b, 'vmul': a * b, 'vnmul': -(a * b),
                 'vdiv': (a / b if b else math.copysign(math.inf, a) if a else math.nan)}[mn]
            _setd(uc, names[0], r)
        elif full in ('vmla.f64', 'vmls.f64', 'vfma.f64', 'vfms.f64', 'vnmla.f64', 'vnmls.f64'):
            d = _getd(uc, names[0]); p = _getd(uc, names[1]) * _getd(uc, names[2])
            r = {'vmla': d + p, 'vfma': d + p, 'vmls': d - p, 'vfms': d - p, 'vnmla': -d - p, 'vnmls': -d + p}[mn]
            _setd(uc, names[0], r)
        elif full in ('vneg.f64', 'vabs.f64', 'vsqrt.f64'):
            v = _getd(uc, names[1])
            _setd(uc, names[0], -v if mn == 'vneg' else abs(v) if mn == 'vabs' else (math.sqrt(v) if v >= 0 else math.nan))
        elif full in ('vcmp.f64', 'vcmpe.f64'):
            a = _getd(uc, names[0]); b = _getd(uc, names[1]) if len(ops) > 1 and names[1] else 0.0
            if math.isnan(a) or math.isnan(b): nzcv = 0b0011
            elif a == b: nzcv = 0b0110
            elif a < b: nzcv = 0b1000
            else: nzcv = 0b0010
            f = uc.reg_read(A.UC_ARM_REG_FPSCR); uc.reg_write(A.UC_ARM_REG_FPSCR, (f & 0x0fffffff) | nzcv << 28)
        else:
            return False
    except Exception:
        return False
    uc.reg_write(A.UC_ARM_REG_PC, (pc + insn.size) | 1)
    return True

if __name__ == '__main__':
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_INSN_INVALID
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS); uc.ctl_set_cpu_model(A.UC_CPU_ARM_CORTEX_M7)
    uc.mem_map(0, 0x10000); uc.hook_add(UC_HOOK_INSN_INVALID, handler)
    # s0=3.0 ; vcvt.f64.f32 d1,s0 ; vadd.f64 d2,d1,d1 ; vdiv.f64 d3,d2,d1 ; vcvt.f32.f64 s0,d3 ; nop
    code = bytes.fromhex('b7eec01a' '31ee012b' '82ee013b' 'b7eec30b' '00bf')
    uc.mem_write(0x1000, code); uc.reg_write(A.UC_ARM_REG_S0, struct.unpack('<I', struct.pack('<f', 3.0))[0])
    uc.emu_start(0x1001, 0x1000 + len(code) - 2 + 2)
    print('result s0 =', _gets(uc, 's0'), '(expect 2.0)', 'd2 =', _getd(uc, 'd2'), STATS)
