#!/usr/bin/env python3
"""USB routing probe: 1.5 s 200 Hz sine (0.1) on USB out ch0/1, record USB in ch0/1; print the 200 Hz level (dBFS) that
comes back. RE-AMP: sine goes through the chain -> strong. NORMAL: USB playback not routed to the chain -> ~silence.
  usb_probe.py [OUTDIR]   -> prints 'level_db=<x>'"""
import sys, subprocess, time, wave, numpy as np, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
fs, P = 48000, 240
out = sys.argv[1] if len(sys.argv) > 1 else _REPO + '/work/dev/usbprobe'
os.makedirs(out, exist_ok=True); S = out + '/probe_' + time.strftime('%H%M%S')
n = int(1.5 * fs); s = 0.1 * np.sin(2 * np.pi * np.arange(n) / P); s[:2400] *= np.linspace(0, 1, 2400); s[-2400:] *= np.linspace(1, 0, 2400)
x = np.zeros((n, 4)); x[:, 0] = s; x[:, 1] = s
with wave.open(S + '_play.wav', 'wb') as w:
    w.setnchannels(4); w.setsampwidth(4); w.setframerate(fs); w.writeframes((x * 2**31 * 0.999).astype('<i4').tobytes())
rec = subprocess.Popen(['arecord', '-q', '-D', 'hw:3,0', '-f', 'S32_LE', '-c', '4', '-r', '48000', '-d', '3', S + '_rec.wav'])
time.sleep(0.4); subprocess.run(['aplay', '-q', '-D', 'hw:3,0', S + '_play.wav'], check=True); rec.wait()
with wave.open(S + '_rec.wav') as w: y = np.frombuffer(w.readframes(w.getnframes()), '<i4').reshape(-1, 4)[:, 0] / 2**31
t = np.arange(len(y)); c = np.abs(np.sum(y * np.exp(-2j * np.pi * t / P))) * 2 / max(1, (n - 4800))
print('level_db=%.1f' % (20 * np.log10(c + 1e-12)))
