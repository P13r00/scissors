# Preset format (A1, A2). Started from static analysis; P2 diffing needs real exports.

## .mg30mk2patch "all presets" file `[STATIC]` (FUN_004c8320 / FUN_004be900)
- Size 0x135700 = 128 records × 0x26ae (9902) bytes. No header, no checksum (size is the only check).
- Record layout:
  | off | size | content |
  |---|---|---|
  | 0x000 | 4 | preset id |
  | 0x004 | 3×0x8e (426) | preset data: 3 chunks of 142 bytes. A chunk is selected by a "current index" byte, so the 3 chunks are probably the 3 scenes `[HYPOTHESIS]`. |
  | 0x1ae | 4 | IR present flag (0 = no user IR) |
  | 0x1b2 | 0x4c | IR metadata / name (`" ir name:"` log) `[HYPOTHESIS]` |
  | 0x1fe | 0x2000 | IR data (the legacy format stored a WAV here) `[HYPOTHESIS]` |
  | 0x21fe | 0x4b0 (300 dwords) | unknown, passed to IR upload FUN_004bdc30 |
- Within each 142-byte chunk, bytes 0x0c..0x58 are byte-sized fields that import masks to
  0x0f if bit7 is set. These are probably the per-block model/type/on fields `[HYPOTHESIS]`.
  P2 diffing will map them.
- Legacy size 0x12c800 = 128 × 0x2590, converted on import.

## Transport: MIDI SysEx `[STATIC]` (class NuxMidiTransmissionMG30MK2, FUN_004ba690)
Write preset chunk: `f0 43 58 70 0b 01 <slot> <chunk 0..2> <213 bytes packed> f7` (222 bytes).
- Packing: each pair of bytes b1,b2 → 3 bytes: b1>>6, ((b1<<8|b2)>>7)&0x7f, b2&0x7f (FUN_004b7b00).
- Sent with timeout 1000 (ms?) and a reply callback (FUN_004ba8e0), so the device acks `[HYPOTHESIS]`.
- Not yet found: the read/dump request messages (needed for a Linux-native dump). Next place to
  look: the other methods of NuxMidiTransmissionMG30MK2 and xrefs to FUN_00b0e360 (the send helper).

## Gen2 export files (fw 6.0.5 / QuickTone 2.6.7.16), 2026-12-13
- Single preset `.mg30patch` = 9 902 B. All-presets `.mg30patch` = 1 267 456 B = 128 × 9 902 B exactly. `[STATIC]`
- The 1A single-preset file appears byte-for-byte at offset 0 of the all-presets file → bank file = 128 fixed-size
  records, slot order presumably 1A,1B,… (only slot 0 checked). `[STATIC]`
- Same layout as the bank file on disk; no extra container header. Next (P2): split the 128 records, diff them, map fields.

### First batch diffs (backups/presets/20261213_batch/, consecutive single-preset exports of 3D) `[STATIC]` file diffs
- Bank record 11 ≈ 3D (3 B differ vs `3d_edited`) → slot order 1A,1B,1C,1D,2A,… very likely. `[STATIC]`
- 3D original → edited (post MOD/DLY parallel→series + AMP gain +1): offs 97, 239, 381 (stride 142 → likely 3 per-scene
  copies of a routing byte). parallel again (01) flips the same 3 bytes back → routing byte ×3 `[STATIC]`.
  AMP gain +1 NOT visible here → check (maybe not saved before export, or scene-local). `[HYPOTHESIS]`
- 02 reverb off: 1 B @12 (block on/off area in header?). 03 amp→Brit 2000: 13 B from @7 (model id + param defaults).
- 04 EFX before EQ (block order): offs 101-102, 243-244, 385-386 (again ×3, stride 142).
- 07 scene 2 gain min: @153, @174; 08 gain max: @174-175 → gain value 16-bit? at @174 (scene 2 region). 
- 05_assign and 06_scene: no export file (06 impossible: export resets to scene 1). Assignment change in batch capture only.
- 05 assignment (1A, footswitch 2 DLY → AMP): 05_1A_button_2_dly == original 1A export (0 B diff). dly→amp: offs 130, 272, 414
  (×3, stride 142 again), value 5 → 3. → FS2 target is a block index: AMP=3, DLY=5 `[STATIC]` file diff.
  FS left/middle (preset/scene up/down) not exportable as assignments (owner). Capture p: those presses = 10 pkts.
- Working layout hypothesis: 3 × 142-B per-scene records starting ~@88 (routing @97, order @101, FS2 @130 in scene 1).
  `[HYPOTHESIS]`

### Gain resolved from existing exports (2026-12-13, no re-capture needed) `[STATIC]` file diffs
- Scene records start at **offset 0**, stride 142 (scene1 @0, scene2 @142, scene3 @284); scene2 bytes 150.. repeat scene1 bytes 8..
  So routing = scene+97, order = scene+101/102, FS2 target = scene+130 (all ×3).
- AMP gain = scene+32 (1 B, 0..100): 3D scene2 @174: 21 → 0 (07 min) → 100 (08 max). Scene1 gain @32 = 21 in orig AND in
  3d_edited → the capture-e "+1" was never saved (matches index: "not saved"); not a format problem.
- AMP model = scene+7 (25 → 24 Brit 2000) and its params scene+32..39 changed in scene 1 ONLY → amp model is scene-local. `[STATIC]`
- Side effects still unexplained `[HYPOTHESIS]`: scene+11 0x47→0x07 (bit6 cleared) on first gain edit in scene 2;
  scene+33 61→65 at gain max; 02 reverb off sets bit6 at @12 (0x02→0x42). Bit6 may be an on/off or "scene-edited" flag.
- Optional on-unit check (when back): gain change in scene 1 by a known step, export → confirm @32 and the bit6 / +33 side effects.
- 2026-12-13 owner check, 1A "Sextape Deftones" scene 1, exports gain 30 / gain 31 (work/presets/09_1A_scene1_gain{30,31}, sha 8ffee111…):
  the two files are BYTE-IDENTICAL, both with scene1 @32 = 30 → offset +32 = gain CONFIRMED for scene 1 `[HW]`+`[STATIC]`.
  The "31" did not reach the export, the second time a +1 step was lost (see capture e) → open question: does a 1-step edit
  not mark the preset dirty, so QuickTone exports/saves the old state? `[HYPOTHESIS]`. Scenes in this preset have different amp
  models (+7: 9 / 1 / 1) → amp model per scene confirmed again `[STATIC]`. 1A here ≠ factory 1A (8 789 B differ) → owner loaded another preset.
- Owner re-test with explicit Save (work/presets/09_1A_scene1_gain71, sha dcfa6151…): 30 → 71 changes ONLY @32 (30→71).
  → scene1 gain = +32 `[HW]`+`[STATIC]`, no side bytes. The +11 bit6 / +33 changes in 07/08 are NOT caused by a gain
  edit as such (maybe a first edit in a non-current scene, or another knob) `[HYPOTHESIS]`. Lesson: always press Save explicitly before export.

## P4 transport decoded (2026-12-13, captures a/d/e/f/batch/n/o/p; tools/usbmidi.py, tools/mg30_sysex.py)
**Correction:** scene chunks start at record offset **4** (bytes 0..3 = slot number, u32 LE, 0..127). All 384 chunks
read from the unit (op 0x0b) equal `record[4+ch*142 : 4+ch*142+142]` of the bank export `[STATIC]` (capture vs file).
So the "scene+N" offsets above are record-relative; **chunk offset = record offset − 4**. Chunk fields (chunk-relative):
| chunk off | field | evidence |
|---|---|---|
| 0..11 | 12 block bytes, index = block id (AMP=3, CAB/IR?=9, RVB=8, DLY=5 per FS2); low bits = model, **bit6 = bypassed** | CC echo + exports `[STATIC]` |
| 28..35 | AMP params 1–8 (28 = gain, 0..100) | CC 0x18–0x1f echo = chunk 28–35 after amp change `[STATIC]`, gain `[HW]` |
| 93 | routing byte (post-amp MOD/DLY: 02 = series, 03 = parallel `[HYPOTHESIS]` from f + f2) | op 0x0d + exports |
| 94..105 | block order: 12 block ids in chain order (e.g. 00 05 01 04 02 03 09 0a 06 07 08 0b) | op 0x0d = these 13 bytes `[STATIC]` |
| 106..121 | preset name, ASCII, 16 B (3D: "LT UBER CHUNK") | `[STATIC]` |
| 126 | FS2 target block id (record 130) | `[STATIC]` |
- IR part: record 0x1ae = u32 IR flag + 32-B IR name (op 0x09; unit sends "--------" when flag 0, QuickTone stores zeros);
  0x1fe = 8 192 B IR data (op 0x10); 0x21fe = 1 200 B (op 0x11, sent as 1 280 B; last 80 B are QuickTone junk). 17/128 factory
  presets carry an IR (slots 0-3,8-11,27,80-83,109-111,115). All verified byte-exact `[STATIC]`.

### Message set `[STATIC]` (captured traffic, fw 6.0.5 / QuickTone 2.6.7.16)
Frame `f0 43 58 70 <op> <mode> <body> f7`; mode 00 read req, 02 read reply, 01 write, 03 write ack. 8-bit data packed 2→3.
| op | read req body | reply / write body | meaning |
|---|---|---|---|
| (no 70) `f0 43 58 00 f7` | – | `10` + "6.0.5" + "MG-30" | version |
| (no 70) `f0 43 58 60 f7` | – | `60` "MG-30" … 0a | device name (+ current slot?) |
| 0x62 | write `01 02 06 07 10 …` → ack `03 01` | | host hello/handshake |
| 0x14 0x15 0x0f 0x18 0x19 | empty | small global blobs (0x15: `0a 02 54` = current slot 0x0a …; 0x0f: 0..0x55 list) | globals `[HYPOTHESIS]` |
| 0x09 | slot + 7×00 | slot + packed 36 B | IR flag + IR name |
| 0x0b | slot ch + 6×00 | slot ch + packed 142 B | stored preset scene chunk |
| 0x0c | 00 ch + 6×00 | slot ch + packed 142 B | **edit buffer** (current preset, unsaved) |
| 0x0d | empty | 13 B raw: order[12] + routing | live block order/routing; **write 0d01 seen** (QuickTone reorder) |
| 0x10 / 0x11 | 6-B addr (2·slot as 14 bit; offset = b11<<9\|b9<<7\|b10, unit 2 B / 1 B) | addr + packed 128 B | IR data / IR tail |
| 0x6c | idx 0..23 | idx + packed 36 B | 24 user-IR names ("--------" = empty) `[HYPOTHESIS]` |
| 0x58 | 3-B addr (`00 00 10`, step 2) + 167×00 | addr + 157 B | address-based read of an unknown region — **check in fw: a generic memory read would help B-track** `[HYPOTHESIS]` |
| 0x7e | – | unit→host notify: `7e 02 <op> 00 <slot> …` (op 0b = preset edited, 0d = order/routing changed) | host then re-reads 0c×3 + 09 |
- Import of one preset (capture o) = 09 write → 64× 10 write → 10× 11 write (last ack `11 03 03` after ~130 ms = commit) →
  3× 0b write (slot ch). Every write is acked (`<op> 03 …`). Save in QuickTone = the 3× 0b writes only.
- Short MIDI: PC `c0 nn` both ways = preset select (unit 1A→3D sends c0 0b; QuickTone selects with c0 nn). Unit sends CC
  `b0 <cc> <val>` for every on-unit edit: CC 0..11 = block bytes 0..11 (raw, incl. bit6; e.g. stomp press → `b0 07 07`,
  RVB off → `b0 08 42`), CC 0x18–0x1f = AMP params (chunk 28–35), CC 0x42/0x45/0x46 = chunk 76/79/80 (CAB params?),
  CC 0x4e = focused block id, CC 0x4f = EXP pedal position, CC 0x50 = scene (QuickTone sends 01/02, unit sent 00),
  CC 0x4d (QuickTone sent 0x32 at start; unknown). → CC↔chunk-offset is a **table**, not a constant shift (matches fw
  `FUN_d820(cc_map[], param[] …)`, notes/firmware.md MIDI) `[STATIC]`.
- In the batch capture most edits came FROM the unit (CC + 7e), i.e. the owner edited on the unit; only reorder (0d01),
  scene select (CC 0x50) and saves (0b01) came from QuickTone. Host→unit param edit message (if not CC) is still unseen.
- Codec + builder: `tools/mg30_sysex.py` (dry run only). selftest: rebuilds capture o's 78 write messages from the 1A export,
  77 identical, 1 differs only in the 80 junk pad bytes; build-dump = the 542 read requests of capture a, all identical.
  A Linux-native backup (read all) and import is therefore possible without QuickTone once the unit is back (send via amidi).

## P2 chunk map (2026-12-13, tools/preset.py; bank stats over 128 factory presets + CC echoes) — chunk-relative
| off | field | tag |
|---|---|---|
| 0..11 | block bytes, block id order 0 WAH,1 CMP,2 EFX,3 AMP,4 EQ,5 GATE,6 MOD,7 DLY,8 RVB,9 IR,10 S/R,11 PATCH; model = low 6 bits (per-category index, BYPASS=0), bit6 = bypassed | `[STATIC]` |
| 12..88 | param area: for each block in id order **1 count byte + fixed slots**: WAH 2, CMP 4, EFX 6, AMP 8, EQ 12, GATE 4, MOD 6, DLY 8, RVB 4, IR 6, S/R 3, PATCH 2 (count offs 12,15,20,27,36,49,54,61,70,75,82,86) | `[STATIC]` stats: each count byte is fully determined by that block's model (cond. entropy 0) and never exceeds its capacity; ends exactly at 88 |
| 89..92 | 89: 19..86 (mostly 50), 90: 0/3, 91: 0/1, 92: 1..125 (120 most common → BPM?) | `[HYPOTHESIS]` |
| 93 | routing (factory values 0,2,3,4) | `[STATIC]` |
| 94..105 | block order (12 block ids) | `[STATIC]` |
| 106..121 | name (16 B ASCII) | `[STATIC]` |
| 122 | CTRL assign (fw `FUN_325c`, table 0x29424: 8 = DLY) | `[STATIC]` fw+file |
| 123..126 | **123/124 = external switch EX.KEYA/EX.KEYB action** (same action table as CTRL, `FUN_325c`, UI range 0..14, 13↔14 paired); **125 = EXP1 target, 126 = EXP2 (external pedal) target**: low nibble 0 none,1 WAH,2 EFX,3 AMP,4 MOD,5 DLY,6 RVB (>6 → none), high nibble = which of the model's 2 EXP params (fw `FUN_11bf0`, table 0x11e38). The owner's "FS2 DLY→AMP" (126: 5→3) is the EXP2 target. | `[STATIC]` fw (2026-12-13) |
| 127..135 | constant in all factory presets (0,100,0,100,0,0,0,80,0) | `[STATIC]` |
| 136..141 | 3 × u16 LE? (pairs 136/137 = 138/139 = 140/141, e.g. 44 11 = 0x0b2c = 2860) — 3 equal values per chunk (EXP/time?) | `[HYPOTHESIS]` |
- **CC numbering = chunk byte without the count bytes** `[STATIC]`: CC 0..11 = block bytes; CC 12..76 = the 65 param slots in order
  (CC = off − number of count bytes at/before off). Verified on every CC in the batch capture: AMP params 28..35 → CC 24..31,
  IR params 76/79/80 → CC 66/69/70, stomp/RVB toggles CC 7/8. CC 0x4d (77) = next global (89?) `[HYPOTHESIS]`, 0x4e focus, 0x4f EXP, 0x50 scene.
  This is exactly the fw `FUN_d820` behaviour (CC → raw param byte) → A6: a host CC to 0..11 writes a block byte raw,
  incl. model + bit6, with no per-block range check (fw static) → **test on unit: CC 3 with an out-of-list value** (P5).
- IR block byte is the **device** value; QuickTone's CAB vector maps UI index → device value (20 = USER: 14 of 17 presets with
  IR flag use 20, the other 3 carry an IR but select a stock cab) `[STATIC]`. Amp model change on the unit also reset IR 20→8 (03 diff).
- A2 answer: per-category index per block slot (block byte), not a global id `[STATIC]`.
- Amp change on the unit rewrites the AMP params (defaults per model) and some IR params; no other blocks change.

## Byte 93 + assign fields cross-checked on the factory bank (2026-12-13, tools/preset.py) `[STATIC]`
- Byte 93 bit3 (CMP alt) set exactly in the presets whose CMP model is ≥ 4 (17C: CMP 12, b93 10 = par3 + cmpALT;
  22C: CMP 8, b93 8) → fw flag meaning confirmed by data; drive-in-CMP is an official, factory-used feature.
  EFX-alt / MOD-alt / RVB-alt never appear in factory presets. b93 values: 0 ×89, 2 ×18, 3 ×8, 1 ×5, 4 ×4, others 1 each.
- EXP1 target = WAH/p0 in 119/128 presets (built-in pedal = wah), EX.KEYA/B mostly EFX/DLY → field decode consistent.

## Byte 93 parallel-bit sanitizer `[HW]` 2026-12-17 (not found statically; emulator E1/E2 did not model it)
- Order bytes 94..105 are accepted raw (any order, shown on the unit chain view: T12b).
- Parallel bits (b93 & 3) are **cleared in the active scene** after a 0x0c or 0x0d write, and in a stored scene when it is
  activated (CC 80), unless the parallel members are adjacent in the order. Kept: stock `… MOD DLY RVB` (T12a) and
  **`… EFX MOD DLY AMP …` (MOD∥DLY pre-amp, split drawn on unit, T12g)**. Cleared: `MOD EFX DLY` (DLY∥EFX, T12c),
  `MOD DLY AMP RVB` (RVB∥AMP, T12d), 0x0d variants T12e/f (MOD/DLY off there). The 0x0d reply echoes the raw value.
  Rule "member k needs member k-1 directly before it" = `FUN_114c` `[STATIC]`+`[EMULATED]` (firmware.md).
- Consequence for goal 2: non-adjacent parallel joins (DLY∥EFX, RVB∥AMP) need a firmware patch; pre-amp MOD∥DLY works now.
- b93 bit2 = WAH-on mirror, recomputed at boot (`FUN_68fa`); the 12-13 factory data had 18 stale chunks.

## 2026-12-27 Unit -> host on scene/preset change (GitHub #1) `[HW]` (Scissors 195D6B95)
- Footswitch scene changes: CC 80 = 0/1/2 (0-based) on channel 1; preset change: program change (0-based), plus CC 78
  (focused block) on focus moves (work/p7/listen_scene2.txt). Scene change from an external switch on CTRL/EX.KEY (actions
  13/14) not tested (no switch); emulator: FUN_325c(13/14) ends in the (stubbed) UI page call -> likely the same scene-change
  path as the footswitches `[HYPOTHESIS]`.
- mg30tui follows the unit (Listener + UI.on_midi; port shared via a wrapped mg30_port.open_port); tests in mg30tui_tests.py.
