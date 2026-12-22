#!/usr/bin/env python3
"""M5 CPU measurement on the unit (needs a firmware with feature 'cpum', e.g. core5). Read-only except the sweep, which
writes the UNSAVED edit buffer (op 0x0c) and restores it (original chunks + PC reselect) at the end.

  mg30_cpu.py measure [SECS=2]   one window on the current sound: per-block cycles, executor total, load
  mg30_cpu.py sweep [SECS=1]     every model of WAH/CMP/EFX/MOD/DLY/RVB (all 6 slots step through models together)
  mg30_cpu.py wah [SECS=1]       WAH only, set via MIDI CC 0 (the edit-buffer write does not reach the live WAH byte);
                                 merges the WAH rows into the newest sweep_*.json -> new sweep_<stamp>.json
Output: summary on stdout + JSON in work/m5/. Units = CPU cycles (DWT CYCCNT, 600 MHz); budget per 8-sample block
= the measured executor period (expected 100 000)."""
import sys, os, time, json, select
sys.path.insert(0, os.path.dirname(__file__))
import mg30_sysex as SX
from mg30_send import Rx, find_port
OUT = '/home/user/mg30/work/m5/'
TYPES = [('WAH', 0, 6), ('CMP', 1, 23), ('EFX', 2, 36), ('MOD', 6, 36), ('DLY', 7, 9), ('RVB', 8, 14)]  # name, block id = byte, count
BNAME = {5: 'GATE', 0: 'WAH', 1: 'CMP', 2: 'EFX', 3: 'AMP', 9: 'IR', 4: 'EQ', 10: 'S/R', 6: 'MOD', 7: 'DLY', 8: 'RVB', 11: 'PATCH'}
SLOTTYPE = {0: 'WAH', 1: 'CMP', 2: 'EFX', 6: 'MOD', 7: 'DLY', 8: 'RVB'}
NAMES = {}
for l in open('/home/user/mg30/work/fw_1.0.5/block_models.tsv'):
    p = l.rstrip('\n').split('\t'); NAMES[(p[0], int(p[2]))] = p[3]


class Unit:
    def __init__(s):
        port = find_port()
        if not port: sys.exit('MG-30 not on USB')
        s.fd = os.open(port, os.O_RDWR | os.O_NONBLOCK); s.rx = Rx()
        os.makedirs(OUT, exist_ok=True)
        s.log = open(OUT + 'midi_%s.jsonl' % time.strftime('%Y%m%d_%H%M%S'), 'a'); s.t0 = time.time()

    def _io(s, m, want, tmo=2.0):
        os.write(s.fd, m); s.log.write(json.dumps({'t': round(time.time() - s.t0, 4), 'dir': 'out', 'msg': m.hex()}) + '\n')
        end = time.time() + tmo
        while time.time() < end:
            r, _, _ = select.select([s.fd], [], [], 0.02)
            if r:
                try: s.rx.feed(os.read(s.fd, 4096))
                except BlockingIOError: pass
            while s.rx.msgs:
                x = s.rx.msgs.pop(0)
                s.log.write(json.dumps({'t': round(time.time() - s.t0, 4), 'dir': 'in', 'msg': x.hex()}) + '\n')
                if want(x): return x
        return None

    def op(s, op, mode, body):
        m = SX.msg(op, mode, body)
        assert op in (0x5a, 0x0c), 'mg30_cpu only sends op 0x5A and 0x0c'
        want = lambda x: x[:4] == b'\xf0\x43\x58\x70' and x[4] in (op, 0x7f)
        r = s._io(m, want)
        for i in range(3 if op == 0x5a else 0):   # op 0x5A is a read/idempotent toggle: retry (unit busy after a model load)
            if r is not None: break
            print('  (no reply to op %02x, retry %d)' % (op, i + 1)); time.sleep(0.5); r = s._io(m, want, 3.0)
        if r is None: sys.exit('no reply to op %02x' % op)
        return r

    def m5a(s, mode, sub, body=b''):
        r = s.op(0x5a, mode, bytes([sub]) + bytes(body))
        if r[4] != 0x5a: sys.exit('op 0x5A not supported: stock firmware? (%s)' % r.hex())
        d = r[6:-1]
        if d[0] == 0x7f: sys.exit('op 0x5A sub %d error %d (code 4 or 127 = feature not in this firmware)' % (d[1], d[2]))
        return d

    def pc(s, n):
        os.write(s.fd, SX.pc(n)); time.sleep(0.8)

    def peek(s, a, n):
        d = s.m5a(0, 5, [a & 127, a >> 7 & 127, a >> 14 & 127, a >> 21 & 127, a >> 28, n])
        return bytes(d[1 + 2 * i] << 4 | d[2 + 2 * i] for i in range(n))

    def live(s):
        p = int.from_bytes(s.peek(0x20003688, 4), 'little'); return s.peek(p, 12)

    def info(s):
        d = s.m5a(0, 0); return dict(preset=d[7], scene=d[8])

    def edit_read(s, slot):
        out = []
        for ch in range(3):
            r = s.op(0x0c, 0, bytes([slot, ch]) + b'\0' * 6)
            if r[4] != 0x0c or len(r) != 222: sys.exit('bad 0x0c read reply %s' % r[:12].hex())
            out.append(SX.unpack(r[8:-1])[:142])
        return out

    def edit_write(s, slot, chunks):
        for ch, c in enumerate(chunks):
            r = s.op(0x0c, 1, bytes([slot, ch]) + SX.pack(bytes(c)))
            if r[4] != 0x0c or r[5] not in (2, 3): sys.exit('0x0c write not acked: %s' % r.hex())


def g7(b, k):
    v = 0
    for x in b[:k]: v = v << 7 | x
    return v
def acc(b): n = g7(b, 4); return dict(n=n, sum=g7(b[4:], 7), max=g7(b[11:], 4), mean=g7(b[4:], 7) / n if n else 0)


def window(u, secs):
    u.m5a(1, 8, [3]); time.sleep(secs); u.m5a(1, 8, [0])
    recs = []
    for p in (0, 1):
        d = u.m5a(0, 9, [p])[2:]
        for i in range(6): r = d[16 * i:16 * i + 16]; recs.append(dict(id=r[0], **acc(r[1:])))
    t = u.m5a(0, 9, [2])[2:]
    tot = dict(dropped=g7(t[1:], 4), cal=g7(t[5:], 4), exe=acc(t[9:]), per=acc(t[24:]), pmin=g7(t[39:], 4))
    return recs, tot


def describe(recs, tot, lv):
    per = tot['per']['mean'] or 1
    print('  pos id  block  model                   mean   max   (%% of period, mean-cal)')
    for p, r in enumerate(recs):
        typ = SLOTTYPE.get(r['id']); b = lv[r['id']] if r['id'] < 12 else 0
        nm = ('%s%s' % (NAMES.get((typ, b & 0x3f), '#%d' % (b & 0x3f)), ' (off)' if b & 0x40 else '')) if typ else ''
        print('  %2d %3d  %-6s %-20s %7.0f %6d  %5.1f %%' % (p, r['id'], BNAME.get(r['id'], '?'), nm, r['mean'], r['max'],
                                                          100 * (r['mean'] - tot['cal']) / per))
    e = tot['exe']
    print('  executor mean %.0f max %d = %.1f %% / %.1f %% (max) of period; period mean %.0f min %d max %d (n %d); cal %d; dropped %d' % (
        e['mean'], e['max'], 100 * e['mean'] / per, 100 * e['max'] / per, per, tot['pmin'], tot['per']['max'], tot['per']['n'],
        tot['cal'], tot['dropped']))


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ('measure', 'sweep', 'wah'): sys.exit(__doc__)
    secs = float(a[1]) if len(a) > 1 else (2.0 if a[0] == 'measure' else 1.0)
    u = Unit(); inf = u.info(); stamp = time.strftime('%Y%m%d_%H%M%S')
    if a[0] == 'measure':
        lv = u.live(); recs, tot = window(u, secs); describe(recs, tot, lv)
        json.dump(dict(kind='measure', info=inf, live=lv.hex(), recs=recs, tot=tot), open(OUT + 'cpu_%s.json' % stamp, 'w'), indent=1)
        print('->', OUT + 'cpu_%s.json' % stamp); return
    slot = inf['preset']; orig = u.edit_read(slot)
    if a[0] == 'wah': return wah(u, inf, slot, orig, secs, stamp)
    print('sweep on preset %d (edit buffer only; restored at the end). Turn the volume down.' % slot)
    rows = []
    try:
        for k in range(max(c for _, _, c in TYPES)):
            ch = [bytearray(c) for c in orig]
            fresh = []
            for typ, bid, cnt in TYPES:
                m = min(k, cnt - 1)
                for c in ch: c[bid] = m              # bit6 clear = on, model m
                if k < cnt: fresh.append((typ, bid, m))
            u.edit_write(slot, ch); time.sleep(0.7)
            lv = u.live()
            recs, tot = window(u, secs)
            by = {r['id']: r for r in recs}
            for typ, bid, m in fresh:
                ok = (lv[bid] & 0x7f) == m
                r = by.get(bid)
                rows.append(dict(type=typ, model=m, name=NAMES.get((typ, m), '?'), mean=r['mean'] - tot['cal'] if r else None,
                                 max=r['max'] if r else None, live_ok=ok))
            print('step %2d: exe %.0f (%.1f %%) %s' % (k, tot['exe']['mean'], 100 * tot['exe']['mean'] / (tot['per']['mean'] or 1),
                  ' '.join('%s%d=%.0f' % (t, m, by[b]['mean'] - tot['cal']) for t, b, m in fresh if b in by)))
            rows.append(dict(step=k, exe=tot['exe'], per=tot['per'], dropped=tot['dropped']))
    finally:
        u.edit_write(slot, orig); u.pc(slot)
        back = u.edit_read(slot)
        print('restored edit buffer + PC %d: %s' % (slot, 'identical' if back == orig else 'DIFFERS (reselect the preset on the unit)'))
    f = OUT + 'sweep_%s.json' % stamp
    json.dump(dict(kind='sweep', info=inf, rows=rows), open(f, 'w'), indent=1); print('->', f)


def wah(u, inf, slot, orig, secs, stamp):
    import glob
    prev = sorted(glob.glob(OUT + 'sweep_*.json'))
    if not prev: sys.exit('no sweep_*.json to merge into: run sweep first')
    base = json.load(open(prev[-1]))
    print('WAH via CC 0 on preset %d (edit buffer only; restored at the end). Turn the volume down.' % slot)
    rows = []
    try:
        for m in range(6):
            os.write(u.fd, bytes([0xb0, 0, m])); time.sleep(0.7)     # CC 0 = WAH block byte: bit6 clear = on, model m
            lv = u.live(); ok = (lv[0] & 0x7f) == m
            recs, tot = window(u, secs); r = {x['id']: x for x in recs}.get(0)
            rows.append(dict(type='WAH', model=m, name=NAMES.get(('WAH', m), '?'), mean=r['mean'] - tot['cal'] if r else None,
                             max=r['max'] if r else None, live_ok=ok))
            print('WAH%d: live %02x %s  %s cycles' % (m, lv[0], 'ok' if ok else 'NOT LIVE', '%.0f' % rows[-1]['mean'] if r else '-'))
    finally:
        u.edit_write(slot, orig); u.pc(slot)
        back = u.edit_read(slot)
        print('restored edit buffer + PC %d: %s' % (slot, 'identical' if back == orig else 'DIFFERS (reselect the preset on the unit)'))
    merged = [r for r in base['rows'] if r.get('type') != 'WAH'] + rows
    f = OUT + 'sweep_%s.json' % stamp
    json.dump(dict(kind='sweep', info=base['info'], merged_from=os.path.basename(prev[-1]), rows=merged), open(f, 'w'), indent=1)
    print('->', f, '(merged with', os.path.basename(prev[-1]) + ')')


if __name__ == '__main__':
    main()
