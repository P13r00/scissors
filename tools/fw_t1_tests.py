#!/usr/bin/env python3
"""[EMULATED] T1 extension-data round trip: every core7 tail field (stomp lists + F2 modes/long lists, X1/X2 incl. EFX/MOD,
F1 EXP maps, F7 S/R mode, persistent flags in preset 127) written with mg30ed encodings into several presets/scenes, then
mg30ed backup (READ all 128x3 tails through the SysEx hook) -> restore into a FRESH unit image (stock chunks, no tails)
-> every payload and VALID state identical. A STALE tail (chunk changed after signing) is not resurrected by the restore.
The QuickTone export/import part is an owner check (QuickTone sends only the 0x8e chunks: tails become STALE = stock).
Usage: fw_t1_tests.py BUILD"""
import sys, os
B = sys.argv[1] if len(sys.argv) > 1 else 'core7'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
import fw_ext_tests as X, mg30ed as ED
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
def run(e, msgs):
    for m in msgs: X.send(e, m)
def tails(e): return [(X.py_state(e, n, s), bytes(e.r8(X.IMG + n * 0x300 + s * 0x100 + 0x8e + 4, 110))) for n in range(128) for s in range(3)]

e = X.setup()
W = ED.write_tail
run(e, W(3, 0, 4, ED.stomp_payload(['L=DLY,RVB', 'M=MOD', 'C=AMP', 'ctrl=toggle', 'down=mom'])) +
       W(3, 0, 4 + 0x38, ED.long_payload(['longD=EFX', 'longU=IR', 'longt=900'])) + [ED.m5a(1, 3, [3])])
run(e, W(3, 1, 4 + 0x40, ED.exp_entries('DLY.2:0-99,router.blend:100-0')) + W(3, 1, 4 + 0x4c, ED.exp_entries('MOD.1:10-60')) +
       W(3, 1, 4 + 0x58, bytes([1])) + [ED.m5a(1, 3, [3])])
xs, _ = ED.xslot_payload(7, 2, ['X1=EFX:3@AMP', 'X2=MOD:12@DLY'], force=True)
run(e, [m for off, d in xs for m in W(7, 2, 4 + off, d)] + [ED.m5a(1, 3, [7])])
run(e, [ED.m5a(1, 10, [0x03, 0x00])] + W(127, 0, 4 + 0x6b, bytes([0, ord('F'), 0x03])) + [ED.m5a(1, 3, [127])])
run(e, W(9, 0, 4, ED.stomp_payload(['L=DLY'])) + [ED.m5a(1, 3, [9])])
ch = bytearray(e.r8(X.IMG + 9 * 0x300, 0x8e)); ch[20] ^= 1; e.w8(X.IMG + 9 * 0x300, bytes(ch))   # QuickTone-style chunk change
before = tails(e)
valid = [k for k, (st, _) in enumerate(before) if st == 1]
check(sorted(valid) == [9, 10, 23, 381] and before[27][0] == 2,
      'source: VALID tails %s, preset 9 STALE (%d)' % (valid, before[27][0]))

rx = []
for m in ED.backup_msgs():
    X.send(e, m); r = X.last_reply(e)
    if r: rx.append(bytes(r[2]))
img = ED.backup_image(rx)
check(sum(img[k * 0x72] == 0xE7 for k in range(384)) == 4 and img[27 * 0x72] == 0, 'backup image: 4 valid tails kept, the STALE one dropped')

e2 = X.setup()                                                    # fresh unit: stock chunks (as after a preset restore), no tails
e2.w8(X.IMG + 9 * 0x300, bytes(ch))                               # same chunk as the source (its tail was stale)
run(e2, ED.restore_msgs(img))
after = tails(e2)
same = [k for k in valid if after[k] == before[k]]
check(same == valid, 'restore: payload + VALID state identical for %d/%d tails' % (len(same), len(valid)))
check(after[27][0] == 0, 'stale tail not resurrected (state %d)' % after[27][0])
check(all(after[k][0] == 0 for k in range(384) if k not in valid), 'no other scene gained a tail')
print('T1 tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
