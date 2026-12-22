#!/usr/bin/env python3
"""[EMULATED] core7b flash guard (2026-12-20 [HW] lock-up: XIP code reached from the audio IRQ during a flash erase).
Counts instruction fetches from XIP flash (0x60000000..) while running the stock audio-path encoder dispatch FUN_8408
(called every audio block from IRQ1) and the page-0 draw:
  1. flags off                -> 0 XIP fetches (dormant = no flash execution at all)
  2. UI|EDIT on, editor open  -> XIP fetches > 0 (sanity: the gate opens)
  3. same + flash_busy = 1    -> 0 XIP fetches, no crash
  4. flag off after use       -> exactly one more XIP entry (cleanup: editor closed), then 0
  5. stock FUN_af88 / FUN_afd0 / FUN_b018 through the entry hooks: flash_busy == 1 while the FlexSPI IP command runs, 0 after
Usage: fw_flashguard_tests.py <build>"""
import sys, os
B = sys.argv[1] if len(sys.argv) > 1 else 'core7b'
sys.argv = [sys.argv[0], B]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fw_ui_tests as U
import fw_screen as SCR
from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ

fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

SYM = U.SYM
for s in ('flash_busy', 'xip_gate', 'hk_fl_af88', 'ed'):
    if s not in SYM: sys.exit('build %s has no %s (flashguard missing?)' % (B, s))

e = SCR.setup(B); U.frames(e)
n = [0]
e.uc.hook_add(UC_HOOK_CODE, lambda uc, a, sz, ud: n.__setitem__(0, n[0] + 1), begin=0x60000000, end=0x61ffffff)

def run(blocks=40, draws=2):
    n[0] = 0
    for _ in range(blocks): e.call(U.ENC_DISPATCH, limit=50_000_000)
    for _ in range(draws): e.call(U.DRAW0, limit=200_000_000)
    return n[0]

print('== 1. flags off: audio-path encoder dispatch + draw never execute from flash')
U.feat(e, 0); run(2, 1)                                   # settle (cleanup entry if anything was on)
check(run() == 0, 'XIP fetches with flags off = %d' % n[0])

print('== 2. UI|EDIT on, editor open: gate opens')
U.feat(e, 0x03); U.enc(e, 2, +1); U.frames(e)
check(e.r8(SYM['ed'] + 8)[0] == 1, 'editor open')
check(run() > 0, 'XIP fetches with editor open = %d' % n[0])

print('== 3. flash_busy set (erase/program running): no XIP fetch, stock path, no crash')
e.w32(SYM['flash_busy'], 1)
check(run() == 0, 'XIP fetches while flash_busy = %d' % n[0])
e.w32(SYM['flash_busy'], 0)
check(run() > 0, 'XIP again after flash_busy cleared = %d' % n[0])

print('== 4. flag off while the editor is open: one cleanup entry, then dormant')
U.feat(e, 0)
n[0] = 0; e.call(U.ENC_DISPATCH, limit=50_000_000)
check(n[0] > 0 and e.r8(SYM['ed'] + 8)[0] == 0, 'cleanup entry closed the editor (%d fetches)' % n[0])
U.frames(e)
check(run() == 0, 'then dormant: XIP fetches = %d' % n[0])

print('== 5. stock erase/program leaves through the entry hooks set flash_busy')
TBL = 0x2000a9f8
e.w32(TBL + 0x24, 0xb0dd); e.w32(TBL + 0x28, 0xb0d9)      # chip-table wrappers (init FUN_aede) -> stubbed below
for a in (0xaf88, 0xb094, 0x65e0):                       # harness default stubs (fw_emu STUBS) -> real code here
    if a in e.stubs: e.unstub(a)
for a in (0xb0d8, 0xb0dc, 0xe656): e.stub(a, 'fl_%x' % a)
seen = []
e.uc.hook_add(UC_HOOK_CODE, lambda uc, a, sz, ud: seen.append(e.r32(SYM['flash_busy'])), begin=0xe656, end=0xe656)
def mcr0_idle(uc, acc, a, sz, v, ud): uc.mem_write(0x402a8000, b'\0\0\0\0')   # MCR0.SWRESET self-clears
e.uc.hook_add(UC_HOOK_MEM_READ, mcr0_idle, begin=0x402a8000, end=0x402a8003)
for fn, args in ((0xaf88, (0x61f00000,)), (0xafd0, (0x61f00000,)), (0xb018, (0x80190000, 0x61f00000))):
    seen.clear(); e.call(fn, *args, limit=2_000_000)
    check(seen and all(v == 1 for v in seen) and e.r32(SYM['flash_busy']) == 0,
          'FUN_%x: flash_busy during IP command %s, after %d' % (fn, seen, e.r32(SYM['flash_busy'])))
seen.clear(); e.call(0x65e0, 0, limit=5_000_000)           # mg_preset_persist(0): erase + 3 page programs
check(len(seen) >= 4 and all(v == 1 for v in seen) and e.r32(SYM['flash_busy']) == 0,
      'mg_preset_persist(0): every IP command under flash_busy (%d commands)' % len(seen))

print('fw_flashguard_tests %s: %s' % (B, 'ALL OK' if not fails else '%d FAIL' % fails))
sys.exit(1 if fails else 0)
