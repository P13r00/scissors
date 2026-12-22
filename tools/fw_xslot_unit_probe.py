#!/usr/bin/env python3
"""[EMULATED] core6 on-unit xslot hang repro: the unit's own preset 1A (record from a backup) + the exact extension
payload read from the unit (1A scene 0 tail), FEAT_XSLOT on. Reports per-block instruction counts, faults and runaways
(a.call limit), and whether X1 engages. Variants: the unit's descriptor as is, and alternatives (anchor / model) to
narrow the trigger.
Usage: fw_xslot_unit_probe.py [build=core6] [backup.mg30patch] [tails.bin] [blocks=400]"""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
BK = sys.argv[2] if len(sys.argv) > 2 else _REPO + '/backups/presets/20261220_pre_core6_resume.mg30patch'
TL = sys.argv[3] if len(sys.argv) > 3 else _REPO + '/backups/presets/20261220_pre_core6_resume.tails.bin'
NBLK = int(sys.argv[4]) if len(sys.argv) > 4 else 400
sys.argv = [sys.argv[0], B]                                       # fw_xslot_tests reads argv[1] = build
import fw_route_render as RR
RR.REC = open(BK, 'rb').read()[:9902]                              # slot 0 = 1A (record incl. 4-B header)
import fw_xslot_tests as XT                                       # sets RT.P / SYM for the build
RT = XT.RT
from fw_render import pluck, SR
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_WRITE, UcError

TAIL = open(TL, 'rb').read()[:0x72]                                # 1A scene 0 tail
assert TAIL[0] == 0xE7, 'no valid tail for 1A scene 0 in %s' % TL
PL = TAIL[4:]
X1 = bytes(PL[0x08:0x08 + 24]); X2 = bytes(PL[0x20:0x20 + 24])
order = list(RR.REC[4 + 94:4 + 106])
print('build %s | 1A order %s | X1 %s | X2 %s | stomp %s' % (B, order, X1[:8].hex(), X2[:8].hex(), PL[:8].hex()))

def probe(name, xdescs, nblk=NBLK, flag=True):
    RT.ON = {}                                                    # keep the unit's own block bytes
    a = RT.make(True, order=order)
    XT.FEAT[0] = flag; XT.set_ext(a, xdescs); XT.FEAT[0] = True
    snap0 = snapshot(a)
    x = pluck(nblk * 8, t0=0.05, dur=0.25)
    cnt = [0]; h = a.uc.hook_add(UC_HOOK_CODE, lambda uc, ad, sz, ud: cnt.__setitem__(0, cnt[0] + 1))
    per, first_act, err = [], None, None
    ent = XT.SYM['hk_stub_0']
    for b in range(nblk):
        s = struct.pack('<8f', *x[b * 8:b * 8 + 8]); a.w8(RR.CHAIN_IN[0], s); a.w8(RR.CHAIN_IN[1], s)
        cnt[0] = 0
        try:
            a.call(ent, limit=5_000_000)
        except (UcError, Exception) as e:
            err = 'block %d: %s: %s' % (b, type(e).__name__, e); per.append(cnt[0]); break
        per.append(cnt[0])
        if cnt[0] >= 5_000_000: err = 'block %d: runaway (>= 5M instr)' % b; break
        if first_act is None and a.r8(XT.SYM['xs'] + 10)[0] & 1: first_act = b
    a.uc.hook_del(h)
    pages = changed(snap0, snapshot(a))
    xs = XT.SYM['xs']
    act, over, load = a.r8(xs + 10)[0], a.r8(xs + 11)[0], a.r32(xs + 12)
    base = sorted(per[:3])[1] if len(per) >= 3 else (per[0] if per else 0)
    mx = max(per) if per else 0; at = per.index(mx) if per else -1
    print('%-34s blocks %3d  instr/blk median %6d max %7d @%d  X1 engaged @%s  active %d over %d load %d  %s' % (
        name, len(per), sorted(per)[len(per) // 2] if per else 0, mx, at, first_act, act, over, load, err or 'no fault'))
    return per, err, pages

def snapshot(a):
    return {(b, e): bytes(a.uc.mem_read(b, e - b + 1)) for b, e, _p in a.uc.mem_regions()}
def changed(s0, s1):
    out = set()
    for (b, e), d0 in s0.items():
        d1 = s1[(b, e)]
        if d0 == d1: continue
        for o in range(0, len(d0), 4096):
            if d0[o:o + 4096] != d1[o:o + 4096]: out.add((b + o) >> 12)
    return out

CLONE = [(0x3e000, 0x40000), (0x2002e000, 0x20030000), (0x80580000, 0x80660000)]
def runs(pg):
    out, st = [], None
    for p in sorted(pg):
        if st is None or p != prev + 1:
            if st is not None: out.append((st, prev))
            st = p
        prev = p
    if st is not None: out.append((st, prev))
    return ', '.join('%#x-%#x' % (a << 12, (b + 1 << 12) - 1) for a, b in out)

if __name__ == '__main__':
    _, _, off = probe('UNIT payload, FEAT_XSLOT OFF', [X1], flag=False)
    _, _, on = probe('UNIT: X1 as read (DLY:3@RVB)', [X1])
    extra = {p: 1 for p in on if p not in off}
    inside = {p for p in extra if any(lo <= p << 12 < hi for lo, hi in CLONE)}
    stray = {p: extra[p] for p in extra if p not in inside}
    print('pages written only with the extra on: %d (inside clone windows %d)' % (len(extra), len(inside)))
    print('  inside : %s' % runs(inside))
    print('  STRAY  : %s' % (runs(stray) or 'none'))
    print('  (off-run changed %d pages, on-run %d)' % (len(off), len(on)))
