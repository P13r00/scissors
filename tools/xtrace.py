#!/usr/bin/env python3
"""core7d xslot first-load trace (struct xl in xslot.c, 1896 B): parse + describe. Used by dev.py xtrace (PEEK on the unit)
and fw_xslot_loadtime_tests.py (emulator)."""
import struct
SIZE = 1896
PH = ('idle', 'staging', 'load', 'running')

def parse(b):
    magic, blk, thr, shed_blk, on, shed_ph, nraw, nshed, run_n = struct.unpack_from('<IIIIBBBBI', b, 0)
    ph = [dict(zip(('n', 'max', 'sum', 'over', 'ldmax'), struct.unpack_from('<5I', b, 24 + 20 * i))) for i in range(4)]
    ent = lambda o: dict(zip(('d', 'ldu', 'room', 'ph', 'shed', 'prog'), struct.unpack_from('<IIIBBH', b, o)))
    raw = [ent(104 + 16 * i) for i in range(min(nraw, 96))]
    pre = [ent(1768 + 16 * i) for i in range(8)] if nshed else []
    return dict(ok=magic == 0x584c4430, blk=blk, thr=thr, shed_blk=shed_blk, on=on, shed_ph=shed_ph, nshed=nshed,
                run_n=run_n, ph=ph, raw=raw, pre=pre)

def describe(t):
    if not t['ok']: return 'no trace (xslot never started a first load since boot, or not a core7d build)'
    L = ['first-load trace: %d timed blocks, guard threshold %d, recording %s, run blocks %d' %
         (t['blk'], t['thr'], 'ON' if t['on'] else 'done', t['run_n'])]
    for i in (1, 2, 3, 0):
        h = t['ph'][i]
        if h['n']: L.append('  %-8s blocks %5d  executor max %6d  mean %6d  over-threshold %4d  load-work max %6d' %
                            (PH[i], h['n'], h['max'], h['sum'] // h['n'], h['over'], h['ldmax']))
    if t['nshed']:
        L.append('  GUARD SHED at block %d in phase %s; 8 blocks before (executor / load work / room / phase):' % (t['shed_blk'], PH[t['shed_ph']]))
        L.append('    ' + '  '.join('%d/%d/%d/%x' % (e['d'], e['ldu'], e['room'], e['ph']) for e in t['pre']))
    r = t['raw']
    if r: L.append('  first %d blocks executor: %s' % (len(r), ' '.join(str(e['d']) for e in r[:24]) + (' ...' if len(r) > 24 else '')))
    return '\n'.join(L)
