#!/usr/bin/env python3
"""Read-only dump of the bootloader area (flash 0x60000000, 256 KiB) via op 0x5A sub 5 PEEK (patched firmware), in
batches; two full passes must match. Output: work/bootloader/bl_<date>.bin + sha256. Queue item 3 / B7.
Usage: mg30_bldump.py [--live]"""
import sys, os, hashlib, time
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
import mg30ed as E
from mg30_winscan import peek_msgs
BASE, SIZE, STEP, BATCH = 0x60000000, 0x40000, 64, 512

def dump(live, tag):
    out = b''
    for b0 in range(0, SIZE, STEP * BATCH):
        addrs = [BASE + b0 + k * STEP for k in range(BATCH)]
        rx = E.replies(E.send(peek_msgs(addrs), 'bl%s_%05x' % (tag, b0), live), 5)
        d = [E.unnib(r[1:]) for r in rx if r[0] == 5]
        if not live: return None
        if len(d) != BATCH or any(len(x) != STEP for x in d): sys.exit('batch %x: %d replies' % (b0, len(d)))
        out += b''.join(d)
    return out

if __name__ == '__main__':
    live = '--live' in sys.argv
    a = dump(live, 'a')
    if not live: sys.exit(0)
    b = dump(live, 'b')
    print('passes equal:', a == b)
    os.makedirs(_REPO + '/work/bootloader', exist_ok=True)
    fn = _REPO + '/work/bootloader/bl_%s.bin' % time.strftime('%Y%m%d')
    open(fn, 'wb').write(a); print(fn, len(a), 'sha256', hashlib.sha256(a).hexdigest()[:16])
    if a != b: sys.exit('PASSES DIFFER')
