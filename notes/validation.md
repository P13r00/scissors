# Validation: where the per-block model restriction lives (A3)

## Status: QuickTone side ANSWERED `[STATIC]`. Device side is OPEN (P5).

**Answer (QuickTone side):** QuickTone restricts models only in the UI, by construction.
On import, `.mg30mk2patch` bytes go to the unit essentially verbatim. There is no model-ID
range check and no category check anywhere on that path `[STATIC]`.

## Catalog / UI `[STATIC]`
- QuickTone builds one model list per category (see model_ids.md). The UI can only offer what
  is in a block's list.
- Two categories have an A/B list pair differing by one model (EFX: TOUCH WAH; DLY: DUOTIME).
  This may be a context-dependent restriction `[HYPOTHESIS]`. Its readers are not traced yet.
- CAB has an index permutation vector (catalog+0xd0).
- The catalog init is FUN_00855860. Its only caller is FUN_008412a0, which calls it 6×, once
  per device type.

## Import path (Ghidra project `ghidra/QuickTone`, outputs in `work/qt_2.6.7.16_ghidra/`)
| Function | Role |
|---|---|
| FUN_00847c00 | Import menu: JUCE FileChooser per format (*.mg30patch, *.mg30mk2patch, *.nuxpreset, *.mg400patch, *.mg101patch, *.mg300MK2patch) |
| FUN_004bf1a0 | mg30mk2patch import: calls the reader, keeps the 0x135700 buffer at this+0x50, starts the per-preset loop |
| FUN_004c8320 | File reader. **Only check: file size.** 0x135700 = current format. 0x12c800 = legacy (128×0x2590 records, converted by FUN_004c87c0, IR rebuilt as RIFF/WAVE). Any other size → NULL. |
| FUN_004c8b30 | Run on each 142-byte chunk. For bytes 0x0c..0x58: if bit7 is set, byte &= 0x0f. Nothing else. |
| FUN_004bf2e0 | Per preset (this+0x4e = counter, up to mgr+0x640 presets). If record+0x1ae ≠ 0, uploads the IR first (FUN_004bdc30 with record+0x21fe). Then FUN_004ba690(record+4). |
| FUN_004c4b50 | Copies 0x1aa bytes into the model unchanged. Current chunk = base + byte[obj+0x1c][3] × 0x8e. |
| FUN_004ba690 | Sends 3 SysEx messages, one per 142-byte chunk (see preset_format.md). No checks. |
| FUN_004b7b00 | 8→7-bit packer: 2 bytes → 3 bytes (b1>>6, (b1b2>>7)&0x7f, b2&0x7f). |

## Consequences
- A hand-edited preset with a foreign model ID in any block will be sent unchanged by
  QuickTone's import (or by our own sender). What the unit does with it is P5 (A4).
- Not checked yet: the device→QuickTone direction (parsing a preset read from the unit) and
  the TOUCH WAH / DUOTIME list-B selector. Neither is needed for P5.
