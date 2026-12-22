#!/usr/bin/env python3
"""gen_tables.py measured-weights path: synthetic sweep (cycles = emulated instr x 1.5, exe = blocks + resident) in the
exact format of mg30_cpu.py sweep -> weights.h must reproduce instr x 1.5 x MARGIN, resident and budget. Restores weights.h."""
import os, sys, json, subprocess, tempfile, re
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
ROOT = _REPO + '/'; G = ROOT + 'tools/fwpatch/gen_tables.py'; H = ROOT + 'tools/fwpatch/weights.h'
sys.path.insert(0, ROOT + 'tools'); import mg30_cpu as C
prov = {}; cur = None
for l in open(ROOT + 'work/p7/cpu_results.txt'):
    m = re.match(r'(\w+): max', l)
    if m: cur = m.group(1)
    elif l.strip().startswith('all:'): prov[cur] = [int(v.split(':')[1]) for v in l.split(':', 1)[1].split()]
RES, PER = 7000.0, 100100.0
rows = []
for k in range(max(c for _, _, c in C.TYPES)):
    for typ, bid, cnt in C.TYPES:
        if k < cnt: rows.append(dict(type=typ, model=k, name='?', mean=prov[typ][k] * 1.5, max=0, live_ok=True))
    blocks = sum(prov[t][min(k, c - 1)] * 1.5 for t, _, c in C.TYPES)
    rows.append(dict(step=k, exe=dict(mean=blocks + RES, max=0, n=1), per=dict(mean=PER, max=0, n=1), dropped=0))
old = open(H).read(); ok = True
try:
    f = tempfile.NamedTemporaryFile('w', suffix='.json', delete=False); json.dump(dict(kind='sweep', info={}, rows=rows), f); f.close()
    out = subprocess.run([sys.executable, G], env=dict(os.environ, MG30_SWEEP=f.name), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    h = open(H).read()
    tab = [int(x) for x in re.search(r'W_TABLE_INIT (.*)', h).group(1).split(',')]
    exp = [int(round(v * 1.5 * 1.15)) for t, _, _ in C.TYPES for v in prov[t]]
    chk = [('MEASURED note', 'MEASURED' in h), ('table = cycles x margin', tab == exp),
           ('resident', int(re.search(r'W_RESIDENT (\d+)', h).group(1)) == int(round(RES * 1.15)) + 1),
           ('budget = 85 % period', int(re.search(r'W_BUDGET (\d+)', h).group(1)) == int(PER * 0.85))]
    rows2 = [r for r in rows if r.get('model') != 3 or r.get('type') != 'DLY']    # missing model -> must refuse
    json.dump(dict(kind='sweep', info={}, rows=rows2), open(f.name, 'w'))
    out2 = subprocess.run([sys.executable, G], env=dict(os.environ, MG30_SWEEP=f.name), capture_output=True, text=True)
    chk.append(('incomplete sweep refused', out2.returncode != 0 and 'not measured' in out2.stderr))
    for n, r in chk: print('%-28s %s' % (n, 'OK' if r else 'FAIL')); ok &= r
finally:
    open(H, 'w').write(old); os.unlink(f.name)
print('weights tests:', 'ALL OK' if ok else 'FAILED'); sys.exit(0 if ok else 1)
