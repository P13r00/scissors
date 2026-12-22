#!/usr/bin/env python3
"""[EMULATED] tests for the M2 router blob (work/fw_patched/<build>/). Real master DSP code for all blocks; AMP proxy =
passthrough (slave not emulated), PATCH level block = passthrough (its level table is boot-filled -> 0 in emulation).
Usage: fw_router_tests.py [build=router] [--wav]"""
import sys, os, struct, subprocess, math, time
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('-') else 'router'
P = _REPO + '/work/fw_patched/%s/' % B
STOCK_IMG = os.environ.get('MG30_T4_IMAGE')
from unicorn import UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_PC, UC_ARM_REG_LR
import fw_route_render as RR
from fw_render import pluck, SR
from fw_audio import write_wav

SYM = {}
for line in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout.splitlines():
    p = line.split()
    if len(p) == 3: SYM[p[2]] = int(p[0], 16)
REC0 = 0x200000dc
STOCK = [5, 0, 1, 2, 3, 9, 4, 10, 6, 7, 8, 11]          # GATE WAH CMP EFX AMP IR EQ S/R MOD DLY RVB PATCH
ON = {6: 0x01, 7: 0x02, 8: 0x02}
fails = 0

def check(cond, msg):
    global fails
    fails += not cond; print('  %-4s %s' % ('OK' if cond else 'FAIL', msg))

def passthru(uc, addr, size, ud):
    for s, d in ((UC_ARM_REG_R0, UC_ARM_REG_R2), (UC_ARM_REG_R1, UC_ARM_REG_R3)):
        uc.mem_write(uc.reg_read(d), bytes(uc.mem_read(uc.reg_read(s), 32)))
    uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

def make(patched, order=STOCK, b93=0, route=(0, 0, 0, 0)):
    os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin' if patched else (STOCK_IMG or _REPO + '/work/fw_1.0.5/master_t4_code.bin')
    os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin' if patched else _REPO + '/work/fw_1.0.5/unpacked/stream_t4.bin'
    a = RR.make(order, b93, ON)
    patch_fn = a.r32(0x2000002c + 0x20 + 11 * 0xc + 4) & ~1
    a.uc.hook_add(UC_HOOK_CODE, passthru, begin=patch_fn, end=patch_fn)
    set_route(a, route)
    if patched and 'xslot_data_init' in SYM: a.call(SYM['xslot_data_init'] & ~1)   # boot preset load does this (F6 data pack)
    return a

def set_route(a, route):
    for k, v in zip((131, 132, 133, 135), route): a.w8(RR.LIVE + k, [v])

def run(a, x, patched, fn=None):
    L, R = [], []
    ent = SYM['hk_stub_0'] if patched else 0x14924
    for b in range(len(x) // 8):
        s = struct.pack('<8f', *x[b * 8:b * 8 + 8]); a.w8(RR.CHAIN_IN[0], s); a.w8(RR.CHAIN_IN[1], s)
        if fn: fn(a, b)
        a.call(ent, limit=20_000_000)
        oL, oR = a.r32(REC0 + 12 * 0x1c), a.r32(REC0 + 12 * 0x1c + 4)
        L += struct.unpack('<8f', a.r8(oL, 32)); R += struct.unpack('<8f', a.r8(oR, 32))
    return L, R

def maxdiff(x, y): return max(abs(p - q) for p, q in zip(x, y))
def rms(x): return math.sqrt(sum(v * v for v in x) / max(1, len(x)))

if __name__ == '__main__':
    t0 = time.time()
    NB = int(0.5 * SR) // 8 * 8
    x = pluck(NB, t0=0.05, dur=0.3)
    wav = '--wav' in sys.argv
    ref = make(False); refL, refR = run(ref, x, False)
    print('stock serial reference: rms %.4f (%.0f s)' % (rms(refL), time.time() - t0))

    print('== R0 routing off (bytes 0) via hook == stock executor, bit-exact')
    a = make(True); L, R = run(a, x, True)
    check(L == refL and R == refR, 'max |diff| %.3g' % maxdiff(L + R, refL + refR))

    print('== R1 enable, mask 0, anchors auto (=no branch) == stock serial, bit-exact (our executor loop)')
    a = make(True, route=(0, 0x10, 0xff, 0)); L, R = run(a, x, True)
    rs = SYM['rs']
    check(a.r8(rs + 4 + 4 + 4 + 13 + 1)[0] == 1, 'router active after adoption')
    check(L == refL and R == refR, 'max |diff| %.3g' % maxdiff(L + R, refL + refR))

    print('== R2 dry blend: split before GATE(5), merge after RVB(8), B empty; A -6 dB, B -12 dB, AMP latency 56')
    a = make(True, route=(0, 0x10, 0x85, 0x96)); L, R = run(a, x, True)
    ga, gb, lat = 10 ** (-6 / 20), 10 ** (-12 / 20), a.r8(SYM['router_amp_lat'], 2)
    lat = struct.unpack('<H', lat)[0]
    exp = [ga * refL[i] + gb * (x[i - lat] if i >= lat else 0.0) for i in range(len(x))]
    check(lat == 56 and maxdiff(L, exp) < 1e-4, 'out == gA*serial + gB*input(delayed %d) max |diff| %.3g' % (lat, maxdiff(L, exp)))

    print('== R3 B = {DLY} auto anchors, levels 0 dB: in + wet(dry 0) == stock serial DLY (dry 1)')
    a = make(True, route=(0x80, 0x10, 0xff, 0x00)); L, R = run(a, x, True)
    check(maxdiff(L, refL) < 1e-4 and rms(L) > 0.01, 'max |diff| vs stock serial %.3g (rms %.4f)' % (maxdiff(L, refL), rms(L)))

    print('== R4 B = {DLY, RVB}, split before AMP(3), merge after RVB: amp lane || dly+rvb lane (latency comp on B)')
    a = make(True, route=(0x80 | 0x00, 0x11, 0x83, 0x00)); L, R = run(a, x, True)
    check(all(math.isfinite(v) for v in L + R) and rms(L) > 0.01, 'finite, rms %.4f (stock %.4f)' % (rms(L), rms(refL)))
    if wav: write_wav(_REPO + '/work/p7/audio/router_R4_amp_par_dlyrvb.wav', L, R)

    print('== R5 switch routing on at 0.1 s and off at 0.3 s: stock fade used, adoption, no NaN/jumps')
    sw = {int(0.1 * SR) // 8: (0x80, 0x11, 0x83, 0x00), int(0.3 * SR) // 8: (0, 0, 0, 0)}
    states = []
    def fn(a, b):
        if b in sw: set_route(a, sw[b])
        states.append(a.r8(rs + 4 + 4 + 4 + 13, 2))
    a = make(True); L, R = run(a, x, True, fn)
    act = [s[1] for s in states]
    on_at = next((i for i in range(len(act)) if act[i]), None); off_at = next((i for i in range(on_at or 0, len(act)) if not act[i]), None)
    check(on_at and off_at and all(math.isfinite(v) for v in L), 'active from block %s (switch %d), inactive from %s (switch %d)' % (
        on_at, int(0.1 * SR) // 8, off_at, int(0.3 * SR) // 8))
    jump = max(abs(L[i + 1] - L[i]) for i in range(len(L) - 1)); jr = max(abs(refL[i + 1] - refL[i]) for i in range(len(refL) - 1))
    check(jump < 2 * jr + 0.05, 'largest sample step %.3f (stock signal %.3f)' % (jump, jr))
    if wav: write_wav(_REPO + '/work/p7/audio/router_R5_switching.wav', L, R)
    print('router tests: %s (%.0f s)' % ('ALL OK' if not fails else '%d FAILED' % fails, time.time() - t0))
    sys.exit(1 if fails else 0)
