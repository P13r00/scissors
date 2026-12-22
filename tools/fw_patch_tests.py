#!/usr/bin/env python3
"""EMULATOR-ONLY patch prototypes (owner approved 2026-12-14). Bytes are changed in the emulator's memory only;
no firmware image/file is produced. Each test runs unpatched vs patched. Designs: notes/patch_designs.md."""
import sys, os, struct, math
sys.path.insert(0, os.path.dirname(__file__))
import fw_emu_tests as T
from fw_emu_tests import fresh, LIVE, routing, run_executor, show_routing, show_mix, sysex

def patch(e, addr, old, new):
    cur = e.r8(addr, len(old)); assert cur == bytes(old), 'patch site mismatch at %#x: %s' % (addr, cur.hex())
    e.w8(addr, bytes(new))

print('== P1 CTRL table entry 15 -> AMP (0x29433: 00 -> 03); FUN_325c(15) toggles which byte?')
for patched in (False, True):
    e = fresh()
    if patched: patch(e, 0x29433, [0x00], [0x03])
    b0 = e.r8(LIVE, 12); e.call(0x325c, 15); b1 = e.r8(LIVE, 12)
    print('   %-9s idx 15: %s' % ('patched' if patched else 'stock', ['blk %d %02x->%02x' % (i, b0[i], b1[i]) for i in range(12) if b0[i] != b1[i]]))
e = fresh(); patch(e, 0x29433, [0x00], [0x09]); b0 = e.r8(LIVE, 12); e.call(0x325c, 15); b1 = e.r8(LIVE, 12)
print('   patched to 09 (IR): %s' % ['blk %d %02x->%02x' % (i, b0[i], b1[i]) for i in range(12) if b0[i] != b1[i]])

print('== P2 parallel member set {6,7,8} -> {1 CMP, 2 EFX, 7 DLY} (0x147e0 #6->#1, 0x147e4 #7->#2, 0x147e6 #8->#7)')
print('   stock order GATE WAH CMP EFX AMP IR EQ S/R MOD DLY RVB PATCH, b93=1 -> expect EFX || CMP (two drives in parallel)')
for patched in (False, True):
    e = fresh()
    if patched:
        patch(e, 0x147e0, [0x06, 0x28], [0x01, 0x28]); patch(e, 0x147e4, [0x07, 0x28], [0x02, 0x28]); patch(e, 0x147e6, [0x08, 0x28], [0x07, 0x28])
    e.call(0x7264, sysex(e, 0x0D, 1, [5, 0, 1, 2, 3, 9, 4, 10, 6, 7, 8, 11, 1]))
    r = routing(e); print('  ', 'patched' if patched else 'stock'); show_routing(*r); print('   mix:'); show_mix(run_executor(e, r[0]))

print('== P3 no extra dry in a parallel join (0x14a20 cbnz r0 -> b 0x14a3a), DLY || EFX order, b93=1')
for patched in (False, True):
    e = fresh()
    if patched: patch(e, 0x14a20, [0x58, 0xb9], [0x0b, 0xe0])
    e.call(0x7264, sysex(e, 0x0D, 1, [5, 0, 1, 6, 2, 7, 3, 9, 4, 10, 8, 11, 1]))
    r = routing(e); out = run_executor(e, r[0])
    print('   %-8s DLY (pos 5) out = %g = positions %s' % ('patched' if patched else 'stock', out[5], [i for i in range(12) if int(out[5]) >> i & 1]))

print('== P4 behavioural prototype: CC value 127 on a block CC = toggle on/off keeping the model (pre-processor before FUN_daa2)')
def cc_toggle(e, c, v):
    if c < 12 and v == 127:
        cur = e.r8(LIVE + c)[0]; v = cur ^ 0x40
    e.w8(0x20066000, [0xB0, c, v]); e.call(0x12ca2, 0x20066000); e.call(0xdaa2)
e = fresh(); e.call(0x737a, sysex(e, 0x0F, 1, list(range(86))))
for blk in (7, 3, 9):
    b0 = e.r8(LIVE + blk)[0]; cc_toggle(e, blk, 127); b1 = e.r8(LIVE + blk)[0]; cc_toggle(e, blk, 127); b2 = e.r8(LIVE + blk)[0]
    print('   CC %d=127 twice: %02x -> %02x -> %02x (model kept, only bit6 flips)' % (blk, b0, b1, b2))
