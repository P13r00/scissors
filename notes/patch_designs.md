# Track B patch designs — DESIGN ONLY (no image may be produced before B7 + tested recovery, CLAUDE.md)

All addresses: master t4 code image (ITCM link address), fw V1.0.5. `[STATIC]` analysis; none tested.

| goal | patch | location | size / kind | notes / risk |
|---|---|---|---|---|
| 3 | CTRL / EX.KEY can toggle AMP or IR | action table **0x29424** (16 B ITCM const): only spare entry = **15** (0x00, duplicate of WAH) → 0x03 (AMP) or 0x09 (IR). Bytes 0x29434+ (indices 16–31) are other data (0x91, 0x00, 0x92, … read past the table) — do not touch | 1 data byte (2nd target needs the table moved/extended = code patch) | index 15 not reachable from the device UI (max 12/14) → set byte 122/123/124 by 0x0c/0x0b preset write. `FUN_325c` toggles `preset[code] ^= 0x40` for code < 0xb. AMP bit6 honoured by slave (id → 0); IR bit6 honoured (`FUN_2a11c`). UI name for 15 = whatever the UI string table holds (cosmetic). |
| 3 | multi-block toggle | `FUN_325c` (0x325c): replace single toggle with a loop over a bitmask (e.g. from unused bytes 127..135) | code | needs free code space (ITCM 0x3e000? see firmware.md B6 b) + branch. |
| 3 | CC = pure on/off toggle | `FUN_d93a` (0xd93a): when value ∈ {0, 127} keep model bits, set/clear bit6 only | small code | makes external MIDI controllers preset-independent. |
| 2 | any block as parallel branch | `FUN_146ee` member test **0x147e0–0x147e8** (`cmp r0,#6; itt ne; cmpne #7; cmpne #8; bne`) | 4–8 B code | widen the set (e.g. via a 12-bit mask). Executor mix (`FUN_14924`) is generic; dry gain only exists for MOD/DLY/RVB (`FUN_14a56`) → non-member branch would output dry+wet itself → extra dry. |
| 2 | no extra dry in parallel join | `FUN_14924` dry add (`if cVar10 == 0` → `FUN_cde8(in…)`) | small code | needed for "X ∥ Y" without the dry copy (T12 shows the stock sound). |
| 4 | spillover across different DLY/RVB models | 2nd slot instance in ITCM 0x3e000/0x3f000 + DTCM 0x2002e000/f000, work RAM in SDRAM, executor + loader changes | large | depends on bootloader FlexRAM split and CPU headroom (unknown). |
| 1 | IR position independent of AMP | master: run cab on master (no cab code there) or send a 2nd stream to slave | very large | out of scope for now. |

Prerequisites before any of these: B1 (meaning of the two u32 in the update header, notes/stuck.md), B7 (bootloader
behaviour on a bad image + tested DFU recovery), and a way to verify a patched image offline (emulation of the changed
function with Unicorn: `[EMULATED]` before `[HW]`).

## Emulator-only prototype results (2026-12-14, owner-approved; tools/fw_patch_tests.py → work/p7/patch_results.txt) `[EMULATED]`
In-memory byte changes in Unicorn only — no image produced.
- **P1** `0x29433: 00 → 03`: CTRL/EX.KEY index 15 toggles **AMP** (byte 3 0x10→0x50); `→ 09` toggles **IR**. Stock idx 15 = WAH.
  Preset side: set byte 122/123/124 = 15 via op 0x13 or 0x0c. 1-byte data patch.
- **P2** `0x147e0 #6→#1, 0x147e4 #7→#2, 0x147e6 #8→#7` (6 B): parallel members become CMP/EFX/DLY → stock order + b93=1 gives
  **CMP ∥ EFX** (EFX out = EFX + CMP + WAH-out dry). Generalising (any block via a mask) needs a few more bytes of code.
- **P3** `0x14a20: 58 b9 (cbnz r0) → 0b e0 (b 0x14a3a)`: parallel join without the extra dry — DLY ∥ EFX out = DLY + EFX
  (stock: + MOD/dry). 2-byte patch; changes the stock post-FX parallel sound too (QuickTone's parallel mode) → make it
  a flag if ever built.
- **P4** behavioural prototype (Python pre-processor, not a byte patch): CC value 127 on a block CC flips bit6 only
  (DLY 42→02→42, AMP 10→50→10, IR 14→54→14). Needs ~10–20 B of new code in `FUN_d93a` (or a hook) — not yet written.
