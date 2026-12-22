#!/usr/bin/env python3
"""core7d: mg30ed commit guard ignores EXP-mapped scene bytes (fake unit, no USB). Usage: mg30ed_guard_tests.py"""
import sys, os; sys.path.insert(0, os.path.dirname(__file__))
import mg30ed as E
N = 5
class Fake:
    def __init__(s, flash, edit, ram_tail): s.mem = {}; s.flash, s.edit, s.ram = flash, edit, ram_tail
    def info(s): return dict(preset=N, scene=0)
    def edit_read(s, n): return [bytes(x[:0x8e]) for x in s.edit]
    def peek(s, a, n):
        if 0x61f00000 <= a < 0x62000000: o = a - 0x61f00000 - N * 0x1000; sc, off = o // 0x100, o % 0x100; return bytes(s.flash[sc][off:off + n])
        o = a - 0x80190000 - N * 0x300; sc, off = o // 0x100, o % 0x100 - 0x8e; return bytes(s.ram[sc][off:off + n])
def tail(maps):
    t = bytearray(0x72); t[0] = 0xE7
    for i, p in enumerate(maps): t[4 + 0x40 + 4 * i:4 + 0x44 + 4 * i] = bytes([1, p, 0, 127])
    return t
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
base = [bytearray(range(0x8e)) + tail([]) for _ in range(3)]
fl = [bytearray(b) for b in base]; fl[0][0x8e:] = tail([21])         # stored map: EXP1 -> scene byte 21 (EFX P1)
ed = [bytearray(b) for b in base]; ed[0][21] = 99                     # pedal moved it
check(E.commit_check([N], Fake(fl, ed, [b[0x8e:] for b in base])) is None, 'stored map: byte 21 moved by the pedal -> not an edit')
ed[0][22] = 77
r = E.commit_check([N], Fake(fl, ed, [b[0x8e:] for b in base])); check(r is not None and 's0:22' in r and 's0:21' not in r, 'other byte 22 still refused: %s' % r)
fl2 = [bytearray(b) for b in base]; ed2 = [bytearray(b) for b in base]; ed2[1][64] = 5
ram = [bytes(b[0x8e:]) for b in base]; ram[1] = bytes(tail([64]))
check(E.commit_check([N], Fake(fl2, ed2, ram)) is None, 'RAM-only map (unsaved mg30ed exp) on scene 2 byte 64 -> ignored')
ram[1] = bytes(tail([]))
check(E.commit_check([N], Fake(fl2, ed2, ram)) is not None, 'no map -> byte 64 refused as before')
print('guard tests:', 'ALL OK' if not fails else '%d FAILED' % fails); sys.exit(1 if fails else 0)
