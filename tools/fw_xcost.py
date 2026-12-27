#!/usr/bin/env python3
"""[EMULATED] extra-slot running cost: per audio block in steady state, instructions + data accesses by memory class for the
chain with/without an extra (default X1 = DLY 1 @AMP, the core7d HW trace case: +29k cycles/block measured vs weight 8480).
MPU (tools/fw_mpu_dump.py): SDRAM + OCRAM = device (uncached), TCM normal. Cycle estimate = instr x CPI + uncached reads x RD +
uncached writes x WR (env MEMCOST=CPI,RD,WR; default 1.76,40,30 as fw_xslot_memcost.py).
Usage: fw_xcost.py [build=xw] [TYPE:model@ANCHOR] [blocks=64]"""
import sys, os, struct
B = sys.argv[1] if len(sys.argv) > 1 else 'xw'
SPEC = sys.argv[2] if len(sys.argv) > 2 else 'DLY:1@AMP'
NBLK = int(sys.argv[3]) if len(sys.argv) > 3 else 64
sys.argv = [sys.argv[0], B]
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fw_xslot_tests as XT
RT = XT.RT; SYM = XT.SYM
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from fw_render import pluck
CPI, RD, WR = (float(v) for v in os.environ.get('MEMCOST', '1.76,40,30').split(','))
# Unicorn memory hooks miss VFP loads/stores (vldr/vstr/vldm...: 399 vldr per block in a DLY model, ~1 read hooked) ->
# accesses are counted from a code hook: capstone decode (cached per address) + effective address from the registers.
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM, ARM_OP_REG
import unicorn.arm_const as UA
_md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); _md.detail = True
_DEC = {}
_REGMAP = {}
def _ureg(cs_reg):
    if cs_reg not in _REGMAP:
        n = _md.reg_name(cs_reg).upper(); n = {'SB': 'R9', 'SL': 'R10', 'FP': 'R11', 'IP': 'R12'}.get(n, n)
        _REGMAP[cs_reg] = getattr(UA, 'UC_ARM_REG_' + n)
    return _REGMAP[cs_reg]
def decode(uc, ad, sz):
    d = _DEC.get(ad)
    if d is None:
        d = ()
        for i in _md.disasm(bytes(uc.mem_read(ad, sz)), ad, 1):
            m = i.mnemonic.split('.')[0]
            ld = m.startswith(('ldr', 'vldr', 'ldm', 'vldm', 'pop', 'vpop', 'ldrex'))
            st = m.startswith(('str', 'vstr', 'stm', 'vstm', 'push', 'vpush', 'strex'))
            if not (ld or st): break
            mem = [o for o in i.operands if o.type == ARM_OP_MEM]
            regs = [o for o in i.operands if o.type == ARM_OP_REG]
            dbl = 2 if m.startswith(('ldrd', 'strd')) else 1
            if mem:
                o = mem[0].mem; post = len(i.operands) > 2 and i.operands[-1].type != ARM_OP_MEM and mem[0] is not i.operands[-1] and m not in ('ldrd', 'strd')
                d = ('m', ld, o.base, o.index, o.disp, o.lshift if hasattr(o, 'lshift') else 0, dbl, post, i.mnemonic)
            elif m in ('push', 'pop', 'vpush', 'vpop'):
                n = sum(2 if _md.reg_name(r.reg).startswith('d') else 1 for r in regs)
                d = ('s', ld, m.startswith(('push', 'vpush')), n)
            else:                                                    # ldm/stm/vldm/vstm: base + list
                n = sum(2 if _md.reg_name(r.reg).startswith('d') else 1 for r in regs[1:])
                db = m.endswith('db')
                d = ('l', ld, regs[0].reg, n, db)
        _DEC[ad] = d
    return d
def accesses(uc, ad, sz):
    """-> (is_load, first address, number of 32-bit transfers) or None"""
    d = decode(uc, ad, sz)
    if not d: return None
    if d[0] == 'm':
        _, ld, base, idx, disp, sh, n, post, mn = d
        b = (uc.reg_read(_ureg(base)) if base else 0)
        if base and _md.reg_name(base) == 'pc': b = (ad + 4) & ~3
        ea = b if post else b + disp + ((uc.reg_read(_ureg(idx)) << sh) if idx else 0)
        return ld, ea & 0xffffffff, n
    if d[0] == 's':
        _, ld, push, n = d; sp = uc.reg_read(UA.UC_ARM_REG_SP)
        return ld, (sp - 4 * n if push else sp) & 0xffffffff, n
    _, ld, base, n, db = d; b = uc.reg_read(_ureg(base))
    return ld, (b - 4 * n if db else b) & 0xffffffff, n
IDS = {'WAH': 0, 'CMP': 1, 'EFX': 2, 'AMP': 3, 'EQ': 4, 'GATE': 5, 'MOD': 6, 'DLY': 7, 'RVB': 8, 'IR': 9, 'SR': 10, 'PATCH': 11}
import subprocess
BSS = []                                       # (name, addr, size) of blob .bss objects (nm -S)
for l in subprocess.run(['arm-none-eabi-nm', '-S', RT.P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines():
    f = l.split()
    if len(f) == 4 and 0x81fb0000 <= int(f[0], 16) < 0x81fc0000: BSS.append((f[3], int(f[0], 16), int(f[1], 16)))
CLS = [('X1 work (delay line)', 0x80580000, 0x805e0000), ('X2 work', 0x805e0000, 0x80640000),
       ('X1 staging', 0x80640000, 0x80643000), ('X1 fakeptr', 0x80643000, 0x80643040), ('X1 fakelive', 0x80643040, 0x80643100),
       ('X1 out', 0x80643100, 0x80643200), ('X1 ctl/par (all types)', 0x80643200, 0x80644000), ('X1 aux extra (DLY OCRAM part)', 0x80644000, 0x80650000),
       ('X2 aux', 0x80650000, 0x80660000),
       ('data pack (tables)', 0x80660000, 0x8066e000)] + \
      [('bss ' + n, v, v + z) for n, v, z in BSS] + [('blob RAM other', 0x81fb0000, 0x81fc0000),
       ('stock SDRAM', 0x80000000, 0x90000000), ('OCRAM (device)', 0x20200000, 0x20280000)]
def cls(a):
    for i, (n, lo, hi) in enumerate(CLS):
        if lo <= a < hi: return i
    return None

def profile(spec):
    RT.ON = {6: 0x01, 7: 0x02, 8: 0x02}
    a = RT.make(True); live = a.r8(RT.RR.LIVE, 0x8e)
    if spec:
        typ, rest = spec.split(':'); m, anc = rest.split('@')
        XT.set_ext(a, [XT.xdesc(typ, int(m), IDS[anc], live)])
    else: XT.set_ext(a, [])
    x = pluck(8 * (700 + NBLK), t0=0.002, dur=0.3)
    RT.run(a, x[:8 * 700], True)                               # first load done (~400 blocks), steady state after
    c = {'ins': 0, 'r': [0] * len(CLS), 'w': [0] * len(CLS)}
    def hc(uc, ad, sz, ud):
        c['ins'] += 1
        r = accesses(uc, ad, sz)
        if r:
            k = cls(r[1])
            if k is not None: c['r' if r[0] else 'w'][k] += r[2]
    def hm(uc, acc, ad, sz, val, ud):
        k = cls(ad)
        if k is not None: c['w' if acc == UC_HOOK_MEM_WRITE or acc == 17 else 'r'][k] += 1
    def hr(uc, acc, ad, sz, val, ud):
        k = cls(ad)
        if k is not None: c['r'][k] += 1
    def hw(uc, acc, ad, sz, val, ud):
        k = cls(ad)
        if k is not None: c['w'][k] += 1
    h = [a.uc.hook_add(UC_HOOK_CODE, hc)]
    RT.run(a, x[8 * 700:], True)
    for q in h: a.uc.hook_del(q)
    n = NBLK; act = a.r8(SYM['xs'] + 10)[0]
    return {'ins': c['ins'] / n, 'r': [v / n for v in c['r']], 'w': [v / n for v in c['w']], 'act': act}

def cyc(p): return p['ins'] * CPI + sum(p['r']) * RD + sum(p['w']) * WR
base = profile(None); ext = profile(SPEC)
print('extra %s, build %s, %d steady blocks, cost model CPI %.2f, uncached read %d, write %d (cycles)' % (SPEC, B, NBLK, CPI, RD, WR))
print('active bits with extra: %s' % bin(ext['act']))
print('%-46s %10s %10s %10s %10s' % ('per block', 'chain', '+extra', 'delta', 'delta cyc'))
print('%-46s %10.0f %10.0f %10.0f %10.0f' % ('instructions', base['ins'], ext['ins'], ext['ins'] - base['ins'], (ext['ins'] - base['ins']) * CPI))
for i, (nm, _, _) in enumerate(CLS):
    for k, w in (('r', RD), ('w', WR)):
        d = ext[k][i] - base[k][i]
        if base[k][i] or ext[k][i]:
            print('%-46s %10.0f %10.0f %10.0f %10.0f' % ('%s %s' % (nm, 'reads' if k == 'r' else 'writes'), base[k][i], ext[k][i], d, d * w))
print('%-46s %10.0f %10.0f %10.0f' % ('estimated cycles', cyc(base), cyc(ext), cyc(ext) - cyc(base)))
print('SUMMARY: extra costs ~%.0f cycles/block (estimate); HW core7d DLY 1 trace: ~29 000; DLY 1 weight 8 480' % (cyc(ext) - cyc(base)))
