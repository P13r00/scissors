#!/usr/bin/env python3
"""Analyse a tlat_run.py recording: per-click arrival (xcorr with the emitted click + -20 dB onset), grouped by state.
  tlat_an.py OUTDIR TAG"""
import sys, json, wave, numpy as np
out, tag = sys.argv[1:3]; S = f'{out}/{tag}'; m = json.load(open(f'{S}_meta.json')); fs = m['fs']
w = wave.open(f'{S}_rec.wav'); y = np.frombuffer(w.readframes(w.getnframes()), '<i4').reshape(-1, 4)[:, 0] / 2**31
k = np.arange(64); click = np.hanning(64)*np.sin(2*np.pi*2000*k/fs)*0.3
st = m['starts']
# global offset from first click: correlate first 2 s of recording
seg = y[:int(3*fs)]; c = np.correlate(seg, click, 'valid'); off = int(np.argmax(np.abs(c))) - st[0]
def state_at(t):
    s = m['vb']; last = -9
    for te, v in m['events']:
        if te <= t: s, last = v, te
    return s, t - last
rows = []
for i in st:
    t = i/fs; s, since = state_at(t)
    lo = i + off - 300; win = y[lo:lo+3000]
    if len(win) < 3000: continue
    cc = np.correlate(win, click, 'valid'); xl = int(np.argmax(np.abs(cc))) - 300
    env = np.abs(win); on = int(np.argmax(env > env.max()*0.1)) - 300
    rows.append((t, s, since, xl, on, 20*np.log10(env.max()+1e-12)))
print(f'global offset {off} smp ({off/fs*1e3:.1f} ms) incl. ALSA start skew')
for r in rows[:6]: print('  t=%.2f %s since=%.2f xcorr %d onset %d peak %.1f dB' % r)
for s in (m['vb'], m['va']):
    sel = [r for r in rows if r[1] == s and r[2] > 0.3]
    if not sel: continue
    xl = np.array([r[3] for r in sel]); on = np.array([r[4] for r in sel]); pk = np.array([r[5] for r in sel])
    print(f'state {s}: n={len(sel)} xcorr lag median {np.median(xl):.0f} (min {xl.min()} max {xl.max()})  onset median {np.median(on):.0f} (min {on.min()} max {on.max()})  peak {np.median(pk):.1f} dBFS')
