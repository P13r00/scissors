#!/usr/bin/env python3
"""[EMULATED] M6 extra slots end-to-end (build with router + ext + xslot). Extra DLY/RVB anchored after PATCH (last)
must equal: stock chain, then a separate original slot (same model + params, same cold start through the stock loader).
Usage: fw_xslot_tests.py [build=xs]"""
import sys, os, struct, math
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'xs'
import fw_router_tests as RT
RT.P = P = _REPO + '/work/fw_patched/%s/' % B
import fw_ext_tests as X
from fw_audio import AudioEmu, write_wav
from fw_render import pluck, SR
from fw_emu import G18
import subprocess
SYM = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3}
RT.SYM = SYM
IMG = 0x80190000
fails = 0
FEAT = [True]                                                     # USB flag FEAT_XSLOT set by set_ext (builds with feat.h)
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

def set_ext(a, xdescs):
    """valid extension tail for preset 0 scene 0 with X1/X2 descriptors; RAM image chunk = live chunk."""
    live = a.r8(RT.RR.LIVE, 0x8e); a.w8(IMG, live); a.w8(G18 + 1, [0]); a.w8(G18 + 0x36, [0])
    pl = bytearray(110)
    for off, d in zip((0x08, 0x20), xdescs): pl[off:off + len(d)] = d
    c = X.crc16(bytes(pl), X.crc16(X.norm(live)))
    a.w8(IMG + 0x8e, bytes([0xE7, 1, c & 0xff, c >> 8]) + bytes(pl))
    a.w32(SYM['ext'], 0)                                          # ext_live reloads on next use
    if 'g_feat' in SYM:                                           # USB flag FEAT_XSLOT (after rt_init: it clears .bss)
        a.call(SYM['rt_init'] & ~1); a.w32(SYM['g_feat'], 0x04 if FEAT[0] else 0)

def xdesc(typ, model, anchor, live):
    t = {'DLY': (1, 61, 9), 'RVB': (2, 70, 5), 'EFX': (3, 20, 7), 'MOD': (4, 54, 7)}[typ]
    return bytes([t[0], model, anchor, 0]) + bytes(live[t[1]:t[1] + t[2]])

def engage_watch():
    """RT.run callback recording the first block in which xslot X1 is active (chunked first load: muted until done)."""
    w = {'blk': None}
    def fn(a, b):
        if w['blk'] is None and b > 0 and a.r8(SYM['xs'] + 10)[0] & 1: w['blk'] = b - 1   # state after block b-1
    return w, fn
def reference(stage1, typ, model, live, start=1):
    """original slot in the same emulated environment as the chain (RT.make, stock image), settled with the same
    model/params (boot-style load), processing stage1 = the stock chain output."""
    a = RT.make(False); blk = {'DLY': 7, 'RVB': 8, 'EFX': 2, 'MOD': 6}[typ]; fn = {'DLY': 0x157e0, 'RVB': 0x15a44, 'EFX': 0x14ff4, 'MOD': 0x1538c}[typ]
    a.preload(typ, model); a.call(0x14a56, blk, 1)
    L, R = stage1; oL = list(L[:8 * start]); oR = list(R[:8 * start])   # extras engage at block `start` (executor handover
    for k in range(start, len(L) // 8):                                 # + chunked first load) -> the original starts there too
        l, r = a.block(fn, L[k * 8:k * 8 + 8], R[k * 8:k * 8 + 8]); oL += l; oR += r
    return oL, oR

if __name__ == '__main__':
    NB = int(0.75 * SR) // 8 * 8; x = pluck(NB, t0=0.2, dur=0.25)   # onset block 1200: after the chunked first load (1 KB/block, ~400 blocks)
    ref = RT.make(False); stage1 = RT.run(ref, x, False); live = ref.r8(RT.RR.LIVE, 0x8e)
    for typ, model in (('DLY', 3), ('RVB', 4), ('EFX', 12), ('MOD', 3)):   # F6: EFX/MOD types (2026-12-20)   # RVB 4 SPRING: a real reverb that fits the MEASURED budget alone (2026-12-19)
        print('== extra %s model %d after PATCH (X1) == stock chain -> separate original %s' % (typ, model, typ))
        a = RT.make(True); set_ext(a, [xdesc(typ, model, 11, live)])
        w, fw = engage_watch(); L, R = RT.run(a, x, True, fw)
        z = reference(stage1, typ, model, live, w['blk'] + (1 if typ == 'MOD' else 0))   # MOD: first active block = settle step (dry), exact from the next [EMULATED 12-20]
        print('     (engaged at block %s = %.1f ms: chunked zero-fill of the work RAM)' % (w['blk'], (w['blk'] or 0) * 8 / 48))
        d = max(abs(p - q) for p, q in zip(L + R, z[0] + z[1]))
        wet = math.sqrt(sum(v * v for v in L[int(0.35 * SR):]) / len(L))
        # RVB: bit-exact when the first load finishes in block 0 (build with -DZF_CHUNK=0x1000000u, checked 2026-12-18); with
        # the chunked load it engages ~33 blocks later and differs by <= -60 dB from an original started at that block
        # (the error is minimal at the engage block and grows with offset either way: a block-clock-dependent RVB state).
        tol = 2e-4 if typ == 'RVB' else 0
        audible = wet > 1e-3 if typ in ('DLY', 'RVB') else max(abs(p - q) for p, q in zip(L, stage1[0])) > 1e-3   # EFX/MOD: no tail; must change the sound
        check(d <= tol and audible, 'max |diff| %.3g (tol %g), tail rms %.4f, audible %s, xslot active=%s' % (d, tol, wet, audible, a.r8(SYM['xs'] + 4 + 6, 1)[0] if 'xs' in SYM else '?'))
        if typ == 'DLY': write_wav(_REPO + '/work/p7/audio/xslot_extra_dly.wav', L, R)
    print('== routing ON (dry blend 0x85, A -6/B -12 dB) + extra DLY after PATCH == router output -> original DLY')
    rt = (0, 0x10, 0x85, 0x96)
    a = RT.make(True, route=rt); set_ext(a, []); s1r = RT.run(a, x, True)
    a = RT.make(True, route=rt); set_ext(a, [xdesc('DLY', 3, 11, live)]); w, fw = engage_watch(); L, R = RT.run(a, x, True, fw)
    z = reference(s1r, 'DLY', 3, live, w['blk'])
    check(L == z[0] and R == z[1] and s1r[0] != stage1[0], 'max |diff| %.3g (routing changes the chain: %s)' % (
        max(abs(p - q) for p, q in zip(L + R, z[0] + z[1])), s1r[0] != stage1[0]))
    print('== X1 = 2nd DLY (model 5) after AMP, X2 = RVB slot model 8 (DIGI-DLY) after RVB, routing off: finite, chain DLY unaffected')
    a = RT.make(True); set_ext(a, [xdesc('DLY', 5, 3, live), xdesc('RVB', 8, 8, live)])
    L, R = RT.run(a, x, True)
    check(all(math.isfinite(v) for v in L + R) and max(abs(v) for v in L) < 4, 'finite, peak %.3f' % max(abs(v) for v in L))
    write_wav(_REPO + '/work/p7/audio/xslot_two_extras.wav', L, R)
    sys.path.insert(0, os.path.dirname(__file__) + '/fwpatch'); import gen_tables as GT
    print('== weights (%s):' % GT.NOTE.split()[0] + ' load = resident + chain models + admitted extras; over budget -> newest extra bypassed')
    chain = GT.RESIDENT + sum(GT.W[t][(live[GT.W_BYTE[t]] & 0x3f) if (live[GT.W_BYTE[t]] & 0x3f) < len(GT.W[t]) else 0] for t in GT.W_TYPES)
    wx1, wx2 = GT.W['DLY'][5] + GT.XS_OVH, GT.W['RVB'][8] + GT.XS_OVH
    for budget, want_act, want_over in ((0, 3, 0), (chain + wx1 + wx2 - 1, 1, 2), (chain + min(wx1, wx2) - 1, 0, 3)):   # greedy admission: below the smaller extra -> both refused
        a = RT.make(True); set_ext(a, [xdesc('DLY', 5, 3, live), xdesc('RVB', 8, 8, live)])
        RT.run(a, x[:8], True); a.w32(SYM['xs_budget'], budget)       # after the first block (rt_init clears .bss)
        L, R = RT.run(a, x[:8 * 900], True)                        # 900 blocks: first load (1 KB chunks) of both extras done
        act, over, load = a.r8(SYM['xs'] + 10)[0], a.r8(SYM['xs'] + 11)[0], a.r32(SYM['xs'] + 12)
        exp_load = chain + (wx1 if want_act & 1 else 0) + (wx2 if want_act & 2 else 0)
        check(act == want_act and over == want_over and load == exp_load,
              'budget %s: active %d over %d load %d (want %d/%d/%d; chain %d, budget default %d)' % (
                  budget or 'default', act, over, load, want_act, want_over, exp_load, chain, GT.BUDGET))
    if 'g_feat' in SYM:
        print('== model change on a running extra: staging spread over blocks, no cost spike, new model adopted')
        from unicorn import UC_HOOK_CODE
        a = RT.make(True); set_ext(a, [xdesc('DLY', 3, 11, live)]); cnt = [0]
        RT.run(a, x[:8 * 600], True)                                    # engaged + loaded (first load ~400 blocks at 1 KB)
        h = a.uc.hook_add(UC_HOOK_CODE, lambda uc, ad, sz, ud: cnt.__setitem__(0, cnt[0] + 1))
        per = []
        def fn(a2, b):
            if b == 20: set_ext(a2, [xdesc('DLY', 1, 11, live)])        # model 3 -> 1 (descriptor rewritten)
            per.append(cnt[0]); cnt[0] = 0
        L, R = RT.run(a, x[8 * 120:8 * 520], True, fn); a.uc.hook_del(h); per = per[1:] + [cnt[0]]
        base = sorted(per[:20])[10]; spike = max(per[21:]) - base   # block 20 also reloads the extension (harness rewrite)
        xsb = a.r8(SYM['xs'] + 4, 4); ctl = None
        check(all(math.isfinite(v) for v in L + R) and a.r8(SYM['xs'] + 16)[0] == 1 and spike < 9000,
              'finite, clone model now %d, max extra instr/block during the change %d (base %d)' % (a.r8(SYM['xs'] + 16)[0], spike, base))
        print('== USB flag FEAT_XSLOT off: extras in the extension are ignored -> stock chain bit-exact')
        FEAT[0] = False; a = RT.make(True); set_ext(a, [xdesc('DLY', 3, 11, live)]); L, R = RT.run(a, x, True); FEAT[0] = True
        check(L == stage1[0] and R == stage1[1] and a.r8(SYM['xs'] + 10)[0] == 0, 'flag off -> bit-exact stock, no extra active')
    print('== extension removed -> stock executor again (bit-exact with stock)')
    a = RT.make(True); set_ext(a, [])
    L, R = RT.run(a, x, True)
    check(L == stage1[0] and R == stage1[1], 'bit-exact with the stock chain')
    print('xslot tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
