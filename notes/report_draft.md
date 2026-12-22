# P8 report — DRAFT 3, final structure (2026-12-18; `[STATIC]` = read in code, `[EMULATED]` = firmware code run in Unicorn, `[HW]` = on the MG-30; ⏳ = placeholder, filled after the named unit step)

MG-30 EN Gen2, firmware V1.0.5 (6.0.5), QuickTone 2.6.7.16. Unit now runs patched combined image **core3** (CRC 273F66DC);
every patch in it is dormant (stock behaviour) until enabled over USB. Test logs: notes/history.md; plan: notes/fw_spec.md.

## Goal 1 — type-free slots
- **No patch (works `[HW]`):** each DSP slot has a fixed model table = its own category **plus one official alt category**:
  EFX 21–35 = MOD models, MOD 16–35 = drives, CMP 4–22 = drives, RVB 7–13 = delays. Selected by CC (`b0 <block> <index>`)
  or a 0x0c edit write; the firmware sets the byte-93 flag itself. On the unit (display + listening): CE-1 in EFX (T02),
  DIGI-DLY in RVB (T03), drive in CMP (T04), T SCREAM in MOD (T05) all accepted and sound right. → two delays (DLY + delay
  in RVB), two modulations, three drives at once, with QuickTone hiding some of it.
- AMP off + IR on = cab-only path `[HW]` (T14).
- **Not reachable, even with the current patches:** anything outside those tables (delay in MOD, reverb in DLY, a second
  AMP, IR detached from the AMP). Out-of-table indices are clamped to bypass `[EMULATED]`/display `[HW]`. Extra DLY/RVB
  instances via patch M6 (below) are the only "more models" route planned.

## Goal 2 — alternative routing
- **No patch:** a parallel MOD/DLY/RVB (byte-93 bits 0/1) takes the input of the block before it; reorder via op 0x0d.
  But the firmware **clears non-adjacent parallel bits** on load and on scene change (`FUN_114c`) `[HW]`, so stock only
  gives the documented adjacent joins.
- **Patch parfree (8 B) `[HW]`:** removes that sanitizer → DLY ∥ EFX pre-amp, RVB ∥ AMP (clean blend) survive all 3 scenes
  and CC 80 scene switches; audible A/B confirmed. Limits stay: branch must be MOD/DLY/RVB, the extra dry can't be removed.
- **Patch router (M2) `[HW]`:** two lanes, any blocks on lane B, split/merge anywhere, per-lane level (0 dB … mute),
  AMP-latency compensation (T-lat = 56 samples `[HW]`). On the unit: clean blend with levels, DLY on its own lane, B at
  0 dB == stock sound. Switch click found on HW and fixed (0/11 clicks vs 11/11) `[HW]` in core3. Stock presets bit-exact
  when routing is off `[EMULATED]`.

## Goal 3 — free control mapping
- **No patch `[HW]`:** global MIDI CC map (SysEx 0x0f, 86 targets) is remappable and persists; CC 80 selects scenes;
  CTRL accepts out-of-UI values 13/14 = scene down/up; EXP target out of range = none (T07–T09). An external MIDI
  controller can already reach any block byte, parameter or scene. One CC → one target; no pure toggle.
- **Patch stomp (M3) `[HW]`:** hold CTRL → stomp mode: DOWN/UP/CTRL each toggle a list of blocks (per preset, stored in
  an extension tail QuickTone doesn't touch), CTRL can rotate scenes; no preset change, exit OK. Bug on HW: DOWN/UP LEDs
  swapped → fixed in core4/core5 `[EMULATED]`, not flashed yet.

## Goal 4 — spillover
- **No patch `[HW]` (P5c):** tails survive preset **and** scene changes iff the DLY/RVB model id stays the same
  (14A↔14B tails kept; 6A↔6B reverb kept/delay cut; scene with a different delay model → delay cut, reverb kept).
  Practical rule: keep the same DLY and RVB model across presets/scenes; parameters may jump.
- **Different models (M8, core6 `[EMULATED]`):** the old model keeps ringing in a second instance; needs a second instance (M6 extra slots, built + `[EMULATED]`, not on the unit). It depends on the
  CPU headroom: emulated instruction counts say a full chain with the heaviest models = 48 % of the budget at 1 cycle per
  instruction, 72 % at 1.5; a 2nd DLY+RVB adds up to ~21k → possibly over. **M5 (next flash) measures real cycles.**

## Patched firmware status
| feature | what | state |
|---|---|---|
| tboot1/tboot2 | bootloader accepts modified images; code in the ITCM padding is loaded | `[HW]` ✅ |
| parfree | non-adjacent parallel joins kept | `[HW]` ✅ |
| router (M2) | two-lane routing, levels, latency comp, click fix | `[HW]` ✅ |
| ext + mg30ed (M4) | extension tail per preset, op 0x5A, Linux CLI editor | `[HW]` ✅ (used by stomp/router tests) |
| stomp (M3) | CTRL-hold stomp mode + LEDs | `[HW]` ✅ except LED swap → fixed in core4 `[EMULATED]` |
| cpum (M5) | per-block CPU cycles via DWT, op 0x5A sub 8/9, `dev.py cpu measure/sweep` | `[EMULATED]`, in **core5** (not flashed) |
| xslot (M6) | 2 extra DLY/RVB slots on either lane, CPU budget guard, chunked first load, lane-B wet-only | `[EMULATED]`, in **core6**; weights provisional until M5 ⏳ |
| ui/edit (M7) | play-page status line, chain editor, themed main page, STALE warning; code runs from the flash gap behind a CRC guard | `[EMULATED]`, in **core6**; on-unit check ⏳ |
| USB flags | op 0x5A sub 10: UI / EDIT / XSLOT / HOME / THEME / SPILL, off at power-on unless saved as default (`--save`) | `[EMULATED]`, in **core6** |
| M8 | spillover across different models ("ping-pong" with the extra slot) | `[EMULATED]` in **core6** (tail bit-exact with no-change run); unit ⏳ |
Flash order: **core5m** (marker test proves the flash gap) → **core6** (= core5m + xslot/ui/edit, all behind USB flags).

## Risks / safety (as observed)
- Every firmware flash **resets user IRs** (slots 1A/1B, probably the whole IR library) to factory; presets are kept.
  `dev.py postflash` restores the owner's IRs and checks them against the backup.
- Recovery: DFU (UP+DOWN at power-on) + official V1.0.5 updater, done once on the unit. Bootloader + HW config are never
  written; `mg30_send.py` refuses SysEx 04/70/72/76/77/78 writes.
- B1/B7: no encryption/signature; patched images boot (`[HW]`). The two header u32 are the image lengths `[STATIC]`;
  patches never change the lengths. Bootloader checks themselves remain unread (not in the update).
- Code in the flash gap (core6 UI): only reached through a CRC-checked guard; a missing/corrupt gap falls back to stock
  `[EMULATED]`. Gap readability on the unit ⏳ (`dev.py datacheck` after core5m).
- CPU overload (M6/M8): an over-budget chain could produce audio dropouts; M6 refuses combinations above the budget,
  which M5 will calibrate.

## Open
- ⏳ core5m flash + `dev.py datacheck` (flash gap) → core6 flash.
- ⏳ M5 on the unit (`dev.py cpu measure/sweep`) → `dev.py weights` → rebuild → M6-dev, then M8 code.
- ⏳ M7 on the unit (readability, encoder feel, UI review round 3 answers).
- Slave: classic-amp dispatch + IR bank mapped; IR-stage emulation stopped (notes/stuck.md), amp models not emulated.

## Summary table (final form; fill ⏳ cells from the unit)
| goal | without a patch | with the patched firmware | evidence |
|---|---|---|---|
| 1 type-free slots | own category + one alt category per slot (EFX←MOD, MOD←drives, CMP←drives, RVB←delays) | + extra DLY/RVB instances (M6) | `[HW]` pairs; M6 ⏳ |
| 2 routing | stock post-FX + DLY∥EFX, RVB∥AMP (parfree) | two lanes, split/merge anywhere, levels, latency comp | `[HW]` |
| 3 control mapping | CC remap, CTRL 13/14 | stomp mode: any blocks per switch, CTRL toggle/scene | `[HW]` |
| 4 spillover | same model id across presets/scenes | different DLY/RVB models via M8 (one tail per type) | `[HW]` / M8 `[EMULATED]`, unit ⏳ |

## Likelihood estimates (Claude's judgement, 2026-12-20 evening, before the core7b flash — not evidence)
| Item | Est. | Basis / main risk |
|---|---|---|
| core7b flashes, postflash OK, 1A save completes | 85 % | Linux flasher `[HW]`; lock-up cause `[EMULATED]` (46 XIP fetches/block -> 0); risk: another XIP path |
| Saves (unit / QuickTone / COMMIT) safe on core7b | 85 % | all three erase/program leaves guarded |
| Boot fix + S1 power-on escape | 85 % | emulated; persistent flags `[HW]` core6 |
| Router (lanes, split/merge, levels) | 95 % | `[HW]` since core3 |
| Stomp lists / CTRL modes | 95 % | `[HW]` core3/core5m |
| stomp2 (momentary, long press, per-scene) | 80 % | new edge machine, emulated only |
| UI status line + editor (4 pages) | 75 % | editor opened `[HW]` core6; new pages emulated; now gated |
| EXP free mapping (F1) | 75 % | real pedal scaling untested |
| S/R return mix (F7) | 65 % | analog loop path modelled only |
| One extra DLY/RVB slot | 55 % | core6 hang with an extra; fixes emulated; CPU tight (1A 77.6k / 85k) |
| Extra EFX/MOD slot (F6) | 45 % | + shared OCRAM/DTCM pages |
| Spillover across models (M8) | 50 % | depends on extras |
| Both extras at once, typical preset | 30 % | CPU (resident ~20k) |
| >= 1 more freeze during the core7 checklist | 50 % | xslot last; power cycle + CTRL escape |
| Permanent brick | < 2 % | bootloader never written; DFU reflash proven (VM + Linux) |
