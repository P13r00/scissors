#!/usr/bin/env python3
"""Emulator checks for patched builds (M1+). Usage: fw_build_tests.py <build-name> [...]   (work/fw_patched/<name>/)
Each build: (1) its feature tests with the blob loaded, (2) same with the padding zeroed (= bootloader did not load
it) -> stock behaviour, (3) regression: fw_emu_tests.py output on the patched image == on the stock image."""
import sys, os, subprocess, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_emu import Emu
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_PC, UC_ARM_REG_LR
P = _REPO + '/work/fw_patched/'
ok_all = True

def check(name, cond, msg):
    global ok_all
    ok_all &= bool(cond); print('  %-4s %s' % ('OK' if cond else 'FAIL', msg))

def emu(name, unload=False):
    e = Emu(image=P + name + '/master_t4_code.bin')
    if unload: e.w8(0x30214, bytes(0x38000 - 0x30214))
    os.environ['MG30_T4_STREAM'] = P + name + '/stream_t4.bin'     # e.load_flash() maps the patched stream
    return e

def ret_hook(e, addr, val):
    from unicorn import UC_HOOK_CODE
    def h(uc, a, s, u):
        uc.reg_write(UC_ARM_REG_R0, val); uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    e.uc.hook_add(UC_HOOK_CODE, h, begin=addr, end=addr)

def t_tboot2(name):
    for unload, flash, want in ((False, False, 0xC0DE0002), (True, True, 0xC0DE0003), (True, False, 0x5106C)):
        e = emu(name, unload); ret_hook(e, 0x15e4c, 0x5106C)          # stock crc32 stubbed -> sentinel
        if flash: e.load_flash()
        else: e.w8(0x60040000 + 0x30400, bytes(0x7c00))              # flash without blob (stock image)
        e.call(0xff10); v = e.r32(0x20013474); s = e.r8(0x20019044, 8)
        check(name, v == want, 'padding %s, flash blob %s: CRC word %08x (want %08x), text %r' % ('zeroed' if unload else 'loaded', flash, v, want, s))

def t_tboot1(name):
    e = emu(name); check(name, e.r8(0x37ff0, 4) == b'MG3X', 'marker bytes in padding')

def regression(name):
    env = dict(os.environ); base = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_emu_tests.py'],
                                                  capture_output=True, text=True, env=env).stdout
    env['MG30_T4_IMAGE'] = P + name + '/master_t4_code.bin'; env['MG30_T4_STREAM'] = P + name + '/stream_t4.bin'
    new = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_emu_tests.py'], capture_output=True, text=True, env=env).stdout
    d = [(a, b) for a, b in zip(base.splitlines(), new.splitlines()) if a != b]
    check(name, not d and len(base) == len(new) and len(base) > 100, 'fw_emu_tests regression identical (%d lines)%s' % (
        len(base.splitlines()), '' if not d else ' DIFF: %s' % d[:3]))
    return new

def t_router(name):
    r = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_router_tests.py', name], capture_output=True, text=True)
    for l in r.stdout.splitlines():
        if l.strip().startswith(('OK', 'FAIL')): print('  router' + l[1:])
    check(name, r.returncode == 0, 'fw_router_tests.py')

def t_ext(name):
    r = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_ext_tests.py', name], capture_output=True, text=True)
    check(name, r.returncode == 0, 'fw_ext_tests.py (%d checks)' % r.stdout.count(' OK '))

def t_stomp(name):
    r = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_stomp_tests.py', name], capture_output=True, text=True)
    check(name, r.returncode == 0, 'fw_stomp_tests.py (%d checks)' % r.stdout.count(' OK '))

def t_xslot(name):
    r = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_xslot_tests.py', name], capture_output=True, text=True)
    check(name, r.returncode == 0, 'fw_xslot_tests.py (%d checks)' % r.stdout.count(' OK '))

def t_ui(name):
    r = subprocess.run([sys.executable, os.path.dirname(__file__) + '/fw_ui_tests.py', name], capture_output=True, text=True)
    check(name, r.returncode == 0, 'fw_ui_tests.py (%d checks)' % r.stdout.count(' OK '))

TESTS = {}
if __name__ == '__main__':
    for n in sys.argv[1:]:
        print('==', n)
        feats = open(P + n + '/DIFF.txt').readline().split('features=')[1].split()[0].split(',')
        for f in feats:
            t = globals().get('t_' + f) or TESTS.get(f)
            if t: t(n)
        if '--noreg' not in sys.argv: regression(n)
    print('ALL OK' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)
