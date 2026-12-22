#!/usr/bin/env python3
"""Scenario tests on the emulated master image (fw_emu.Emu). Prints [EMULATED] results; see notes/firmware.md."""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_emu import Emu, LIVE, G18
REC = open(_REPO + '/backups/presets/20261213_gen2_v105_1A_CT-RectoBeast.mg30patch', 'rb').read()
NAMES = ['WAH', 'CMP', 'EFX', 'AMP', 'EQ', 'GATE', 'MOD', 'DLY', 'RVB', 'IR', 'S/R', 'PATCH']
MSG = 0x20065000

def fresh():
    e = Emu(); e.w8(LIVE, REC[4:146]); return e

def sysex(e, op, mode, body):
    m = bytes([0xF0, 0x43, 0x58, 0x70, op, mode]) + bytes(body) + b'\xf7'
    e.w8(MSG, m); return MSG

# slot state structs: byte +1 = model currently loaded (FUN_14628 waits until all match the live buffer)
SLOTSTATE = {0: 0x20002460, 2: 0x20001394, 1: 0x200008a4, 4: 0x200020b0, 6: 0x200021f8, 8: 0x20002314, 7: None}

def sync_slots(e):
    """Pretend every slot finished loading its model (what the audio-side loaders do over many blocks)."""
    import struct as _s
    SLOTSTATE[7] = _s.unpack('<I', e.img[0x14ab0:0x14ab4])[0]
    live = e.r8(LIVE, 12)
    for blk, st in SLOTSTATE.items():
        m = live[blk] & 0x3f or 1
        e.w8(st + 1, [m])
    amp = _s.unpack('<I', e.img[0x14ab4:0x14ab8])[0]
    a = live[3]
    e.w8(amp + 1, [e.r8(amp)[0] if a & 0x40 else a & 0x3f])

def routing(e):
    """Run FUN_146ee, decode the 12 executor records (base 0x200000e4, 0x1c each) + member list 0x20000234."""
    before = e.r8(0x200000e4, 12 * 0x1c)
    sync_slots(e)
    for n in range(4000):                       # one call per 8-sample audio block; rebuild after the fade
        e.call(0x146ee)
        if e.r8(0x200000e4, 12 * 0x1c) != before: break
    e.calls = n + 1
    recs = []
    for k in range(12):
        R = 0x200000e4 + k * 0x1c
        bid = e.r8(R)[0]; inl, inr, outl, outr = (e.r32(R + o) for o in (0xc, 0x10, 0x14, 0x18))
        recs.append((bid, inl, outl, e.r8(R + 9)[0]))
    mem = list(e.r8(0x20000234, 3))
    return recs, mem

def show_routing(recs, mem):
    outs = {r[2]: i for i, r in enumerate(recs)}
    for i, (bid, inl, outl, f9) in enumerate(recs):
        src = 'out of pos %d' % outs[inl] if inl in outs else ('chain input' if i == 0 else 'in=%#x (=input of pos %d)' % (inl, i - 1))
        print('   pos %2d %-5s in<-%s dryflag %d' % (i, NAMES[bid] if bid < 12 else bid, src, f9))
    print('   members (pos|0x10=parallel):', [hex(x) for x in mem])

def run_executor(e, recs):
    """Replace every block process fn by a tag writer (out = tag, ignores input), run executor FUN_14924 once, and
    return each position's output value. tag(pos) = 2**pos so sums decode to the set of positions mixed in."""
    from unicorn import UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR
    fns = {}
    for k in range(12):
        R = 0x200000e4 + k * 0x1c
        fns[e.r32(R + 4) & ~1] = k
    def hook(uc, addr, size, ud):
        if addr in fns:
            k = fns[addr]; v = struct.pack('<f', float(2 ** k)) * 8
            uc.mem_write(uc.reg_read(UC_ARM_REG_R2), v); uc.mem_write(uc.reg_read(UC_ARM_REG_R3), v)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    h = e.uc.hook_add(UC_HOOK_CODE, hook)
    e.w8(0x20011324, b'\0' * 0x40)            # chain input = 0
    e.stub(0x146ee, 'routing(already built)'); e.stub(0x148e8, 'fade_gain(neutralised)')
    e.call(0x14924)
    e.unstub(0x146ee); e.unstub(0x148e8); e.uc.hook_del(h)
    out = []
    for k in range(12):
        R = 0x200000e4 + k * 0x1c
        out.append(struct.unpack('<f', e.r8(e.r32(R + 0x14), 4))[0])
    return out

def show_mix(out):
    for k, v in enumerate(out):
        bits = [i for i in range(12) if int(v) >> i & 1]
        print('   pos %2d out = %-7g = tags of positions %s' % (k, v, bits))

if __name__ == '__main__':
    print('== E1 op 0x0d order + byte93=1 (DLY || EFX), then FUN_146ee')
    e = fresh()
    e.call(0x7264, sysex(e, 0x0D, 1, [5, 0, 1, 6, 2, 7, 3, 9, 4, 10, 8, 11, 1]))
    print('   order @0x20003bfc', list(e.r8(0x20003bfc, 12)), 'live+0x5e', list(e.r8(LIVE + 0x5e, 12)), 'b93', e.r8(LIVE + 0x5d)[0])
    r = routing(e); print('   rebuilt after', e.calls, 'blocks'); show_routing(*r)
    print('   executor mix (block k writes 2**k, ignoring input):'); show_mix(run_executor(e, r[0]))

    print('== E2 op 0x0d: ... MOD DLY AMP RVB ..., byte93=2 (RVB || AMP)')
    e = fresh()
    e.call(0x7264, sysex(e, 0x0D, 1, [5, 0, 1, 2, 6, 7, 3, 8, 9, 4, 10, 11, 2]))
    r = routing(e); show_routing(*r); print('   executor mix:'); show_mix(run_executor(e, r[0]))

    def cc(e, c, v):
        e.w8(0x20066000, [0xB0, c, v]); e.call(0x12ca2, 0x20066000)   # MIDI rx: pending[cc]=1, value
        e.call(0xdaa2)                                                  # apply pass (FUN_dc00 body)

    print('== E3 CC map identity via op 0x0f write, then CC 2 = 21 (EFX <- MOD model 1)')
    e = fresh()
    e.call(0x737a, sysex(e, 0x0F, 1, list(range(86))))
    print('   map @0x2001548c[:12]', list(e.r8(0x2001548c, 12)), 'stub log', [x[0] for x in e.log])
    print('   before: EFX byte %#x b93 %#04x' % (e.r8(LIVE + 2)[0], e.r8(LIVE + 0x5d)[0]))
    cc(e, 2, 21)
    print('   after : EFX byte %#x b93 %#04x (bit4 = EFX alt)  EFX params %s' % (e.r8(LIVE + 2)[0], e.r8(LIVE + 0x5d)[0], list(e.r8(LIVE + 0x14, 7))))
    cc(e, 2, 5)
    print('   restore CC 2 = 5: EFX byte %#x b93 %#04x' % (e.r8(LIVE + 2)[0], e.r8(LIVE + 0x5d)[0]))
    for blk, val, bit in ((1, 9, 3), (6, 20, 5), (8, 8, 6)):
        cc(e, blk, val)
        print('   CC %d = %d -> byte %#x, b93 bit%d = %d' % (blk, val, e.r8(LIVE + blk)[0], bit, e.r8(LIVE + 0x5d)[0] >> bit & 1))

    print('== E4 remap via op 0x0f: target 7 (DLY byte) -> CC 20')
    m = list(range(86)); m[7] = 20
    e.call(0x737a, sysex(e, 0x0F, 1, m))
    d0 = e.r8(LIVE + 7)[0]
    cc(e, 7, 0x02); print('   CC 7 = 0x02 -> DLY byte %#x (was %#x; expect unchanged)' % (e.r8(LIVE + 7)[0], d0))
    cc(e, 20, 0x02); print('   CC 20 = 0x02 -> DLY byte %#x (expect 0x2)' % e.r8(LIVE + 7)[0])
    print('   storage writes logged:', [x for x in e.log if x[0] == 'storage_write'][:2])

    print('== E5 scene via CC 80')
    e = fresh(); e.call(0x737a, sysex(e, 0x0F, 1, list(range(86))))
    for v in (1, 2, 0):
        cc(e, 80, v); print('   CC 80 = %d -> scene byte (+0x18)+0x36 = %d, scene sel 0x20003a8e = %d' % (v, e.r8(G18 + 0x36)[0], e.r8(0x20003a8e)[0]))

    print('== E6 op 0x0c edit-buffer write (kit t06_edit_efx_mod.syx = 1A with EFX 21 + b93 0x10), 3 chunks')
    sys.path.insert(0, os.path.dirname(__file__)); import mg30_send
    e = fresh()
    for m in mg30_send.split_msgs(open(_REPO + '/work/p5/kit/t06_edit_efx_mod.syx', 'rb').read()):
        e.w8(MSG, m); e.call(0x707e, MSG)
    print('   live EFX byte %#x b93 %#04x order %s' % (e.r8(LIVE + 2)[0], e.r8(LIVE + 0x5d)[0], list(e.r8(LIVE + 0x5e, 12))))
    print('   calls:', sorted(set(x[0] for x in e.log)), '| storage writes:', sum(1 for x in e.log if x[0] == 'storage_write'))

    print('== E7 CTRL / EX.KEY action FUN_325c(index) for index 0..31: what changes in the live buffer / scene state')
    for idx in range(32):
        e = fresh()
        b0 = e.r8(LIVE, 0x8e); g0 = e.r8(G18, 0x60); s0 = e.r8(0x20003a8e, 2)
        try:
            e.call(0x325c, idx, limit=2_000_000); err = ''
        except Exception as x:
            err = str(x)[:60]
        b1 = e.r8(LIVE, 0x8e); g1 = e.r8(G18, 0x60); s1 = e.r8(0x20003a8e, 2)
        ch = ['live+%#x %02x->%02x' % (i, b0[i], b1[i]) for i in range(0x8e) if b0[i] != b1[i]]
        ch += ['g18+%#x %02x->%02x' % (i, g0[i], g1[i]) for i in range(0x60) if g0[i] != g1[i]]
        ch += ['scenesel %s->%s' % (s0.hex(), s1.hex())] if s0 != s1 else []
        if len(ch) > 6: ch = ['scene load (%d bytes; scene store empty in emulation)' % (len(ch) - 1)] + [c for c in ch if c.startswith('g18')]
        print('   idx %2d: %s %s' % (idx, ', '.join(ch) or 'no change', err))

    print('== E9 preset change FUN_647a(n): writes to DLY/RVB work RAM or slot state? (14A->14B same models, 6A->6B DLY differs)')
    from unicorn import UC_HOOK_MEM_WRITE
    ALL = open(_REPO + '/backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch', 'rb').read()
    WATCH = [('DLY work SDRAM', 0x80200000, 0x80260000), ('RVB work OCRAM', 0x20240000, 0x20280000),
             ('DLY slot ctl', 0x20001300, 0x20001300 + 0x100), ('slot code ITCM', 0x38000, 0x3e000),
             ('slot coef DTCM', 0x20028000, 0x2002e000)]
    for a, b in ((52, 53), (20, 21)):
        e = fresh()
        for s in (a, b):
            r = ALL[s * 9902:(s + 1) * 9902]
            for ch in range(3): e.w8(0x80190000 + s * 0x300 + ch * 0x100, r[4 + ch * 142:4 + (ch + 1) * 142])
        hits = {}
        def wh(uc, acc, addr, size, val, ud):
            for n, lo, hi in WATCH:
                if lo <= addr < hi: hits[n] = hits.get(n, 0) + 1
        e.call(0x647a, a); d1 = e.r8(LIVE + 7)[0]; r1 = e.r8(LIVE + 8)[0]
        h = e.uc.hook_add(UC_HOOK_MEM_WRITE, wh)
        e.call(0x647a, b); e.uc.hook_del(h)
        print('   slot %d -> %d: DLY byte %#x -> %#x, RVB %#x -> %#x | writes to watched areas: %s' % (
            a, b, d1, e.r8(LIVE + 7)[0], r1, e.r8(LIVE + 8)[0], hits or 'none'))
        print('     calls on the path:', sorted(set(x[0] for x in e.log)))

    print('== E10 slot loader decision FUN_edac(ctl, rec, 2): ctl = {wanted, loaded, requested, count, phase}')
    for name, ctl, req in (('DLY', 0x20001300, 4), ('DLY', 0x20001300, 9), ('DLY', 0x20001300, 40), ('EFX', 0x20001394, 21),
                           ('EFX', 0x20001394, 40), ('EFX', 0x20001394, 63), ('MOD', 0x200021f8, 12)):
        e = fresh()
        cur = e.r8(ctl, 4)
        e.w8(ctl + 2, [req]); e.w32(ctl + 0x3c + 8, 0)
        rv = e.call(0xedac, ctl, ctl + 0x3c, 2)
        after = e.r8(ctl, 4)
        print('   %s count %d: loaded %d, request %2d -> wanted %2d, return %d (%s)' % (
            name, cur[3], cur[1], req, after[0], rv, 'keep running' if rv == 0 else 'start crossfade/reload'))

    print('== E11 whole kit through the real entry points (SysEx FUN_d684 after op-table init FUN_d50e; CC FUN_12ca2 +')
    print('   apply FUN_daa2; PC FUN_12cc6). Per file: messages, faults, persistent writes (storage/flash stubs).')
    import glob
    e = fresh()
    ALL = open(_REPO + '/backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch', 'rb').read()
    for s in range(128):
        r = ALL[s * 9902:(s + 1) * 9902]
        for ch in range(3): e.w8(0x80190000 + s * 0x300 + ch * 0x100, r[4 + ch * 142:4 + (ch + 1) * 142])
    e.call(0xd50e)
    PERSIST = ('storage_write', 'storage_write2', 'preset_persist', 'flash_erase', 'flash_prog')
    for f in sorted(glob.glob(_REPO + '/work/p5/kit/*.syx')):
        msgs = mg30_send.split_msgs(open(f, 'rb').read()); faults = []; n0 = len(e.log)
        for m in msgs:
            try:
                if m[0] == 0xF0:
                    e.w8(MSG, m); e.call(0xd684, MSG, len(m))
                elif m[0] & 0xF0 == 0xB0:
                    e.w8(0x20066000, m); e.call(0x12ca2, 0x20066000); e.call(0xdaa2)
                elif m[0] & 0xF0 == 0xC0:
                    e.w8(0x20066000, m); e.call(0x12cc6, 0x20066000)
            except Exception as x:
                faults.append(str(x)[:50])
        p = [x[0] for x in e.log[n0:] if x[0] in PERSIST]
        print('   %-28s %4d msgs  faults %d %s  persistent writes: %s' % (os.path.basename(f), len(msgs), len(faults),
              faults[:1], ({k: p.count(k) for k in set(p)} or 'none')))
