# MG-30 Chain Unlock — Agent Instructions

## Goals
1. **Type-free slots** — any effect model in any block.
2. **Alternative routing** — parallel branches beyond the stock post-FX option.
3. **Free control mapping** — any footswitch/CTRL toggles any block(s) or selects any scene.
4. **Spillover** — delay/reverb tails survive preset changes.
Not a goal: a second amp/cab path.

Two tracks, always in this order:
- **Track A — preset/protocol level, no firmware changes.** Test whether the
  restrictions live only in the editor/UI.
- **Track B — firmware.** Only for what Track A can't do.

Questions A1–A7 / B1–B7: `notes/questions.md`. Facts, where to look, layout,
tools: `notes/reference.md`. Read only the section you need for the current phase.

## Hard rules
- Modified firmware (owner decision 2026-12-14, accepts the risk that recovery from a
  broken app through DFU mode is untested): images may be built in `work/fw_patched/`.
  Before the owner flashes one: (1) presets backed up (P5 T00); (2) official V1.0.5
  reflash through DFU mode verified on the unit once; (3) every patch `[EMULATED]`
  and the image diffed against the original — only intended bytes differ;
  (4) one new patch per flash, smallest first — EXCEPT (owner 2026-12-18) one combined image of patches that are each dormant by default (stock behaviour until enabled over USB), enabled + tested one at a time; every patch in it `[EMULATED]`, combined regression run. Build convention (owner 2026-12-18): every new feature ships behind a USB enable flag (stock behaviour until enabled), so it qualifies for a combined image. Recovery = DFU (UP+DOWN at power-on)
  + official V1.0.5 updater (`notes/recovery.md`). Claude never flashes; the owner does.
  Never touch the bootloader area (first 256 KiB of flash) or the HW config block.
- Writes to stored preset slots (save/dump to the unit): back up all presets first
  (`tools/dev.py backup`; factory-reset procedure in `notes/recovery.md`), one change at a time.
  Unsaved edit-buffer changes (undone by reselecting the preset) may be batched in one
  A/B run (owner 2026-12-18).
- Never modify files in `orig/`. Work on copies in `work/`.
- Number/byte/endianness conversions: Python only, never in your head.
- Analyse only the firmware + QuickTone versions recorded in `notes/reference.md`.
  Never mix versions.
- Tag every finding (below). Never upgrade a tag without evidence.
- Same approach failed 3 times → write it up in `notes/stuck.md`, then ONE attempt with a clearly different method
  (written into `stuck.md` before trying it) is allowed (owner 2026-12-19). That fails too → STOP, ask for steering.
  In combined images a stopped item is dropped and reported, not blocking the rest.
- Identify known library code (NXP SDK, CMSIS-DSP, USB stack, RTOS, app framework)
  before analysing unknown code.

## Provenance tags
`[HYPOTHESIS]` names/strings/structure only · `[STATIC]` code, xrefs or file diffs ·
`[EMULATED]` confirmed by running the code · `[HW]` confirmed on the MG-30.

## Token budget (Pro plan — usage limits are the bottleneck)
- Script first: write a parser/diff/export script and read its SUMMARY.
  Never paste hex dumps, full preset files or large decompiles into the chat.
- Ghidra: export functions/xrefs/strings to files once (headless), then query
  them. Decompile individual functions via MCP only when the files aren't enough.
- Chain queue items (`notes/next_session.md`) in one session until the next step needs the
  owner physically (flash, listening test, unit menu) or the context gets large (owner 2026-12-18).
  After each item: results to `notes/`, queue + checklist updated. Then tell the human so they can /clear.
- Read `notes/` files selectively (grep, specific sections), not whole files.
- Bulk mechanical work (labelling many functions, boilerplate scripts): delegate
  to a cheaper-model subagent if available.
- Don't call MCP tools speculatively; state what you expect to learn first.

## Phase checklist
Next session: `notes/next_session.md` (unit tests: `notes/p5_plan.md` from T00; patched firmware spec `notes/fw_spec.md`).
- [x] P1 Collect: Gen2 firmware zip ✅, matching QuickTone ✅, exported presets ✅ (backups/presets/); versions recorded ✅.
- [x] P2 Preset diffing → `notes/preset_format.md` ✅ ("P2 chunk map"), `tools/preset.py` ✅ (A1, A2 answered `[STATIC]`; 89..92/123..141 still `[HYPOTHESIS]`).
- [x] P3 QuickTone analysis → `notes/model_ids.md` ✅, `notes/validation.md` ✅ (A3 QuickTone side: no import check; device side → P5), `notes/preset_format.md` started (file layout + SysEx write msg).
- [ ] P4 USB capture → transport documented, sender script working. Captures a–o ✅; decode ✅ (preset_format.md "P4 transport"); codec/builder tools/mg30_sysex.py ✅ dry-run; live send ✅ `[HW]` 2026-12-17 (CC, PC, 0x0c, 0x0d, 0x0f, dumps). Sender tools/mg30_send.py ✅ (dry-run default, blocks HW-config ops).
- [ ] P5 Foreign-model test, one block at a time (A4). (needs unit) T00 backup ✅ 2026-12-17; T01–T09, T12 `[HW]` display ✅; audio T02–T05, T14 `[HW]` ✅ 2026-12-18. Kit ✅ `notes/p5_plan.md` + tools/make_p5_kit.sh. Message effects `[EMULATED]` ✅ (tools/fw_emu_tests.py). Linux backup tools/mg30_backup.py ✅.
- [ ] P5b Controls: assignment fields + MIDI CC table; out-of-range tests (A5, A6). (needs unit) CC map `[STATIC]` ✅ (firmware.md "MIDI CC map"); T07/T08/T09 `[HW]` ✅ 2026-12-17 (CC 80 scenes, remap persists, CTRL 13/14, EXP oor).
- [x] P5c Spillover: scene vs preset change (A7) `[HW]` ✅ 2026-12-18: tails survive preset AND scene changes iff the block model id is unchanged.
- [x] P6 Firmware triage (B1) → `notes/firmware.md` ✅ (not encrypted, no visible signature; bootloader not in update).
- [ ] P7 Firmware: dispatch, resources, routing, switches, preset-change path (B2–B6). Static pass done in `notes/firmware.md` (B2/B4/B5/B6 mechanisms) + SysEx op table ✅, all ops classified ✅, emulated audio (spillover/routing) ✅, CPU headroom ✅, emulator-only patch prototypes ✅, Ghidra labels ✅; B1 header u32 = image lengths `[STATIC]` ✅; open: B7 (bootloader), slave audio emulation (IR stage stuck, notes/stuck.md).
- [ ] P9 Patched firmware — plan final `notes/fw_spec.md` (M0 unit tests, M1 build chain next, M2 router, M3 stomp, M4 extension+editor, M5 CPU, M6 extra slots, M7 on-unit GUI, M8 spillover). Investigations I1–I9 ✅. Plan v2 offline-first: M1/M2/M3/M4/M6/M7-off ✅ (LED driver found 12-17, firmware.md); device phase M0 2026-12-17: P5 display ✅, T-spare ✅, T-lat ✅ 56 smp `[HW]` 2026-12-18, DFU reflash verified ✅ (owner: 12-13 update counts); new 8-B patch P-par (parfree) `[EMULATED]`; CRC readable over USB (op 70 R page 28, stock EC776A69 `[HW]`); M1-dev ✅ 2026-12-18 `[HW]`: tboot1 (98AF3A9D), parfree (BABB7EF3 + T12c/d kept + audible A/B), tboot2 → C0DE0002 = padding loaded by bootloader. Flash resets user IRs (1A/1B) to factory. Combined image **core** (parfree+router+ext+stomp, dormant) flashed ✅ CRC F9E987B4. M2-dev router audio `[HW]` ✅ 12-18 (blend/levels/DLY lane OK). **core3 flashed** ✅ CRC 273F66DC: router click fix `[HW]`, stomp mode M3-dev `[HW]` (DOWN/UP LED swap → fixed in core4 `[EMULATED]`, not flashed). **core5m** (core4 LED fix + M5 cpum + gap marker) **flashed** ✅ CRC BFBE44F9 2026-12-19: LEDs `[HW]`, datacheck `[HW]`, CPU sweep `[HW]` (resident ~20k cycles, budget 85 001); `dev.py cpu`. **core6** = core5m + xslot/ui/edit behind USB flags (`dev.py feat`), UI code in the flash gap (CRC-guarded) + M8 spillover (FEAT_SPILL) + persistent flags, rebuilt on MEASURED weights `[EMULATED]` CRC 29F95A6E, not flashed (owner 12-19: skip, ship in **core7** = core6 + F1–F7 + S1–S3 + T1, fw_spec.md "core7 plan"). core7 offline 2026-12-19: S1, S3, F4, S2, 9-bit flags, F2+F5, F3, F1, F7 `[EMULATED]` (interim build core7pre); F6 static pass partial; 12-20: core6 boot hang explained (retained SDRAM bss → ITCM boot token) + xslot first load cycle-bounded `[EMULATED]` (core7wb4); F6 EFX/MOD extras + mg30ed stomp/exp/srmix `[EMULATED]` (core7f6b); editor pages + T1 ✅; **core7 built** (CRC A387C3F6), device checklist notes/core7_tests.md. **core7b** (core7 + flashguard) flashed 12-20 CRC A2550414: persist fix `[HW]`, S1/stomp2/srmix `[HW]`; xslot first load = overload lock-up on HW → off until explained; core7c fixes queued. **core7d** built 12-21 CRC 105EFBFE `[EMULATED]` (fast redraw: back buffer + dirty tiles; big-knob editor; EXP-aware COMMIT guard; xslot first-load trace `dev.py xtrace`; page-9 select flag move9), **flashed 12-22** (CRC `[HW]`); tests: notes/core7d_tests.md; big-knob turn is event k0 `[HW]` -> **core7e** (fix, CRC A1E6201E + home repaint diag, regress ALL OK, not flashed). USB routing mode settable over op 14 (`dev.py usbmode`). Workflow: one-page queue notes/next_session.md + tools/dev.py.
- [ ] P8 Report: what's unlocked via presets, what needs a patch, risks (B7). Draft 3 ✅ `notes/report_draft.md` (2026-12-18, final structure, ⏳ = unit steps).
