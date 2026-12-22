# Reference

## Versions in use
- Firmware: MG-30 EN Gen2 V1.0.5 (`orig/firmware/NUX_MG30_Firmware_EN_Gen2_V1.0.5_Windows.zip`,
  sha256 6175b04d…9a15; .bin sha256 f66bf97e…9a62, 47 028 307 B; updater `NUX Device Updater.exe` PE32)
- QuickTone: V2.6.7.16 Windows (`orig/quicktone/NUX_QuickTone_V2.6.7.16_Windows.zip`,
  sha256 95990e1e…1f2a; contains one `QuickTone.exe`, PE32 i386, 190 MB, sha256 0d64728f…71d6).
  Extracted to `work/qt_2.6.7.16/`. Framework: native C++ **JUCE**, ImageBase 0x400000,
  .rdata VA = file off + 0x400e00 `[STATIC]`. Model catalog: see `notes/model_ids.md`.
- Unit as found 2026-12-13 `[HW]`: **Gen1 firmware V4.0.3** (CPU1 v1.01.11 build 1537, CPU2 v1.01.04
  build 0918). Updated to Gen2 V1.0.5 on 2026-12-13 — unit shows k6.0.5 = internal version `6.0.5` of the 1.0.5 image [HW]. Must be on Gen2 V1.0.5 before any capture/analysis on the unit (version match).
- Presets: exported 2026-12-13 from Gen2 fw 6.0.5 / QuickTone 2.6.7.16: `backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch`
  (1 267 456 B, sha256 e2387a43…3522, read-only; orig/ is write-protected — owner may copy it to orig/presets/). Single preset 1A "CT-RectoBeast": `backups/presets/20261213_gen2_v105_1A_CT-RectoBeast.mg30patch` (9 902 B, sha256 f587c7fb…b360).
  Taken after the update; unit was factory-reset before export (owner) → these are factory presets. Slot 3D since modified by batch saves.
(Gen2 firmware only works with Gen2 QuickTone. English-version firmware only for
English-version units.)

## P1 first look (fw 1.0.5) — extracted to `work/fw_1.0.5/`
- .bin starts with ASCII `NUX DFU` header; `NUX MG-30 DF…` string at 0x18 `[STATIC]`.
- Whole-file entropy 4.95 bits/byte; most 64 KiB windows 4–6.6, one at ~0x59b30a is 7.4,
  a zero-fill near the end. Not uniformly encrypted; may hold compressed parts `[HYPOTHESIS]` (B1).
- `FCFB` at 0x11a2c5f: possible embedded i.MX RT boot image `[HYPOTHESIS]`.

## Target facts
Known:
- 2× NXP i.MX RT crossover MCUs (Arm Cortex-M7). Exact parts UNKNOWN.
- 2× AKM AK4558EN codecs.
- 11 movable blocks: WAH, CMP, GATE, EFX, AMP, IR, EQ, S/R, MOD, DLY, RVB.
  Optional parallel routing exists only for post-FX (MOD/DLY/RVB).
- Firmware V5: Serial/Branch modes for Send/Return; Pro Scene; USB loopback;
  external footswitch tip/ring assignable to Scene UP/DN.
- Gen2: NAM loader (10 slots in AMP), MONO OCTAVE added as a MOD model, Scene Copy,
  new global settings.
- MIDI CC mapping is customisable via QuickTone (per NUX). No 5-pin MIDI DIN;
  a user review reports MIDI over USB `[HYPOTHESIS]` — verify.
- Delay/reverb tails are cut on preset change `[HW]` (owner observation).
- Controls: on-board footswitches, CTRL, EXP 1 jack, included dual footswitch,
  built-in expression pedal.
- Editor: QuickTone (desktop, Windows/macOS only). Presets export/import as files.

USB identity (2026-12-13, lsusb on Linux host) `[HW]`:
- VID:PID **1fc9:8260** (NXP VID), "NUX MG-30", bcdDevice 1.01, USB 2.0 high-speed (480M).
- 4 interfaces, all class 1 Audio, protocol 0x20 (UAC2): if0 Audio Control; if1 Audio Streaming
  (EP 0x83 iso IN 784 B); if2 Audio Streaming (EP 0x01 iso OUT 784 B + EP 0x81 iso IN 4 B feedback);
  if4 **MIDI Streaming** (EP 0x02 bulk OUT 512, EP 0x82 bulk IN 512). Interface 3 is skipped.
- **No HID and no vendor-specific interface.** The editor transport must be USB-MIDI (SysEx) `[HW]`
  (descriptor-level). QuickTone's hidapi strings are not used for the MG-30.
- **DFU mode** (UP+DOWN at power-on) `[HW]` 2026-12-13: re-enumerates as **9527:c157** "NUX MG-30 DFU"
  (non-NXP VID), bcdDevice 1.01, serial 2108271031 (differs from normal mode), one **HID** interface
  (report desc 33 B), EP 0x81 interrupt IN 64 B, EP 0x02 interrupt OUT 64 B, high-speed.
  Normal-mode serial is 230111153751.
- Linux: class-compliant. ALSA `hw:3,0,0  NUX MG-30 MIDI 1` (card number can change).

Unknown (fill in with tags):
- Preset file format; USB transport: USB-MIDI confirmed (above), SysEx message set unknown.
- Model ID tables and per-block allowed lists — QuickTone very likely contains them.
- Exact RT parts, load address, one or two images in the update.
- Which processor runs which blocks.

## Where to look first (Track A)
1. **Exported preset files:** export, change ONE thing, export again, diff.
   Repeat to map every field. Build `tools/preset.py` (parse + write).
2. **QuickTone app:** analysable without the pedal. Model name strings → nearby ID
   tables → per-block category lists and validation code. Check the framework
   first (Qt, Electron/JS, .NET); JS or .NET may be readable almost as source.
3. **USB traffic:** capture QuickTone ↔ MG-30 (QuickTone in a Windows VM with USB
   passthrough, capture with usbmon on the Fedora host). Map messages to preset
   fields. If it's MIDI SysEx, a small script can send presets without QuickTone.

## Where to look (Track B)
- i.MX RT flash images usually have a FlexSPI Configuration Block (`FCFB`) near
  0x400 and an IVT near 0x1000; the IVT gives entry point and load address. An
  update file may instead be a raw app image.
- Load NXP's SVD for the exact part into Ghidra (GhidraSVD / SVD-Loader-Ghidra).
- Audio is likely SAI + eDMA: SAI/DMA IRQ → block-processing loop → per-block
  dispatch. Look for function-pointer tables indexed by model ID or category,
  and for the preset loader's validation of model IDs per block.
- Cross-reference model-name strings in firmware with IDs learned in Track A.

## Layout
```
orig/            downloaded firmware, QuickTone installers, exported presets (read-only, untrusted)
work/            copies, extracted/carved files
captures/        USB captures (.pcapng)
ghidra/          Ghidra projects (firmware, QuickTone if native)
svd/             NXP SVD files
tools/           preset.py, sender scripts, Unicorn harnesses
notes/
  questions.md       A1–A7, B1–B7
  reference.md       this file
  preset_format.md   field map, with tags
  model_ids.md       ID → name → category → allowed blocks
  validation.md      where the per-block restriction is enforced
  routing.md         chain order, parallel post-FX, Branch S/R
  controls.md        footswitch/CTRL/EXP/scene assignments, MIDI CC map, action IDs
  spillover.md       scene vs preset behaviour, preset-change path, buffers
  resources.md       per-block memory/CPU preallocation evidence
  recovery.md        preset backup, factory reset, boot modes, debug port
  stuck.md           dead ends
```

## Tools
- Python 3 in `.venv` (run with `python3 -I` on anything in `orig/` or `work/`)
- binwalk v3, strings, xxd, ImHex / a hex differ
- Ghidra 12.x (JDK 25) + pyghidra-mcp; GhidraSVD
- Unicorn for function-level emulation
- Wireshark + usbmon; mido / python-rtmidi if the transport is MIDI
- Detect It Easy; then asar (Electron) or ilspycmd (.NET) depending on QuickTone

## Needs the physical MG-30 (ask the human)
- USB captures, sending test presets, observing results (P4, P5, P5b, P5c).
- Chip markings, debug (SWD) pads, boot-mode pins; flash readout if the update is encrypted.
- Testing any firmware patch and the recovery path.

## Ghidra (QuickTone 2.6.7.16)
- Project `ghidra/QuickTone` (auto-analysed, 471 s, 71 431 functions). Function list: `work/qt_2.6.7.16_ghidra/functions.tsv`.
- Query scripts in `tools/ghidra_scripts/`: QtFuncs, QtXrefs (refs to addrs), QtRefsFrom (calls+strings
  per function), QtDecomp. Run them with
  `analyzeHeadless ghidra QuickTone -process QuickTone.exe -noanalysis -readOnly -scriptPath tools/ghidra_scripts -postScript <S>.java <abs outfile> <addrs…>`

## QuickTone under Wine (2026-12-13)
- Wine 11.23 (wow64) runs QuickTone; MIDI via winealsa. Wine names the port
  "NUX MG-30 - NUX MG-30 MIDI 1"; QuickTone matches the exact name "NUX MG-30" (string list in exe:
  "NUX MG-30", "NUX MG-50", …) and never opens it `[HW]` (+winmm trace: only GetDevCaps, no Open).
- Fix: `tools/mg30_bridge [log]` = ALSA user client+port "NUX MG-30" ↔ kernel MG-30, logs SysEx hex
  (IN/OUT, timestamp). Start it BEFORE QuickTone.
- Gen1 QuickTone also links libusb-style functions (hid_submit_bulk_transfer…) `[STATIC]`, probably for DFU.
- Bridge bug fixed: direct sends to the kernel port fail with ENODEV unless subscribed → private
  "to device" port subscribed to MG-30 in. Round-trip verified with aseqsend `[HW]`.
- **Handshake** `[HW]`: QuickTone (Gen1 2.4.12.27) polls `f0 43 58 00 f7` every 1 s. Unit (fw 4.0.3)
  replies 45 B: `f0 43 58 10` + ASCII "v4.0.3" zero-padded + ASCII "MG-30" zero-padded + `f7`.
  (Full offsets → next session's protocol analysis; raw in captures/*.sysex.log.)

## Ghidra labels (2026-12-14)
- `ghidra/MG30fw` now carries `mg_*` names + plate comments for 98 master and 19 slave functions (source:
  work/p7/labels_t{4,3}.tsv, extracted from notes/firmware.md; applied with tools/ghidra_scripts/FwRename.java, which also
  created 20 missing functions). Re-apply after edits: `analyzeHeadless ghidra MG30fw -process <prog> -noanalysis
  -scriptPath tools/ghidra_scripts -postScript FwRename.java <tsv> <report>` (not -readOnly). Backup of the pre-rename
  project: scratchpad only (ephemeral). Known cosmetic issue: `mg_sysex_op0f_write` @0x737a created with size 1.
- Unicorn harness: tools/fw_emu.py (master, Cortex-M7, double-precision VFP via tools/fw_vfpdp.py), fw_audio.py (slot
  code + WAV), fw_render.py / fw_route_render.py (scenarios), fw_cpu.py (instruction counts), fw_patch_tests.py
  (emulator-only patch prototypes), fw_emu_tests.py (E1–E11 regression). Run with `.venv/bin/python`.
- Full master decompile (once, 939 functions): `work/fw_1.0.5/ghidra/dec_t4_all.c` (FwDecompAll.java); query one function
  with `tools/decfn.py <addr|name>`, its literal loads with `tools/fw_lits.py <entry>`. UI: `tools/fw_images.py`,
  `tools/fw_screen.py` (emulated screenshots), notes/ui_map.md. Patched builds: `tools/fw_build.py`, tests
  `tools/fw_build_tests.py <builds…>` (fw_router/ext/stomp/xslot/ui_tests.py per feature).
