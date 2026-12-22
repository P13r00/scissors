#!/usr/bin/env python3
"""[EMULATED] persistent USB flags (feat.h): `mg30ed.py feat ui,edit --save` messages through the real SysEx hook, then a
simulated power cycle (fresh emulator, RAM preset image of preset 127 carried over = what the flash holds) -> flags restored
at boot; QuickTone-style overwrite of preset 127's chunk (tail stale) -> all off. Usage: fw_feat_tests.py BUILD"""
import sys, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import fw_ext_tests as X, mg30ed as ED
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))
def flags(e):
    X.send(e, X.op5a(1, 10, [0x7f])); r = X.last_reply(e); return r[2][1] if r else None
REC = lambda e: e.r8(X.IMG + 127 * 0x300, 0x300)
import re as _re, subprocess as _sp
_cf = open(P + 'CFLAGS.txt').read() if os.path.exists(P + 'CFLAGS.txt') else ''
_m = _re.search(r'-DFEAT_DEFAULT=(0x[0-9a-fA-F]+|\d+)u?', _cf); FDEF = int(_m.group(1), 0) if _m else 0
_sy = _sp.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout
XS = ' xslot_prepare' in _sy                     # beta: xslot/spill not linked -> their bits stay off
DEF7 = FDEF & 0x7f & ~(0 if XS else 0x24)        # low 7 bits reported by the 1-byte read
e = X.setup()
check(flags(e) == DEF7, 'power-on without a stored default: flags %s (built-in default %#x)' % (flags(e), DEF7))
for m in [ED.m5a(1, 10, [3, 0])] + ED.write_tail(127, 0, 4 + 0x6b, bytes([0, ord('F'), 3])) + [ED.m5a(1, 3, [127])]:
    X.send(e, m)
persisted = any(n == 'preset_persist' for n, _ in e.log)
rec = REC(e)
e2 = X.setup(); e2.w8(X.IMG + 127 * 0x300, rec)                       # power cycle: flash content of preset 127
check(persisted and flags(e2) == 3, 'after --save + power cycle: flags %s (persist called %s)' % (flags(e2), persisted))
e3 = X.setup(); bad = bytearray(rec); bad[20] ^= 1; e3.w8(X.IMG + 127 * 0x300, bytes(bad))   # chunk changed -> tail stale
check(flags(e3) == DEF7, 'preset 127 overwritten (tail stale) -> built-in default flags %s' % flags(e3))
# ---- core7: 9-bit flags (2 data bytes), old 1-byte read form, range check, hi byte persisted
def rd2(e):
    X.send(e, X.op5a(1, 10, [0x7f])); r = X.last_reply(e); d = r[2] if r else b''
    return (d[1] | d[4] << 7) if len(d) > 4 else None, d
e4 = X.setup()
X.send(e4, ED.m5a(1, 10, [0x41, 0x03])); v, d = rd2(e4)
check(v == 0x1c1, '2-byte write 0x41,0x03 -> flags %s (want 0x1c1 = ui,stomp2,exp,srmix)' % (hex(v) if v is not None else d.hex()))
X.send(e4, ED.m5a(1, 10, [0x00, 0x7f])); r = X.last_reply(e4)
check(r and r[2][0] == 0x7f and rd2(e4)[0] == 0x1c1, 'bits beyond FEAT_ALL rejected (error reply), flags unchanged')
X.send(e4, ED.m5a(1, 10, [0x05])); v, _ = rd2(e4)
check(v == (0x05 if XS else 0x01), 'old 1-byte write (core6 tools) still works: %s (xslot bit dropped when not linked)' % hex(v))
for m in [ED.m5a(1, 10, [0x01, 0x02])] + ED.write_tail(127, 0, 4 + 0x6b, bytes([0x02, ord('F'), 0x01])) + [ED.m5a(1, 3, [127])]:
    X.send(e4, m)
e5 = X.setup(); e5.w8(X.IMG + 127 * 0x300, REC(e4))
check(rd2(e5)[0] == 0x101, 'saved ui+srmix (hi byte) -> power cycle -> %s' % hex(rd2(e5)[0] or 0))
# ---- S1 power-on escape (feature featesc): hk_bootkeys on bl FUN_d8e (0xc2f6); FUN_d8e stubbed, key table preset
import subprocess
nm = dict((l.split()[2], int(l.split()[0], 16)) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True,
          text=True).stdout.splitlines() if len(l.split()) == 3)
if 'hk_bootkeys' in nm:
    import fw_build as FB
    stub = FB.bl_decode(open(P + 'stream_t4.bin', 'rb').read(), 0xc2f6)
    check(stub is not None and 0x2c0 <= stub < 0x3fc, 'bl at 0xc2f6 -> veneer %s' % (hex(stub) if stub else None))
    def boot(ctrl_held, other=None):
        e = X.Emu(); e.load_flash(); e.stub(0xd8e, 'keys_d8e')
        for k in range(0x1b): e.w8(0x20014d00 + 2 * k, b'\xff\xff')          # released
        if other is not None: e.w8(0x20014d00 + 2 * other, b'\x00\x00')
        if ctrl_held is not None: e.w8(0x20014d30, ctrl_held.to_bytes(2, 'little'))
        e.call(stub)
        called = [n for n, _ in e.log] == ['keys_d8e']
        for s_ in range(128):
            r = X.ALL[s_ * 9902:(s_ + 1) * 9902]
            for ch in range(3): e.w8(X.IMG + s_ * 0x300 + ch * 0x100, r[4 + ch * 142:4 + (ch + 1) * 142])
        e.w8(X.IMG + 127 * 0x300, rec)                                          # flash holds the saved flags (3)
        e.call(0xd50e); e.stub(0x8126, 'preset_msg'); e.stub(0x677c, 'ir_677c'); e.stub(0x675a, 'ir_675a')
        e.w8(X.G18 + 1, [0]); e.w8(X.G18 + 0x36, [0]); e.call(0x647a, 0)
        X.send(e, X.op5a(1, 10, [0x7f])); r = X.last_reply(e)
        return called, (r[2][1], r[2][3]) if r and len(r[2]) > 3 else None
    c, r = boot(0xffff); check(c and r == (3, 0), 'boot, CTRL released: stock FUN_d8e called, flags restored %s' % (r,))
    c, r = boot(0x0000); check(c and r == (0, 1), 'boot, CTRL held (16 samples): flags 0, escaped reported %s' % (r,))
    c, r = boot(0x0001); check(r == (3, 0), 'CTRL bounced in the last 16 samples: not an escape %s' % (r,))
    c, r = boot(0xffff, other=0x19); check(r == (3, 0), 'UP held (not CTRL): flags restored %s' % (r,))
    e = X.setup(); e.w8(X.IMG + 127 * 0x300, rec)                           # power-on path never ran the hook (stale RAM safety)
    check(flags(e) == 3, 'no boot hook run -> unchanged behaviour (flags %s)' % flags(e))
else: print('  (featesc not in this build: S1 checks skipped)')
print('feat tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
