#!/usr/bin/env python3
"""[EMULATED] stuck.md 4th attempt: data-flow trace of the slave IR stage (FUN_2a11c) for an impulse with IR on.
Logs every data access (range hooks on DTCM/OCRAM/SDRAM) during the first NB blocks: per PC, reads/writes with
nonzero vs zero 32-bit values (as float when plausible). Output: the ordered chain of PCs that write nonzero data, and
for the PCs that read nonzero data but only write zeros, the zero operands they read (address + value) = candidate
missing factors. Usage: fw_slave_trace.py [blocks=16] [ir_byte=1]"""
import sys, os, struct, math
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_slave_emu import Slave, ir_setup, IRS
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_PC
NB = int(sys.argv[1]) if len(sys.argv) > 1 else 16
IRB = int(sys.argv[2], 0) if len(sys.argv) > 2 else 1
IN, OUT = 0x20071000, 0x20071100

s = Slave(); idx, ch = ir_setup(s, 0, 0, IRB)
print('IR byte %#x -> index %d (setup %s)' % (IRB, idx, 'ok' if idx >= 0 else 'FAILED'))
log = []          # (blk, seq, pc, 'R'/'W', addr, size, value)
cur = {'blk': 0, 'seq': 0}
def mem(uc, acc, ad, sz, v, ud):
    pc = uc.reg_read(UC_ARM_REG_PC)
    if acc == UC_MEM_WRITE: val = v & ((1 << (8 * sz)) - 1) if sz < 8 else v
    else: val = int.from_bytes(bytes(uc.mem_read(ad, min(sz, 8))), 'little')
    cur['seq'] += 1; log.append((cur['blk'], cur['seq'], pc, 'W' if acc == UC_MEM_WRITE else 'R', ad, sz, val))
hs = [s.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, mem, begin=lo, end=hi)
      for lo, hi in ((0x20000000, 0x2007ffff), (0x20200000, 0x203fffff), (0x80000000, 0x83ffffff))]
s.uc.ctl_flush_tb()                 # setup already translated the code without read instrumentation
x = [1.0] + [0.0] * (8 * NB - 1)
y = []
for k in range(NB):
    cur['blk'] = k
    s.w8(IN, struct.pack('<8f', *x[k * 8:k * 8 + 8])); s.call(0x2a11c, IN, OUT)
    y += struct.unpack('<8f', s.r8(OUT, 32))
for h in hs: s.uc.hook_del(h)
print('output peak %.4g (nonzero samples %d of %d), %d accesses logged' % (max(map(abs, y)), sum(1 for v in y if v), len(y), len(log)))

def fl(v):
    f = struct.unpack('<f', struct.pack('<I', v & 0xffffffff))[0]
    return f if math.isfinite(f) and (f == 0 or 1e-30 < abs(f) < 1e30) else None
def tiny(v, sz):   # "nonzero data": a float that is not 0 and not denormal-ish garbage
    if sz != 4: return v != 0
    f = fl(v); return f is not None and f != 0

# PC summary in first-seen order
from collections import OrderedDict
P = OrderedDict()
for b, q, pc, rw, ad, sz, v in log:
    d = P.setdefault(pc, {'R0': 0, 'Rnz': 0, 'W0': 0, 'Wnz': 0, 'zr': {}, 'wa': set(), 'first': q})
    nz = tiny(v, sz)
    if rw == 'R':
        d['Rnz' if nz else 'R0'] += 1
        if not nz and sz == 4: d['zr'][ad] = d['zr'].get(ad, 0) + 1
    else:
        d['Wnz' if nz else 'W0'] += 1; d['wa'].add(ad & ~0xff)
# taint: addresses ever written with nonzero data (plus the input buffer)
nzaddr = set(range(IN, IN + 32, 4))
taint_pcs = []
for b, q, pc, rw, ad, sz, v in log:
    if rw == 'W' and tiny(v, sz): nzaddr.add(ad)
print('\nPCs that write nonzero data (first-seen order): pc  Rnz/R0  Wnz/W0  written pages')
for pc, d in P.items():
    if d['Wnz']: print('  %#07x  %5d/%-5d %5d/%-5d %s' % (pc, d['Rnz'], d['R0'], d['Wnz'], d['W0'], ' '.join('%#x' % a for a in sorted(d['wa'])[:4])))
print('\nPCs that read nonzero data but write only zeros (dead ends): pc, zero-valued operand addresses (count)')
for pc, d in P.items():
    if d['Rnz'] and d['W0'] and not d['Wnz']:
        z = sorted(d['zr'].items(), key=lambda kv: -kv[1])[:5]
        print('  %#07x  Rnz %d W0 %d  zeros read at %s' % (pc, d['Rnz'], d['W0'], ', '.join('%#x(%d)' % kv for kv in z)))
# output writers
ow = [(pc, v) for b, q, pc, rw, ad, sz, v in log if rw == 'W' and OUT <= ad < OUT + 32]
print('\nwriters of OUT: %s' % sorted(set('%#x' % pc for pc, _ in ow)))
# never-written-in-run, read-as-zero addresses near the IR struct (state that the boot should have filled)
irz = sorted({ad for b, q, pc, rw, ad, sz, v in log if rw == 'R' and IRS <= ad < IRS + 0x3100 and not tiny(v, sz)})
print('IR struct offsets read as zero: %d, e.g. %s' % (len(irz), ' '.join('+%#x' % (a - IRS) for a in irz[:24])))
import pickle; pickle.dump(log, open(_REPO + '/work/p7/slave_trace.pkl', 'wb'))
print('SUMMARY log -> work/p7/slave_trace.pkl')
