#!/usr/bin/env python3
"""[EMULATED] warm-boot retention of the blob RAM (SDRAM 0x81fb0000, 64 KiB, outside every stock init range).
rt_init() zeroes the blob bss only when ram_magic is missing. If SDRAM keeps its content across a reset/short power-off
(DFU reset, watchdog, quick power cycle), the old bss (g_feat, router/xslot state with valid magics) survives and the
flags enabled before the reset are active at boot without any USB message.
Simulation: session 1 enables flags over USB; 'reboot' = fresh emulator (ITCM reloaded from the image, as the bootloader
does every boot [HW C0DE0002]) with the blob RAM copied over BEFORE any blob code runs; then the boot preset load.
Usage: fw_warmboot_tests.py BUILD [expect=bug|fixed]"""
import sys, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
B = sys.argv[1] if len(sys.argv) > 1 else 'core6'
EXPECT = sys.argv[2] if len(sys.argv) > 2 else 'fixed'
sys.argv[1:] = [B]; sys.path.insert(0, os.path.dirname(__file__))
P = _REPO + '/work/fw_patched/%s/' % B
os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
import re as _re
import fw_ext_tests as X
from fw_emu import Emu, G18
_ld = open(P + 'link.ld').read()                  # blob RAM region of this build (SDRAM 0x81fb0000 before 2026-12-27, DTCM after)
_r = _re.search(r'RAM \(rw\)\s*:\s*ORIGIN = (0x[0-9a-f]+), LENGTH = (0x[0-9a-f]+)', _ld)
BLOB_RAM, BLOB_LEN = int(_r.group(1), 16), int(_r.group(2), 16)
fails = 0
import re as _re, subprocess as _sp
_cf = open(P + 'CFLAGS.txt').read() if os.path.exists(P + 'CFLAGS.txt') else ''
_m = _re.search(r'-DFEAT_DEFAULT=(0x[0-9a-fA-F]+|\d+)u?', _cf); FDEF = int(_m.group(1), 0) if _m else 0
XS = ' xslot_prepare' in _sp.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True, text=True).stdout
DEF7 = FDEF & 0x7f & ~(0 if XS else 0x24)        # beta: built-in default flags (low 7 bits), xslot/spill not linked
SESS = 0x04 if XS else 0x40                       # session flag: xslot (as on 12-20) or, without xslot, stomp2
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

def boot(blob_ram=None):
    """X.setup() with the blob RAM preset before the first hooked call (= retained SDRAM)."""
    e = Emu(); e.load_flash()
    if blob_ram is not None: e.w8(BLOB_RAM, blob_ram)
    for s in range(128):
        r = X.ALL[s * 9902:(s + 1) * 9902]
        for ch in range(3): e.w8(X.IMG + s * 0x300 + ch * 0x100, r[4 + ch * 142:4 + (ch + 1) * 142])
    e.call(0xd50e)
    e.stub(0x8126, 'preset_msg'); e.stub(0x677c, 'ir_677c'); e.stub(0x675a, 'ir_675a')
    e.w8(G18 + 1, [0]); e.w8(G18 + 0x36, [0])
    e.call(0x647a, 0)                               # boot preset load (hooked entry) = first blob code of this boot
    return e
def flags(e):
    X.send(e, X.op5a(1, 10, [0x7f])); r = X.last_reply(e); return r[2][1] if r else None

print('build %s (expect %s)' % (B, EXPECT))
e = boot()
check(flags(e) == DEF7, 'cold boot: flags %s (default %#x)' % (flags(e), DEF7))
X.send(e, X.op5a(1, 10, [SESS]))                    # session: feat xslot (as on 12-20; stomp2 without xslot)
check(flags(e) == SESS, 'session: one flag -> flags %s' % flags(e))
ram = bytes(e.r8(BLOB_RAM, BLOB_LEN))
e2 = boot(ram)                                      # reset with SDRAM retained, ITCM fresh from the image
f2 = flags(e2)
if EXPECT == 'bug':
    check(f2 == 4, 'warm reboot, SDRAM retained: flags %s (stale xslot active at boot = the 12-20 boot hang trigger)' % f2)
else:
    check(f2 == DEF7, 'warm reboot, SDRAM retained: flags %s (want the power-on value %#x: bss re-zeroed every boot)' % (f2, DEF7))
e3 = boot(b'\xa5' * BLOB_LEN)                       # random SDRAM (no magic)
check(flags(e3) == DEF7, 'cold boot with garbage SDRAM: flags %s' % flags(e3))
e4 = boot(ram); X.send(e4, X.op5a(1, 10, [SESS | 1])); check(flags(e4) == SESS | 1, 'after the warm reboot, USB flags still settable')
print('SUMMARY %s: %s' % (B, 'ALL OK' if not fails else '%d FAIL' % fails))
sys.exit(1 if fails else 0)
