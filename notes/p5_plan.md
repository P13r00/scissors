# P5 / P5b / P5c test plan (unit needed) — kit built 2026-12-13, DRY-RUN until the owner is present

Kit: `tools/make_p5_kit.sh` → `work/p5/kit/*.syx` (31 files). Send: `tools/mg30_send.py FILE --live --log
captures/p5_<test>.jsonl` (one file per step; it stops on a missing ack / `7f` unsupported reply).
Read result: `tools/mg30_sysex.py decode-log captures/p5_<test>.jsonl`. Owner reports what they see and hear.

## Preconditions (all before the first --live)
1. QuickTone closed (port exclusive). Unit on preset **1A** (`t00_select_1A.syx`).
2. Backups exist: `backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch` (restore = QuickTone import).
   Fresh Linux-native backup (read-only ops), first --live runs:
   `mg30_send.py work/p5/kit/t00_dump_all.syx --live --log captures/p5_t00_d1.jsonl` (542 requests, no STOP) →
   `mg30_backup.py ir-requests captures/p5_t00_d1.jsonl work/p5/t00_d2.syx` → send it (log p5_t00_d2.jsonl) →
   `mg30_backup.py assemble backups/presets/<date>_linux_backup.mg30patch captures/p5_t00_d1.jsonl captures/p5_t00_d2.jsonl`
   → `cmp` with the AllPatch export (expect identical except slot 3D, edited in the batch session). Tool selftest: the
   a_connect capture rebuilds all 128 records byte-identical to QuickTone's export `[HW data]`.
3. Factory reset = UP+CTRL at power-on `[STATIC]`, untried. Restore of the global CC map = `t08_ccmap_identity.syx`.
4. Tests T01–T07, T09, T11 change the **edit buffer only** (CC / op 0x0c, never 0x0b): nothing is stored unless
   someone presses SAVE. Revert = `t00_select_1A.syx` (PC reload) or power cycle. **Do not press SAVE.**
5. One test at a time; `t00_editread.syx` before and after each to log the edit buffer (blocks, byte 93, ctrl/fs2).

Emulation status (2026-12-13): T02–T06, T07, T08, T12c/d/e/f message effects `[EMULATED]` (0x0c: no storage write) (firmware.md "[EMULATED] confirmations"); sound = `[HW]` pending.

Audio `[EMULATED]` (work/p7/audio/*.wav): T10 spillover 14A→14B continuous, 6A→6B DLY cut / RVB continues with new params; T12 routing mixes rendered (AMP = passthrough). Listen before the HW session.
Whole-kit dry run on the emulated master: 0 faults, only t08 persists `[EMULATED]` (firmware.md E11). Re-run after
any kit change: `.venv/bin/python tools/fw_emu_tests.py` (E11 section).

## Owner UI check (QuickTone + unit, read-only, 2 min)
In QuickTone and on the unit, open the model list of CMP, EFX, MOD and RVB: does CMP offer drives, EFX offer modulations,
MOD offer drives, RVB offer delays? (QuickTone has lists EFX(B) = CMP alt and DLY(B) = RVB alt `[STATIC]`.) Whatever the UI
already offers is official; T02–T05 then only matter for the pairs the UI hides.
Also: in QuickTone, can DLY be dragged between EFX and AMP, and RVB right after AMP? If yes, T12 routings are reachable
from QuickTone (its post-FX parallel switch sets byte 93); note any position QuickTone refuses.

## Tests (expected = `[STATIC]` firmware prediction; record the result with the `[HW]` tag)
| # | send | expected | answers |
|---|---|---|---|
| T01 | t01_dly_on / _off | DLY (DIGITAL DELAY) on/off; unit echoes CC; editread byte7 02/42 | sender + CC path work |
| T02 | t02_efx_mod21, then _restore | EFX shows **CE-1** (fw list `[STATIC]`), byte2=0x15, **b93 bit4 set by fw**; chorus sound | A4: MOD in EFX |
| T03 | t03_rvb_dly8, _restore | RVB block becomes **DIGI-DLY** (fw list `[STATIC]`), b93 bit6 set → **two delays at once** with DLY on | A4 + goal 1 |
| T04 | t04_cmp_drv9, _restore | (official: factory 17C/22C use it) CMP becomes a drive (BLUES DRV? `[HYPOTHESIS]`: CMP 4..22 = EFX-B list by count), b93 bit3 | A4 |
| T05 | t05_mod_efx20, _restore | MOD becomes **T SCREAM** (fw list `[STATIC]`), b93 bit5 | A4 |
| T06 | t06_edit_efx_mod, _restore | same as T02 via op 0x0c write (ack `0c 03`) | 0x0c edit path; preset-level foreign model |
| T07 | t07_scene1/2/3 | scene changes (CC 80) | A6 scene via CC |
| T08 | t08_ccmap_dly_cc20 → t08_cc20_dly_on → t01_dly_off(CC 7: should do nothing now) → **t08_ccmap_identity** | CC 20 now toggles DLY; CC 7 ignored; map survives power cycle (record 0xf) | A6 remap |
| T09 | t09_ctrl13, t09_ctrl14 (press CTRL), t09_exp1_oor (move EXP) then t06_edit_restore | ctrl 13 = scene up, 14 = scene down (`[EMULATED]`); byte 125 = 0x07 → EXP1 target clamped to none | A5/A6 out-of-UI |
| T10 | t10_pc_14A → play, let delay ring → t10_pc_14B; then 6A → 6B | 14A→14B: DLY (PAN DELAY?) + RVB tails survive (same models); 6A→6B: DLY tail cut, RVB tail kept | A7, spillover |
| T12 | t12a → t12b → t12c → t12d, each followed by t06_edit_restore | a: stock DLY∥MOD; b: reordered chain accepted (unit display shows new order); c: DLY parallel to EFX pre-amp (dry+drive+delay into amp); d: RVB parallel to AMP = amp + dry DI + reverb (clean blend; AMP branch lags dry by ≥ 8 samples `[STATIC]` → expect comb filtering, listen for it) | goal 2 without patch. If QuickTone's own reorder (op 0d) allows these orders, users can do it without hand edits |
| T12e/f | turn MOD/DLY(/RVB) on by CC (`b0 06 01`, t01_dly_on, `b0 08 02`), then t12e_0d_dly_par_efx / t12f_0d_rvb_par_amp, restore t12_0d_restore_1A | same as T12c/d but via op 0x0d (the message QuickTone itself sends for reorder + series/parallel; fw writes order + byte 93 raw, no checks `[STATIC]`) → if this works, QuickTone's reorder UI may already allow it | goal 2 |
| T10b | on 14A: play, t07_scene1 → t07_scene2 → t07_scene3 (tails ring); then t10b_14A_s2_dly_analog and repeat 1→2; t10b_14A_restore | same DLY model in all scenes → tail survives scene changes; scene 2 with ANALOG → DLY tail cut on 1→2, RVB tail kept | A7 scenes |
| T14 | (slave: AMP id 0 = no-op `bx lr`, in place → cab-only `[STATIC, strong]`) `b0 03 50` (AMP DUAL RECT 0x10 → |0x40 off), IR on; restore `b0 03 10` | AMP bypassed, cab IR still applied (cab-only path) | goal 1 (IR without amp) |
| T11 | optional, last: t11_RISKY_efx40 | slot loader clamps index ≥ 36 to 0 `[EMULATED]` → EFX should go to **bypass** (dry). Residual risk: device UI shows the model name by index (junk text / UI fault). Lower volume first; revert = power cycle | out-of-range handling |

Model numbers in T02–T05 are slot-table indices (alt range = official list continued:
EFX 21..35 = MOD 1..15, MOD 16..35 = EFX-B 1..19(20), RVB 7..13 = DLY-B 1..7, CMP 4..22 = drives) — names from work/fw_1.0.5/block_models.tsv (fw MOD 15 'MONO OCT' = QuickTone SUOCTAVE, same index).

## After
Write results to `notes/questions.md` (A4–A7) with `[HW]`; byte 93 bit meanings → preset_format.md.
If T02–T05 work: the four "foreign" pairs are unlocked at preset level (QuickTone-independent); anything outside
those pairs (e.g. DLY in MOD, AMP anywhere) has no DSP table entry → Track B.
