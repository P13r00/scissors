#!/usr/bin/env python3
"""T-lat run (MG-30 in USB RE-AMP mode, ALSA PCM gains at 0 dB): clicks every PER s on USB out ch0/1 while recording,
toggling one CC between two values every TOG s. Run from repo root.
  tlat_run.py OUTDIR TAG CC VAL_A VAL_B   (CC = "files": VAL_A/VAL_B = comma-separated .syx lists)
  tlat_run.py OUTDIR TAG CC VAL_A VAL_B [DUR=14] [PER=0.25] [TOG=2]   (starts with VAL_B sent before the run)"""
import sys, subprocess, time, wave, numpy as np, os, json
out, tag, cc, va, vb = sys.argv[1:6]; dur = float(sys.argv[6]) if len(sys.argv) > 6 else 14
per = float(sys.argv[7]) if len(sys.argv) > 7 else 0.25; tog = float(sys.argv[8]) if len(sys.argv) > 8 else 2
fs = 48000; S = f'{out}/{tag}'
def ccfile(v):
    p = f'{out}/cc{cc}_{int(v,0)}.syx'
    if not os.path.exists(p): subprocess.run(['.venv/bin/python','tools/mg30_sysex.py','build-cc',cc,v,p],capture_output=True)
    return p
def send(v): subprocess.run(['.venv/bin/python','tools/mg30_send.py',*(v.split(',') if cc == 'files' else [ccfile(v)]),'--live','--log',f'{S}_cc.jsonl'],capture_output=True)
n = int(dur*fs); x = np.zeros((n, 4)); k = np.arange(64); click = np.hanning(64)*np.sin(2*np.pi*2000*k/fs)*0.3
t0 = 0.5; starts = []
t = t0
while t < dur - 0.3:
    i = int(round(t*fs)); x[i:i+64, 0] = click; x[i:i+64, 1] = click; starts.append(i); t += per
w = wave.open(f'{S}_play.wav','wb'); w.setnchannels(4); w.setsampwidth(4); w.setframerate(fs); w.writeframes((x*2**31*0.999).astype('<i4').tobytes()); w.close()
for ctl in ('PCM,0', 'PCM,1'): subprocess.run(['amixer', '-q', '-c', '3', 'sset', ctl, '64'])   # host gains reset to -23/-20 dB on re-enumeration
send(vb); time.sleep(0.5)
rec = subprocess.Popen(['arecord','-q','-D','hw:3,0','-f','S32_LE','-c','4','-r','48000','-d',str(int(dur+3)),f'{S}_rec.wav'])
time.sleep(1.0)
pl = subprocess.Popen(['aplay','-q','-D','hw:3,0',f'{S}_play.wav']); tp = time.time()
events = []; state = vb; nxt = tp + t0 + tog
while pl.poll() is None:
    if time.time() >= nxt:
        state = va if state == vb else vb; ts = time.time(); send(state); events.append((ts - tp, state)); nxt += tog
    time.sleep(0.005)
rec.wait(); send(vb)
json.dump({'fs':fs,'per':per,'t0':t0,'starts':starts,'events':events,'va':va,'vb':vb}, open(f'{S}_meta.json','w'))
print('events', [(round(a,2),b) for a,b in events])
