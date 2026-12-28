# Next session — single linear plan

Rules for this file: ONE page. "Now" = current state, "Queue" = ordered steps, top item is next. When a step is done,
delete it from the queue, put the result in the topic note (fw_spec.md / firmware.md / questions.md), and add one line
to notes/history.md. Don't add history here.

## Now (2026-12-20 night) — core7 offline work DONE; next = owner flash + notes/core7_tests.md
- Unit: **stock V1.0.5** (CRC EC776A69); presets+IRs == backups/presets/20261220_pre_core6_resume (sha 7daae3be). Tails still in
  flash (stock ignores them): 1A sc0 = stomp lists + X1 DLY:3@RVB. core6 will NOT be flashed again (boot bug).
- Done today `[EMULATED]`: core6 boot hang explained + fixed (ITCM boot token, rt.c); xslot first load cycle-bounded (xslot.c);
  **F6 EFX/MOD extra types** (clones bit-exact 35+35 models, data pack flash gap -> SDRAM, UI icons/editor chips, mg30ed);
  mg30ed commands `stomp` (scene/modes/long lists), `exp` (F1), `srmix` (F7) + tools/fw_mg30ed_tests.py (in regress);
  slave IR emulation unstuck (stuck.md). Builds: **core7** = final (editor pages + T1 added; CRC A387C3F6; full regress ALL OK, REGRESS_OK stamped).
- 2026-12-20: **tools/mg30tui.py** = curses TUI over mg30ed (chain table + lanes, stomp ●-grid, CPU bar, extras/EXP/S/R prompts,
  pending edits -> `w`). Offline-tested only: snapshot mode (`--snapshot --keys`) + pty runs; stomp .syx byte-identical to
  mg30ed CLI. LIVE path (r/i/b/live w) untested on the unit; live tail write gated on a today backup + typed 'yes'.
  Keys reworked same day to spreadsheet style (arrows + Space on cells, +/- steps, hint line); tools/mg30tui_tests.py 28 checks.
  TUI counts BOTH extra slots in the budget check (mg30ed xslot only counts the slots named in the command).
- RULE (owner-visible, 2026-12-20): a feature that hung the unit stays OFF the hardware until the hang is explained in the emulator.
  Boot hang: explained. xslot freeze: suspect only (first-load overrun) → xslot stays off until the light-preset test (queue 7).

## Before (2026-12-19)
- Unit: firmware **core5m** (core3 + LED fix + cpum + flash-gap marker), CRC BFBE44F9 `[HW]`, datacheck ALL OK, LEDs OK.
  Presets + IRs = backups/presets/20261219_post_core5m.mg30patch.
- CPU measured `[HW]`: period 99.6k cycles, resident ~20k, full model sweep (WAH needs the toe switch ON) → MEASURED weights
  (budget 85 001). Extras room on a typical preset ≈ 15k cycles (one real reverb, or DLY + an RVB-slot delay).
- **core6** rebuilt on measured weights: CRC **29F95A6E**, regress ALL OK `[EMULATED]`, NOT flashed (fw_spec.md "M5-dev").
- Stuck: slave IR-stage emulation (notes/stuck.md, 3 attempts) — owner: continue or drop?
- Device workflow = `tools/dev.py` (status / backup / regress / flash-prep / postflash / datacheck / cpu / weights / feat / usbmode);
  WAH-only CPU sweep: `tools/mg30_cpu.py wah` (toe switch ON first).

- core7 offline progress (fw_spec.md "core7 progress"): S1 ✅, S3 ✅, F4 ✅, S2 ✅, flags 9-bit ✅, F2+F5 ✅, F3 ✅, F1 ✅, F7 ✅ `[EMULATED]`; interim build core7pre (all but F6): full regress ALL OK (test builds core7s1/core7s3; core6 dir untouched).

## Owner does only these physical things
- Flash: DFU power-on (UP+DOWN) + click Update in the VM. Everything before/after: `dev.py flash-prep BUILD` / `dev.py postflash BUILD`.
- Listening tests: one multiple-choice answer per A/B flip run.

## STOPPED (2026-12-20 16:18): unit HUNG after a tail COMMIT on core7 (flags none) — hang rule applies
- Linux flasher (mg30_flash.py core7) WORKED: postflash core7 OK (CRC A387C3F6, IRs restored, read-back == reference,
  backup 20261220_post_core7.mg30patch; tails backup 20261220_post_core7.tails.bin = 1 valid tail, 1A sc0).
- Queue item 1 done `[HW]`: clone windows untouched power-on RAM (TCM noise, SDRAM 1-biased decay), unchanged over 2 passes;
  ITCM 0x36000 == core7 xassets.bin (13/13 samples). feat = none, linked all 9; info amp_lat 56.
- Queue item 2 -> HANG: `mg30ed.py xslot 0 0 X1=off --live` = 1 tail write (payload 0x08, 24 zero B; ACKed 02 02 00 00 0c 18)
  + COMMIT (op 5a 01 03 00) -> no reply; afterwards no reply to 0x5A info nor stock op 70 CRC (USB MIDI still enumerated).
  Log work/mg30ed/xslot0_0_20261220_161835_004989.jsonl. Owner `[HW]`: screen FROZEN, NO audio = full lock-up (not just USB).
- Analysis so far `[HYPOTHESIS]`/`[STATIC]`: COMMIT = ext.c sub 3 -> FW_PERSIST 0x65e0 (erase + program flash 0x61f00000+n*0x1000)
  from the SysEx context. (a) xg_hk_render0/xg_hk_enc0 (hdr.S) jump into XIP code (0x60540000 gap) on EVERY call, flags
  only checked inside XIP -> a redraw during flash program = XIP fetch mid-program -> lock-up. Against: postflash IR restore
  (flash 0x61800000) under core7 and core6 `feat --save` COMMIT both worked. (b) new in core7 on the persist/reload path of
  the CURRENT preset (1A active, info preset 0): xslot data pack init from XIP / loader / boot token. Emulator has no main
  loop/LCD task/FlexSPI timing (fw_spec.md 613) -> why regress passed. Risk: lock-up between erase and program => 1A sector
  erased -> check 1A after power cycle; restore from 20261220_post_core7.mg30patch (+ .tails.bin) if broken.
- After power cycle `[HW]` 16:22: boots, CRC A387C3F6, flags none. **1A flash sector ERASED (all 0xFF, 3 scenes), never
  programmed**; 1A IR intact; other 127 presets identical (backup 20261220_after_hang.mg30patch, tails: 0 valid).
  => lock-up INSIDE FW_PERSIST between erase and program. Stock 0x0b writes + on-unit SAVE use the same persist -> owner told:
  NO saves / QuickTone writes on core7. 1A restore (from 20261220_post_core7) only after the fix or on stock firmware.
- ROOT CAUSE `[STATIC]` (2026-12-20 evening): audio IRQ1 -> FUN_12758 -> 1b370 -> FUN_8288 (every 8-sample block, ~6 kHz)
  -> FUN_8408 calls page[cur].encoder fn UNCONDITIONALLY -> page 0 = xg_hk_enc0 (ITCM thunk checks only xip_ok) -> hk_enc0
  in XIP 0x60543b80, every block, flags or not. Stock flash erase/program (af88/b018 via e656, wrappers b1b2/b1d4 = FlexSPI
  WREN/poll, NO cpsid) keeps IRQs on -> an I-cache miss on hk_enc0 during erase = fetch from busy flash -> lock-up.
  core6 had the same thunk and survived 2 COMMITs (I-cache luck; core7 has more cached SDRAM code -> evictions).
  Fix (core7b): thunks check flags + a flash-busy flag in ITCM before entering XIP; wrap stock af88/afd0/b018 to set
  flash_busy; emulator test: zero XIP fetches from the audio path with flags off / with flash_busy set.
- Cause confirmed `[EMULATED]`: core7 flags off = 46 XIP fetches per audio block. Fix built: **core7b** = core7 + flashguard
  (fw_spec.md "2026-12-20 (evening)"); fw_flashguard_tests ALL OK; full regress -> see Queue 0.
- Owner decision 12-20: stay on core7, NO saves on the unit, 1A stays blank until core7b is flashed.

## Queue (in order)
00. **xed7 FLASHED 2026-12-28 `[HW]`** CRC 44A6DCE9, presets/IRs/tails == pre-flash (backup 20261228_pre_xed7 + .tails.bin),
   flags as saved. 26A scene 1 params restored (were all 127, unknown cause). Stomp mode on 26A [HW] OK.
   Open: XT2 on 26A scene 2 went silent once, not reproduced. xed7 checklist 1-7 ALL WORK [HW] 12-28. Released as v0.3.0 (CRC 9F9A3FB8, extras on by default, GPL-3.0-or-later). Parked: ZDL porting study (zdl_porting/).
0. core7b `[HW]` 12-20 evening: flashguard fix OK, S1/boot OK, stomp2 OK, srmix OK, exp works but only with toe switch/WAH on,
   editor opens but redraws constantly + knob map off, xslot -> overload lock-up (fw_spec.md "2026-12-20 (night)").
   Unit: core7b, flags none (saved), 2B sc0 tail = stomp lists + EXP1->EFX.3 + srmix on; 22C sc0 tail = X1 DLY (dormant).
1. core7c FLASHED 2026-12-21 `[HW]`: postflash OK (CRC 040A1E07, read-back == REF sha 7daae3be, IRs restored),
   tails unchanged (2 valid: 2B, 22C; backups/presets/20261221_post_core7c.tails.bin), flags none. 22C restore was already done.
   dev.py crc() fixed: unit prints CRC without leading zeros. NEXT = notes/core7c_tests.md (edprobe, EXP toe, xslot last).
2. core7c tests `[HW]` 12-21: test 1 editor: still flickers; edprobe = editor draws 0/s, stock renderer 0/s -> repaint by a
   direct framebuffer writer outside page 0 (popup / other task). Knobs work. Big knob mapped (ui_map.md "Big knob").
   NEXT offline = **core7d**: (a) editor input -> big knob (owner 12-21): open = unchanged (knob 4 turn); inside: turn = value,
   tilt UP/DOWN (keys 21/18) = cursor, tilt LEFT/RIGHT (keys 9/6) = page prev/next, push (key 1) = close; clear their
   pending flags while open (as key 7 today) so stock never acts; knobs 1-4 stock again inside the editor. (b) 'flicker' =
   owner 12-21: NOT constant repaint, a visibly SLOW redraw on every change (matches edprobe 0 draws/s idle). Cause [STATIC]:
   ui_edit_render -> on any hash change draw(0)+draw(1) = full page (frame + all fields) into BOTH buffers incl. the shown
   one, per-pixel glyph() from XIP with per-glyph alpha prep (bright()+divide over the palette). Fix: draw back buffer only
   + flip, redraw only changed fields (cursor old/new row, value), cache glyph alpha; measure draw cycles in the emulator.
   core7c test 2 EXP `[HW]` 12-21 (2B sc0, e1=EFX.1 DRIVE 0-100): toe OFF -> DRIVE follows pedal, volume stays full OK;
   no volume dips while moving OK; toe ON -> no audible WAH sweep OK; toe ON: owner 'no wah' (no sweep) OK. Final 2B map: e1=DLY.1 (delay LEVEL) 0-100.
   Guard note: while a mapping drives a param, the edit buffer differs from flash -> mg30ed refuses COMMIT until the value
   matches (owner matched it by pedal). core7d idea: ignore EXP-mapped params in the unsaved-edits guard.
   core7c test 3 xslot `[HW]` 12-21: 26A sc0 X1=DLY:1@AMP (tail COMMIT OK, no hang = flashguard holds). feat +xslot ->
   NO freeze, unit responsive 30 s, but X1 never active: refused(budget) bit 1, overrun guard events 1, shed level 3,
   load shown 63371 (= base chain; provisional 72151/85001). => real first-load/run cost >> weight 8780 [HYPOTHESIS];
   guard catches the overload that locked core7b (owner: no audible click/dropout at enable). xslot flag back off. 22C step skipped (same result expected, no info).
   core7d: instrument xslot first load on HW (cycles per block of load + first run, via xinfo) before any fix.
   core7c tests DONE (1-3).
   2 (EXP) + 3 (xslot) still open on the unit.
2b. 12-21 owner: home+theme+edit+exp SAVED as power-on default (feat --save; verify after next power cycle).
   core7d scope = big-knob editor + guard ignores EXP-mapped params + xslot first-load instrumentation + SLOW REDRAW fix
   (fw_spec.md "2026-12-21 core7d": profile done, plan steps 1-5). Start: step 1+3+4 (cheap), then 2, then 5.
   + page-9 chain-move page: tilt L/R selects block, turn moves it (ui_map.md "Page 9"), own flag.
   core7d progress 12-21: redraw steps 1-5 DONE `[EMULATED]` (fw_spec.md "Result 2026-12-21", fw_draw_tests ALL OK). big-knob input, EXP guard, xslot trace, page 9 (flag move9) DONE `[EMULATED]` -> **core7d built** CRC 105EFBFE (work/fw_patched/core7d; core7d0 = core7c rebuilt = draw-test reference), `dev.py regress core7d` ALL suites passed (323 checks, REGRESS_OK), checklist
   notes/core7d_tests.md. **core7d FLASHED 12-22** `[HW]` CRC 105EFBFE, postflash OK (IRs restored, backup 20261222_post_core7d), saved flags back: ui,edit,home,theme,exp. 12-22 test 1 on HW: redraw OK, tilts OK `[HW]`, but big-knob TURN = event **k0** (not k1: ui_map.md correction) -> editor value never changed, stock preset selector opened. Fixed in **core7e** (core7d + k0 for editor value and move9; 9 bytes differ), regress ALL OK. test 2 EXP guard `[HW]` 12-22 OK (2B s1, pedal mid: 'ignoring EXP-mapped bytes s0:62(12->13)', no refusal, map written). test 4 xslot trace `[HW]` 12-22 (core7d, 26A s1, no freeze, guard shed cleanly): staging 131 blk max 94703 (1 over 85001), load 404 blk max 82810 (0 over), RUNNING 75 blk mean 92355 max 94857 (69/75 over) -> shed level 3 after 64; base afterwards 63371 (75%). => NOT a first-load problem: the running extra DLY costs ~29k cycles vs the weight that admitted it -> next: fix the extra-slot weight (measure DLY-extra cost; budget check must use it). uiprof `[HW]` 12-22 (core7d): home paint last 532 ms / max 1037 ms (210 tiles), editor last 405 ms / max 2103 ms (35 tiles) = ~300x the emulated instruction count -> OPEN: find why (XIP fetch uncached? SDRAM blob RAM uncached? DWT includes ISR time?) before more UI work. core7e FLASHED 12-22 (CRC A1E6201E `[HW]`): editor big-knob turn `[HW]` OK; test 3 page 9 move9 `[HW]` OK (turn selects both ways, stops at ends; tilt L/R moves; flag on for that boot only). SPILL `[HW]` 12-22 core7e: flags +spill (not saved), 2A (DUOTIME/PLATE) -> 2D (ANALOG/HALL) with a ringing chord -> **FREEZE**, owner restarted; no trace survived; after restart xinfo on the current preset: base load 86 669 / 85 001 (102 %) already over budget, guard events 0. Hang rule: spill OFF the unit until explained in the emulator (suspect: tail clone on top of a >100 % chain; guard did not save it). SLOW REDRAW cause `[HW]` 12-22: home repaints ALL 210 tiles back-to-back (~400 ms each, loop busy ~90%; uncached XIP/SDRAM `[STATIC]` firmware.md I2); trigger unknown (not the level meter slot 13, not home hash: fw_blink_tests.py `[EMULATED]` 0 paints) -> core7e now carries read-only diag (hdbg, `dev.py homedbg`), CRC A1E6201E, regress ALL OK. After flash: homedbg -> fix trigger + move hot gfx path to ITCM. NEXT = OWNER: flash core7e, then core7d tests 1 (turn) + 2-4 (xslot trace last); then decide the xslot first-load fix from `dev.py xtrace`.
2c. Issue #2 (WAH flex) `[EMULATED]` build xw: step 1 +replace/+toe; step 2 = X1 EFX/MOD @WAH+replace (allow-listed) runs
   in WAH's own memory (X1 only, WAH_MEM_SLOTS 1). HW after the extra-cost fix (2d).
2d. Extra-cost fix `[EMULATED]` (fw_spec.md 2026-12-27 "Extra-cost fix"): clone hot state + blob .bss moved from uncached
   SDRAM to free DTCM -> extra DLY 1 estimate 24.1k -> 8.2k (~weight). Full regress x3full ALL OK (REGRESS_OK).
   OWNER NEXT: (1) unit on USB -> `mg30_winscan.py --live --dtcm` read-only, 2 passes with playing / preset changes between
   (confirms the DTCM gap is unused) ; (2) build the flash image = Scissors config (FEAT_DEFAULT 0x3db) + xslot, owner flashes;
   (3) `dev.py xtrace` with X1 DLY:1@AMP on 26A (12-22 case): running cost ~weight? then X1 EFX 3 @WAH+replace (WAH memory).
   Note: .bss in DTCM is active for ALL features (not behind a flag) -> one active change in that image (rule 4).
2k. **xed5 [HW] OK** 12-27 (owner 'works'; flags +xed +stomp2 RAM). **xed6** = xed5 + F2 mode 2 tap+hold (fw_spec.md "F2 mode 2").
   Regress NOT run yet (stopped 12-27 by owner) -> first `dev.py regress xed6`, then owner: flash xed6; 26A sc1: STOMP+ page DOWN -> TAP+HOLD (or mg30ed stomp 100 L=EFX
   M=MOD,X1 C=S/R scene=0 down=tap+hold up=mom longD=CMP after a backup), test tap = EFX, hold = CMP while held.
2j. **xed5** 12-27 `[EMULATED]`, **[HW] OK 12-27** (owner 'works'; flags +xed +stomp2 RAM), = xed4 (key race fix) + XT1/XT2 labels on page 9 (replaces the type name, owner option B),
   home row and block-page strip (block page: 2nd extra keeps its type label, slot limit; fw_spec.md "XT icons everywhere").
   Full regress ALL OK (REGRESS_OK), CRC 5030B0CF. NEXT owner: flash xed5; 26A sc1 X1 MOD 7 @MOD (RAM) + flags +xed: block page strip XT1 icon
   + tilts around XT1 (no skips), page 9 XT1 label + moves (MOD block must not move), home row XT1.
2i. xed3 page-9/block-page test `[HW]` 12-27 (26A sc1, X1 MOD 7 @MOD, video): display OK; XT1 entry skipped sometimes
   (key race IRQ vs main loop, fw_spec.md "xed3 on the unit") -> **xed4** = key handling in the main loop (page 1/9 key
   pointers aliased). fw_xed/p9 tests ALL OK; full regress: see history. NEXT owner: flash xed4, same scene, repeat tilts
   L/R around XT1 on the block page and XT1 moves on page 9 (no skips, MOD block must not move).
2h. **STOPPED 2026-12-27 (hang rule)**: xed3 FLASHED `[HW]` CRC 34DB5448 (no postflash/backup by owner choice). Flags +xed (RAM),
   `mg30ed xslot 100 1 X1=EFX:3@AMP --ram` (admitted: weight 14782, load 78153/85001). Owner selected 26A **scene 2** ->
   FROZEN screen + glitchy audio (before page 9 was opened -> xp9 code not reached); restart: CRC OK, xed off (RAM).
   Offline `[EMULATED]` fw_xcost.py xed3: **EFX:3@AMP extra = +20.1k cycles/block** (instr 9.8k + 256 uncached reads of
   the clone WORK RAM in SDRAM 10.2k) vs weight 14 782 -> admitted overload; DLY:1@AMP = +8.2k (OK). First EFX extra on its
   own memory on HW (earlier EFX/MOD tests ran @WAH+replace in WAH's OCRAM, MOD phaser OK).
   UNEXPLAINED: why the S2 guard (GUARD_N 64 blocks, cap W_BUDGET) did not shed X1 (core7c shed a DLY cleanly).
   => xslot EFX/MOD extras NOT on their own memory on the unit until explained. NEXT offline: (1) emulate the guard with this
   case (executor cycles over threshold -> shed level 3 reached? audio IRQ total vs period incl. resident ~20k);
   (2) EFX/MOD clone work RAM -> faster memory or weights from fw_xcost per model; (3) then retest page 9 with X1 = DLY
   (DLY extra cost == weight [EMULATED]) or MOD @WAH+replace (HW-proven).
2g. **xed3 BUILT** 12-27 `[EMULATED]` = xed2 (block-page entries for XT1/XT2) + page 9 with extras + lanes (xp9.c), all behind
   flag `xed` (fw_spec.md "Page 9 with extras + lanes — BUILT"). fw_p9_tests ALL OK; full regress ALL OK (REGRESS_OK), CRC 34DB5448.
   OWNER NEXT (after regress OK): `dev.py flash-prep xed3 --linux`, flash, `dev.py postflash xed3`, then flags +xslot,xed (RAM):
   (1) 26A, X1 EFX @AMP from the PC -> tilt UP (page 9): XT1 tag after AMP, 7 per row; turn big knob onto XT1, tilt R/L moves it;
   (2) X1 after WAH: knob-2 click -> XT1 in WAH's place (hear the EFX instead of WAH), click again -> back;
   (3) select MOD, knob-1 click -> pink bar under MOD + header; knob 1 / knob 2 turns move split/merge; click again -> off;
   (4) block page (page 1): tilt R from the anchor -> XT1 entry (xed2 part). Answer: works / what looks wrong.
2f. FEAT_XED `[EMULATED]` 12-27 (fw_spec.md "FEAT_XED"): X1 EFX/MOD @WAH+replace is edited in the WAH entry of the block
   page (owner choice a). Build **xed1** = xcost2 + xed (flag `xed`, dormant), CRC 1A50B324, full regress ALL OK (391 checks). HW test after flashing: 26A sc1, X1 = EFX/MOD
   @WAH+replace from the PC, `dev.py feat` +xslot,xed (RAM), block page -> WAH: model turn / knobs / knob-2 click, CPU stays OK.
   **[HW] 12-27: FLASHED, X1 page on WAH works** (fw_spec.md). Open: knob-2 page click on a >4-param model; sound/clicks feedback.
2e. (superseded for X1 by 2f) edit the extras on the pedal in the stock BLOCK PAGE (page 1; long-press a block button; tilt L/R,
   turn = model, knobs = params): design + facts in fw_spec.md "On-board editing of the extras". Start offline: static pass on
   page-1 keys 0x148c and draw 0x205d4, confirm encoder IRQ context, then implement behind a new USB flag (emulator tests).
   Unit state 12-27: firmware xcost1 (CRC 2CFFD19E); xcost2 (+ home page scene fix, CRC C130B9B9) regress ALL OK (REGRESS_OK) -> flash
   with the next image. Saved flags ui,edit,xslot,home,theme,exp,move9. 26A sc1 X1 = owner's phaser (RAM unless SAVEd on
   the pedal; stored = BLUES DRV EFX 6 @GATE). Weights now overestimate (re-run dev.py cpu sweep on the new layout).
3. B7 offline: analyse work/bootloader/bl_20261220.bin (Ghidra, NXP SDK first): chunk index vs sequential placement.
4. Optional offline: slave IR stage (stuck.md result 12-20).
5. Later: P8 final report.
- 2026-12-22 **Scissors v0.1.0-beta.1 FLASHED** `[HW]` CRC 195D6B95, IRs restored, Scissors boot logo uploaded (19 s, status 3,
  settings byte5 = 1), owner: logo OK, fast redraw OK, presets/sound OK. Both MIDI backends (raw ALSA + python-rtmidi) `[HW]`.
  Repo private on GitHub (P13r00/scissors), release workflow (Linux + Windows; macOS runners never started).
  NEXT: NAM upload — USB capture of one QuickTone NAM upload (VM) on the Scissors firmware -> op + payload (firmware.md "NAM upload").
- 2026-12-22 **v0.2.0-beta.1 released** (GitHub pre-release, Linux + Windows builds OK): NAM upload (op 0x58, byte-identical to
  QuickTone, read-back `[HW]`), cab IR import (QuickTone conversion decoded, <=0.00013 dB, read-back + A/B by ear `[HW]`),
  IR slot select CC 9=25/CC 66=slot-1 `[HW]`, restore, TUI A/B compare. Firmware unchanged (195D6B95).
  Open: Windows/macOS hardware test; IR display curve exact (approx. now); xslot weights; spill freeze (off).
