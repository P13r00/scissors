"""Feature registry for tools/fw_build.py. Each feature: C sources + hooks + raw byte patches.
hook kinds:
  ptr   : site = address of a code pointer word in a const table; replaced by the stub, stock = old pointer.
  call  : site = address of a 32-bit `bl` in stock code; stock target taken from that bl. Blob fn gets the same args.
  entry : site = function entry; first `n` bytes (position-independent, checked) are displaced into a trampoline.
raw patches: (addr, old_bytes, new_bytes) - data/strings, or a few verified code bytes (parfree); old bytes are verified.
All addresses: master t4 V1.0.5 ITCM image = stream_t4 offset."""

FEATURES = {
    # T-boot1: no code; one byte in the unused ITCM padding changes -> image CRC on the info page changes.
    'tboot1': dict(src=[], hooks=[], raw=[(0x37ff0, b'\x00' * 4, b'MG3X')], blob=False),
    # T-boot2: blob in padding + guarded hook on the CRC call: info page shows C0DE0002 if the padding is loaded.
    'tboot2': dict(src=['feat_boot2.c'], hooks=[dict(kind='call', site=0xff1c, fn='hk_boot2_crc')], raw=[]),
    # M2 R1 two-lane router: executor call in the audio path (FUN_ecc4) -> hk_exec (stock executor when routing off).
    'router': dict(src=['router.c'], hooks=[dict(kind='call', site=0xed4e, fn='hk_exec')], raw=[]),
    # M4 extension tail + SysEx op 0x5A: preset load (entry FUN_647a), on-unit save (bl FUN_6508 in FUN_6566), SysEx dispatch (entry 0xd556)
    'ext': dict(src=['ext.c'], hooks=[dict(kind='entry', site=0x647a, n=4, fn='hk_load'),
                                      dict(kind='call', site=0x65be, fn='hk_save'),
                                      dict(kind='entry', site=0xd556, n=4, fn='hk_sysex')], raw=[]),
    # M3 stomp mode (needs 'ext' for the lists): page-0 footswitch event calls
    'stomp': dict(src=['stomp.c', 'ext.c'], hooks=[dict(kind='call', site=0x241a, fn='hk_fs_pair'),
                                                  dict(kind='call', site=0x24b8, fn='hk_fs_ctrl'),
                                                  dict(kind='call', site=0x4442, fn='hk_led')], raw=[]),
    # M6 extra block slots X1/X2 (DLY/RVB clones), run by the router executor; descriptors in the extension payload
    # M7 UI part 1: status overlay on the play page (page-0 draw: bl FUN_103b6 at 0x232a2); shows what is linked in
    # USB flags (feat.h, op 0x5A sub 10): FEAT_UI / FEAT_HOME / FEAT_THEME. 'xip' = sources linked into the flash gap
    # (stream 0x500000, XIP 0x60540000), entered only through CRC-guarded ITCM thunks (xip.c).
    'ui': dict(src=['ui.c', 'ui_gfx.c', 'ui_home.c', 'ext.c'], hooks=[dict(kind='call', site=0x232a2, fn='hk_render0', gate=0x1b)], raw=[],
               xip=['ui.c', 'ui_gfx.c', 'ui_home.c']),
    # M7 UI part 2: chain editor (needs 'ui'): ENC3 on the play page opens it; page-0 encoder handler = page table
    # 0x2760c entry 0 word +8 (FUN_8e78, pc-relative prologue -> pointer hook instead of entry hook); core7c: knob-4 click (key 7) handled inside hk_enc0
    # (veneer area full; key state update FUN_4ea and FUN_8408 run back to back in the audio IRQ, FUN_1b370)
    # core7d: hook fn = ITCM dispatcher move9.c hk_encx (page 0 -> XIP hk_enc0 via xip_gate(FEAT_EDIT); page 9 -> FEAT_MOVE9);
    # alias: page 9's encoder pointer (0x276a4, stock FUN_8e66) -> the same stub (veneer area full)
    'edit': dict(src=['ui_edit.c', 'ui_gfx.c', 'ext.c', 'move9.c'], hooks=[dict(kind='ptr', site=0x27614, fn='hk_encx', alias=[0x276a4])], raw=[],
                 xip=['ui_edit.c', 'ui_gfx.c']),   # FEAT_EDIT
    # 12-27 FEAT_XED: X1 (EFX/MOD @WAH+replace) edited on the stock block page (page 1) in WAH's place. ITCM (encoder runs in
    # the audio IRQ; code in XIP behind xip_gate(FEAT_XED, 2), like the editor). Page 1's encoder (0x27624, stock FUN_8d68) + draw (0x27628, stock 0x205d4) pointers -> the 'edit'
    # feature's hk_encx stub (move9.c dispatches by page / return address). Needs 'edit' + 'xslot'.
    # 12-27 + page 9 (chain move) with extras XT1/XT2 + lanes (xp9.c): page 9's draw pointer (0x276a8, stock FUN_28cbe) too.
    # 12-27 race fix: page 1 / page 9 KEY pointers (0x27620 FUN_148c, 0x276a0 FUN_12ec) too (main-loop key handling).
    'xed': dict(src=['xed.c', 'xp9.c', 'xt7.c', 'ext.c', 'move9.c'], hooks=[], raw=[], alias_to={'hk_encx': [0x27624, 0x27628, 0x276a8, 0x27620, 0x276a0]}, xip=['xed.c', 'xp9.c', 'xt7.c']),
    # P-par: stock parallel joins for non-adjacent MOD/DLY/RVB members (DLY||EFX, RVB||AMP with byte 93 bits 0/1).
    # FUN_114c (control-side member list) clears byte 93 bit0/bit1 unless members are adjacent [STATIC][HW 2026-12-17];
    # the audio builder FUN_146ee handles non-adjacent members already [EMULATED E1/E2]. Patch = NOP the two clearing stores.
    'parfree': dict(src=[], hooks=[], raw=[(0x11a8, bytes.fromhex('82f85d30'), bytes.fromhex('aff30080')),
                                          (0x11d4, bytes.fromhex('81f85d20'), bytes.fromhex('aff30080'))], blob=False),
    # M5 CPU measurement (dormant; op 0x5A sub 8/9). No hooks of its own: router hk_exec calls it (weak), ext op 0x5A reads it.
    # Build together with 'router' and 'ext'.
    'cpum': dict(src=['cpum.c', 'ext.c'], hooks=[], raw=[]),
    # Flash-gap data (stream 0x4d0000..0x580000): marker test (verify after flashing: dev.py datacheck). Fonts dropped (owner: stock only).
    'marker': dict(src=[], hooks=[], raw=[], blob=False,
                   data=[(0x4d0000, 'marker.bin'), (0x4f0000, 'marker_4f0000.bin'), (0x528000, 'marker_528000.bin'),
                         (0x57f000, 'marker_57f000.bin')]),
    'xslot': dict(src=['xslot.c', 'ext.c'], hooks=[], raw=[], assets=True),          # FEAT_XSLOT (audio path: ITCM)
    # S1 power-on escape (core7, NOT flagged = the safety net): bl FUN_d8e (stock power-on key sampling) in FUN_c2b0 ->
    # hk_bootkeys: CTRL held at power-on -> persistent USB flags skipped for this boot (feat.h). Needs 'ext'.
    # core7b flash guard (not flagged, safety net; REQUIRED by fw_build whenever XIP code is linked): flash_busy while the
    # stock erase/program leaves run (entry hooks, 4 displaced bytes = push + mov r5,r0); XIP thunks + XIP readers check it.
    'flashguard': dict(src=['flashguard.c'], hooks=[dict(kind='entry', site=0xaf88, n=4, fn='hk_fl_af88'),
                                                    dict(kind='entry', site=0xafd0, n=4, fn='hk_fl_afd0'),
                                                    dict(kind='entry', site=0xb018, n=4, fn='hk_fl_b018')], raw=[]),
    'featesc': dict(src=['ext.c'], hooks=[dict(kind='call', site=0xc2f6, fn='hk_bootkeys')], raw=[]),
    # S3: scene copy in the save dialog (bl FUN_6354 at 0x2afc in FUN_292c) -> extension follows the copied scene. Needs 'ext'.
    # Data-dormant: presets without extension tails are untouched.
    # F1 free EXP mapping (FEAT_EXP): stock EXP1/EXP2 write calls in FUN_11348. Router targets need 'router'.
    'exp': dict(src=['exp.c', 'ext.c'], hooks=[dict(kind='call', site=0x117ee, fn='hk_exp1'),
                                             dict(kind='call', site=0x11830, fn='hk_exp2')],
                raw=[(0x117d8, bytes.fromhex('16d1'), bytes.fromhex('00bf')),    # core7c: hk_exp1 on every pass (exp.c replays the
                     (0x117de, bytes.fromhex('15d1'), bytes.fromhex('00bf'))]),  # stock toe/changed branches when unmapped)
    # F7 S/R return-mix (FEAT_SRMIX): no hook of its own; router hk_exec swaps the S/R record fn (needs 'router', 'ext')
    'srmix': dict(src=['srmix.c', 'ext.c'], hooks=[], raw=[]),
    'scenecopy': dict(src=['ext.c'], hooks=[dict(kind='call', site=0x2afc, fn='hk_scenecopy')], raw=[]),
}
