#!/usr/bin/env python3
"""[EMULATED] startup picture upload on the STOCK firmware handlers (no patch involved): op 0x14 global settings R/W
(byte 5 = custom picture), 6000 x op 0x61 W chunks -> recorded flash erase/program calls == the image at 0x1b5d000,
completion flag; then the stock boot-screen function FUN_10bb8 with byte 5 = 1 draws flash 0x61b5d000 -> framebuffer
must equal the uploaded bytes (= pixel order x*480+y confirmed). Usage: fw_bootpic_tests.py [BUILD]"""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else None
if B:
    P = _REPO + '/work/fw_patched/%s/' % B
    os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import fw_ext_tests as X, mg30_sysex as SX, bootpic as BP
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
e = X.setup()
flash = {}; erases = []
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_LR
def ret(uc): uc.reg_write(UC_ARM_REG_R0, 0); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
def prog(uc, a, sz, ud):
    src, off, n = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2)); flash[off] = bytes(uc.mem_read(src, n)); ret(uc)
def era(uc, a, sz, ud): erases.append(uc.reg_read(UC_ARM_REG_R0)); ret(uc)
for a_ in (0xb094, 0xaf88): e.stubs.pop(a_, None)        # our recorders replace the default flash stubs
e.uc.hook_add(UC_HOOK_CODE, prog, begin=0xb094, end=0xb094); e.uc.hook_add(UC_HOOK_CODE, era, begin=0xaf88, end=0xaf88)
G8 = 0x2000a2cc
print('== op 0x14 global settings: write back with byte 5 = 1')
g = bytearray(e.r8(G8, 26))                              # bootpic.py reads the settings with the Scissors peek (op 0x5A sub 5)
g[5] = 1; X.send(e, BP.settings_write_msg(bytes(g))); check(e.r8(G8, 26) == bytes(g), 'write: settings RAM == sent (byte 5 = %d)' % e.r8(G8 + 5)[0])
print('== op 0x61: 6000 chunks of a position-coded test image')
raw = bytearray(BP.NB)
for x in range(BP.W):
    for y in range(BP.H): struct.pack_into('<H', raw, 2 * (y * BP.W + x), (x * 37 + y * 11 + (x >> 3)) & 0xffff)   # row-major (upload format)
raw = bytes(raw); msgs = BP.chunk_msgs(raw); st = []
for m in msgs:
    X.send(e, m); rr = [x for n, x in e.log if n in ('reply_a', 'reply_b', 'reply_c', 'sysex_send')]
    st.append(e.r8(0x200191dc)[0])
g18 = e.r32(0x20003688 + 0x18)
img = b''.join(flash[o] for o in sorted(flash))
base = min(flash) & ~0xf0000000
check(len(erases) == BP.NB // 0x1000 + (1 if BP.NB % 0x1000 else 0), 'erases %d (4 KB sectors, first %#x)' % (len(erases), erases[0] if erases else 0))
check(base == 0x1b5d000 and img == raw, 'programmed %d B at flash +%#x == uploaded image' % (len(img), base))
check(st[-1] == 3 and set(st[:-1]) == {2} and e.r8(g18 + 0x2e)[0] == 1, 'status 2 per chunk, 3 at the end; completion flag G18+0x2e = %d' % e.r8(g18 + 0x2e)[0])
print('== stock boot screen FUN_10bb8 with byte 5 = 1 draws flash 0x61b5d000')
e.w8(0x61b5d000, raw); e.w8(0x20003684, [0]); e.w32(0x20019cf4, 0); e.w32(0x200036cc, 0); e.w8(G8 + 5, [1])
b0 = e.r32(0x20014a1c); e.call(0x10bb8, limit=400_000_000); b1 = e.r32(0x20014a1c)
fb = e.r8(0x80000000 + b1 * 0xbb800, BP.NB)
want = bytearray(BP.NB)                                   # framebuffer is column-major: FB[x*480+y] = picture[y*800+x]
for x in range(BP.W):
    for y in range(BP.H): want[2 * (x * BP.H + y):2 * (x * BP.H + y) + 2] = raw[2 * (y * BP.W + x):2 * (y * BP.W + x) + 2]
check(b1 == 1 - b0 and fb == bytes(want), 'framebuffer %d == uploaded picture transposed (upload row-major y*800+x, RGB565 LE)%s' % (b1, '' if fb == bytes(want) else ' %d bytes differ' % sum(a != c for a, c in zip(fb, want))))
if not os.environ.get("BPDBG"): pass
print("bootpic tests:", 'ALL OK' if not fails else '%d FAILED' % fails)
if os.environ.get('BPDBG'):
    ks = sorted(flash); print('erases', [hex(x) for x in erases[:3]], 'prog offs', [hex(k) for k in ks[:3]], len(ks), 'lens', set(len(v) for v in flash.values()))
    print('first prog == raw[0:256]?', flash[ks[0]] == raw[:256], 'second == raw[256:512]?', flash[ks[1]] == raw[256:512])
    print('first prog head', flash[ks[0]][:8].hex(), 'raw head', raw[:8].hex())
    rm = bytearray(BP.NB)
    for x in range(BP.W):
        for y in range(BP.H): rm[2 * (y * BP.W + x):2 * (y * BP.W + x) + 2] = raw[2 * (x * BP.H + y):2 * (x * BP.H + y) + 2]
    print('fb == row-major(raw)?', fb == bytes(rm), 'fb head', fb[:8].hex(), 'fb@x=1', fb[960:968].hex(), 'raw@x=1', raw[960:968].hex())
    print('log names', set(n for n, _ in e.log))
sys.exit(1 if fails else 0)
