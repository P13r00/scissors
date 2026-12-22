#!/usr/bin/env python3
"""Set the MG-30 USB routing mode over SysEx op 0x14 (26-B global settings block 0x2000a2cc, byte +0x11:
NORMAL 0x01, RE-AMP 0x12 [HW] 2026-12-18). Reads the block, changes only that byte, writes it back (op 14 mode 1), reads again.
  usb_mode.py read | normal | reamp      (live)"""
import sys, os, json, subprocess, time
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
T = os.path.dirname(os.path.abspath(__file__)); D = _REPO + '/work/dev/usbmode'; os.makedirs(D, exist_ok=True)
PY = sys.executable; VAL = {'normal': 0x01, 'reamp': 0x12}; NAME = {v: k for k, v in VAL.items()}
def xfer(m, tag):
    f = '%s/%s_%s.syx' % (D, tag, time.strftime('%H%M%S')); open(f, 'wb').write(m)
    subprocess.run([PY, T + '/mg30_send.py', f, '--live', '--log', f[:-4] + '.jsonl'], check=True, capture_output=True)
    return [bytes.fromhex(json.loads(l)['msg']) for l in open(f[:-4] + '.jsonl') if '"in"' in l]
def dec(p): return b''.join((p[i] << 14 | p[i + 1] << 7 | p[i + 2]).to_bytes(2, 'big') for i in range(0, len(p), 3))[:26]
def enc(b):
    b = b + b'\0' * (len(b) & 1); o = []
    for i in range(0, len(b), 2): v = b[i] << 8 | b[i + 1]; o += [v >> 14 & 3, v >> 7 & 127, v & 127]
    return bytes(o)
def read():
    r = [m for m in xfer(bytes.fromhex('f043587014 00f7'.replace(' ', '')), 'r14') if m[4:6] == b'\x14\x02']
    assert r, 'no op 14 reply'; p = r[0][6:-1]; b = dec(p); assert enc(b) == p, 'codec mismatch'; return b
b = read(); print('block', b.hex(), 'mode byte %#04x (%s)' % (b[0x11], NAME.get(b[0x11], '?')))
if len(sys.argv) > 1 and sys.argv[1] in VAL:
    nb = bytearray(b); nb[0x11] = VAL[sys.argv[1]]
    if bytes(nb) == b: print('already', sys.argv[1]); sys.exit(0)
    acks = xfer(bytes.fromhex('f04358701401') + enc(bytes(nb)) + b'\xf7', 'w14')
    print('ack', [a.hex() for a in acks if a[4] == 0x14])
    b2 = read(); print('after', b2.hex(), 'mode byte %#04x (%s)' % (b2[0x11], NAME.get(b2[0x11], '?')))
    assert b2 == bytes(nb), 'read-back differs'
