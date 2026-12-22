#!/usr/bin/env python3
"""Render spillover / routing scenarios with the real master DSP slot code (Unicorn). Writes work/p7/audio/*.wav and
prints tail-energy numbers. [EMULATED] audio — slot code is real; envelope/crossfade tables are assumed (fw_audio.py)."""
import sys, os, math, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_audio import AudioEmu, SLOTFN, SLOTS, write_wav, LIVE
SR = 48000; OUT = _REPO + '/work/p7/audio/'
ALL = open(_REPO + '/backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch', 'rb').read()
lab = lambda s: '%d%s' % (s // 4 + 1, 'ABCD'[s % 4])

def pluck(n, t0=0.1, dur=0.35, f=220.0, amp=0.35):
    out = []
    for i in range(n):
        t = i / SR - t0
        if 0 <= t < dur:
            ph = (f * t) % 1.0
            out.append(amp * (2 * ph - 1) * math.exp(-t * 9))
        else: out.append(0.0)
    return out

def setup(a, slot):
    for s in range(128):
        r = ALL[s * 9902:(s + 1) * 9902]
        for ch in range(3): a.w8(0x80190000 + s * 0x300 + ch * 0x100, r[4 + ch * 142:4 + (ch + 1) * 142])
    a.call(0x647a, slot)
    for name in ('DLY', 'RVB'):
        blk = SLOTS[name][0]; b = a.r8(LIVE + blk)[0]
        a.preload(name, b & 0x3f); a.w8(LIVE + blk, [b])       # keep on/off bit from the preset
    a.call(0x14a56, 7, 1); a.call(0x14a56, 8, 1)                 # serial dry gain

def render(first, second=None, t_switch=0.7, secs=3.0, chain=('DLY', 'RVB')):
    a = AudioEmu(); setup(a, first)
    n = int(secs * SR); x = pluck(n); L = []; R = []
    for blk in range(n // 8):
        if second is not None and blk == int(t_switch * SR) // 8:
            a.call(0x647a, second)
        l = x[blk * 8:blk * 8 + 8]; r = l
        for name in chain:
            l, r = a.block(SLOTFN[name], l, r)
        L += l; R += r
    return L, R, a

def energy(S, t0, t1): return sum(v * v for v in S[int(t0 * SR):int(t1 * SR)])

if __name__ == '__main__':
    pairs = [(52, 53), (20, 21)]           # 14A->14B same DLY+RVB models; 6A->6B DLY 7->1, RVB same
    for a_, b_ in pairs:
        ref, _, e0 = render(a_, None)
        sw, swr, e1 = render(a_, b_)
        write_wav(OUT + 'spill_%s_ref.wav' % lab(a_), ref, _)
        write_wav(OUT + 'spill_%s_to_%s.wav' % (lab(a_), lab(b_)), sw, swr)
        print('%s -> %s: live DLY %#x RVB %#x after switch | tail energy 0.75-2.5 s: no-switch %.4f, switched %.4f (ratio %.2f)' % (
            lab(a_), lab(b_), e1.r8(LIVE + 7)[0], e1.r8(LIVE + 8)[0], energy(ref, .75, 2.5), energy(sw, .75, 2.5),
            energy(sw, .75, 2.5) / max(energy(ref, .75, 2.5), 1e-12)))
        print('   energy around switch 0.65-0.70 / 0.70-0.75: %.4f / %.4f' % (energy(sw, .65, .70), energy(sw, .70, .75)))
    print('== isolated chains for 6A -> 6B (DLY model changes, RVB model same)')
    for chain in (('DLY',), ('RVB',)):
        ref, refr, _ = render(20, None, chain=chain); sw, swr, _ = render(20, 21, chain=chain)
        tag = chain[0]
        write_wav(OUT + 'spill_6A_to_6B_%s_only.wav' % tag, sw, swr); write_wav(OUT + 'spill_6A_ref_%s_only.wav' % tag, ref, refr)
        print('   %s only: tail energy 0.75-2.5 s no-switch %.4f, switched %.4f (ratio %.2f); 0.70-0.75: %.4f' % (
            tag, energy(ref, .75, 2.5), energy(sw, .75, 2.5), energy(sw, .75, 2.5) / max(energy(ref, .75, 2.5), 1e-12), energy(sw, .70, .75)))
