#!/usr/bin/env python3
"""Switch-click measurement (MG-30 in USB RE-AMP mode): steady 200 Hz sine on USB out ch0/1 (= chain input), record USB in
ch0/1 (= processed output) while alternating two .syx file lists every TOG s. Click metric: period residual
r[n] = y[n] - y[n-240] (one sine period at 48 kHz); a steady (even distorted) chain gives small r, a discontinuity a spike.
  click_run.py OUTDIR TAG FILES_A FILES_B [DUR=20] [TOG=1.5] [AMP=0.1]
Then: click_run.py --an OUTDIR TAG  -> per switch peak |r| around the switch vs baseline (quiet mid-interval windows)."""
import sys, subprocess, time, wave, numpy as np, json
fs, P = 48000, 240


def run(out, tag, fa, fb, dur=20, tog=1.5, amp=0.1):
    S = f'{out}/{tag}'
    n = int(dur * fs); s = amp * np.sin(2 * np.pi * np.arange(n) / P)
    s[:2400] *= np.linspace(0, 1, 2400); s[-2400:] *= np.linspace(1, 0, 2400)
    x = np.zeros((n, 4)); x[:, 0] = s; x[:, 1] = s
    w = wave.open(f'{S}_play.wav', 'wb'); w.setnchannels(4); w.setsampwidth(4); w.setframerate(fs)
    w.writeframes((x * 2**31 * 0.999).astype('<i4').tobytes()); w.close()
    for ctl in ('PCM,0', 'PCM,1'): subprocess.run(['amixer', '-q', '-c', '3', 'sset', ctl, '64'])
    send = lambda f: subprocess.run(['.venv/bin/python', 'tools/mg30_send.py', *f.split(','), '--live', '--log', f'{S}_send.jsonl'],
                                    capture_output=True)
    send(fb); time.sleep(0.5)
    rec = subprocess.Popen(['arecord', '-q', '-D', 'hw:3,0', '-f', 'S32_LE', '-c', '4', '-r', '48000', '-d', str(int(dur + 3)), f'{S}_rec.wav'])
    tr = time.time(); time.sleep(1.0)
    pl = subprocess.Popen(['aplay', '-q', '-D', 'hw:3,0', f'{S}_play.wav']); tp = time.time()
    ev = []; st = fb; nxt = tp + 2.0
    while pl.poll() is None:
        if time.time() >= nxt and time.time() < tp + dur - 1.5:
            st = fa if st == fb else fb; t1 = time.time(); send(st); ev.append((t1 - tr, time.time() - tr, st)); nxt += tog
        time.sleep(0.005)
    rec.wait(); send(fb)
    json.dump({'events': ev, 'fa': fa, 'fb': fb, 'tp': tp - tr, 'dur': dur}, open(f'{S}_meta.json', 'w'))
    print(len(ev), 'switches; now: --an', out, tag)


def an(out, tag):
    S = f'{out}/{tag}'; m = json.load(open(f'{S}_meta.json'))
    w = wave.open(f'{S}_rec.wav'); y = np.frombuffer(w.readframes(w.getnframes()), '<i4').reshape(-1, 4)[:, 0] / 2**31
    r = np.abs(y[P:] - y[:-P]); r = np.concatenate([np.zeros(P), r])
    lvl = np.sqrt(np.mean(y[int((m['tp'] + 2) * fs):int((m['tp'] + 4) * fs)]**2))
    ev = m['events']; pk = []; base = []
    for i, (t0, t1, st) in enumerate(ev):   # switch lands between send start and ~0.3 s after send end
        a, b = int((t0 - 0.05) * fs), int((t1 + 0.35) * fs); seg = r[a:b]
        j = int(np.argmax(seg)); pk.append((seg[j], (a + j) / fs - t0, 'A' if st == m['fa'] else 'B'))
        if i + 1 < len(ev):
            c, d = int((t1 + 0.45) * fs), int((ev[i + 1][0] - 0.1) * fs)
            if d > c: base.append(r[c:d].max())
    bmax = max(base); bmed = float(np.median(base))
    print(f'{tag}: out rms {20*np.log10(lvl+1e-12):.1f} dBFS; baseline peak |r| median {bmed:.2e} max {bmax:.2e}')
    for v, dt, s in pk:
        print(f'  ->{s} peak {v:.2e}  x{v/bmed:6.1f} baseline  at send+{dt*1000:5.0f} ms {"CLICK" if v > 3*bmax else ""}')
    print(f'  {sum(v > 3*bmax for v,_,_ in pk)}/{len(pk)} switches > 3x max baseline')


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[0] == '--an': an(a[1], a[2])
    else: run(a[0], a[1], a[2], a[3], *map(float, a[4:]))
