#!/usr/bin/env python3
"""Read-only snapshot of the DTCM gap 0x20030c00..0x2003ffff on the unit (op 0x5A sub 5 PEEK, 64 B every 64 B = full
coverage), saved as raw bytes; with two files: byte-level comparison. Extra-cost fix 2026-12-27: proves the stock firmware
never writes the gap the patch's hot state + .bss move into (power-on TCM noise is expected and must stay unchanged).
Usage: mg30_dtcmsnap.py snap OUT.bin | mg30_dtcmsnap.py cmp A.bin B.bin"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
LO, HI = 0x20030c00, 0x20040000
if sys.argv[1] == 'snap':
    import mg30_winscan as W, mg30ed as E
    addrs = list(range(LO, HI, 64))
    rx = E.replies(E.send(W.peek_msgs(addrs), 'dtcmsnap', True), 5)
    data = [bytes(E.unnib(r[1:])) for r in rx if r[0] == 5]
    assert len(data) == len(addrs) and all(len(d) == 64 for d in data), 'got %d of %d replies' % (len(data), len(addrs))
    open(sys.argv[2], 'wb').write(b''.join(data)); print('saved %d bytes %#x..%#x -> %s' % (64 * len(data), LO, HI, sys.argv[2]))
else:
    a, b = open(sys.argv[2], 'rb').read(), open(sys.argv[3], 'rb').read()
    diff = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
    pages = sorted({(LO + i) & ~0xff for i in diff})
    print('SUMMARY: %d of %d bytes differ%s' % (len(diff), len(a), (' in %d x 256 B pages, first %s' % (len(pages), ', '.join(hex(p) for p in pages[:8]))) if diff else ''))
