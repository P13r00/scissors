#!/usr/bin/env python3
"""Read-only scan of the M6 clone windows on the unit (op 0x5A sub 5 PEEK; patched firmware). Each window is sampled
(64 B every STEP bytes) in two passes; per window: samples non-zero, samples changed between passes. A window the stock
firmware uses shows non-zero and/or changing data with all flags off.
--dtcm: scan the DTCM gaps instead (extra-cost fix 2026-12-27: candidate home for the extras' hot state + blob .bss;
no literal loads point there [STATIC fw_litref]): 0x200270c0+0x2e0, 0x20027ac8+0x538, 0x20030c00..0x2003ffff, every 64 B.
Usage: mg30_winscan.py [--live] [--dtcm] [out.json]"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import mg30ed as E

WIN = [  # name, start, length, sample step
    ('ITCM X0 0x3e000', 0x3e000, 0x1000, 0x40), ('ITCM X1 0x3f000', 0x3f000, 0x1000, 0x40),
    ('DTCM X0 0x2002e000', 0x2002e000, 0x1000, 0x40), ('DTCM X1 0x2002f000', 0x2002f000, 0x1000, 0x40),
    ('ITCM clone code 0x36000', 0x36000, 0x2000, 0x200),
    ('SDRAM WORK0 0x80580000', 0x80580000, 0x60000, 0x1000), ('SDRAM WORK1 0x805e0000', 0x805e0000, 0x60000, 0x1000),
    ('SDRAM STAGING/AUX 0x80640000', 0x80640000, 0x20000, 0x400),
    ('ref: stock DLY work 0x80200000', 0x80200000, 0x60000, 0x4000), ('ref: stock slot DTCM 0x20028000', 0x20028000, 0x1000, 0x100),
]

if '--dtcm' in sys.argv:
    WIN = [('DTCM gap 0x200270c0', 0x200270c0, 0x2c0, 0x40), ('DTCM gap 0x20027ac8', 0x20027b00, 0x500, 0x40),
           ('DTCM gap 0x20030c00', 0x20030c00, 0xf400, 0x40),
           ('ref: stock ZI 0x200273a0 (in use)', 0x200273a0, 0x700, 0x40), ('ref: stack 0x20026000', 0x20026000, 0x1000, 0x40)]

def peek_msgs(addrs):
    return [E.m5a(0, 5, [x & 127, x >> 7 & 127, x >> 14 & 127, x >> 21 & 127, x >> 28, 64]) for x in addrs]

def scan(live):
    addrs = [s + o for _, s, ln, st in WIN for o in range(0, ln, st)]
    passes = []
    for p in range(2):
        rx = E.replies(E.send(peek_msgs(addrs), 'winscan%d' % p, live), 5)
        data = [E.unnib(r[1:]) for r in rx if r[0] == 5]
        if live and len(data) != len(addrs): sys.exit('pass %d: got %d of %d replies (unit stalled?)' % (p, len(data), len(addrs)))
        passes.append(data)
    if not live: return None
    i = 0; res = []
    for name, s, ln, st in WIN:
        n = len(range(0, ln, st)); a, b = passes[0][i:i + n], passes[1][i:i + n]
        nz = [hex(s + k * st) for k in range(n) if any(a[k])]
        ch = [hex(s + k * st) for k in range(n) if a[k] != b[k]]
        res.append({'win': name, 'samples': n, 'nonzero': len(nz), 'changed': len(ch), 'nz_first': nz[:4], 'ch_first': ch[:4]})
        print('%-34s samples %4d  non-zero %4d  changed %4d  %s' % (name, n, len(nz), len(ch), (nz[:3] if nz else '')))
        i += n
    return res

if __name__ == '__main__':
    live = '--live' in sys.argv
    out = [x for x in sys.argv[1:] if not x.startswith('--')]
    r = scan(live)
    if r and out: json.dump(r, open(out[0], 'w'), indent=1)
