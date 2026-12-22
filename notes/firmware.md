# Firmware notes (MG-30 EN Gen2 V1.0.5 only)

Tool: `tools/fw_unpack.py <fw.bin> work/fw_1.0.5/unpacked` → `stream_t3.bin`, `stream_t4.bin`, header record.

## Container (`NUX DFU`) `[STATIC]`
- 0x00 `NUX DFU`, u8 2 @7, u32 LE file length @8 (matches), u32 2 @0xC, VID/PID 9527:c157 @0x10
  (= DFU-mode USB ids), name `NUX MG-30 DFU` @0x14. 0x214 version `6.0.5`.
- TOC @0x224, entries (tag, u32 len, u32 off): TEXT (release notes, en/zh) @0x3bc len 0x8e3;
  BINA @0xc9f len 0x2cd8ab4; EXTR @0x2cd9753 len 0x100 = **all zeros**.
- BINA = 87 083 records × 540 B = 0x1C header + 512 data.
  hdr[0] = running bucket id (1..0x64, ~880 records each — progress only); hdr[3] = type;
  hdr[12:16] BE u32 = chunk index in the stream; last chunk of each stream has index 0xFFFFFFFF.
  No per-record checksum field (all other header bytes constant).
  - type 1: one record, file header: `~"NUXMG-306.0.5    "` (bytes are bitwise-NOT of ASCII),
    then u32 0x01586eed, u32 0x000ce2ba (meaning unknown; not CRC32/byte-sum/word-sum of
    streams, BINA or file — tested).
  - type 3: 30 392 chunks → `stream_t3.bin` 15 560 704 B (0xED7000).
  - type 4: 56 690 chunks → `stream_t4.bin` 29 025 280 B (0x1BAE400).

## B1 answer (provisional)
- **Update 2026-12-18 `[STATIC]`: the two u32 in the type-1 record are the image lengths**, big-endian at data +0x14/+0x18:
  0x00ed6e58 = stream t3 (slave) length, 0x01bae20c = stream t4 (master) length; the last 512-B chunk of each stream
  holds stale bytes of the previous chunk after that length (checked: identical) → not a checksum. Data name field =
  ~"NUXMG-306.0.5" (bytes XOR 0xff). Patched images keep both lengths (nothing appended) — consistent with the
  `[HW]` accepted flashes (core, core3). Remaining unknown: what the bootloader does with them (B7, not in the update).
- **Not encrypted** `[STATIC]`: both streams start with plain Cortex-M vector tables, contain
  readable NXP SDK source paths, ASCII strings, valid Thumb reset vectors.
- **No signature found in the container** `[STATIC]`: EXTR (256 B = RSA-2048 size) is zero-filled;
  no per-record MAC. The two u32 in the type-1 header are the only integrity candidates (unknown
  algorithm). Updater exe (`NUX Device Updater.exe`, JUCE) has no crypto/hash/signature strings
  (only JUCE/FLAC library CRC) `[STATIC, strings only]` → it most likely streams the 540-B records as-is
  over the DFU HID interface. Device-side checks live in the bootloader (first 256 KiB of each flash,
  not in the update) → unknown. `[HYPOTHESIS]` unit accepts any well-formed container; the two u32
  in the type-1 record may be a checksum the bootloader verifies (find out before any B7 patch).

## The two images `[STATIC]`
| stream | CPU (from SDK paths) | role (path) | SP | reset | version strings |
|---|---|---|---|---|---|
| t3 | **MIMXRT1176** | `SOFT\slave` (SAI, eDMA, SEMC, FlexSPI, LPUART) | 0x20040000 | 0x0003723d | `v1.01.11 built-0821` @0x386ff |
| t4 | **MIMXRT1052** | `SOFT\master` (USB device, eLCDIF, ADC/ADC_ETC, GPIO, PIT, XBARA, SAI, LPUART, FlexSPI) | 0x20027000 | 0x00028fa5 | `Firmware: v2.1.01Q0` @0x2a4dc, `v6.0.5` @0x2a8ba, `DFU=USB+CHANNEL` |
- Both link code at 0x0 (ITCM) + DTCM stack → a boot stage copies code into TCM `[HYPOTHESIS]`.
- Master = UI/USB/controls; slave = DSP (audio) `[HYPOTHESIS]` from driver set. Both bare-metal
  (`fsl_os_abstraction_bm.c`). Build host paths `Y:\Studio\MG-XX\MG-30\SOFT\{master,slave}`.
- t4 contains `FCFB` @0x1e0cc0 and @0x1e0cec (possible embedded boot image / FlexSPI config).
- Entropy (256 KiB/char, 0–9): t3 `78888884..... 5888888888885..0554.......37777774.74777447778`;
  t4 `6676561656656532..40..55544555555555445445455455514554555555555555555444444544655555555 50...02  1 12  1 1 266`.

## Toolchain / memory map `[STATIC]` + `[EMULATED]`
- Both images: ARM Compiler (Keil MDK) runtime: Reset → SystemInit → `__main` → init-table walker
  (slave 0x37264, master 0x28fcc) → `main`. VTOR = 0; code+RO in ITCM at 0, padded to 0x40000.
  App code ends at 0x3a516 (slave) / 0x30213 (master). NXP MCUXpresso SDK drivers, bare-metal.
- `tools/fw_initemu.py` (Unicorn) ran the init tables `[EMULATED]` → RAM dumps in
  `work/fw_1.0.5/ram_t{3,4}/`. Slave: DTCM 0x20000000–0x2000c933 (RW, decompressed),
  ZI OCRAM 0x20201000 len 0x154000. Master: DTCM 0x20000000–0x2000b12e + SDRAM ZI regions
  (0x80000000 len 0x177000, 0x80404c00 len 0x17933c, 0x8086e000 len 0x1738900, …),
  0x20030000 (0xc00 copied from image 0x2ca47), 0x80180000 (0x795c from image 0x263a3).
- **Both streams are flashed at +0x40000** (a 256 KiB boot region below is NOT in the update):
  master stream_t4 → 0x60040000 (122/124 overlay modules then contain their own slot's coef-page
  literal; offsets 0..0x30000 give ≤77/124) `[STATIC]`; slave stream_t3 → 0x30040000 (all 9 amp weight
  blocks then start with data; with offset 0 three are empty) `[STATIC]`. Flash part strings:
  MX25L12833F (16 MiB), W25Q16/32JV. Bootloader/HAB config not available (not in update) → B1 device
  side unknown.
- Ghidra project `ghidra/MG30fw` (programs `slave_t3_code.bin`, `master_t4_code.bin`), set up by
  `tools/ghidra_scripts/FwSetup.java` (layout from `tools/fw_layout.py`, SVD labels from
  `work/svd/`), extra functions from pointers `FwFindPtrs.java`. Exports:
  `work/fw_1.0.5/ghidra/funcs_t{3,4}.tsv` (entry,size,ncallers,name,callees,strings,periph,ram refs).
  Query: `tools/ghidra_q.sh <t3|t4> FwDecomp.java <out> <addrs…>`; `tools/fw_calltree.py`;
  `tools/fw_peek.py <t3|t4> <addr> [n] [--str]`.

## Slave (RT1176) = AMP / NAM processor `[STATIC]`
- `main` 0x2ce5c: init, then loop: wait until sample counter `*0x2000c894 >= 0x30` (DMA IRQ adds 8)
  → 48-sample blocks; calls 0x2dc3c (read command from master), 0x13ce8 (model state machine),
  0x2dcdc, 0x146d8(1) (refers "USER AMP 01"). GPIO DR_SET/CLR 0x4000 toggle = CPU-load indicator.
- 0x2dc3c: command struct at `*0x20006274`: byte +3 = amp id (&0x3f, bit6 → 0), bytes +0x1c..+0x23 =
  8 params (≤99, or bit7 → &0xf); mapped to slots via table `0x200022bc[id*16]`. Reload trigger.
- **AMP descriptor table** 0x2f9fc, 0x20 B per id, ids 0x24..0x3f (`FUN_147b4` loader,
  `FUN_13cc0` switch per id): {weights ptr, size, init fn, fn, 0, 0, fn, fn}.
  - 0x24..0x2c: 9 built-in amps, weights in slave flash 0x307b8000 + n*0x16000 (= stream 0x778000+).
  - 0x2d..0x35: placeholders (same as 0x2c data/fns 0x14bd1/0x14fc1).
  - 0x36..0x3f: **10 NAM slots**, weights in SDRAM 0x80760000 + n*0x2000 (filled at runtime);
    loader checks magic bytes at +0x26..0x28 (`N ? X`).
  - ids < 0x24 → `FUN_14084(id, …)` = call of the **classic-amp table** 0x20001240 entry `id` (+0xc = process fn) `[STATIC]`;
    table built by `FUN_13fd6` → emulated (tools/fw_slave_emu.py): **36 distinct process fns** for ids 0..35, id 0 = 0x13fad
    (`bx lr`, AMP off), entry {id, coef size, coef ptr, process, init, …, memset/memcpy helpers, work 0x1000, work SDRAM
    0x80320000 + id×0x1000} `[EMULATED]` 2026-12-18.

## Master (RT1052) = effects DSP via per-block code overlays (B2/B3 core) `[STATIC]`
- Master flash XIP 0x60000000; stream_t4 at 0x60040000. Boot copies (`FUN_c00a`, `FUN_bfe4`,
  `FUN_c1f6`; memcpy = `FUN_3900(dst,src,n)`), as stream offsets: 0x90000→SDRAM 0x80260000 (0x150000,
  all overlay modules), 0x52000→0x803b0000 (0x8000), 0x5a000→0x803b8000 (0x36000, shared tables),
  0x200000→0x8066e000 (0x200000), 0x0→0x80000000 (0x8000, then memcmp = self-check),
  0x1780000→0x80190000 (0x4000).
- Effect models are **position-dependent code modules** (8 KiB: code page + coefficient page) kept in
  SDRAM. Each processing block has a fixed **slot**: 4 KiB ITCM code window + 4 KiB DTCM coef window
  + its own OCRAM/SDRAM work area. Model change = copy the model's record (list of {dst,src,len}
  triples; len with src 0 = zero-fill) into the slot (`FUN_ee3c` schedule, `FUN_edac` state machine:
  0 run / 1 fade-out from history buffer / 2 muted while loading), then call ITCM window directly.
- Module literals contain the slot's absolute addresses (e.g. 0x20029000, 0x20208000) → a module is
  **linked for one slot**; the same effect exists as separate builds per slot (same coefficient page,
  different code page). Tool: `tools/fw_models.py` → `work/fw_1.0.5/models.txt`.

| slot fn | preset byte (bit6=off, &0x3f=model) | ITCM | DTCM coef | work RAM | table (stride) | entries | block: index ranges |
|---|---|---|---|---|---|---|---|
| 0x14ae0 | +0 | 0x38000 | 0x20028000 | OCRAM 0x20204000 (16K) | 0x271e4 (0x3c) | 6 | **WAH** only |
| 0x14c94 | +1 | 0x39000 | 0x20029000 | OCRAM 0x20208000.. (~30K) | DTCM 0x2000094c (0x6c) | 23 | **CMP**: 0–3 comps, **4–22 = EFX(B) drives** (19) |
| 0x14ff4 | +2 | 0x3a000 | 0x2002a000 | OCRAM 0x20210000 (32K) | DTCM 0x200014e0 (0x54) | 36 | **EFX**: 0–20 drives/T-Wah, **21–35 = MOD models** |
| (slave) | +3 | – | – | – | slave 0x2f9fc | 64 names | **AMP** (slave RT1176) |
| 0x15c3a | +4 | resident 0x15e0c | – | – | – | – | ? (GATE/S-R?) |
| (slave) | +5 | – | – | – | – | – | **IR/CAB** (slave, 0x2a11c) `[HYPOTHESIS]` |
| 0x1538c | +6 | 0x3b000 | 0x2002b000 | OCRAM 0x20218000 (32K) | 0x21dc8 (0x54) | 36 | **MOD**: 0–15 mods, **16–35 = EFX models** |
| 0x157e0 | +7 | 0x3c000 | 0x2002c000 | SDRAM 0x80200000 (0x60000) | 0x26690 (0x3c) | 9 | **DLY** only |
| 0x15a44 | +8 | 0x3d000 | 0x2002d000 | OCRAM 0x20240000 (256K) | 0x256c8 (0x48) | 14 | **RVB**: 0–6 reverbs, **7–13 = delays** (no DUOTIME) |
| 0x140ca | other struct byte0 (<6) | resident 0x144f8 | – | – | – | – | EQ? `[HYPOTHESIS]` |
- Names: per-block display lists in SDRAM image 0x80186450 (`tools/fw_blocklists.py` →
  `work/fw_1.0.5/block_models.tsv`). **Firmware model index = QuickTone list index** (EFX 15=T-Wah,
  13=ST SINGER, 16–20 Gen2 drives; MOD/DLY/RVB match) `[STATIC]`. QuickTone's extra lists explain
  themselves: **DLY(B) (7, no DUOTIME) == firmware RVB 7–13**; **EFX(B) (19, no Touch Wah) ==
  firmware CMP 4–22** (count match; 13 of them confirmed by shared tables).
- Slot functions all share: fade/crossfade state machine, history buffer (0x408 samples), 8-sample
  blocks, called from the eDMA audio IRQ path `[STATIC]`.
- **Goal 1 implication** `[STATIC]`, needs `[HW]`: cross-category placement already exists in firmware
  tables: CMP←drives, EFX←MOD, MOD←EFX, RVB←delays. Reachable by preset byte alone if QuickTone or
  the device UI doesn't already expose it (QuickTone has the B-lists, so maybe it does). Not in
  tables: WAH elsewhere, DLY←reverb, anything←AMP/IR (slave), reverb outside RVB (256 KiB OCRAM
  work area exists only there). Those need a module **re-linked for the target slot** (code literals
  hold slot addresses) + enough work RAM in that slot.
- [CORRECTED 2026-12-13, see E10: loader clamps ≥ count to 0] **No range check** seen in slot functions: id = byte & 0x3f (0–63) indexes tables of 6–36 entries →
  out-of-range ids read past the table (crash risk). Device preset-load validation not yet checked.

## Block "alternate type" flags = official cross-category feature `[STATIC]`
- `FUN_3738` (run on every preset/scene load) reads preset byte **+0x5d** and sets the UI min/max
  model index per block: bit3 → CMP range 4..22 (drives) else 1..3; bit4 → EFX 21..35 (MOD models)
  else 1..20; bit5 → MOD 16..35 (EFX models) else 1..15; bit6 → RVB 7..13 (delays) else 1..6.
  +0x5d bits0-1 go to the routing code (`FUN_146ee`, B4); bit2 used in `FUN_3d5c`.
- DSP side ignores these ranges (slot indexes table with byte & 0x3f). So for these four pairs the
  restriction is UI only, and the official way in is flag bit + model byte.

## Preset buffer layout seen from master code `[STATIC]` (live buffer = *0x20003688, 0x8e B/scene)
- +0 WAH, +1 CMP, +2 EFX, +3 AMP, +4 ?, +5 IR?, +6 MOD, +7 DLY, +8 RVB (bit6 = block off, &0x3f model);
  +9 used with value 0x19/0x14 (`FUN_6566`), +0xd/+0xe (WAH params?), +0x10..0x13 CMP params,
  +0x15..0x1a EFX params, +0x4c (&0x1f), +0x5b/+0x5c tempo (14-bit, 30..480 BPM), +0x5d flags,
  +0x5e (0xc B) and +0x6a (0x10 B) preset-global (copied once, not per scene).
- Storage: 128 presets × 0x300 B (3 scenes × 0x100, 0x8e used each), base `*0x69d8` (alt `*0x6a04`).
  Matches QuickTone's 3×0x8e chunks.

## B6 preset / scene change path `[STATIC]`
- Preset load `FUN_647a(n)` / `FUN_67d2(n)`: memcpy 3 scenes → scene buffer, then `FUN_6300(scene)`:
  memcpy scene → live buffer, `FUN_3738` (UI ranges), `FUN_3d5c`, `FUN_3f50` (UI page state). Sends a
  message {0xb|0xc, 0, n} via `FUN_8126` (to slave/USB?). **No DSP reset, no global mute on this path.**
- Scene change = `FUN_6300` only (same mechanics).
- DSP reacts per slot on the next audio blocks: if a slot's model id is unchanged → **no reload, state
  and tail kept** (`FUN_edac` returns 0). If changed → wet fades out (~0x7f blocks, history buffer),
  then dry passthrough while the record is copied incrementally (`FUN_ee3c`); the record's zero-fill
  triples clear the work buffers (DLY: SDRAM 0x80200000 len 0x60000; RVB: OCRAM 0x20240000 0x40000).
- Block off (bit6): input gated, model keeps running (trails); DLY/RVB pass the flag into the model.
  Others: 0x2580-sample (200 ms) run-out counter, then hard bypass.
- So the tail cut on preset change (owner `[HW]`) is explained when DLY/RVB **model differs** between
  presets (single instance per slot → old model must be unloaded). Prediction to test `[HW]`: same
  DLY/RVB model in both presets → tail survives (maybe with param jump). Spillover for different
  models needs a second instance (B6 option b): no spare ITCM window/work RAM in current layout
  (ITCM windows 0x38000–0x3dfff used; 0x3e000/0x3f000 free? check) → patch-heavy.

## B4 routing `[STATIC]`
- Block table DTCM 0x2000004c, 12 × {id, process fn, io (0x11 mono, 0x12 mono→st, 0x22 stereo)}:
  0 WAH 0x14ae1 · 1 CMP 0x14c95 · 2 EFX 0x14ff5 · 3 AMP proxy 0xea11 (send to slave / receive) · (ids 4 EQ, 5 GATE, 10 S/R confirmed by CTRL table, see B5)
  4 0x15c3b (EQ? resident) · 5 0x274b1 (GATE? on/off byte+5, params +0x32/+0x33) · 6 MOD 0x1538d (0x12)
  · 7 DLY 0x157e1 (0x22) · 8 RVB 0x15a45 (0x22) · 9 0xea89 (copy only: IR placeholder? IR runs on
  slave) · 10 S/R 0xeaa1 (params +0x53..+0x55) · 11 PATCH LEVEL 0xec49 (byte +0xb, level +0x58).
  Preset bytes +0..+0xb = per-block {bit6 off, model} for these ids `[HYPOTHESIS]` for 4/5/9/10/11.
- Order: 12-byte preset-global array (likely +0x5e, copied in `FUN_647a`). `FUN_146ee` builds the
  executor (12 × 0x1c-byte records: block, fn, io, in/out buffer ptrs from table 0x200000e8; buffers
  0x20011324..). Parallel: only for block ids **6/7/8** (hard-coded test), 2nd/3rd post block can be
  marked |0x10 if mask bit set (mask byte at +0xc of the order struct, from +0x5d&3 / preset) → its
  input pointers are set to the previous block's input; outputs mixed (`FUN_14a56`).
- Goal 2 patch idea: relax the `id ∈ {6,7,8}` test (one compare chain in `FUN_146ee`) so any block can
  take the previous block's input; mixing code is generic. Risk: io mode (mono/stereo) mismatches,
  and the mixer assumes MOD/DLY/RVB positions.

## B5 switches / CTRL `[STATIC]`
- Key scan `FUN_ba8` (called via `FUN_1b370` from the **audio DMA IRQ**): 8-column matrix, 3-bit
  column select on a GPIO (DR_SET/CLR bits 0x8000/0x10000/0x20000), 3 row inputs, 16-bit shift-register
  debounce per key → table 0x20014d00; jack-detect inputs (CTRL/EXP plugs) with 32-bit shift debounce.
  Event helpers `FUN_8b4/952/9f6/ad6` (press / release / hold 500 ms / 1000 ms, key pairs = combos).
- **Footswitch actions are hard-coded branch chains** in the UI page handlers (`FUN_240c` page 0,
  `FUN_148c` page 1, …; page table 0x2760c {id, fnA, fnB, fnC}). No action table to patch.
- **CTRL / assign action** `FUN_325c(preset byte +0x7a)`: low 5 bits index the lookup table at
  **0x29424** (ITCM const = patchable data): 0 none(0x7f) · 1 TAP(0xf) · 2 CMP(1) · 3 GATE(5) · 4 EFX(2)
  · 5 EQ(4) · 6 S/R(0xa) · 7 MOD(6) · 8 DLY(7) · 9 RVB(8) · 10 scene step(0xe) · 11 0xd · 12 WAH(0) ·
  13 0x10 · 14 0x11. Action codes < 0xb toggle `preset[code] ^= 0x40` (one block). Bit 0x20 of the
  index adds tap/scene variants. Callers: UI pages + EXP toe switch (`FUN_11348`). MIDI CC: not via
  this function (TODO find the CC handler, B5 last part).
- This confirms block ids: 0 WAH, 1 CMP, 2 EFX, 3 AMP, 4 EQ, 5 GATE, 6 MOD, 7 DLY, 8 RVB, 9 IR, 10 S/R,
  11 PATCH LEVEL.
- Goal 3 patch ideas: (a) data-only: retarget unused table entries (13/14) or extend the table to
  AMP(3)/IR(9) → same toggle code works for any block id < 0xb (IR = 9; AMP = 3 then relies on the
  slave honouring bit6). (b) multi-block toggles need a code change in `FUN_325c` (loop over a mask).

## MIDI (A6 device side) `[STATIC]`
- Byte-stream parser `FUN_12cfa` (ring buffer 0x800): CC → `FUN_12ca2` (sets flag[cc]=1, value[cc]
  in table 0x20016418: 128 flags + 128 values), PC → `FUN_12cc6` (preset load `FUN_647a(pc&0x7f)`,
  scene 0), SysEx → `FUN_d684` (dispatcher; contains "DFU=DOWN+UP+POWERON; RESET=UP+CTRL+POWERON;").
- CC mapping `FUN_d820(cc_map[], param[], shadow[], n)`: per parameter byte an assigned CC number; on
  CC the value is written **raw into the parameter byte** (&0x7f; for params ≥0x80 only low nibble
  replaced). Flag at +0x100 = query → reply `0xb00b`-tagged message. Callers 0xd8da/0xd93a/0xd9d4/0xdb70
  (parameter groups; not yet decompiled). If a CC is mapped to a block byte, CC can set model+on/off
  directly with no per-block range check.

## Status 2026-12-13 (P6 done, P7 largely done statically) and next steps
Answered `[STATIC]`: B1 (provisional), B2, B4, B5 (mostly), B6 (mechanism). B3 partly (per-slot RAM
in the B2 table). Open:
1. B1: meaning of the two u32 in the type-1 record (checksum over what?). Try: sum/CRC over the 512-B
   data parts only, per stream, CRC32 variants (`tools/fw_unpack.py` gives the streams).
2. [DONE 2026-12-13 → "MIDI CC map"] Callers of `FUN_d820` (0xd8da, 0xd93a, 0xd9d4, 0xdb70) → where the CC map lives (global / preset)
   and which parameter bytes are CC-addressable (A6). The query for these was not run this session.
3. [PARTLY DONE 2026-12-13 → "Slave IR handling"] Master↔slave link: how AMP/IR model + params reach the slave (`FUN_ea10` side, slave `FUN_2dc3c`
   reads struct at *0x20006274). Needed for "AMP/IR anywhere" and to confirm byte +3/+9 meaning.
4. [2026-12-13: see "B6 option b — spare slot resources" below] Spare resources for a 2nd DLY/RVB instance (B6 option b): ITCM 0x3e000–0x3ffff unreferenced
   (needs FlexRAM split from bootloader → unknown; RAM total suggests RT1062-class part).
5. Track A tests this enables (P5/P5c, need unit, one change at a time, after backup):
   a. set +0x5d bit4 + EFX byte 21..35 (MOD in EFX) via QuickTone if exposed, else hand-edited preset;
   b. RVB block with delay (bit6, 7..13); c. same DLY model in two presets → does the tail survive a
   preset change? (predicted yes); d. out-of-range model byte (e.g. EFX=40) ONLY after a), with
   factory-reset combo known (UP+CTRL at power-on) — risk of crash.

## SysEx op table (master t4) `[STATIC]` (2026-12-13, work/p4/fw/*.c)
- `FUN_d684` (MIDI SysEx entry): if `f0 43 58 70` (`FUN_d646`) → helper 0x81a0: handler = table[op] at RAM 0x200197f4 + op*9
  (`{u8 op, u32 read_fn, u32 write_fn}`), write_fn if mode byte == 1 else read_fn. Table filled at boot by `FUN_d50e`
  from const list @0x20008d8c (DTCM init data, terminator op 0x7f); default handler 0x6aaf = reply `7f 02` (unsupported).
  Full list: `notes/sysex_op_table.txt` (49 ops; R/W addresses). Ops not seen in captures but present: 03,04,05,0a,0e,12,13,16,17,
  50–55,60,61,6a,6b,6d,6e,70–72,75–78,7c,7d (map later from QuickTone xrefs / host tests).
- **0x0c write** (0x707e): slot = b6&0x7f (≤127), scene = b7&3, unpack 142 B → `FUN_68fa` → copy into edit buffer scene;
  after scene 2: name (16 @+106) + order (12 @+94) copied to globals, `FUN_6300(active scene)` applies. Ack `0c 03 slot ch 01`.
  **No model/param range checks** — `FUN_68fa` only sets routing byte(+93) bit2 = !(byte0 bit6) (WAH on) → so routing bit2 is
  derived; bits 0–1 = parallel mode `[STATIC]`.
- **0x0b write** (0x7164): `slot < 128` check, unpack, `FUN_68fa`, store; after chunk 2 `FUN_65e0` (persist) and if slot ==
  current → `FUN_647a` (reload). No model checks either. → A3/A4 device side: foreign/out-of-list model bytes are accepted
  by the transport; any limit must be in the DSP slot code (per-slot table sizes, §B2) — out-of-range index = risk of garbage
  coefficients/crash → test with an in-range foreign model first (e.g. a MOD model id that exists in EFX's table 21–35).
- **0x58** (R 0xb768 / W 0xb672): indexed item transfer, `index < count` (count @ [DAT_bb30]+0x1c), sub-op 0/1 = 8 KiB,
  2–6 = 128 B pieces into buffer DAT_bb3c(+0x18 / +0x2018 / +0x2098) → user IR library `[HYPOTHESIS]`. **Not** a generic memory read.
- 0x03 write (0x6cc8): stores 3 bytes into global struct +0x5b,+0x5c,+0x5a (both copies) and acks `03 02 …` → a global setting.

## MIDI CC map (A6 / goal 3) `[STATIC]` (2026-12-13, work/p7/*.c, tools/fw_cctable.py, fw_dis.py, fw_litref.py)
- Rx: `FUN_12ca2` — any `Bn cc vv` (**any channel**) → pending[cc]=1, val[cc]=vv&0x7f in struct 0x20016418
  ({pending[128], value[128], notify[128]}).
- Map table SDRAM 0x80187030 (init data): 22 groups {type, cc_ptr, live_ptr, shadow_ptr, count}; cc arrays = one RAM byte
  per target at **0x2001548c (86 B)**. Live base 0x20003770 = chunk byte 0. Groups:
  type 0x10 → bytes 0..11 (block bytes, `FUN_d93a`); types 0..11 → per-block param runs (+0xd WAH 2, +0x10 CMP 4,
  +0x15 EFX 6, +0x1c AMP 8, +0x25 EQ? 12, +0x32 GATE? 4, +0x37 MOD 6, +0x3e DLY 8, +0x47 RVB 4, +0x4c IR 6, +0x53 S/R 3,
  +0x57 2) via `FUN_d820`; singles: 0x11 → +0x59 (byte 89), 0x12 → +0x2ec (focus), 0x13 → +0x2fa (EXP pos),
  **0x14 → scene** (`FUN_d9d4`: val&3 → `FUN_6300`), 0x15 +0x96, 0x16 +0xa5, 0x17 +0x93, 0x18 +0x9b, 0x19 (`FUN_d8da`,
  → 0x20020b65). 12+65 params + 9 globals = 86 entries.
- **The map is a global setting, remappable over SysEx op 0x0f**: R (0x7341) replies `f0 43 58 70 0f 02` + 86 B + `f7`;
  W (0x737b) copies 86 B from msg+6 → 0x2001ae84, persists as storage record 0xf (`FUN_dd20(0xf,…,0x56)`), reloads
  into 0x2001548c (`FUN_dc8e`), ack via `FUN_6a66(0xf,3,…)`. Factory default (`FUN_be38`) = **identity map[i]=i**
  → matches the observed CC numbering (CC 0..11 blocks, 12..76 params, 77..85 globals, CC 80 = scene).
- Values: written raw (&0x7f). For bytes with bit7 set the low nibble is replaced. **No range checks.**
- Block byte via CC (`FUN_d93a` → `FUN_daa2`): if the model bits (&0x3f) changed → `FUN_36bc(block)` for CMP/EFX/MOD/RVB
  **sets or clears the +0x5d alt-range flag automatically** (model ≥ split: CMP ≥4, EFX ≥21, MOD ≥16, RVB ≥7; tables
  0x20003610..1c = {min,max,altmin,altmax}), then `FUN_da44` loads the new model's default params from the per-block
  defaults table (0x2000aa74 + blk*0x28: base +0x18, stride +0x1c, **index not bounds-checked** → out-of-range model =
  junk params read from RAM past the table; a memcpy, so it should not crash by itself). Only the bit6 (on/off) change → no reload.
  AMP (`FUN_3aaa`): model 0 → 1; model < 0x36 also sets the IR byte +9 from the auto-cab table 0x41a4[model*4].
- Duplicate CC numbers in the map: the pending flag is cleared by the first matching target → **one CC drives only one
  target** (no multi-block toggle via one CC) `[STATIC]`. Unused targets: assign a CC nobody sends (e.g. 127).
- Consequences: (1) MOD-in-EFX etc. = a single CC (`b0 02 15` = EFX → first MOD model, flag set by fw); no hand-edited
  preset needed for the first P5 test. (2) An external MIDI controller can toggle any block (bit6) or select a scene (CC 80
  default; remappable). (3) Footswitch/CTRL assignment is a separate preset-level mechanism (05_assign), not this table.

## Ops QuickTone never sends — classified (2026-12-13) `[STATIC]`
QuickTone 2.6.7.16 inline headers (`tools/qt_sysex_ops.py`, 5 device-class copies; MG-30 Gen2 copy = MK2 class
~0x4b8000–0x4c2000) send: 03 R/W, 05 R, 06 W, 07 W, 08 W, 09, 0b, 0c **R only**, 0d, 0f R/W, 10, 11, 12 W, 13, 14, 15,
16 W, 17 W, 18, 19, 58, 61 W, 62 W, 6a, 6b, 6c, 6d W, 6e W, 75 W, 7c R. Present in fw only:
| op | fw R / W | meaning | use |
|---|---|---|---|
| 0c W | 0x707f | edit-buffer write of one scene chunk (QuickTone only reads 0c) | **P5 tool** (no persist) |
| 0a R | 0x7003 | read **stored** scene chunk (scene buffer, `scene*0x8e`) of the current preset, b7&3 = scene | compare saved vs edit |
| 0e R | 0x72e7 | trivial echo reply | – |
| 04 R/W | 0x6d79 / 0x6dbf | R: `12 23 <lang?> 34`; W with magic `12 23 x 34` → `FUN_d190`+`FUN_d3e8`: sets **language** in the HW config block and **erases/programs flash 0x3f000** | **NEVER** |
| 76 R/W | 0x7eb5 / 0x7ed1 | raw 0x68-B **HW config block** (RAM 0x20015500 ↔ flash 0x3f000, + a 0x100-B block by variant) | **NEVER W** (R ok) |
| 77 R/W | 0x7da9 / 0x7dfd | magic `12 23 x 34`: **codec variant** 0 AK4558 / 1 PCM1840+AK4454 / 2 AK4619 → flash 0x3f000 | **NEVER** (no audio) |
| 78 R/W | 0x7e35 / 0x7e7d | same pattern, config byte +0x21 | **NEVER W** |
| 70 R/W | 0x9ca3 / 0x9cfb | **factory test mode**: 30 pages {name list, RAM values}: keys (UP/DN/CTRL 1/EX.KEYA/B), encoders, LEDs R/G, jacks, CODEC/TFT/EEPROM/DSP/SDRAM; W mode 2 = test flag | avoid |
| 72 R/W | 0x8063 / 0x80ab | R: meter/IO name strings (CPU1, RUN, GT-IN, OUT-L/R…); W mode 2: 16 floats → 0x2000a4dc (**IO gain trims**, default 1.0) | avoid |
| 50–55 | 0x135cf… | IR library alt. interface (`FUN_b480`: kind0 = 153 × 0x30 IR records = 25 cabs + 128 user IRs; kind2 = 8 KiB IR buffer); 51/52 stubs; 55 = 1-bit flag 0x20020b66 | not needed |
| 60 R | 0x7991 | read 0x80 B of the 0x664-B record (RAM 0x2001a7c8 = startup picture, see 60/61 below, not settings; USB mode not there `[HW]`; offset = 4×7-bit at msg+6). **Stock bug** `[EMULATED]`+`[HW]` 12-18: reply goes through the short-reply routine 0x6a66 (15-B buffer 0x2001909c, F7 at +0xe overwritten by the 198-B copy) → unterminated SysEx, host drops it; nothing arrives. Use op 0x5A sub 5 peeks instead (`mg30ed.py dumpram 0x2001a7c8 0x664 OUT`) | broken |
| 71 R/W | 0x27889 / 0x27897 | sub-ops 0/1/2; reads CC-target 81 (+0x96) and 0x20003680/81 | `[HYPOTHESIS]` |
| 7d R | 0x7a19 | 8-B status (`7f 3f` + live +0x1e/+0x27 + …) | – |
- **Safety rule**: never send 04 W, 76 W, 77 W, 78 W, 70 W, 72 W. 0x3f000 lies inside the first 256 KiB of flash
  (bootloader area, see recovery.md), so a bad write there may hit the recovery path itself. Not needed for any goal.
- Nothing here is a hidden routing/assignment/model-unlock command. Goal-relevant host paths stay: 0c W (edit buffer),
  0b W (store), CC map 0f, CCs.

## Assignment bytes 122..126 `[STATIC]` (2026-12-13, work/p7/fs_assign.c, f246.c)
- UI editor `FUN_843e` (encoder stepping via `FUN_9324(kind, ptr, excl1, excl2, max)`): 122 CTRL max 12; 123/124 max 14,
  mutually exclusive with CTRL and each other, 13↔14 auto-paired.
- 123/124 → `FUN_325c` in the EXP/ext-switch handler `FUN_11348` → **EX.KEYA / EX.KEYB** (external footswitch) actions.
- 125 → `FUN_11984` (EXP1), 126 → `FUN_11a8c` (EXP2, only if global +0x26 == 2): low nibble = target via table 0x11e38
  `[ff,0,2,3,6,7,8]` (1 WAH, 2 EFX, 3 AMP, 4 MOD, 5 DLY, 6 RVB; >6 → 0 = none), high nibble = param A/B of that model.
- Goal 3 summary: preset-level actions = CTRL + EX.KEYA/B (one block toggle or tap/scene each, table 0x29424; AMP/IR
  not in the table, indices >14 hit junk/no-ops), EXP1/2 targets fixed to 6 blocks × 2 params. Main footswitch functions
  are hard-coded (page handlers). → Multi-block or AMP/IR toggles need a patch (Track B), or an external MIDI
  controller via the CC map (one block per CC, any block incl. AMP/IR bit6).

## Parallel routing, exact rule (goal 2) `[STATIC]` (2026-12-13, work/p7/f146ee.c, exec.c)
- `FUN_146ee` (run each audio block via executor `FUN_14924`; rebuilds only if order+mask changed, memcmp 13 B — **no
  validation of the order array**): walk the 12 chain positions; the k-th block whose id ∈ {6 MOD, 7 DLY, 8 RVB}
  (k = 0,1,2 in chain order) is "member k". If k ≥ 1 and mask bit (k-1) is set (mask = byte 93 & 3), member k is
  parallel: its input = the input of **the block at the previous chain position, whatever block that is**.
- Mixing in `FUN_14924`: after a parallel member runs, out += previous position's out, and for the first parallel member
  of the group also out += its input (dry). Dry gain of members (`FUN_14a56` → model state +0x14): 1 for serial
  members, 0 for a parallel member and its predecessor (only takes effect if the predecessor is a member too).
- Each position has its own 8-sample out buffers (records 0x200000e4 + pos*0x1c: id, fn, io, inL, inR, outL, outR).
- **Preset-level consequence (Track A, no patch):** reorder the chain so that MOD/DLY/RVB #2 or #3 directly follows any
  block X → with bit0/bit1 set it runs parallel to X; mix = X_out + member_wet + X_in (dry). Examples: DLY ∥ EFX before
  the amp, RVB ∥ AMP (clean blend: amp + dry DI + reverb). Limits: only MOD/DLY/RVB can be the parallel branch, at most
  2 parallel joins, the dry X_in is always added once (cannot be removed without a patch), mono/stereo io mixing
  untested. Order with a duplicated/missing id or id ≥ 12 is accepted unvalidated → crash/odd risk, don't.
- Tests: notes/p5_plan.md T12.

## AMP / IR position on the master `[STATIC]` (2026-12-13, work/p7/proxy.c)
- AMP proxy `FUN_ea10`: if link flag == 1, input → send buffer (to slave), else send zeros; output = receive buffer
  from the slave (≥ 1 block = 8 samples later), then out R = out L. IR record `FUN_ea88` = gain-1 copy only.
- → AMP + IR (cab) are processed together on the slave at the AMP's chain position; the IR position in the order array
  has no audible effect `[STATIC]`. "IR anywhere" (e.g. cab after the delay) or "IR without amp in another slot" =
  slave-side change (Track B). AMP+IR as a unit can be moved in the order like any block.
- Parallel to AMP (p5_plan T12d): the AMP branch lags the dry path by ≥ 8 samples → comb filtering likely when mixed.
- Op 0x0d W (`FUN_7264`): body = 12 order bytes + byte 93, written raw to live +0x5e.. / +0x5d and the scene-buffer copy, then `FUN_6380(2)`; reply `0d 02` + echo. **No validation** `[STATIC]`; format `[HW]` (batch capture: reorder, f: series↔parallel = byte 93 02↔03).
- CC on a block byte is not a toggle: the whole byte (bit6 + model) is written, model 0 = BYPASS → an external controller must send `model` / `model|0x40` for that preset's model, otherwise it changes the model too `[STATIC]`. A pure on/off toggle per CC needs a patch (or a controller that tracks the unit's CC echo).

## Slave IR handling + master→slave link `[STATIC]` (2026-12-13, work/p7/slave_users.c)
- The slave keeps a mirror of the whole 0x8e scene chunk (`FUN_24fcc` memcpy 0x8e ↔ `*0x20006274`), so the link
  carries the full preset chunk, not just AMP fields.
- IR on the slave (`FUN_2a07c`, `FUN_2a11c`, `FUN_2a40e`): byte +9 bit6 = IR off (wet 0 / dry 1.0), id = +9 & 0x3f:
  1–8 = cabs with mic (+0x4c) × position (+0x4d) variants (index (id-1)*24 + mic*3 + pos), 9–19 → single IRs 0xc0+,
  21–24 → 0xb6+id, **20 = USER IR** (index +0x51, ≤ 0x97 → 0xf0+idx), 25 = special (+0x4c + 0x170). +0x4e/+0x4f/+0x50 =
  IR params (≤100, default 50: level / low / high cut tables).
- AMP id with bit6 → 0 on the slave (bypass path `[HYPOTHESIS]`: id 0 handled by `FUN_14084`). So **AMP off + IR on =
  cab-only** at the AMP's chain position (preset level; test: CC 3 = model|0x40 with IR on). IR before AMP or IR in a
  different chain position needs slave + master changes (single slave stream).

## B6 option b — spare slot resources (2026-12-13) `[STATIC, weak]`
- No literal load points into ITCM 0x3e000–0x3ffff or DTCM 0x2002e000–0x2002ffff (fw_litref; aligned-word hits there
  are instruction bytes and the flash offset 0x3f000). The six slots use ITCM 0x38000+n*0x1000 / DTCM 0x20028000+n*0x1000
  (n = 0..5) → **two more 4 KiB code + coef window pairs look free** (n = 6, 7), assuming the bootloader's FlexRAM split
  keeps ITCM up to 0x3ffff (the app never writes IOMUXC_GPR16/17 → bootloader/fuses decide; unknown).
- Work RAM for a 2nd DLY: SDRAM (DLY already uses 0x80200000 len 0x60000; SDRAM is large). A 2nd RVB needs ~256 KiB
  (RVB uses OCRAM 0x20240000) → SDRAM only, slower. CPU headroom per 8-sample block: unknown (needs HW timing).
- → Spillover with different models (2 alternating DLY/RVB instances) or a 7th/8th slot is plausible on memory, but is a
  large code patch (slot manager, executor, model loader) — Track B, after B7.
- Correction 2026-12-13: CTRL table entries 13/14 are in use (actions 0x10/0x11); the only spare entry is 15 (dup WAH). Indices 16–31 read past the 16-B table. See notes/patch_designs.md.

## B1 — updater side resolved `[STATIC]` (2026-12-13, Ghidra project `ghidra/Updater`, work/updater/*.c)
- `NUX Device Updater.exe` (sha256 in work/updater; copy of the one in the V1.0.5 zip) file check `FUN_00417070`: reads the
  0x23c-B header, checks magic `NUX DFU` + byte 2, shows Product/Version from the TEXT part, compares version numbers;
  if hdr byte 0x13 == 2 also reads the 0x3bc-B header incl. EXTR (0x100 B → +0x3c8). **No checksum, hash or signature
  check of the data.**
- Update `FUN_00417c70`: `hid_open_path` (DFU HID), flush reads, then for each of (BINA len / 0x21c) records: read 540 B
  from the file and send it **unchanged** as 9 HID output reports of 0x41 B: `00 01 <part 0..8> 00 <60 data bytes>`
  (5 retries per report). **No reads/acks from the device during the transfer**; "success" = all writes succeeded.
  EXTR u32 #0 = seconds to wait after the transfer (0 in V1.0.5).
- → The two u32 in the type-1 record are forwarded to the bootloader untouched; if anything verifies them, it is the
  bootloader (not in the update file, not readable offline). A rejected image would not be reported by the updater —
  only the device's behaviour (display / reboot / stays in DFU) would show it.

## [EMULATED] confirmations (2026-12-13, tools/fw_emu.py + fw_emu_tests.py, output work/p7/emu_results.txt)
Harness: Unicorn on master code + init RAM, live buffer 0x20003770 loaded with preset 1A scene 1, I/O + flash + UI stubbed,
slot "model loaded" bytes synced (FUN_14628 gate), block process fns replaced by tag writers (out = 2^pos) for the mix test.
- **2026-12-17 `[HW]` caveat for E1/E2:** the real unit clears non-adjacent parallel bits in the active scene (preset_format.md "Byte 93 parallel-bit sanitizer"); the emulation did not run that code path.
- E1 op 0x0d order `GATE WAH CMP MOD EFX DLY AMP …` + b93=1 → DLY input = MOD out = EFX input; members [3, 5|0x10, 10];
  dry flags EFX/DLY = 0; executor: DLY out = DLY + EFX + MOD (dry). **DLY ∥ EFX confirmed.**
- E2 order `… MOD DLY AMP RVB …` + b93=2 → RVB ∥ AMP: RVB out = RVB + AMP + DLY(dry). **Confirmed.**
- E3 op 0x0f identity write (storage record 0xf written) → CC 2=21: EFX byte 0x15, b93 0x10; CC 2=5 restores b93 0;
  CC 1=9 → bit3, CC 6=20 → bit5, CC 8=8 → bit6. **Auto alt-flag confirmed.** (Default params for the new model come
  from runtime-filled tables → zeros in emulation; on the unit they will be the model defaults — not emulated.)
- E4 op 0x0f remap target 7 → CC 20: CC 7 ignored, CC 20 sets DLY byte. **Remap confirmed, persisted (record 0xf).**
- E5 CC 80 = n → scene select byte 0x20003a8e = n.
Tags for T02–T05, T07, T08, T12 predictions upgrade from `[STATIC]` to `[EMULATED]` (audio itself still `[HW]`-pending).
- E6 op 0x0c write of kit t06_edit_efx_mod (3 chunks) → live EFX 0x15, b93 0x10, order intact; **no storage write** → edit-buffer tests are non-persistent `[EMULATED]`.

## HW config block (flash 0x6003f000 ↔ RAM 0x20015500, 0x68 B) `[STATIC]` (2026-12-13, work/p7/cfg.c)
- Boot `FUN_1709e`: copies 0x14 B from 0x6003f000; compares with panel IDs `BF039WVE` / `TXW397059S0` (0x28f7c) → +0x21 =
  TFT variant → selects the LCD init sequence. +0x20 = codec variant (AK4558 / PCM1840+AK4454 / AK4619, `FUN_41dc`),
  +0x22 = language; +0x28 (32 B) variant string. Written only by ops 04/76/77/78 (see "Ops QuickTone never sends").
- Nothing about update integrity / the two header u32 → B1 not helped. Confirms the NEVER rule: a wrong value = wrong
  display/codec init (no picture / no audio) from the next boot, and the block lies in the bootloader's flash area.
- E7 `FUN_325c(index)` for 0..31 (CTRL / EX.KEYA/B action) `[EMULATED]`: 0 none; 1 TAP (no buffer change); 2 CMP, 3 GATE,
  4 EFX, 5 EQ, 6 S/R, 7 MOD, 8 DLY, 9 RVB, 12 WAH = toggle bit6; 10 = scene up, 13 = scene up, 14 = scene down (all wrap 1↔3;
  checked from scenes 1/2/3); 11 = global +0x38 := 2 (mode, meaning unknown). Out-of-UI: 15/17/19/30/31 = WAH toggle, odd 21–29 = EFX
  toggle, even 16–28 = nothing. **No crash, no AMP/IR** → AMP/IR on a switch needs the table patch (patch_designs.md).

## Out-of-table model indices — risk per slot `[STATIC]` (2026-12-13, tools/fw_oor_models.py → work/p7/oor_models.txt)
Each model entry = copy records {dst, src, len} (code window, coef window, work RAM) used by the slot loader. Bytes past
the table decoded the same way:
- **No copy (loader copies nothing → old code stays, junk params; lowest risk):** EFX 36–42, 46, 53; CMP 55–60, 63; RVB 46.
- **DANGER (wild dst/len, MB–GB copies → memory corruption / hard fault):** all other out-of-range indices, incl. every
  WAH ≥ 6, MOD ≥ 36, DLY ≥ 9, RVB ≥ 14 (except 46), EFX 43–45, 47–52, 54–63. CMP 23–54 even copies into **EFX's**
  windows (0x3a000 / 0x2002a000) → cross-slot corruption.
- Master-side defaults copy (`FUN_629a`) for out-of-range models only reads junk RAM (harmless) `[EMULATED]` (EFX 36–63 →
  0x2001a9a3–0x2001aa60).
- **CORRECTION (E10, `[EMULATED]`):** the slot loader *is* range-checked. Each slot ctl struct = {wanted, loaded,
  requested, count, phase} with count = table size (WAH 6, CMP 23, EFX 36, EQ 5, MOD 36, DLY 9, RVB 14); `FUN_edac` forces
  any request ≥ count to model 0 (bypass) before it is used as an index. The "DANGER" table above only describes what the
  bytes past the tables contain; the loader never reaches them. Out-of-range model → that block goes to bypass. Residual
  risk: UI name/parameter lookups by model index (defaults copy reads junk harmlessly; name display not checked).
  Same model requested as loaded → `FUN_edac` returns 0 = keep running, no reload (spillover basis) `[EMULATED]`.
- E9 `[EMULATED]`: preset change `FUN_647a` (14A→14B, 6A→6B) writes only the scene buffers/live buffer + UI; **no write to
  DLY/RVB work RAM, slot ctl structs, code or coef windows** → tails are decided solely by the slot loader (`FUN_edac`).
- E11 `[EMULATED]`: **the whole P5 kit (42 files, incl. the 542-message dump) through the real entry points** (SysEx
  `FUN_d684` after op-table init `FUN_d50e`, CC `FUN_12ca2`+`FUN_daa2`, PC `FUN_12cc6`, all 128 factory presets in the
  emulated store): **0 faults; only t08_ccmap_* write storage** (record 0xf). Control: replaying QuickTone's captured
  import (capture o) triggers `preset_persist` + flash erase/program → the detector works. (Limits: DSP audio, slave CPU,
  display not emulated.)

## [EMULATED] audio — spillover (2026-12-14, tools/fw_render.py, WAVs in work/p7/audio/, numbers in spill_results.txt)
Real DLY/RVB slot code (overlay modules from the stream, loader records applied), firmware preset change `FUN_647a`
mid-signal. Harness additions: Cortex-M7 double-precision VFP emulated in Python (tools/fw_vfpdp.py, Unicorn lacks it);
two boot-time tables assumed (crossfade 0x20027534, 512-sample fade-in envelope 0x20200804 — only affect fades).
- DIGITAL DELAY on 1A: echoes at 352.7 ms and 705.4 ms (= model's computed time) → model code runs correctly.
- **14A → 14B (same DLY+RVB models): no gap at the switch, tail continues** (energy 0.75–2.5 s = 1.7× no-switch, new
  preset's params take over).
- **6A → 6B (DLY 7 → 1, RVB same): DLY tail cut to 0** (model reload); RVB tail continues but with 6B's decay/level
  (ratio 0.03 vs no-switch; 6A → 6A control = 1.000 → the switch itself does not touch the reverb).
- → Spillover rule confirmed in emulation: same model id = tail survives, parameters jump to the new preset's values;
  different model = that block's tail is cut. For seamless spillover keep model **and** decay/level similar.

## Ops QuickTone uses — classified (2026-12-14; fw handlers work/p7/ops_rest*.{c,txt}, QuickTone callers qt_send_callers.txt)
| op | dir | meaning | tag |
|---|---|---|---|
| 03 | R/W | **tempo**: live +0x5b/+0x5c (14-bit BPM) + +0x5a (tempo mode), mirrored to the scene buffer | `[STATIC]` |
| 05 | R | status/info block from 0x2000a92c | `[HYPOTHESIS]` |
| 06 | W | preset select (`FUN_6688` + `FUN_647a`) | `[STATIC]` |
| 07 | W | preset copy/move inside the store (0x300 B at 0x80190000 + n*0x300, then load) | `[STATIC]` |
| 08 | W | flag 0x20020b67 + `FUN_b576` (QuickTone caller without strings) | `[HYPOTHESIS]` |
| 09/10/11 | R/W | per-preset user IR: header 36 B / IR data / tail | `[STATIC]`+`[HW]` |
| 0b / 0c / 0d / 0f | | stored chunk / edit-buffer chunk / order+b93 / CC map | `[EMULATED]` |
| 12 | R/W | preset name (16 B, live +0x6a) | `[STATIC]` |
| **13** | R/W | **control assignments** raw: b6 CTRL (+0x7a), b7/b8 EX.KEYA/B (+0x7b/+0x7c), b9+b10 EXP1 target/param (+0x7d), b11+b12 EXP2 (+0x7e), b14–b17 → +0x7f..+0x82 (EXP ranges?); **no validation** | `[STATIC]` |
| 14 | R/W | 26-B global block 0x2000a2cc (global settings page; QuickTone caller = settings UI). Encoding: 2 B big-endian → 3 septets (2+7+7 bits). **+0x11 = USB routing mode: NORMAL 0x01, RE-AMP 0x12** `[HW]` 12-18 (menu diff + op 14 W applies live, audio probe confirms both ways; RAM only, not persisted by op 14). Tool `tools/usb_mode.py`, `dev.py usbmode` | `[STATIC]`+`[HW]` |
| 15 | R/W | current preset number (+ per-preset flag 0x2001a094) / select | `[STATIC]` |
| 16 | W | user-IR import step (QuickTone: "Choose a wav file to load.") | `[STATIC]` |
| 17 | W | per-preset flag 0x2001a094[slot] = b6&1 then reload (`FUN_67d2`); called from the scene UI ("Scene:1/2/3") | `[HYPOTHESIS]` (scene mode, "Pro Scene"?) |
| 18/19 | R/W | globals 0x2000362c / 0x20020b61 (QuickTone callers without strings) | `[HYPOTHESIS]` |
| 58 | R/W | indexed IR-library transfer | `[STATIC]` |
| 60/61 | R / W | 0x664-B record 0x2001a7c8 (R in 0x80 chunks); 61 W writes chunks to flash with erase + progress "%.2f%%" — QuickTone's "Import the Startup Picture" path → **startup picture** | `[STATIC]` |
| 62 | W | host-connect handshake (QuickTone "MIDI Device Change" routine; seen `62 01 02 06 07 10` → `62 03`) | `[HW]`+`[STATIC]` |
| 6a/6b/6c | R/W | IR library: data / tail / 24 headers (same layout as 10/11/09) | `[STATIC]` |
| 6d/6e | W | IR library management (wav import UI; 6e resets IR params to defaults 0x32/0x64) | `[STATIC]` |
| 75 | R/W | 8 B at 0x200195dc | `[HYPOTHESIS]` |
| 7c | R | 10-B status | `[HYPOTHESIS]` |
- Goal-relevant: **op 0x13** is the direct, validation-free way to set CTRL / EX.KEY / EXP assignments in the edit
  buffer (what QuickTone uses). Out-of-UI values behave as in E7 (`[EMULATED]`). Nothing hidden for routing/models/spillover.

## [EMULATED] audio — routing (2026-12-14, tools/fw_route_render.py, work/p7/audio/route_*.wav, route_results.txt)
Real chain executor `FUN_14924` with all master blocks real (GATE, WAH, CMP, EFX T SCREAM, EQ, S/R, MOD CE-1, DLY DIGITAL,
RVB HALL on preset 1A); **AMP proxy replaced by a passthrough** (slave CPU not emulated → no amp/cab sound); output tapped
before PATCH LEVEL (its level table is boot-filled). Orders set with the real op 0x0d handler.
- serial_stock: peak 0.51 · dly_par_efx (b93=1): peak 0.72 · rvb_par_amp (b93=2): peak 1.02 (dry + "amp" + reverb sum)
  · serial_dly_after_efx (same order, b93=0): peak 0.47 → the parallel joins audibly change the mix as predicted.

## Slave AMP bypass → cab-only (T14) `[STATIC, strong]` (2026-12-14, work/p7/slave_*.c)
- Slave audio: SAI IRQ `FUN_2991c` → per-8-sample `FUN_29bfc`: control link = SysEx-like frames (f0…f7, 0x20 B/block)
  inside the SAI stream (`FUN_2529e` rx, `FUN_25166` tx); amp+IR stage `FUN_29e64` (gain → IR convolution `FUN_29ec0`);
  amp model runs in the main loop on 48-sample blocks (`FUN_13ce8` → `FUN_13cc0`).
- Amp id from preset byte +3: bit6 (off) → id 0 (`FUN_2dc3c`). Classic-amp table (36 × 0x38, built by `FUN_13fd6` from
  const list 0x2446c): **entry 0 process fn = 0x13fad = `bx lr`** (no-op) and processing is in place on one buffer →
  AMP off = signal unchanged → IR stage still applies (byte +9 bit6 = IR on/off) → **cab-only path works** (T14).
- Full slave audio emulation not attempted (neural amp weights/NAM, 48-sample main-loop scheduling) — out of scope.
- 2026-12-18 slice `tools/fw_slave_emu.py`: IR bank = flash 0x30080000 → SDRAM 0x80000000 (0x320000 B, `FUN_2d23c`), IR n at
  0x80000000 + n×0x2000 → IR stage 0x20002bb4 +0x4c (`FUN_2a3a6`/`FUN_2a3ea`), process `FUN_2a11c(in, out)`. IR off →
  output == input `[EMULATED]`; IR on → output 0 (3 attempts, notes/stuck.md) — stopped.

## CPU headroom (B6 b) `[EMULATED]` instruction counts (2026-12-14, tools/fw_cpu.py → work/p7/cpu_results.txt)
Budget: 600 MHz / (48 kHz / 8) = 100 000 cycles per 8-sample block. Counts are instructions, steady state, sine input.
- Heaviest model per slot: WAH OCTAVE 2.5k · CMP #6 5.0k · EFX DETUNE 5.7k · MOD ROTARY 8.0k · DLY DUOTIME 9.4k ·
  RVB ROOM 11.3k (RVB HALL 11.3k, SHIMMER 11.1k); medians 1.3k–3.8k.
- Whole chain (executor + resident EQ/GATE/S-R/PATCH + heaviest model in every slot): **47.8k instr/block = 48 % of the
  budget at CPI 1.0, 72 % at CPI 1.5** (CPI unknown: FP latency, SDRAM delay-line traffic; UI/USB run in the gaps).
- A 2nd DLY + 2nd RVB instance (for spillover across different models) adds up to ~20.7k (worst) → 69–103 % → only
  safe with lighter models or one extra instance (e.g. a 2nd RVB ≤ 7.8k = PLATE class). Memory windows exist (B6 b).
  → Spillover-across-models patch is CPU-plausible but tight; needs `[HW]` cycle measurement (GPIO toggle / DWT).

## P8-prep investigations I1–I9 (2026-12-14; scripts work/p8/*.py, decompiles work/p8/*.c)
- **I3 self-check** `[STATIC]`: boot `mg_boot_copy_c` copies flash 0x60040000 (0x8000) → SDRAM 0x80000000 and memcmps =
  **SDRAM test** (flag 0x20003680+0x40), not code integrity. `FUN_ff10`: **CRC32 (table 0x252c8) over flash 0x60040000
  len 0x1940000** → 0x20013474 → hex string 0x20019044 → shown on a UI page (`FUN_23e0c`, glyph sprites). Display only,
  never compared. Stock value = 0xec776a69 (crc32(stream_t4[:0x1940000])) `[STATIC]` → **on-device proof of which image runs**.
  Not equal to the header u32s (0x01586eed / 0x000ce2ba) → B1 unchanged.
- **I2 code space / MPU** `[STATIC]`: MPU (`FUN_f020`): all regions XN=0 (executable); 0x60000000 flash, 0x80000000 SDRAM and
  0xc0000000 = TEX2 device/uncached (!) → SDRAM work RAM is uncached (CPI impact for SDRAM delay lines); ITCM 0–0x20000 and
  DTCM 0x20000000–0x2003ffff normal cached-attr; OCRAM 0x20200000 (256 KiB) B only. Free code: **ITCM image padding
  0x30214–0x37fff (~32 KiB, zeros)**, provided the bootloader copies the full 0x40000 (stream padded to 0x40000 for both CPUs
  → likely, `[STATIC, weak]`). Free DTCM 0x2002e000–0x2002ffff (B6 b). Test on unit before relying on it: T-boot2 below.
- **I1 spare preset bytes** `[STATIC, weak]`: imm-offset scan (master + slave) + emulator watch: 122–126 assignments, 127–130
  EXP ranges (`FUN_843e` +0x7f/+0x81 pointers). **131–133, 135 (0 in all 384 factory scenes) and 136–141 (u16×3, not a byte
  sum/checksum) have no code access found** on either CPU; whole-chunk memcpy only (store/load/scene/slave mirror) → they
  persist. Per scene ×3 = up to 30 B per preset. **`[HW]` 2026-12-17 (T-spare, bytes 131/132/133/135):** survive 0x0c +
  scene switch, 0x0b store (slot 32D) + power cycle, and the on-unit SAVE (live → flash carried a new pattern); no other
  byte changed. QuickTone export not tested (file = same records our dump reads). 32D restored.
- **I4 executor** `[STATIC]`: `FUN_146ee` compares 13 B (order + b93&3) with its copy; on change it **fades out via the
  0x408-sample history buffer** (`FUN_14628`) then rebuilds. Records 7 words: [0..1] = prev out L/R, [2] io, [3] fn, [4] io2,
  [5..6] in L/R ptr, [7..8] out L/R (fixed per position). `FUN_14924` per position: clip/NaN guard (`FUN_148e8`) on in and out,
  fn(inL,inR,outL,outR), parallel mix out += prev out (+ in once). MOD/DLY/RVB carry an internal **dry gain** (state +0x14,
  `FUN_14a56`) → in a parallel lane it must be 0. → A router = new builder (inputs/outputs per lane + mix ops) + small new
  executor; DSP code untouched; reuse the fade for glitch-free route changes.
- **I5 AMP latency** `[STATIC]`: proxy `FUN_ea10` sends in → link buffer, returns the slave's previous output; the slave
  processes 48-sample blocks → AMP lane lags ≥ 48 samples (1 ms) + link pipeline. Exact value: `[HW]` click test.
- **I7 UI** `[STATIC]`: 800×480 eLCDIF, double-buffered **element list** (128 × 12 B: u16 x, y, type, image id …), renderer
  `FUN_103b6` redraws changed elements from bitmap tables; text = glyph image ids (`FUN_23e0c`: '0'–'9' → 0x47c+, 'A'–'F'). New UI =
  placing existing images (block icons, glyphs, stock parallel-route images). `FUN_15f14`/`FUN_15ef2` = bit-banged 8-bit serial
  writes (panel/peripheral), 542 callers. LEDs not yet located. **Full UI map: notes/ui_map.md (M7-off, 2026-12-14).**
- **I8 module relocation** `[STATIC]`: modules make **no external calls** and use no movw/movt addresses; per module only
  literal words into its DTCM coef window / work RAM (code page) and pointer words in the coef page (DLY ~4, RVB ~33/module,
  delay-line taps) → relocation = rewrite words in the slot address ranges (high-confidence by value range). A new slot also
  needs a cloned slot function + work RAM (2nd DLY: SDRAM; 2nd RVB: SDRAM, uncached → slower).
- **I9 interplay** `[STATIC]`: 0x0d / QuickTone reorder writes only order + b93 → lane data must be keyed **by block id**
  (not position) to survive reorders; scene change rewrites the live chunk → rebuild + fade (stock path); 0x0c writes the
  full chunk → editor tool can set lane bytes.
- **Unit tests to add (P5 kit):** T-boot1 = flash an image with one changed string (bootloader accepts a modified image? CRC on
  the info page changes); T-boot2 = string placed in padding 0x30214+ and referenced → is the padding loaded; T-spare =
  write bytes 131–141 via 0x0c, save, reload, export; T-lat = click through parallel AMP/dry route, record output.
- **Preset storage (for the extension record)** `[STATIC]` (work/p8/storage.c, pload.c): RAM image 0x80190000 = 128 × 0x300
  (3 scenes × 0x100, chunk 0x8e + **0x72 unused tail per scene**). Store `FUN_4300(n)` / `mg_preset_persist`: erase flash
  sector **0x61f00000 + n×0x1000**, program 0x300 (rest of the 4 KiB sector stays erased, 0xd00 B more free); IR data
  0x24e0 B at 0x61800000 + n×0x3000. `FUN_4158` copies scene bytes 0x5a–0x5c (tempo) flash→RAM per scene. Global/settings
  records are in an **I2C EEPROM** (`mg_storage_write(id, buf, len)` → `FUN_aabc(0xa0, id<<7, …)`, 128-B pages: id 0 =
  0x1a B, 1 = 4 B, 2 = globals 0x664 B, 0xf = CC map, 0x1f6 = 0x16 B).
  → Extension data per scene fits in the **0x8e–0xff tail** of each scene slot: persisted by the stock store, never sent by
  QuickTone (0x0b writes 0x8e only) → a QuickTone write leaves a stale tail → guard with magic + CRC of the 0x8e chunk.

## Parallel-bit sanitizer FUN_114c + byte 93 bit2 (2026-12-17)
- `FUN_114c` (control side, called from the refresh routine `FUN_12ec`, which also runs `FUN_35cc` alt bits): lists the
  chain positions of MOD/DLY/RVB (ids 6/7/8); clears +0x5d bit0 unless pos1−pos0 = 1, bit1 unless pos2−pos1 = 1
  (stores at 0x11a8 / 0x11d4); sets the |0x10 member markers (UI chain view) only for adjacent pairs. `[STATIC]` disasm;
  stock emulation (tools/fw_parfree_tests.py, op 0x0d → FUN_114c) reproduces all four `[HW]` T12 results `[EMULATED]`.
  The audio builder `FUN_146ee` has no check → only this function blocks DLY∥EFX / RVB∥AMP.
- `FUN_68fa(chunk)` (boot, per chunk): b93 bit2 := WAH on (byte 0 bit6 clear). Explains the 12-13 vs 12-17 backup
  diff (18 factory chunks had a stale bit2; the 12-17 backup has 0 mismatches) `[STATIC]` + `[HW data]`.
- Patch **P-par** (`fw_build.py parfree parfree` → work/fw_patched/parfree, 8 B: NOP.W at 0x11a8 and 0x11d4): bits kept,
  routing DLY∥EFX / RVB∥AMP built `[EMULATED]`. Expected side effect: the unit chain view does not draw the split for
  non-adjacent pairs (markers set only in the adjacent branch) — cosmetic `[STATIC]`. Not flashed.

## Footswitch / block LED driver (M7) — 2026-12-17 `[STATIC]` + CTRL path `[HW]`
- Refresh `FUN_4420` (no static caller; timer/table-called): if UI page byte *0x20003680 == 0x13 (factory-test LED page) →
  `FUN_470c` (16 test values at struct(*(0x20003688+0x34))+10, written by op 70 W mode 1 entry 3); else `FUN_4628` (UP LED
  status/blink state machine, idx 0x0f/0x10/0x11) + `FUN_44ac` (8 block LEDs from block bit6, GLOBAL 0x0a, SAVE 0x0b,
  DOWN.G 0x13, CTRL 0x15/0x16). Then 8-B shadow new 0x2000a950 vs old 0x2000a948 (`FUN_a670` compare); on change → I2C
  dev 0xC0 regs 1..6 via `FUN_ad90`→`FUN_a970` (chip family unknown `[HYPOTHESIS]`, 2-bit-ish masks → PCA955x-like?).
- `FUN_444e(idx, on)`: set/clear bits per {byte, mask} table at 0x20000804 (2 B per idx). Test-page label → idx list 0x20000844.
  | LED | idx | byte/mask | LED | idx | byte/mask |
  |---|---|---|---|---|---|
  | DOWN.R | 0x12 | 4/0x15 | DOWN.G | 0x13 | 4/0x0a |
  | UP.R | 0x0f | 3/0x15 | UP.G | 0x10 | 3/0x0a |
  **Correction `[HW]` 2026-12-18 (stomp LED test): physical LED of shadow byte 3 (idx 0x0f/0x10/0x11) = DOWN, byte 4
  (idx 0x12/0x13/0x14) = UP — the DOWN/UP labels in this table are swapped.** Mask 0x15 = orange on DOWN, UP, CTRL `[HW]`.
  | CTRL.R | 0x15 | 5/0x15 | CTRL.G | 0x16 | 5/0x0a |
  Blocks: COMP 0x08, EFX 0x04, AMP 0x06, IR 0x02, EQ 0x07, MOD 0x03, DLY 0x01, RVB 0x00; GLOBAL 0x0a, SAVE 0x0b.
- CTRL LED (`FUN_44ac`): preset byte 0x7a &0x1f → function type table; type 1..10 = block → LED on iff block on. `[HW]` 12-17:
  CTRL assigned to a block → LED toggles with the block, colour **orange** (which idx/mask = orange not separated `[HYPOTHESIS]`).
  Unassigned CTRL → all off `[HW]`. DOWN.R (0x12) has no normal-mode writer → free for patches.
- Patch hook for stomp LEDs (M3/M7): after `FUN_44ac` in `FUN_4420`, call `FUN_444e(idx, stomp_led(sw))` (or OR into
  0x2000a950) — the change-detect + I2C push then happens for free. Op 70 W / test flag not needed.

## DFU update timing (2026-12-20, usbmon during the core6 reflash, bus 5 dev 4) `[HW]`
- 15.6 s of transfer captured: 4556 OUT reports (64 B, EP 0x02), host gap p50 0.78 ms, device S->C p50 0.22 ms, but a
  ~137 ms stall about every 72 reports (= 8 records = 4 KB of data) → device sector erase+program dominates
  (~11k sectors × 137 ms ≈ 25 min). A native Linux flasher would save the VM/clicks, not the transfer time. Only a
  partial update (changed records only) would be fast; bootloader behaviour for that = unknown (B7), owner decision.
- Capture: captures/ or work/captures/dfu_core6_timing_20261220.pcapng (filter usb.bus_id==5 && usb.device_address==4;
  other devices' 2 s periodic reports are on other buses).
- **Linux flasher** `tools/mg30_flash.py` (2026-12-20): handshake (OUT 0x56+63×00 → IN 00 00 00 "20200322"), reopen, 2 s, then
  every BINA record unchanged as 9×64-B reports `01 part 00 00 +60 B` (hidraw write 00+64). Dry run vs the capture:
  handshake + 4555 data reports IDENTICAL `[HW capture]`. Guards: official sha or REGRESS_OK sha, header magic/len/VID:PID,
  no HID report IDs, --live --yes, double Ctrl-C. **First live run 2026-12-20 (core7): WORKED `[HW]`** — postflash CRC
  A387C3F6, read-back == reference.
  Owner runs it (`! … --live --yes`); unit must not be attached to the VM (QEMU monitor `device_del mg30dfu`).
- **Partial updater** `tools/mg30_partial.py` (2026-12-20, dry run only): rec 0 (type-1 header, identical in all builds incl. the
  two u32 → not a checked content sum) + all 8 records of every changed 4 KB sector (chunk idx // 8). official→core6 = 22
  sectors / 177 records (~5 s), core5m→core6 = 12 / 97 (~3 s). Base proven by `check BASE` (unit CRC over USB, token 15 min).
  **Gate = B7:** each stream's last chunk has index 0xFFFFFFFF → the bootloader may place chunks sequentially (running
  pointer) instead of by index; then a partial update writes to wrong addresses (app broken → full DFU flash). Live needs
  --accept-b7-risk. Resolve first: read-only dump of the bootloader (first 256 KiB of flash, XIP 0x60000000) via op 0x5A PEEK
  on a patched unit → Ghidra: how the record index maps to the flash address.

## Startup picture (boot image) `[STATIC]` + `[EMULATED]` 2026-12-22 (tools/bootpic.py, tools/fw_bootpic_tests.py)
- **op 0x61 W** (0x7ad4): page -> 11 (progress), unpack 0x84 B = {u32 offset LE, 128 B} into the 256-B page buffer
  0x200195f0 (+offset&0xff); offset%4K == 0 -> erase flash +0x1b5d000+offset (FUN_af88); every 2nd chunk program 256 B at
  +0x1b5cf80+offset (FUN_b094 -> FUN_b018; both under the Scissors flash guard); progress G18+0x2d; offset+0x80 == 0xbb800
  -> done: G18+0x2e = 1, timer 0x2000a8a4+0x48. Reply op 61 mode 3, 1 byte: 2 = chunk ok, 3 = done.
- Done handler (0x2020): copies global settings G8+4..6 -> save buffer 0x20019d78 and G8 (0x2000a2cc, 26 B) -> 0x2001aedc,
  FUN_9a44 (save), back to the previous page.
- **op 0x14** R (0x7cb4, reply via 0x7a66) / W (0x7cd4): 26 B global settings at G8 = *(0x20003688+8) = 0x2000a2cc (RAM).
- Boot screen FUN_10bb8: G8[5] != 0 -> FUN_102aa full-screen copy from **flash 0x61b5d000**, 800x480 RGB565 LE,
  source **row-major** (y*800+x), transposed into the column-major framebuffer `[EMULATED]`; G8[5] == 0 -> stock logo.
  Unit 12-22: G8[5] = 0 (stock logo) `[HW]` (peek). Region 0x1b5d000..0x1c19000 is outside bootloader/HW config/presets.

## NAM upload (QuickTone side) — first look 2026-12-22 `[STATIC]`
- QuickTone 2.6.7.16 embeds NeuralAmpModelerCore (strings: "Unsupported root architecture", "Plain WaveNet has only
  submodel 0", "Params vector does not match expected size…"); file filter "*.image;*.nam;" in FUN_005a4940 (file
  dialog; ".image" = startup picture?), "USER AMP" in FUN_005c23e0 / FUN_00672b70.
- Worker class NamFileThread (vftable 0x0b799880, started in FUN_00495770): run() = FUN_00b22350 -> FUN_00b34860,
  FUN_00b411f0, FUN_00b41d80, then copies two 1024-float buffers (0x0b9c0fc0 -> 0x0b9b8f98.., 0x0b9b8fa0 -> 0x0b9b7f98..)
  and calls progress callbacks; no training/fitting strings in the exe -> QuickTone RUNS the .nam model on the PC
  (preview / level match?) `[HYPOTHESIS]`; the device payload + SysEx op are NOT found yet.
- Device: slave (RT1176) has 10 NAM slots (AMP ids 0x36..0x3f, "USER AMP"), weights SDRAM 0x80760000 + n*0x2000.
- Next: USB capture of one QuickTone NAM upload (VM) -> op + payload; compare payload with the .nam weights (json).
- **2026-12-22 SOLVED `[HW]`** (capture captures/20261222_nam_upload_5150.pcapng + firmware 0xb672/0xb768/FUN_6b2c):
  op 0x58, 7-bit LSB-first bitstream body {kind 0, slot 0..9, sub, type, u32 off, u32 total, data}; write sub 3 =
  128-B record (name 32 B | 03 01 | f32 1.0 @52 | 5x50 @100), write sub 1 type 3 = 8 KiB item = NAM A2 **Lite submodel
  weights as float32 LE**, zero-padded, 136-B pieces (first piece sent twice by QuickTone); read sub 4 = record,
  read sub 0 = 8 KiB item. tools/mg30_nam.py regenerates both QuickTone uploads byte-identically; own upload of
  "5150 Red + TS9" to slot 3 confirmed, read-back of slots 1/2/3 == the files' Lite weights `[HW]`.
  QuickTone works with the Scissors firmware `[HW]`.

## User IR import (QuickTone COLLECTION) — SOLVED 2026-12-22 `[HW]` + `[STATIC]`
- QuickTone FUN_004ac350: WAV -> 48 kHz/24-bit mono (FUN_00afe6d0, 48000.0f, 24, 1) -> first 2048 samples ->
  FUN_004aa290: gain g = 10^(-(log10 sqrt max|X|^2 + log10 sqrt min|X|^2)/2) over bins 136..1023 of a 16384-point FFT
  (= 1/sqrt(max|X|*min|X|), 398 Hz..3 kHz) — exact (0.0000 dB) on 5 captures -> reversed float32 -> FUN_004ac610 op 0x6a
  (64 x 128 B, addr7(slot, off, 2)); display curve FUN_005657a0 (600 log columns, peak-hold, height 305) -> FUN_004ac950
  op 0x6b (1200 B + 80 pad, addr7(slot, off, 1)). tools/mg30_ir.py: IR data within 1.5e-5 rel (max 0.00013 dB) of
  QuickTone's on all 5 captures; display curve approximated (~5 % of full scale; display only `[HYPOTHESIS]`).
- Selecting a COLLECTION slot for the current preset: CC 9 = 25 (CAB model COLLECTION), CC 66 = slot-1 `[HW]`
  (the pedal's own selector did not offer it, owner 12-22).
- `[HW]` 12-22: read-back of QuickTone's slot 1 == our conversion (3e-6 dB); own upload to slot 6, read-back identical;
  A/B by CC 66 switching slot 1 <-> 6 while playing: identical (owner), noise test slot audibly different.
- Hang/stuck note in stuck.md resolved by the static RE (gain rule).
