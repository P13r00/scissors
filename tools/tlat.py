#!/usr/bin/env python3
"""T-lat analysis of MG-30 USB captures (4 ch S32_LE 48 kHz).
  tlat.py channels WAV            per-channel level summary + onset times
  tlat.py lag WAV REF CH          per-transient lag of CH vs REF (samples), via onset + cross-correlation"""
import sys, wave, numpy as np
def load(p):
    w = wave.open(p); n = w.getnchannels(); x = np.frombuffer(w.readframes(w.getnframes()), '<i4').reshape(-1, n)
    return x.astype(np.float64) / 2**31, w.getframerate()
def onsets(s, fs, thr_db=-30, gap=0.25):
    env = np.abs(s); pk = env.max()
    if pk <= 0: return []
    thr = pk * 10**(thr_db/20); idx = np.flatnonzero(env > thr); out = []; last = -1e9
    for i in idx:
        if i - last > gap*fs: out.append(i)
        last = i
    return out
a = sys.argv[1:]; x, fs = load(a[1])
if a[0] == 'channels':
    for c in range(x.shape[1]):
        s = x[:, c]; rms = np.sqrt((s**2).mean()); pk = np.abs(s).max(); on = onsets(s, fs)
        print(f'ch{c}: peak {20*np.log10(pk+1e-12):6.1f} dBFS rms {20*np.log10(rms+1e-12):6.1f} dBFS  onsets {len(on)}: {[round(i/fs,3) for i in on[:8]]}')
    if x.shape[1] > 1:
        print('corr matrix (abs, envelope):'); E = np.abs(x); E = E - E.mean(0); C = np.corrcoef(E.T); print(np.round(C, 2))
elif a[0] == 'lag':
    r, c = int(a[2]), int(a[3]); R, S = x[:, r], x[:, c]; lags = []
    for i in onsets(R, fs):
        lo = max(0, i - 200); seg = R[lo:lo+2400]; tgt = S[lo:lo+2400+2400]
        if len(tgt) < 4800: continue
        # onset-based lag (first crossing of -30 dB rel. local peak)
        def first(v): t = np.abs(v).max()*10**(-30/20); return int(np.argmax(np.abs(v) > t))
        o1 = first(seg); o2 = first(tgt)
        # cross-correlation of envelopes in window
        cc = np.correlate(np.abs(tgt), np.abs(seg), 'valid'); xl = int(np.argmax(cc))
        lags.append((round(i/fs, 3), o2 - o1, xl))
    for t, ol, xl in lags: print(f't={t:7.3f}s  onset lag {ol:5d} smp  xcorr lag {xl:5d} smp')
    if lags:
        ol = np.array([l[1] for l in lags]); xl = np.array([l[2] for l in lags])
        print(f'SUMMARY n={len(lags)} onset lag median {np.median(ol):.0f} smp ({np.median(ol)/fs*1e3:.2f} ms)  xcorr median {np.median(xl):.0f} smp ({np.median(xl)/fs*1e3:.2f} ms)')
