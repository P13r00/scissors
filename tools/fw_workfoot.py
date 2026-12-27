"""per EFX/MOD model: highest byte offset touched (read/write while running + copied by its record) in the slot's OCRAM work
window, and any access outside it (OCRAM/SDRAM), stock slot fn, pluck input, 400 blocks.
Usage: fw_workfoot.py [build] [WAH EFX MOD]"""
import sys, struct; import os; sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from fw_audio import AudioEmu, SLOTS, SLOTFN
from fw_render import pluck, SR
_a = sys.argv[:]; sys.argv=['x','xw']; import fw_router_tests as RT; import fw_route_render as RR; sys.argv = _a
x = pluck(400*8, t0=0.002, dur=0.04)
WIN = {'EFX': 0x20210000, 'MOD': 0x20218000, 'WAH': 0x20204000}
for slot in sys.argv[2:] or ('WAH', 'EFX', 'MOD'):
    blk, tab, stride, ctl = SLOTS[slot]; w0 = WIN[slot]; n = {'WAH': 6, 'EFX': 36, 'MOD': 36}[slot]
    rows = []
    for m in range(1, n):
        a = RT.make(False); a.preload(slot, m); a.call(0x14a56, blk, 1) if slot in ('EFX', 'MOD') else None
        e = a.r8(tab + m * stride, stride); cp = 0
        for k in range(0, stride - 11, 12):
            d, src, ln = struct.unpack_from('<III', e, k)
            if ln and src and w0 <= d < w0 + 0x8000: cp = max(cp, d + ln - w0)
        st = {'hi': 0, 'out': set()}
        def hk(uc, acc, addr, size, val, ud):
            if w0 <= addr < w0 + 0x8000: st['hi'] = max(st['hi'], addr + size - w0)
            elif 0x20200000 <= addr < 0x20280000 or 0x80000000 <= addr < 0x82000000: st['out'].add(addr & ~0xfff)
        h = [a.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, hk, begin=0x20200000, end=0x2027ffff), a.uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, hk, begin=0x80000000, end=0x81ffffff)]
        try:
            for b in range(400): a.block(SLOTFN[slot], x[b*8:b*8+8], x[b*8:b*8+8])
        except Exception as ex: st['out'].add(0xdead0000); print('   %s %d: emu error %s' % (slot, m, str(ex)[-40:]))
        [a.uc.hook_del(q) for q in h]
        rows.append((m, max(cp, st['hi']), cp, st['hi'], sorted(st['out'])))
    fit = [r[0] for r in rows if r[1] <= 0x4000 and not r[4]]
    print('%s: models fitting 16 KiB (no outside access): %d/%d -> %s' % (slot, len(fit), len(rows), fit))
    for r in rows: print('   %2d foot 0x%05x (copy 0x%05x run 0x%05x) outside %s' % (r[0], r[1], r[2], r[3], ' '.join('%08x' % o for o in r[4][:6]) or '-'))
