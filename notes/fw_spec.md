# Patched firmware spec (owner decisions 2026-12-14)

Base: MG-30 EN Gen2 V1.0.5, master image only (t4). Built in `work/fw_patched/`. Rules: CLAUDE.md hard rules
(every patch `[EMULATED]` + diffed; one new patch per flash, smallest first; owner flashes).

## Features (in build/flash order)
| # | feature | decisions | base |
|---|---|---|---|
| F1+F2 | **superseded by R1** (custom two-lane router; dry choice included) | – | – |
| F3 | Multi-block toggle | used by stomp mode (F4); a block list = 12-bit mask, any block incl. AMP/IR | `FUN_325c` loop |
| F4 | Preset / stomp mode | see below | new code in footswitch page handlers (`FUN_240c`, `FUN_148c`) |
| F5 | Stomp-mode display | LEDs + screen text "STOMP" | UI drawing code (to locate) |
| – | Spillover across different models | **later**, after CPU is measured on the unit | patch_designs.md |
| – | AMP/IR on stock CTRL (P1) | not requested separately; covered by F3/F4 masks | – |

## F4 behaviour
- **Toggle mode:** hold CTRL (~1 s; firmware already has 500/1000 ms hold events). Short CTRL press keeps its normal
  action. Must make sure the hold doesn't also fire the short-press action.
- **Preset mode** = stock behaviour.
- **Stomp mode:** left (DOWN) and middle (UP) footswitches = multi-block toggle, each with its own block list.
  CTRL = multi-block toggle **or** scene rotation 1→2→3, chosen **per preset**.
- Block lists: **per preset** (3 masks + CTRL-mode bit), stored in unused preset bytes; written by a Linux tool
  (QuickTone won't show them). Candidate bytes 127..135 `[HYPOTHESIS]`: must prove unused + survive save/load/export.
- Loading a preset or scene restores its saved on/off states (stock). Stomp mode itself stays active across preset loads.
- No preset change by footswitch while in stomp mode (hold CTRL to leave), MIDI PC still works.

## Open technical questions (no owner input needed yet)
1. Free code space in the master image for new code (ITCM 0x3e000+? padding in t4? needs boot copy range).
2. Unused preset bytes: which are free in the scene chunk (0x8e B) and preserved by store/load/QuickTone export.
3. LED driver + screen text routine: locate in UI code.
4. Self-check search in the app (stuck.md (b)), before the first patched flash.
5. Header u32 values in the update record: left unchanged (unknown meaning). If the bootloader rejects the image, that is
   the safe outcome → then revisit.

## Architecture v2 (owner 2026-12-14): two lanes, weights, on-device GUI
- **R1 two-lane router**: replace `FUN_146ee` (executor-record builder) with own code. Executor `FUN_14924` is data-driven
  (12 × 0x1c records: block, fn, io, in/out buffer ptrs) → DSP code untouched. Shape (owner): **two lanes A/B, split and
  merge at any point**. Draft encoding per scene (stock order bytes 94..105 kept): lane mask (12 bit, which positions run
  on B) + split mask + merge mask (12 bit each) ≈ 5 B. Split = B takes A's signal at that point; merge = A := A + B
  (optional per-merge level). Empty B between split and merge = clean/dry blend. Stock presets (masks 0) = stock chain.
- **AMP latency**: AMP output returns from the slave ≥ 8 samples late → merging a lane with AMP and one without combs →
  router inserts a compensating delay on the other lane (measure exact lag in emulation).
- **R2 extra instances** (2nd DLY/RVB/MOD…): relocated module copies into spare slot windows n=6,7 (ITCM 0x3e000/0x3f000,
  DTCM 0x2002e000/f000), work RAM SDRAM. Max ~2 extra. Also basis for spillover across models.
- **Weight system** (owner: heavy effects may be unusable): weight per model = emulated worst-case instr/block
  (work/p7/cpu_results.txt), scaled by measured CPI; chain sum must stay ≤ budget (e.g. 85 %). Enforced in the editor
  and in firmware (over budget → newest extra instance stays bypassed + screen warning), never audio dropout.
- **On-device GUI**: extend the existing chain page (unit already reorders blocks on its own: 7e/0d notifications)
  with lane/split/merge editing + weight meter + stomp-list assignment. Linux editor tool first (fast iteration),
  on-device GUI after R1 works.

## Investigations needed (offline unless marked)
| id | question | method | blocks |
|---|---|---|---|
| I1 | spare bytes per scene chunk (0x8e) that survive store/load/0x0c/QuickTone import-export; else a new storage record (`FUN_dd20`) | stats over 128 presets + emulate store/load + QuickTone write path | R1, stomp |
| I2 | free code/data space for new code; MPU/cache attributes (is SDRAM/ITCM executable); hook points | Ghidra MPU init + boot copy ranges + padding scan | all |
| I3 | app self-check at boot (memcmp of 0x8000 copy at 0x80000000): what it compares, does a patch trip it | decompile boot `FUN_c00a`… | all |
| I4 | executor details: buffer pool size, mono/stereo io modes (0x11/0x12/0x22), mix function, rebuild trigger (memcmp 13 B → extend to new bytes) | decompile `FUN_14924`, `FUN_14a56`, emulate | R1 |
| I5 | AMP round-trip latency master→slave→master in samples | emulation of proxy `FUN_ea10` | R1 |
| I6 | CPU: existing load meter? (op 72 R lists "CPU1"/"RUN") — where computed, units | static; then **[HW]** read via op 72 R | weights |
| I7 | UI framework: page table 0x2760c, chain page, draw primitives (text, bitmap, rect), font, encoder/key events, LEDs | Ghidra, emulate draw calls into a framebuffer dump | GUI, stomp |
| I8 | module relocation: module record triples, all slot-absolute literals per module, does relocated copy run identically | fw_models.py + emulation diff | R2 |
| I9 | interplay: scene change, preset change, CC/0x0d edits, QuickTone reorder with lane masks present | emulation | R1 |
Order: I3, I2, I1, I4, I5 → R1 in emulator → I7 → stomp + GUI → I6 [HW] → weights → I8 → R2.

## Decisions 2026-12-14 (round 2) + storage plan
- Routing **per scene**; lanes keyed **by block id** (survives QuickTone reorder); merge = **sum + level per lane** (2 B);
  AMP latency **auto-compensated** (one global value, set once from the T-lat click test).
- **Extra blocks:** 2 extra slots, **type chosen per preset** (any of DLY / RVB / MOD / EFX-drive / CMP-drive). Each extra slot
  reserves work RAM for the largest type (RVB 256 KiB, SDRAM); modules relocated into the slot at load (pointer words fixed by
  address range, firmware.md I8). Weight system limits heavy combos.
- **Storage (owner: option 1 = separate extension data):**
  - In the 0x8e chunk (travels with QuickTone export/import): bytes 131–133, 135 + 136–141 per scene → routing (3 B), lane
    levels (2 B); stomp lists + CTRL mode (~5 B, scene 1 of the preset).
  - **Extension tail 0x8e–0xff of each scene slot** (114 B/scene, flash sector 0x61f00000 + n×0x1000): extra blocks
    (type, model/on, position, params), future features. Header = magic + version + CRC16 of that scene's 0x8e chunk;
    mismatch (e.g. preset overwritten by QuickTone) → extension ignored, preset plays stock.
  - New SysEx op (custom number, rejected as `7f` by stock firmware) to read/write the tail → Linux editor + backup tool.
  - Live/edit path: hook load (RAM image → live) and save (live → RAM image) to carry the tail too.

## Decisions round 3 (2026-12-14)
On-unit GUI = **full editing** (after the router works) · stale extension = **play stock + warning icon** · over budget =
**refuse the edit + red weight meter** · Linux editor = **command line** (`tools/mg30ed.py`).

## FINAL PLAN v2 — offline first (owner 2026-12-14: "do M1,2,3,4,6,7 avoiding the device parts, device parts later")
Each milestone is split into an **offline part** (build → `[EMULATED]` → diff, done now, nothing flashed) and a
**device part** (owner flashes, `[HW]` check), collected in phase DEV below. One new feature per flash still holds.

### Phase OFF (now, no unit)
| step | content | needs |
|---|---|---|
| M1-off | Build chain: C via arm-none-eabi-gcc 15.2 linked into ITCM padding, `tools/fw_build.py` (hooks + blob into stream_t4, repack NUX DFU, header u32 unchanged, byte-exact round trip), diff report, emulator regression. Every hook **guarded** (checks a magic word in the padding; absent → stock path) so an unloaded padding is harmless. Build T-boot1 / T-boot2 images (not flashed). | – |
| M2-off | R1 two-lane router: builder + executor in C, stock builder when no lane data, AMP latency comp as a build constant (placeholder until T-lat), audio renders. | M1-off |
| M3-off | Stomp mode logic (hold CTRL, multi-block masks, CTRL toggle/scene), LED driver + display glyph search, emulated key sequences. | M1-off |
| M4-off | Extension tail (magic + CRC, load/save hooks, stale → stock + warning), custom SysEx op, `tools/mg30ed.py` CLI + backup, emulated round trips. | M1-off |
| M6-off | R2 extra slots: relocation, slot clone, SDRAM work RAM, weights from **emulated** instruction counts (provisional). ✅ | M2-off, M4-off |
| M7-off | On-unit GUI: UI map + editing pages drawn into an emulated framebuffer/element list. ✅ (LEDs open) | M2..M6-off |

### Phase DEV (later, with the unit, in this order)
| step | content |
|---|---|
| M0 | P5 tests from T00 (backup!), official DFU reflash verified, T-spare, T-lat (→ M2 latency constant) |
| M1-dev | flash T-boot1 (modified image accepted? info-page CRC changes) then T-boot2 (padding loaded? marker CRC shown). If padding is not loaded → switch blob to the flash-copy loader fallback before any feature flash. |
| M2-dev | flash router image (T-lat constant filled in), `[HW]` audio check |
| M3-dev | flash stomp image |
| M4-dev | flash extension image, mg30ed round trip on the unit |
| M5 | CPU measurement on the unit (DWT per block via custom op) → real weight table |
| M6-dev | extra slots with measured weights |
| M7-dev | GUI on the unit |
| M8 | spillover across different models (after M5, M6) |

## FINAL PLAN v1 (superseded by v2 above, kept for reference) (milestones; each: build → [EMULATED] → diff → owner flashes → [HW] check; one new feature per flash)
| M | content | where | needs |
|---|---|---|---|
| M0 | P5 tests from T00 (backup!), official DFU reflash verified, T-spare, T-lat | unit | owner |
| M1 | Build chain: C/asm via arm-none-eabi-gcc 15.2 linked at 0x30400 (ITCM padding), patcher (`tools/fw_build.py`: hooks + code blob into stream_t4, repack NUX DFU, header u32 unchanged), diff report, emulator regression (fw_emu_tests + patch tests). **T-boot1**: image with one changed UI string (bootloader accepts modified image? info-page CRC changes). **T-boot2**: string in padding → padding loaded? | offline + unit | – |
| M2 | **R1 two-lane router**: new builder + executor (lanes by block id, split/merge, levels, lane dry-gain = 0, AMP latency comp, stock path when no lane data), audio renders | offline → unit | M1, T-lat value |
| M3 | **Stomp mode** (hold CTRL, multi-block toggles, CTRL toggle/scene per preset, LEDs + "STOMP" glyphs) | offline → unit | M1, LED driver (to locate) |
| M4 | **Extension tail** (magic+CRC, load/save hooks, warning icon) + custom SysEx op + `mg30ed` CLI + backup tool | offline → unit | M1 |
| M5 | **CPU measurement** (DWT cycle counter per block, read via custom op) → weight table + refuse-over-budget | unit → offline | M4 |
| M6 | **R2 extra slots ×2** (type per preset; relocation at load; SDRAM work RAM; weights) | offline → unit | M2, M4, M5 |
| M7 | **On-unit GUI full editing** (lanes, split/merge, levels, extras, stomp lists, weight meter) | offline → unit | M2–M6, UI map |
| M8 | Spillover across different models (uses M6 slots) | later | M5, M6 |
Risk notes: padding load (T-boot2) decides code location (fallback: small loader in a repurposed function copies the blob
from flash to ITCM); SDRAM is uncached (MPU) → extra RVB in SDRAM is heavier; every new hook keeps a stock fallback.

## M1-off result (2026-12-14) `[EMULATED]`
- `tools/fw_build.py <name> <features…>` → `work/fw_patched/<name>/` (container .bin, stream_t4.bin, master_t4_code.bin,
  blob.elf/.map, **DIFF.txt**). `--roundtrip`: extract + repack of the unmodified stream == official file (byte-exact) ✅.
  Build aborts on any changed byte outside the intended ranges, any change beyond ITCM 0x40000, any container byte outside
  type-4 record data; type-1 header (u32s) untouched. Features registry: `tools/fwpatch/features.py`; C sources `tools/fwpatch/`.
- Layout: veneers ITCM **0x2c0–0x3fb** (vector entries for IRQ ≥ 160 — not implemented on RT1052, all DefaultISR) · blob ITCM
  **0x30400–0x37fff** (padding) · blob RAM SDRAM **0x81fb0000** (64 KiB NOLOAD, `rt_init` self-zeroes; gap after ZI end
  0x81fa6900, next user 0x81fe4000 `[STATIC, weak]`). gcc 15.2, `-mcpu=cortex-m7 -mfpu=fpv5-d16 -mfloat-abi=hard -Os`.
- Hooks: `call` (retarget one `bl`) or `entry` (b.w + trampoline with displaced, non-pc-relative instructions). Every hook →
  `hk_stub_i` → `hk_common`: blob magic in ITCM → blob fn; else magic in XIP flash 0x60070400 → **self-copy blob
  flash→ITCM** (header version bit31 = self-copied) → blob fn; else stock target. So an unloaded padding is harmless.
- `tools/fw_build_tests.py <build…>`: feature tests with padding loaded / zeroed + flash, plus **regression** (fw_emu_tests
  output on the patched image == stock). Emulator loads patched images via `Emu(image=…)` or env `MG30_T4_IMAGE`/`MG30_T4_STREAM`.
- Built (NOT flashed): **tboot1** (4 B "MG3X" at 0x37ff0; info-page CRC ec776a69 → 98af3a9d) · **tboot2** (CRC call 0xff1c
  hooked: info page shows **C0DE0002** = padding loaded by bootloader, **C0DE0003** = self-copied, else stock CRC). All tests OK.
- Device part (M1-dev): flash tboot1, read info-page CRC (expect 98AF3A9D); then tboot2 (expect C0DE0002 or C0DE0003).

## M2-off result: R1 two-lane router (2026-12-14) `[EMULATED]`
- **Storage change:** factory scenes use bytes 136–141 (3 × same u16, 49 distinct values) → NOT free. Free per scene = only
  **131, 132, 133, 135** (0 in all 384). Routing uses all 4 → stomp lists move to the M4 extension tail.
- Encoding (per scene, live chunk): 131 = lane-B id mask bits 0–7 · 132 = mask bits 8–11 + **bit4 enable** · 133 = split
  anchor id (low nibble) / merge anchor id (high nibble), 0xF = auto (first / last B block) · 135 = level A (low) / B (high)
  nibble → dB table 0,-1,-2,-3,-4,-5,-6,-8,-10,-12,-15,-18,-24,-30,-40,mute (0 = unity, so zero bytes = plain sum).
  Rule: one branch; blocks between split and merge (chain order) whose id is in the mask run on B, all others on A; B blocks
  outside the window run on A; empty B = dry/clean blend. MOD/DLY/RVB on B get internal dry gain 0 (`FUN_14a56`).
  AMP latency comp: if exactly one lane contains AMP inside the window, the other lane is delayed by `router_amp_lat`
  (blob RAM, default **56 = PLACEHOLDER** 8 + 48, set from T-lat; generated in `tools/fwpatch/gen_tables.py`).
- Code `tools/fwpatch/router.c` (1.5 KiB blob, 4 KiB RAM). Hook: call site **0xed4e** (`bl FUN_14924` in `FUN_ecc4`) →
  `hk_exec`: routing off → stock executor (unchanged path); on → stock builder `FUN_146ee` (fade gains, records, rebuild)
  + own loop (fade multiply `FUN_148e8` on in/out like stock, per-position out buffers, merge into the merge position's out
  buffer, final copy to rec 12 out). Route change: invalidates the builder's 13-B compare copy → stock rebuild path →
  new lane data adopted at the rebuild; re-plans after any stock rebuild (reorder) by comparing that copy.
- Tests `tools/fw_router_tests.py` (also via `fw_build_tests.py router`): R0 off == stock **bit-exact**; R1 enabled without
  branch == stock serial **bit-exact**; R2 dry blend == gA·serial + gB·input(delayed 56) (|Δ| 2e-8); R3 B={DLY} at 0 dB ==
  stock serial DLY **bit-exact** (confirms dry-0 parallel ≡ serial); R4 AMP ∥ DLY+RVB finite; R5 on/off switching adopted
  next block, no NaN, no extra step. WAVs `work/p7/audio/router_R4_*.wav`, `router_R5_*.wav`.
- Note `[EMULATED]`: the stock builder only fades out while `FUN_14628` reports slots loading; a pure order/route change
  rebuilds at once (same as a stock QuickTone reorder) → a click is possible on route change, as in stock.
- Open for M2-dev: T-lat value → gen_tables.py; AMP proxy is passthrough in emulation (real latency only on the unit).

## M4-off result: extension tail + op 0x5A + mg30ed (2026-12-14) `[EMULATED]`
- Facts `[STATIC]`: boot `FUN_9a78` copies **0x300 B/preset** flash 0x61f00000+n·0x1000 → RAM image 0x80190000 (tails
  included), then `FUN_68fa` per chunk (rewrites byte 93 bit2). On-unit save = `FUN_6566(n)`: live → scene buffer
  0x200152e0+s·0x8e → `FUN_6508(n)`: 3 chunks → RAM image, erase + program 0x300. QuickTone 0x0b writes chunks + persist
  `FUN_65e0` (also 0x19→0x14 on byte 9). Current preset = `*(G18+1)`, scene = `*(G18+0x36)` (G18 = `*(0x20003688+0x18)`).
  `FUN_4300(n)` = factory restore of preset n from 0x617c0000 (not a save).
- Tail format (`tools/fwpatch/ext.c`, `ext.h`): +0 0xE7, +1 version 1, +2 CRC16-CCITT over (**normalised** chunk: byte 93
  bit2 cleared, byte 9 0x19→0x14) ‖ payload 110 B. Payload v1: 0x00 stomp (scene 0: maskL, maskM, maskC u16, ctrl mode
  0 stock / 1 toggle / 2 scene rotation), 0x08 X1, 0x20 X2 (M6), rest reserved.
- Hooks: entry `FUN_647a` (load → `ext_live`), call 0x65be (`bl FUN_6508` in save → carry/re-sign current preset's ext to
  the target slot before flash is programmed; saving onto another slot without ext clears it; stale on itself stays stale),
  entry 0xd556 (SysEx dispatch → op **0x5A**: INFO / READ / WRITE / COMMIT / AMP-LAT / PEEK; others → stock).
- `tools/mg30ed.py` (dry-run default, `--live` via mg30_send): info, read, stomp, route (prints the 4 routing bytes +
  edit_sequence patches), lat, peek, backup, restore.
- Tests `tools/fw_ext_tests.py` (23 checks, all OK): dispatch, other ops still stock, write/sign (Python CRC cross-check),
  commit → stock persist, load → ext_live, QuickTone 0x0b → STALE + ignored, re-write, on-unit save after a knob change
  → still VALID, save into another slot carries ext, `FUN_68fa` keeps VALID, peek ranges, mg30ed round trip.
- Open: warning icon for STALE → M7 (UI). Other copy paths (`FUN_6656/6688/6712`, preset swap menus?) not hooked → their
  target slot's tail goes stale/none (safe). M4-dev: on-unit round trip incl. power cycle.

## M3-off result: stomp mode (2026-12-14) `[EMULATED]`
- Keys `[STATIC]` (page-0 play handler `FUN_240c`): **0x1a DOWN, 0x19 UP, 0x18 CTRL**; state arrays pressed 0x2000354c+k,
  latch 0x2000356c+k, held-ms 0x20014d38+4k. `FUN_ad6(DOWN,UP,0)`: bit0/bit2 = press **at release**, bit1/bit3 = held >1 s,
  0x10 combo → bit0 = `FUN_3990(1)` preset step, holds → page 0xf. `FUN_952(UP,CTRL)`: bit2 = CTRL at 100 ms or release →
  `FUN_325c(preset+0x7a)`. Block toggle in stock = `live[id] ^= 0x40` only (everything else polls the live buffer).
  `FUN_325c(10)` = scene step with wrap (save scene, +1 mod 3, `mg_scene_load`).
- `tools/fwpatch/stomp.c`: hooks call 0x241a (`FUN_ad6`) and 0x24b8 (`FUN_952`). Hold CTRL >1 s toggles stomp mode (only if
  the preset has stomp lists); **short CTRL action now fires at release** (so a hold never fires it). Stomp: DOWN = list L,
  UP = list M (XOR bit6 of ids 0–10), DOWN/UP holds swallowed (no footswitch preset change; MIDI PC still works), CTRL =
  list C / scene rotation / stock per `ctrl_mode`. Lists = extension payload scene 0 (M4). Stomp mode survives preset loads.
  `stomp_led(sw)` = state of the first block of a list (for LEDs/screen, M7).
- Tests `tools/fw_stomp_tests.py` (10 checks OK), incl. the whole `FUN_240c` with hooks: list toggled, no preset step.
- **Not done (moved to M7, same UI code):** footswitch LEDs (driver not found: GPIO users 0x8288 = input sampling, 0xba8 =
  key matrix; LEDs likely via the 8-bit serial `FUN_15f14` or the LCD) and the "STOMP" screen text. Page 1 (`FUN_148c`,
  helpers `FUN_9f6`/`FUN_8b4`) not hooked: stomp mode only on page 0.

## M6-off result: extra slots X1/X2 (2026-12-14) `[EMULATED]`
- `tools/fw_slot_clone.py`: clones a slot's code (range + trailing literal pools, bl/b.w re-encoded, literals rebased) and
  relocates model records/pages into extra slot 6/7 (ITCM 0x3e000/0x3f000, DTCM 0x2002e000/f000, SDRAM work 0x80580000 /
  0x805e0000, aux 0x80640000/0x80650000; gap 0x8057e000–0x8066dfff unreferenced `[STATIC, weak]`). DLY (9 models) and RVB
  supported; MOD/EFX (shared 0x200270xx/0x2001b0xx/OCRAM pages) and CMP (private 0x20014830 + SDRAM 0x81fe4000) not.
  RVB ctl struct is 0x8c B (state at +0x80..+0x8b), not 0x80.
- Runtime: clone assets at ITCM 0x36000; `tools/fwpatch/xslot.c` (fake live buffer + pointer table per slot, page relocation
  into staging on model change, synchronous first load); the router executor runs X after its anchor block on that lane.
- **Fixed: the 2× bug.** With extras but routing off, the executor was forced by setting bit 4 (= routing enable) in the
  wanted bytes; `plan()` then read anchor byte 133 = 0 as "split/merge at WAH" → empty lane B = dry tap summed back
  (A + dry ≈ 2×). Now the forced state is internal bit 5 (0x20, scene bits 5..7 masked off); without bit 4 `plan()` keeps
  everything on lane A. The extras engage one block after the extension appears (executor handover block, stock run) —
  only visible as a one-block offset of the clone's delay-line index (test reference models it).
- **Weights (PROVISIONAL)** `tools/fwpatch/gen_tables.py` → `weights.h`: per-model emulated instr/block (work/p7/cpu_results.txt),
  resident 6000, +300 per extra, budget = 85 % of 100k cycles at CPI 1.5 = **56666**. Load = resident + every overlay
  slot's model (on or off — a footswitch may switch it on later) + admitted extras; X1 admitted first, an extra that does
  not fit stays bypassed (`xs.over`, shown by M7). Budget settable in RAM (op 0x5A sub 7) for M5 tuning.
- op 0x5A **sub 6 XINFO** (active, over, load, budget; state of the last audio block, no audio-side call) and **sub 7
  BUDGET**. `mg30ed.py xslot <preset> <scene> X1=DLY:5@AMP X2=RVB:1@RVB [p1=hex] [budget=N] [--from F] [--force]` (params
  from the scene in the AllPatch backup; refuses over budget with the same arithmetic as the firmware), `xinfo`,
  `budget <n>`.
- Tests `tools/fw_xslot_tests.py` (8 checks): extra DLY/RVB after PATCH bit-exact vs a separate original slot; routing ON
  + extra DLY = router output → original DLY (bit-exact); two extras finite; budget admission (all / X1 only / none, load
  values); extension removed → stock bit-exact. `fw_ext_tests.py`: mg30ed xslot → firmware tail → read back; XINFO/BUDGET.
- Device part (M6-dev): needs M5 weights (CPI) and T-lat; X model numbers = stock block-byte model values.

## M7-off result: on-unit UI (2026-12-14) `[EMULATED]`
- UI model + tools: `notes/ui_map.md` (element list, renderer, image banks incl. fonts, page table, encoder events).
  Emulated screenshots of real pages through the firmware's own draw code (`tools/fw_screen.py`).
- Feature **ui**: status line on the play page (EXT? / STOMP / A|B / +DLY +RVB! / nn%CPU); nothing active = pixel-identical
  to stock. Feature **edit**: chain editor opened by ENC3 on the play page (routing, split/merge, levels, lane B, extras with
  budget refusal, stomp lists, CTRL mode). New hook kind **ptr** in `fw_build.py` (code pointer in a const table; used for
  the page-0 encoder handler, whose prologue is pc-relative). Tests `tools/fw_ui_tests.py` (12 checks).
- Not done: footswitch LEDs (driver not found statically, `notes/stuck.md`; `stomp_led()` ready), model names in the
  editor, panel-key shortcuts. Device part (M7-dev): readability/colours/positions on the real screen, encoder feel.
- Builds (NOT flashed): `work/fw_patched/full` = router, ext, stomp, xslot, ui, edit; `xs` = router, ext, xslot.

## 2026-12-17 update after the HW T12 tests
- Stock limit found: `FUN_114c` clears non-adjacent parallel bits (firmware.md "Parallel-bit sanitizer"). **M2 router is
  not affected** (lane data in bytes 131..133, no stock code writes those `[STATIC]` grep; FUN_114c only touches b93 bits 0/1).
- New smallest feature **P-par** (8 B, raw NOPs, build `parfree`, `[EMULATED]` tools/fw_parfree_tests.py): gives DLY∥EFX
  and RVB∥AMP with stock byte 93 — goal 2 minimum without the router. Flash order proposal: tboot1 → parfree → tboot2 → …
- **M0 status 2026-12-17:** P5 display tests ✅ `[HW]`; **T-spare ✅ `[HW]`** (lane bytes 131–133 safe); T-lat ⏳ (needs audio
  interface, owner: not now); official DFU reflash ✅ **met** (owner 2026-12-17: the 12-13 Gen1→Gen2 official V1.0.5 update via DFU in the VM counts); audio checks pending (guitar).

## 2026-12-18 M1-dev result `[HW]`
- tboot1 → info CRC 98AF3A9D (modified image accepted, no signature check). parfree → BABB7EF3, non-adjacent parallel
  bits kept through 0x0c writes and CC 80 scene switches, RVB∥AMP audible (parallel branch much louder: no level comp).
- **tboot2 → C0DE0002: bootloader loads the ITCM padding** → blob-in-padding design confirmed; fallback loader not needed.
- Side effect: every firmware flash resets user IRs (seen on 1A/1B) to factory; presets kept. Restore IRs after flashing.
- Next device steps: M2-dev needs T-lat (audio interface); M3-dev stomp image can go first (independent of T-lat).

## 2026-12-18 core image flashed + T-lat `[HW]`
- Combined image **core** (parfree, router, ext, stomp; dormant by default) flashed by owner: info CRC F9E987B4 ✅, op 0x5A
  INFO answers (amp_lat 56). Presets unchanged; user IRs 1A/1B reset again → restored (backup 20261218c == 20261218b).
- **T-lat = 56 samples (1.17 ms) `[HW]`**: RE-AMP mode, router R2-style lanes (split GATE, merge RVB, B empty = dry), A only
  vs B only toggled in one recording (tools/tlat_run.py + tlat_an.py, work/p9/tlat/rt2*): lat 0 → AMP lane +56 smp (xcorr
  and onset, 21/26 clicks, jitter 0); lat 56 → both lanes 0 (rt3). = static estimate 8 + 48 → AMP_LAT_DEFAULT stays 56.
- Router itself works on the unit (lane A only / B only audible as configured via op 0x0c bytes 131–135) `[HW]`.
- Serial AMP on↔off (stock path) changes nothing (0 smp): AMP-off is a no-op in place, the slave hop stays.
- Next: M2-dev audio checks with guitar (clean blend, DLY∥EFX via lanes, levels), M3-dev stomp (mg30ed stomp …), LEDs.

## 2026-12-18 M2-dev router audio with guitar `[HW]`
Unit on core, preset 1A scene 1 (CLASS A30, chain WAH CMP GATE EFX AMP IR EQ S/R RVB MOD DLY), edits via op 0x0c (all 3
scenes, edit buffer only, never saved) built from backups/presets/20261218c_post_core.mg30patch; A/B flips tools/ab_flip.sh
(7 s), files + logs work/p9/m2dev/ (every send acked). Owner answers:
- G1 clean blend B={} split=GATE merge=IR, A 0 / B 0 dB vs off: **not noticed** (dry masked by the driven amp at unity).
- G2 same, A −12 / B 0 dB: **clear change** (mostly dry DI) → dry lane + per-lane levels work on real audio.
- G3 B={DLY} auto window, B mute vs off: **repeats vanished**, rest unchanged → DLY runs on its own lane, lane level works.
- G4 B={DLY} 0 dB vs off: **same sound, but a click at every switch** (no level jump → no 2× / dry doubling on HW).
- G5 control: unchanged stock edit re-sent every 7 s: **no clicks** → the 0x0c edit path itself is clean.
- G6 control: stock reorder MOD↔DLY via op 0x0d: **no clicks**.
→ **BUG (router): routing on↔off transition clicks; stock rebuilds do not.** Contradicts the M2-off note "click possible,
as in stock". Suspects (offline, emulator): handover block stock executor ↔ hk_exec (per-position out buffers not primed /
one block of zero or double), DLY dry gain set to 0 instantly by FUN_14a56 instead of through the builder fade, merge buffer
cleared late. R5 only checked "no NaN, no extra step" — needs a sine/impulse-continuity check across the switch.
- **Re-check measured `[HW]`** (owner unsure by ear; tools/click_run.py, RE-AMP mode, steady 200 Hz sine over USB, period
  residual |y[n]−y[n−240]| around each switch vs quiet-interval baseline; work/p9/m2dev/click/c_g{4,5,6}_*):
  G5 re-send unchanged 0/11 spikes (≤1.1× baseline) · **G4 router on↔off 11/11 spikes, 15–27× baseline** (peak |r| 0.16–0.30,
  output rms −16 dBFS), ~8 ms long · G6 stock MOD↔DLY reorder 3–7×, but that is a lasting level step (comb sum of the
  steady sine changes: 0.83 / 1.6 after), not a burst — owner heard no click there.
  Per-period (5 ms) level around the router switch: **on → one period +20…+64 %** then steady; **off → one period dip to
  0.56–0.88** then steady. = dry briefly doubled on enable, briefly missing on disable.
  `[HYPOTHESIS]` mechanism: the router changes topology at once (dry tap on lane A) while the DLY's internal dry gain
  (FUN_14a56 → 0 on lane B, back to mix when off) is ramped/applied a block later → ~1 period of A-dry + DLY-dry (on) or
  neither (off). Fix direction: apply the lane switch in the same block as the dry-gain change, or ramp the dry-tap gain over
  the same ramp (crossfade 1 block). Verify in the emulator with this sine-residual metric before the next image.

## 2026-12-18 router click FIXED `[EMULATED]` (build core2, not flashed)
- Cause `[EMULATED]`: a route change never runs the stock fade (fade gain 0x20000238 stays 1.0, also in stock rebuilds). The
  router switched topology in one block while plan() set the B-lane MOD/DLY/RVB internal dry 1→0 (on) / 0→1 (off) via FUN_14a56;
  the model overlays (code at 0x3c000, loaded per model) glide that gain: one-pole 0.9227/block, state model-specific (DLY 2:
  0x2002c170/178). → ~8 ms of doubled / missing dry = the HW click. Emulator reproduces HW (err vs stock 0.24 peak, 8 ms).
- Fix (tools/fwpatch/router.c, pre-fix copy work/router.c.pre_clickfix_1218): internal dry stays 1 always; a lane-B block
  with a dry path contributes out − in (wet only). Exactness checked for all 29 models: (out_dry1 − out_dry0) == input
  ≤ 4e-6, except models that ignore the dry target = 100 % processed (MOD 4 VIBRATOR, 10 U-VIBE, 11 TREMOLO, 15 SUB OCTAVE,
  DLY 5 REVERSE) → used as is (has_dry() bitmasks); DLY 6 PAN 1.8 % residual before fix, 0 after (subtracts).
- Results: tools/fw_router_click.py (sine, error vs stock forced rebuild): core 3/3 switches click → core2 max err 0.000.
  tools/fw_router_click_models.py (all 29 models, on+off): core 42 clicks → core2 0. R0–R5 OK (R3 now bit-exact 0).
  `tools/dev.py regress core2` ALL OK (build tests, parfree, router, both click tests). Expected info CRC 0F18BEEA.
- Same semantics as before in steady state (lane B = wet). Not yet: M6 xslot extra blocks on lane B still use their own dry
  handling (not in core2).

## 2026-12-18 stomp LEDs → build core3 `[EMULATED]`
- Hook `call` 0x4442 in LED refresh `FUN_4420` (bl `FUN_44ac`) → `hk_led` (stomp.c): stock first, then in stomp mode on
  page 0: DOWN = list L (idx 0x12), UP = list M (idx 0x0f), CTRL = list C (idx 0x15, ctrl mode 1 only; scene/stock modes
  leave CTRL stock). Lit with mask 0x15 = the stock "CTRL block on" look (orange `[HW]` 12-17) iff the first block of the
  list is on, dark otherwise. Stock rewrites UP (`FUN_4628`) and CTRL every tick; DOWN mask 0x15 has no stock writer →
  cleared once when stomp ends / page ≠ 0 (`stomp.led`). Dormant = shadow identical to stock.
- Tests: fw_stomp_tests.py +6 LED checks (17 total) ALL OK; `dev.py regress core3` ALL OK (build, parfree, router, click,
  model sweep). DIFF vs core2: only the new hook site 0x4442 (4 B) + blob; 4562 B differ, all in type-4 data.
- **core3** = parfree,router,ext,stomp(+LEDs) + router click fix; sha256 f8b728b1…, info CRC expect **273F66DC**. Not flashed.
- Colour open `[HYPOTHESIS]`: whether mask 0x15 on DOWN/UP also looks orange → check at M3-dev.

## 2026-12-18 core3 flashed ✅ + router click fix `[HW]`
- Owner flashed core3: CRC 273F66DC ✅; postflash: IRs 1A/1B restored, read-back == reference (backups/presets/20261218_post_core3
  == pre_core3 == post_core). USB mode via `dev.py usbmode` (no menu).
- Click re-check (same G4/G5 as 12-18 core run, work/p9/core3/click): **G4 router on↔off 0/11 switches > 3× baseline (peaks
  0.9–1.2×)** vs 11/11 at 15–27× on core; G5 unchanged re-send 0/11. Router really switches: on/off level −15.8/−16.2 dB, same
  signature as the core run. → click fix `[HW]`.
- VM gotcha: windows-11.conf passes the MG-30 (1fc9:8260) through as well as DFU → unit invisible to Linux while the VM runs;
  an owner power-cycle after the flash brought it back to the host. flash-prep now verifies the ISO is in the CD drive.

## 2026-12-18 M3-dev stomp `[HW]` + LED swap fix → core4 `[EMULATED]`
- Owner test on core3, preset 1A (lists L=DLY, M=MOD+RVB, C=AMP, ctrl=toggle, stored via mg30ed stomp 0): hold CTRL → stomp
  mode, DOWN/UP/CTRL toggle the right blocks, no preset change, leaving restores stock — all ✅ `[HW]`. LEDs orange on all three
  ✅, but **DOWN/UP LEDs swapped** (byte 3 = DOWN physically, firmware.md table corrected).
- Fix in stomp.c hk_led (byte 3 ← list L, byte 4 ← list M). Test gap closed: new step toggles L alone (DOWN ≠ UP); it FAILS on
  core3 (reproduces the HW bug) and passes on core4. `dev.py regress core4` ALL OK; hook sites identical to core3.
- **core4** = core3 + LED swap fix, info CRC expect **90067C34**. Not flashed (cosmetic only; owner decides when).

## M5-off result: CPU measurement `cpum` → build core5 (2026-12-18) `[EMULATED]`
- `tools/fwpatch/cpum.c`, feature `cpum` (no own hooks; needs `router` + `ext`). Dormant until op 0x5A **sub 8** (flags bit0 on,
  bit1 reset). Cycle source DWT CYCCNT; stock SDK delay `FUN_3814` enables TRCENA/CYCCNTENA without LAR unlock and zeroes
  CYCCNT `[STATIC]` → usable; samples > 2 M cycles (= a CYCCNT reset inside the window) are dropped + counted.
- While on: router `hk_exec` → `cpum_begin` swaps each chain record's fn pointer (rec w3) for a timing thunk, `cpum_end`
  restores it (only if still the thunk) after the executor → works for stock and router paths. Stats per record position
  (block id, n, u64 sum, max), executor total, period between executor entries (n/sum/min/max), thunk cost `cal`.
  Read with **sub 9** page 0/1 (6 records × 16 B) / page 2 (totals, 43 B), all 7-bit groups MSB first.
- Tests `tools/fw_cpum_tests.py` (in `dev.py regress`): off = bit-exact + untouched; on = audio bit-exact (stock + router),
  pointers restored, one sample per block per record, MOD/DLY/RVB means match fw_cpu.py counts within 0.1 %, executor =
  blocks + 5.6k fades/build, CYCCNT reset → dropped, toggle-off stops sampling, sub 8/9 through the SysEx hook.
- Build **core5** = parfree, router, ext, stomp (with core4 LED fix), cpum: CRC **687DE39F**, vs core4 only blob bytes
  (0x3040c–0x31e7e) differ; regress ALL OK (build, parfree, router×3, ext, stomp, cpum). Not flashed.
- Host: `tools/mg30_cpu.py` / `dev.py cpu measure [s]` (current sound) and `dev.py cpu sweep [s]` (all 6 overlay slots step
  through their models together via the UNSAVED edit buffer, ~1 min; restores the edit buffer + PC reselect; params of
  the old model stay → small bias). Output work/m5/*.json. Read path (INFO, PEEK live, 0x0c read) checked on core3 `[HW]`.
- Next (M5-dev): flash core5 → `dev.py cpu measure` (sanity: period ≈ 100 000 cycles = 600 MHz/6 kHz) → `dev.py cpu sweep`
  → measured weights replace the provisional ones in gen_tables.py/weights.h (cycles, not instr × CPI) → M6-dev.

## 2026-12-18 (evening) offline batch → build **core6** `[EMULATED]` (not flashed)
core6 = parfree, router, ext, stomp, cpum, xslot, ui, edit, marker. Everything new is behind **USB enable flags**: op 0x5A
**sub 10** (`m[7]` = flags, 0x7f = read; reply flags + linked mask). RAM only → power-on = all off = stock.
`tools/fwpatch/feat.h`: FEAT_UI 0x01 (status line + lanes), FEAT_EDIT 0x02 (ENC3 editor), FEAT_XSLOT 0x04 (extras run),
FEAT_HOME 0x08 (themed main page, needs UI), FEAT_THEME 0x10 (Red Wedge palette, runtime; `-DUI_THEME_RW` build flag gone).
router/ext/stomp/cpum stay data-dormant as before (no extension / no sub 8 → stock).
- **UI code in the flash gap (XIP)**: `fw_build.py` feature key `xip` (ui.c, ui_gfx.c, ui_home.c, ui_edit.c) → linker region
  stream 0x500000 = XIP 0x60540000 (≤ 0x28000, below the marker block 0x528000), compiled `-mlong-calls`. Header {'MXIP',
  1, len, zlib CRC32} filled after linking. Hooks into XIP code go through ITCM guard thunks (`xg_<fn>` in hdr.S) →
  `xip.c xip_ok()` checks magic + length + CRC once per power-on; bad/missing gap → stock path. Build check: no ITCM
  branch into XIP. core6: XIP 13 KB, ITCM blob ~9 KB (**14 KB free**, was 4.8 KB in uirev).
  XIP execution safety vs flash writes `[STATIC, weak]`: UI code runs in the same context that already reads fonts/images
  from XIP (banks A/B/C); stock preset/IR writes (`FUN_af88`/`FUN_b094`, sectors 0x61f00000/0x61800000) therefore
  already have to be safe against XIP reads from that context. Needs `[HW]`: core5m `dev.py datacheck` first.
- **Extras on lane B** (xslot_run): internal dry target always 1, lane B subtracts the input (wet only) — same method as
  the router click fix; DLY 5 REVERSE as is. New `tools/fw_xslot_click.py`: routing toggled 3× with an extra on lane B
  → output identical to no-switch run (max diff 0); old code 0.11 (click). 
- **Extras first load** (found while probing M8): the synchronous first load zero-filled up to 0x60000 B with a byte
  loop inside the audio IRQ (~1.5 M instructions = ~15 blocks → dropout on the unit when an extra first engages).
  Now: record triples run in table order, incrementally, 8 KB per block (`ZF_CHUNK`), extra muted until done (DLY engages
  after 48 blocks = 8 ms, RVB 32). rt.c memcpy/memset word-wise when aligned. RVB extra vs an original started at the
  engage block: ≤ -60 dB (bit-exact when the load finishes in block 0, `-DZF_CHUNK=0x1000000u`) → block-clock-dependent
  RVB state; test tolerance 2e-4 for RVB, DLY exact. Still in the IRQ: `stage()` on an extra's model change (2×4 KB copy
  + rebase ≈ 20–30 k instr once) → watch in M6-dev with `dev.py cpu`.
- **STALE warning** (M4 open item): chip "EXT STALE" in the editor header and on the themed main page (status line already
  had "EXT?"). **Other copy paths** (M4 open item) `[STATIC]+[EMULATED]`: `FUN_6688` (op 06 W swap via `FUN_6e38`),
  `FUN_6656`, `FUN_6712` copy/persist the full 0x300-B record → tail moves with its chunk, CRC stays valid, `FUN_6e38` then
  loads the target (hooked) → no hook needed. `tools/fw_ext_swap_tests.py` (swap 5↔9: tail VALID on 9, payload intact).
- **Weights from the unit**: `gen_tables.py` uses the newest `work/m5/sweep_*.json` when present (mean cycles × 1.15,
  resident = max(exe − six blocks), budget = 85 % of the measured period), else the provisional emulated table (unchanged
  output). `dev.py weights` = self-test (`tools/fw_weights_tests.py`, synthetic sweep) + regenerate; then rebuild.
- Tests added to `dev.py regress`: fw_xslot_click, fw_ext_swap_tests, fw_weights_tests; fw_ui_tests: flags off → stock
  pixels + ENC3 stock, sub 10 read/reject, XIP guard (corrupted image → stock), flags on→off → stock, HOME+THEME on/off,
  STALE chips.

## M8 spillover across models — design (2026-12-18) `[EMULATED probe]`, not implemented
Probe `tools/m8_probe.py` (stock DLY, 6A→6B = DLY 7→1, work RAM snapshots, work/m8/probe.txt):
model keeps running **16 blocks** after the preset change (fade-out), then stops; work RAM **frozen** until ≈ +60,
**zero-filled** incrementally ≈ +60…+300, new model runs from **+479** (~80 ms dry-only for that block).
Design "ping-pong" (no delay-line copy):
1. Per DLY/RVB type an *active instance* = stock slot or its clone (X slot of the same type, from M6). Router executor
   already wraps every slot call.
2. Model change on the active instance (live model byte ≠ its model) with FEAT_SPILL and the clone free: the active
   instance becomes the **tail carrier** — the executor calls it with input 0, the old model byte + old params temporarily
   swapped into the live buffer around the stock call (restored after; IRQ-atomic), output added wet-only after the
   chain position; the other instance takes the live model (clone: chunked first load as above; stock slot: its own
   loader, fed the live byte) and the live input.
3. Tail end: output < -90 dBFS for 0.5 s, or 12 s cap → carrier released (stock slot: next model byte handed over;
   clone: stays free). A new change while a tail runs → that tail is cut (as stock).
4. Cost: one extra DLY/RVB model only while a tail runs (weights: admitted like an extra; over budget → stock cut).
Open before coding: hold the stock slot's model while it carries the tail (live-byte swap must also cover
`FUN_edac`'s read, which runs inside the slot fn — check it reads the live buffer, not a copy), clone free while M6
extras use it (rule: extras win), CPU numbers from M5. Order: after M5 measurement + M6-dev.

## 2026-12-18 (night) merged into **core6** (owner: "merge 1,2,3,4") `[EMULATED]`, CRC **A4602E17**, not flashed
- **M8 spillover implemented** (FEAT_SPILL 0x20, `dev.py feat spill`): xslot.c `spill_prepare`/`spill_block` + router.c hook at
  the DLY/RVB position; ping-pong as designed (stock slot ↔ X slot of the same type; extras win the X slot). Stock slot as
  tail: held model byte + params swapped into the live buffer only around its call (`mg_slot_dly` reads live+7 every call
  `[STATIC]`). With the flag on, the router executor stays armed (a stock handover block at the change would reload).
  Clone weight counted only while LIVE/TAIL; over budget → back to stock. Tail end: < -100 dBFS 0.5 s or 12 s.
  `tools/fw_spill_tests.py`: DLY 2→1 during the tail → output **bit-exact** with the no-change run (old model carries the
  tail); flag off → DLY tail cut (stock); change back → seamless (bit-exact); a pluck after the change plays through the
  new model; RVB 2→3 (DLY off) bit-exact. Not tested yet: CPU during a tail (two DLY/RVB), on-unit sound.
- **Extra-slot model change spread out**: staging in 16 chunks (0x200 B/block), clone keeps its old model byte until staged,
  new staging only while the clone's loader is idle. Cost during a change: +65k instr in one block (old) → ~+4k per block
  for 16 blocks `[EMULATED]` (fw_xslot_tests "model change on a running extra").
- **Model names in the editor**: SPLIT/MERGE rows show the block's live model name; extras use the same source. Source =
  the firmware's own display lists in SDRAM (records 0x80186450, names 0x80186828, WAH/EFX/AMP/MOD/DLY/RVB); all 164
  names match block_models.tsv; CMP/EQ/IR etc. have no list → no name.
- **Persistent flags**: `dev.py feat <flags> --save` = backup, then flags as power-on default in preset 127 scene 0's
  extension tail (payload 0x6c/0x6d = 'F', flags) + COMMIT; firmware reads it once the RAM preset image is filled
  (feat_boot). QuickTone overwrite of preset 127 / saving another preset over 127 → stale/none → all off.
  `tools/fw_feat_tests.py` (save → simulated power cycle → restored; stale → 0).

## 2026-12-19 M5-dev: core5m flashed, CPU measured on the unit `[HW]` → core6 rebuilt on MEASURED weights `[EMULATED]`
- core5m flashed, postflash CRC BFBE44F9 `[HW]`; datacheck ALL OK (flash-gap streams 0x4f0000/0x528000/0x57f000) `[HW]`;
  stomp DOWN/UP LEDs correct (core4 fix) `[HW]`, owner. Backup backups/presets/20261219_post_core5m.mg30patch.
- `dev.py cpu measure` (preset 0) `[HW]`: period mean **99 559** cycles (≈100 000 as predicted); chain 61.7 % mean / 63.7 % max.
  RVB HALL 17.0 %, CMP 6.9 %, DLY 6.1 % (max 8.7 %), EFX DIST+ 5.1 %; AMP 0.4 %, IR 0.1 % (amp/cab on the slave).
  Period samples are occasionally corrupt (min 43; whole windows 53k..88k) = CYCCNT-reset glitch, as in emulation.
- `dev.py cpu sweep` `[HW]`: all models of CMP/EFX/MOD/DLY/RVB (36 steps, work/m5/sweep_20261219_114507.json). Costliest
  per type (cycles): CMP 12 901 (#11), EFX 13 150 (#8), MOD 18 764 (#12), DLY 16 157 (#7), RVB 20 820 (#5 SHIMMER);
  RVB-slot delay models 7..13 only 2.3k..6.6k.
- **WAH cannot be switched on over USB**: edit-buffer write (0x0c) does not reach the live WAH byte; CC 0 changes the model
  but bit6 stays "off" → WAH on/off follows the pedal toe switch `[HW]`. With the toe switch ON, `mg30_cpu.py wah` (new
  subcommand, CC 0 per model, merges into the sweep → sweep_20261219_114942.json): WAH 0..3 1 393, #4 2 866, #5 2 159 `[HW]`.
- **Resident (non-overlay blocks + executor) ≈ 20 000 cycles in every step** `[HW]` (emulator estimate was 6 000 instr) →
  weight table: mean × 1.15, resident 23 096, budget 85 001 (= 85 % of the **median** period; gen_tables.py used the mean,
  which the glitched windows pulled to 78 117 → fixed). Consequence: preset 0 scene 1 alone = 69 360 → room for ~15.6k of
  extras, i.e. one real reverb (SPRING) or a DLY + an RVB-slot delay, not DLY + HALL. Firmware refuses correctly (greedy).
- Test scenarios updated to fit the measured budget (mechanism unchanged): xslot reference RVB 2→4 (SPRING; #11 REVERSE is
  phase-dependent, not reference-comparable), two-extras RVB 1→8 (DIGI-DLY), greedy third budget case, ext test X2 RVB:8,
  UI overlay % computed from the budget. mg30_cpu op 0x5A retry (unit busy after a model load: 1 timeout in the first sweep).
- **core6 rebuilt** (same features) on measured weights: CRC **29F95A6E**, regress ALL OK `[EMULATED]`, not flashed.

## core7 plan (owner decisions 2026-12-19) — NOT started
Owner: skip flashing core6; ONE combined image **core7** = core6 + everything below, each behind its own USB flag (dormant =
stock), enabled + tested one at a time on the unit (hard rule 4 exception). Order = smallest risk first; any item that fails
the 3-attempt rule is dropped from core7 and reported, not blocking the rest.
- **F4 CPU-aware warnings** (FEAT_ui/edit): editor + status line show "X refused" / "spill won't fit" for the current
  preset+scene from the same load arithmetic as xslot (measured weights). Pure UI.
- **F2 momentary + long-press (stomp)**: per switch DOWN/UP: mode toggle | momentary (hold = on, release = restore);
  long-press ≥ 600 ms (default, tunable) on DOWN/UP runs a 2nd block list. CTRL long-press stays "exit stomp mode".
  Flag FEAT_STOMP2.
- **F5 per-scene stomp lists**: lists read from the current scene's payload; empty scene list → scene 0's (back-compatible
  with existing ext tails). Flag FEAT_STOMP2 (same).
- **F3 light spillover**: tail clone switches off when its output stays below −70 dBFS for 0.5 s or after 10 s max
  (defaults, tunable over USB) → CPU freed earlier; budget counts the tail only while it runs. Flag FEAT_SPILL (extended).
- **F1 free EXP mapping**: per scene, EXP1 and EXP2 each → up to 3 targets {block, param, min, max} (reversed if min>max);
  empty list → stock EXP target (bytes 125/126) unchanged. Needs: payload layout (check room in the 110-B scene payload),
  hook on the EXP read path (`FUN_11bf0` / table 0x11e38, firmware.md), param write through the stock CC param path
  (map table 0x80187030) so the DSP refresh is the stock one. EXP1 toe switch / WAH auto-engage untouched. Flag FEAT_EXP.
- **F6 type-free extras: EFX + MOD types** for X1/X2 (EFX = 21 drives + 15 mods; MOD = mods + drives). First a static
  investigation of the shared pages (0x200270xx / 0x2001b0xx / OCRAM, fw_slot_clone.py notes) → relocation plan; then
  clone + `fw_xslot_tests`-style bit-exact reference per type; weights already measured for EFX/MOD. Est. 55 % clean.
  Flag FEAT_XSLOT (types 3/4).
- **F7 S/R return-mix** (owner 2026-12-19): optional S/R mode where the chain signal passes through (dry 1.0) and the
  RETURN input is **added** at the S/R block's position (wherever it sits, lane A or B). Send jack unused → return = extra
  input (synth, 2nd guitar, mic); send used → classic parallel FX loop. Stock S/R `mg_block_sr` 0xeaa0 `[STATIC]` (decompile;
  field names `[HYPOTHESIS]`): p+0x53 send level, +0x54 return level (0..99 → gains, smoothed), +0x55 bit0 = mode
  (set → dry 1.0, return 0); otherwise dry 0 (serial loop); jack flags (state+0x1a send, +0x1b return plugged) → unplugged
  return = dry 1.0. Output = dry·in + ret·RETURN, send = in·sendlevel. Patch = after the stock gain setup, if mix mode for
  this scene and return plugged: dry := 1.0, return := level. Per-scene bit in the ext payload, on-unit editor: S/R mode
  LOOP / MIX on the CHAIN page. Flag FEAT_SRMIX. Test: emulated S/R with a synthetic return stream (mix = sum, off = bit-exact).
- **S1 power-on flag escape** (owner 2026-12-19, NOT behind a flag — it is the safety net): holding a switch at power-on
  (CTRL candidate; UP+DOWN = DFU, must not collide) makes `feat_boot` skip the persistent flags (preset 127 scene 0 tail)
  for that boot → all features off = stock. Optional: second gesture clears the saved flags. Needs: power-on switch
  sampling point before/at feat_boot (input sampling GPIO 0x8288, firmware.md). Test: emulated boot with switch held →
  flags 0, without → restored (fw_feat_tests extended). Why: flags persist since core6; a bad saved combo would
  otherwise need DFU + reflash (which also resets user IRs).
- **S2 runtime CPU-overrun fallback** (owner 2026-12-19, part of FEAT_XSLOT/FEAT_SPILL): admission is greedy on measured
  weights; add a runtime guard — if the frame cycle count exceeds the budget N times in a row (cpum counter, M5), drop
  extras/tails (tails first, then X2, X1) until it fits; report the event over USB (`dev.py cpu`). Test: emulated
  inflated weight → fallback fires, stock blocks untouched.
- **S3 hook remaining scene-copy paths** (owner 2026-12-19): `FUN_6656/6688/6712` + preset swap menus (see "Open: ...
  Other copy paths" above) copy the scene chunk without the extension tail → STALE. Same pattern as the hooked path;
  static pass first to confirm what each copies. Test: emulated copy via each path → tail follows (or cleanly STALE).
- **F1 extension — router targets** (owner 2026-12-19): EXP target types also include router lane blend and lane A/B
  levels (not stock params → own write path into the router state, ramped like the click fix). Pedal = A/B blend.
- **T1 extension-data round-trip** (owner 2026-12-19, regression item): stomp lists, EXP maps, S/R mode, router, xslot
  survive `mg30_backup.py` backup → restore and QuickTone export → import (or the loss is documented). Offline part in
  `dev.py regress`; QuickTone part = one owner check.
- Editor (`mg30ed.py`) + on-unit edit pages for F1/F2/F5/F6; `dev.py feat` names for the new flags.
- UI round 3 answers (ui_map.md): EXP sub-page per pedal (F1); lane A/B on the stock block page by a **free knob push**
  (identify the free push on core6 first).
- Gate: `dev.py regress core7` ALL OK + DIFF only intended → owner flashes core7 → per-flag device tests (M7-dev list +
  new F-tests written into p5_plan.md style checklist).

## core7 progress (2026-12-19, offline; core6 sources snapshot = work/fwpatch_core6_snapshot_1219, work/tools_core6_snapshot_1219)
- **S1 power-on escape ✅ `[EMULATED]`** (feature `featesc`, not flagged). Stock power-on key sampling = `FUN_d8e` (called at
  0xc2f6 from boot `FUN_c2b0`, before the preset image load `FUN_9ad4`): 256 matrix scans 1 ms apart into the debounce table
  0x20014d00 (u16 shift register per key k at +2k, sample bit 0 = pressed; `FUN_4ea`: low nibble 0 → pressed array
  0x2000354c+k) and the stock power-on combo check (keys 3/15 → factory init) `[STATIC]`. Hook `hk_bootkeys` (ext.c) runs the
  stock function, then CTRL (key 0x18 → u16 0x20014d30) == 0 (all last 16 samples pressed) → `feat_escaped` → `feat_boot` skips
  the saved flags (g_feat stays 0 = stock for that boot); op 0x5A sub 10 reply byte 3 = escaped (`dev.py feat` prints it).
  DFU (UP+DOWN) is the bootloader's, untouched. Side effect: releasing CTRL after boot = one stock CTRL action (key press seen).
  Clearing the saved flags = `dev.py feat none --save` (no 2nd gesture). Tests fw_feat_tests.py (+6: released/held/bounce/UP/no-hook).
- **Veneer area is nearly full**: core6+featesc uses 224 of 316 B (≈22 B per hook) → ~9 more call hooks (stub 6 B + stock ptr 4 B; entry hooks cost more). Enough for core7 if counted.
- **S3 scene-copy paths ✅ `[EMULATED]`** (feature `scenecopy`, data-dormant: presets without tails untouched). Static pass
  of every 0x8e/0x300 copy (`FUN_38e0`/`b094` callers): `FUN_6656` (persist n), `FUN_6712` (persist range), `FUN_6688`
  (op 06 swap a↔b) move whole 0x300 records → tails follow, CRC is slot-independent (already fw_ext_swap_tests).
  `mg_preset_load_alt` 0x67d2 (footswitch preset load, bypasses hk_load) → `ext_payload_current` reloads on the preset-number
  change (OK). `FUN_1316a` = USB scene dump (no copy). **Only real chunk-only copy: save dialog `FUN_292c` → `FUN_6354(src
  G18+0xd, dst G18+0xe)` at 0x2afc** (scene→scene in the scene buffer; `FUN_38e0` = (dst, src, n)). Hook `hk_scenecopy`:
  target gets the source payload (zeros if none/stale) + scene 0's stomp lists if the source has none + its own 0x6c/0x6d
  (PL_GLOBAL, flags) kept; both without extension → untouched. Tests tools/fw_scenecopy_tests.py (7 checks).
- Payload map for core7 (ext.h, v1-compatible, reserved bytes were 0): 0x00 stomp L/M/C + ctrl_mode + byte 7 (F2 modes),
  0x08 X1, 0x20 X2, 0x38.. F2/F5/F1/F7 (allocated per item), 0x6c/0x6d PL_GLOBAL.
- **F4 CPU-aware warnings ✅ `[EMULATED]`** (FEAT_UI/EDIT display; data from xslot.c). `xslot_spill_warn()`: bit k = spill tail of
  type k (0 DLY, 1 RVB) would not fit now (armed, X slot k free, no tail running: load + w(current model) + OVH > budget);
  bit k+2 = last tail refused (latched until one is admitted). Fix: a refused spill no longer sets `xs.over` (was a bare "+!").
  Status line "SPILL!D/R/DR"; editor footer chip "NO SPILL ROOM"; editor hash includes it. Tests fw_spill_tests.py (+4).
  Finding: preset 0 scene 1 (load 69 360 / 85 001) → RVB spill predicted not to fit, DLY fits.
- **S2 runtime overrun guard ✅ `[EMULATED]`** (part of FEAT_XSLOT/SPILL: runs only while rs.xa != 0). router hk_exec times
  exec_body with CYCCNT (cpum off) → `xslot_guard`: leaky counter (+1 over threshold, −1 under), at 64 (~10 ms sustained) shed
  next non-empty level: 1 spill tails, 2 X2, 3 X1; reset on preset/scene change; CYCCNT-reset samples (>2 M) ignored.
  Threshold `xs_guard` (0 = budget). XINFO (op 0x5A sub 6) reply +2 bytes: shed level, events → `dev.py cpu`/mg30ed xinfo.
  Tests tools/fw_guard_tests.py (10 checks: sheds X2 then X1, live chunk untouched, bursts 30/40 don't fire, scene reset, flags off).
- **Flags 9 bit** (core7): FEAT_STOMP2 0x40, FEAT_EXP 0x80, FEAT_SRMIX 0x100. op 0x5A sub 10 write = 2 data bytes (bits 0–6,
  7–13; core6 reads only the first), read = no data or old 0x7f; reply {lo, linked lo, escaped, hi, linked hi}. Saved: tail
  0x6b = hi (0x6c 'F', 0x6d lo); PL_GLOBAL = 0x6a..0x6d. mg30ed/dev.py feat names stomp2, exp, srmix. fw_feat_tests +4.
- **F2 + F5 ✅ `[EMULATED]`** (FEAT_STOMP2, stomp.c). Payload: 0x07 switch modes (bits 0–1 DOWN, 2–3 UP: 0 toggle,
  1 momentary), 0x38 u16 DOWN-long list, 0x3a UP-long list, 0x3c threshold ×10 ms (0 = 600). Own edge machine on the raw key
  state (pressed 0x2000354c+k, held-ms 0x20014d38+4k): toggle = list at release, long list at the threshold (then no short);
  momentary = listed blocks forced ON while held, exact previous state restored (dropped if the preset/scene changed); combo
  (both / stock 0x10) = no lists, momentary restored; keys held when stomp mode starts are ignored until released; leaving stomp
  mode restores a held momentary. F5: current scene's lists if it has any (0x00..0x07, 0x38..0x3c), else scene 0's (also for
  LEDs, CTRL list C, ctrl mode). Flag off = M3 unchanged (old tests pass). Tests fw_stomp_tests.py (+10).
  Open for item 6: on-unit editor still edits scene 0 lists only (needs current-scene editing + mode/long fields).
- **F3 light spillover ✅ `[EMULATED]`** (FEAT_SPILL). Tail end: below −70 dBFS for 0.5 s or after 10 s (was −100 dBFS / 12 s);
  tunable over op 0x5A sub 11 {−dBFS 40..120, cap 1..60 s} (RAM; .bss 0 = defaults: no initialised RW data in the ITCM blob).
  **Budget fix**: spill weight = running tail model + OVH, OVH only after the tail (was the live model's weight on top of the
  chain block that already counts it → over-counted, refused extras for nothing). Tests tools/fw_spill_f3_tests.py (6 checks):
  −70 dB tail ends 1.49 s after the change vs still ringing at 1.9 s with −100; cap 1 s exact; load 78 140 = chain 70 810 +
  old DLY 7 030 + 300 while the tail runs, 71 110 = chain + 300 after.
- **F1 free EXP mapping ✅ `[EMULATED]`** (feature `exp`, FEAT_EXP, exp.c + router.c). Stock path `[STATIC]`: mg_exp_switch_handler
  FUN_11348 → EXP1 `bl mg_exp1_assign(target, A/B, G18[0x12])` at 0x117ee (EXP mode = toe state G18[0x11] == 1, value changed),
  EXP2 `bl FUN_11a8c(.., G18[0x26])` at 0x11830; stock write = plain live[param] = value (DSP polls). Hooks on both calls.
  Payload 0x40: EXP1 3 × {type, p, min, max}, EXP2 at 0x4c; type 1 = live byte p (0x0c..0x5a only), 2 = router (p 0 blend,
  1 lane A level, 2 lane B level); value = min + (max − min)·pos/100 (reversed if min > max), clamp 0..127; pos = stock value
  (0..100 after the preset EXP range). No entry for that pedal in the scene / flag off → stock call. Router targets: multipliers
  on the merge gains (blend b: A·min(1, 2(1−b)), B·min(1, 2b); levels (v/100)²), one-pole 0.05/block, dropped on preset/scene
  change; byte 135 untouched (no rebuild/fade). Tests tools/fw_exp_tests.py (15): reversed range, refusals (block/routing
  bytes), per scene, blend 0 == stock lane-B mute (3.7e-9), level 50 → ×0.25 (1.5e-8), glide (19 % in 4 blocks), scene drop.
  Toe switch / WAH auto-engage untouched. Veneer now 64 B free.
- **F7 S/R return-mix ✅ `[EMULATED]`** (feature `srmix`, FEAT_SRMIX, srmix.c; payload 0x58 bit0 per scene). Stock
  `mg_block_sr` `[STATIC]`: state 0x20000404 {[0] on; send/return/dry {cur, target} at +0x14/+0x1c/+0x24, per-sample one-pole
  c = 0.999 (literal 0xed78)}; return input = mono buffer 0x2000a59c; dry target 0 only in serial-loop mode (on, 0x55 bit0
  clear, RETURN plugged G18[0x1b]); out = dry·in + ret·RETURN. Wrapper `sr_wrap`: stock call, then out += g·(1 − d)·in with
  d = stock dry reproduced per sample from its state, g 0↔1 with the same smoothing on MIX on/off → total dry exactly 1 in MIX
  whatever the jack state (no dip on (un)plugging), bit-exact stock when g = 0. Installed while FEAT_SRMIX (or g ≠ 0) in the DTCM
  block table entry 10 fn (0x200000c8, {id, fn, io} × 12) **and** the executor record (rebuilds copy the wrapper; one-block
  stock fallback otherwise), stock pointers restored when dormant. Runs from router hk_exec (no own hook). Tests
  tools/fw_srmix_tests.py (10): flag off / LOOP / unplugged bit-exact, MIX = stock + chain (1.4e-5), total dry 1 ± 3e-5 across
  unplug/replug, flag cleared → g → exact 0, pointers survive rebuild + restored.
- **F6 static pass (partial, 2026-12-19)** — scripts: scratchpad f6scan.py (record dst + page-word refs), f6write.py (stock slot
  run under a memory-write watch). Record destinations of all 36 MOD / 36 EFX models stay inside each slot's own ITCM/DTCM/
  work windows (as DLY/RVB). Page/literal refs to 0x200270xx and OCRAM 0x2020xxxx exist for **all** types incl. DLY/RVB (clones
  bit-exact) → shared read-only tables / block-local scratch, not a blocker. **MOD** (models 0, 3, 12, 20, 30) writes only its
  windows, scratch 0x200270xx and **0x200022c0..0x2000233f** → its private range is larger than TYPES['MOD'].priv
  (0x200021f8 + 0x100) → correct priv to ≥ 0x148 B; 0x2001b0xx/0x2001d8xx only read (tables). **EFX**: model table lives in
  DTCM RAM (0x200014e0, not ITCM); under the global write-watch harness the first block runs away (fill from 0x200014c0 to
  unmapped 0x20080000, pc 0x3882) for every model tried, while the same model runs 80 blocks cleanly without the watch →
  harness artifact suspected, open. EFX pages also reference 0x20029xxx (= CMP DTCM window: shared coef tables?) → check
  read vs write next.
  Plan (next session): (1) EFX: reproduce runaway without the watch hook / find the 0x3882 caller (memset len); write-watch
  restricted to RAM ranges; (2) `fw_slot_clone.py test MOD 0,3,12` with the corrected priv (interference + isolation checks);
  (3) assets: 4 types × 2 slots of code + model tables do not fit ITCM 0x36000–0x38000 (8 KB; MOD/EFX tables 3 KB each) →
  tables to the XIP flash gap (read only at model change), code stays ITCM; (4) xslot.c XS_NTYPES 4 (payload type 3 EFX,
  4 MOD), PARAM offsets for MOD/EFX + the +0x5d alt-range bit in the fake live buffer; (5) fw_xslot_tests reference per type.

## 2026-12-19 core6 on the unit (M7-dev, partial; owner stopped the tests for this version)
- postflash: CRC **29F95A6E** `[HW]`. First backup read-back was all zeros (dump stalled right after the IR upload) and the
  first IR 1B upload was cut short; resend + re-read → read-back == reference `[HW]`. dev.py postflash now waits 5 s and
  retries the IR restore once (backups/presets/20261219_post_core6.mg30patch = good).
- Saved default flags found active at power-on: ui,theme,spill (persistence works `[HW]`).
- `feat ui` → play page fully stock (nothing to show) `[HW]`. `feat ui,edit` → ENC3 opens the editor, page switch, ENC4 exit OK `[HW]`.
- `xslot 0 0 X1=DLY:3@RVB` (committed to preset 1A scene 1, load 77 651 / 85 001) + `feat ui,edit,xslot` → the feat reply came
  back, then **no USB reply to anything** (xinfo, info, feat) `[HW]`. Unit state not inspected (owner stopped the tests).
  Open: hang vs USB-only stall; extra-slot first load on HW (staging + chunked zero-fill in the audio IRQ) is the prime suspect.
- State left: preset 1A scene 1 has an X1 tail (inert unless xslot is on); saved default flags = ui,theme,spill (spill uses the
  same clone machinery → consider `dev.py feat none --save` at the next session before anything else).
- **core7pre regression ✅ `[EMULATED]`** (all but F6): build tests, parfree, router (+click, click models), ext, ext swap, stomp,
  xslot, xslot click, spill, ui, feat, cpum, scenecopy, guard, spill F3, exp, srmix, weights: ALL OK. Two old checks updated for
  intended changes: fw_ui_tests (9-bit flag protocol: linked lo now incl. STOMP2; unknown-bit probe = hi byte) and
  fw_spill_tests RVB 2→3 (F3 accounting charges the running tail's OLD model: 65 947 + 19 455 + 300 = 85 702 > 85 001 → refused
  at the measured budget = correct; the old pass relied on the over-lenient accounting; now checked with budget 100 000 =
  seamless, and at the measured budget = refused).

## 2026-12-20 core6 xslot hang — repro + boot hang after it
- Start of session: CRC 29F95A6E, flags none at power-on. Tails (all 384 read, backups/presets/20261220_pre_core6_resume.tails.bin):
  only 1A scene 0 (= display scene 1) VALID: stomp 80 00 40 01 08 00 01 00 + **X1 = DLY:3@RVB** (the 12-19 test; 0-based scene 0).
  **Preset 127 scene 0 tail (saved flags, written once 12-18 22:20) = NONE**, no host write to 127 since (logs checked);
  owner did not clear it. Lost between 12-19 13:28 (xslot COMMIT of preset 0 + flags on + hang) and 12-20 power-on. Unexplained.
  Stock presets+IRs byte-identical to 20261219_post_core6 `[HW]`.
- `feat xslot` on preset 1A (its X1 extra) → feat reply, then nothing; kernel: UAC clock/freq requests err -110 (EP0 dead);
  owner: **silent + UI frozen** = full CPU hang `[HW]`, 2/2 reproducible with this extra.
- `tools/fw_xslot_unit_probe.py` (unit's 1A record + exact payload, FEAT_XSLOT on/off, 400 blocks) `[EMULATED]`: no fault,
  no runaway, peak ~50k instr/blk, X1 engages @64, load 78 667/85 001; snapshot diff: extra writes only inside clone windows
  (0x3e000, 0x2002e000, 0x80581000-2fff, 0x80640000-1fff, 0x80643000) — no stray pages. Limits: zero-over-zero invisible,
  no main loop/RTOS/DMA/FlexSPI. (A global UC_HOOK_MEM_WRITE reproduces the F6 0x3882 memset runaway even with flag off → harness artifact.)
- **After the power-cycle the unit hung at the boot logo** (plain power-on) `[HW]`; DFU (UP+DOWN) reachable. After the 12-19
  hang it still booted → the hang can leave flash state broken (app or stored data). Recovery: DFU reflash core6.
- Suspects: (1) clone windows not free on HW (static evidence weak) → `tools/mg30_winscan.py --live` (read-only PEEK,
  flags off) after the reflash; (2) something in the hang path touching FlexSPI/flash (127 tail loss + boot hang both = flash).
  Do NOT re-enable xslot/spill on the unit until explained.
- **Recovery 2026-12-20** `[HW]`: core6 DFU reflash (VM) → still stuck at the logo (2+ min); factory reset UP+CTRL → no change
  (probably never runs: the combo is handled by the app, which hangs earlier); official V1.0.5 via DFU → **boots**, CRC EC776A69.
  Stock dump vs this morning: all 128 presets' scene data identical, only IR areas of 0/1 reset (normal after a flash);
  IR restore → read-back == 20261220_pre_core6_resume (sha 7daae3be) `[HW]`.
- ⇒ core6's boot hang depends on data only patched code reads (extension tails — 1A sc0 still holds X1 DLY:3@RVB, stock
  leaves tails in flash — or other patch state). Do NOT flash a patched build again until the core6 boot path is emulated
  with the unit's stored tails (1A sc0 payload from backups/presets/20261220_pre_core6_resume.tails.bin) and the hang is
  explained. Update stream coverage: t4 = 0x60040000..0x61BEE400 (incl. IRs 0x61800000); presets 0x61F00000 + bootloader
  block 0x60000000..0x6003FFFF (HW config 0x6003F000) are NOT rewritten by an update.

## 2026-12-20 (pm) core6 hangs explained offline — fixes in core7 sources
**Boot hang = retained blob RAM** `[EMULATED]` (tools/fw_warmboot_tests.py): blob bss lives in SDRAM 0x81fb0000, a gap no stock
init touches; `rt_init()` zeroed it only when `ram_magic` was missing. SDRAM keeps its content across a reset/short power-off
(DFU reset, quick power cycle), so after the xslot hang the old bss came back with a valid magic: **g_feat = xslot still on at
boot**, no USB message needed; `feat_boot` only ever sets g_feat (never clears it). Boot preset = 1A (last used) with its X1
extra → the same hang as the USB-triggered one, at every boot. Fits all observations: core6 DFU reflash still hung (SDRAM kept
across the DFU session), factory-reset combo never ran (app hangs earlier), stock boots (ignores the gap), the 12-19 hang
did not leave a boot hang (unit off overnight → SDRAM decayed). core6: test reproduces flags 4 after the warm reboot.
Same hole in core7's S1 escape (hk_bootkeys also calls rt_init). Also latent: bss of an older build with the same magic
surviving a reflash.
- **Fix (rt.c, all builds from now):** boot token `itcm_boot` in blob .data (ITCM 0x33ba4 in core7wb) — the bootloader
  copies the image into ITCM at every reset [HW C0DE0002] → token 0 at each boot → bss zeroed once per boot. Not a feature
  (no flag): runtime hygiene. core7wb: warm reboot → flags 0 `[EMULATED]`; full regress ALL OK; warm-boot test in `dev.py regress`.
- Consequence: after any hang, a power cycle now boots with the saved flags only (127 tail; currently none), and S1 works.
- Before the next patched flash: unit off ≥ 1 min first is no longer needed with the fix, but harmless.

**xslot freeze (the first hang) — offline checks** (tools/fw_xslot_memcost.py, unit's 1A + X1 DLY:3@RVB):
- Ruled out `[EMULATED]`: unaligned accesses to SDRAM/flash (0; SDRAM is device-type under the MPU → would fault on HW),
  peripheral accesses from the executor (0, also with the extra), accesses above 32 MB SDRAM (0), stack vs DTCM window
  (MSP top 0x20027000, grows down, window 0x2002e000+).
- **Leading suspect: block overrun during the first load.** SDRAM is uncached/device → per-access cost unknown, invisible to
  instruction counts. core6 loading blocks: ~2 160 SDRAM stores + 380 loads per block (8 KB zero-fill / whole record copies)
  on top of a chain that already costs ~61k cycles (measured weights / 1.15; 1.76 cycles/instr vs emulator). Cost model
  (1.76 cyc/instr, SDRAM 40 r / 30 w): **core6 loading block ≈ 196k cycles = 2× the 99.6k period** for ~64 blocks;
  even 10 cycles/store → ~99k. Not proven `[HW]`; a fault loop fits "silent + frozen + USB dead" as well, but nothing in
  the emulated path faults.
- **Mitigation in core7 sources** (xslot.c): ZF_CHUNK 8 KB → 1 KB; record copies chunked too (were whole in one block);
  staging 32 × 256 B with fused copy+rebase (no read-back); the loader works in 256 B steps and stops once CYCCNT shows
  the block's time left (99.6k − chain weight − 8k margin) used up (≥ 1 step/block; CYCCNT enabled by stock FUN_3814).
  Cost model 40/30: worst loading block **89k** (core7wb4). First load of a DLY extra now ~70 ms+ (muted meanwhile).
  xslot + spill suites ALL OK (test pluck moved after the longer load; DLY still bit-exact). Build core7wb4.
- Still open: HW-only users of the clone windows (`mg30_winscan.py --live`, flags off) — first read-only step after the
  next patched flash; then xslot on a LIGHT preset with `dev.py cpu` running before trying 1A.
- Recommended next HW sequence (needs owner): flash core7 → postflash → winscan → cpum on, xslot with a light extra on a
  light preset (watch the guard/cpum numbers during the load) → only then 1A's X1.

## 2026-12-20 F6 EFX + MOD extra types ✅ `[EMULATED]` (build core7f6b)
- Clone A/B (tools/fw_slot_clone.py test, stock vs clone in one emulator + isolation): **MOD 1..35 and EFX 1..35 bit-exact**
  (logs work/p9/f6_mod_all.log, f6_efx_all.log). Model 0 of EFX/MOD = bypass: the stock block turns live 0 into a load of
  model 1 → not usable as an extra (xslot refuses it, mg30ed/editor skip it).
- Fixes found on the way: MOD private ctl = **0x200021f8..0x20002313 (0x11c B)** (measured by snapshot diff; ends where RVB's
  begins; the 12-19 note "up to 0x2000233f" included RVB). Clone ctl/par layout had 0x100 spacing → ctl (MOD 0x11c, EFX 0x140)
  overlapped par: now par = ctl + 0x180 (test harness and xaddr). EFX "runaway at 0x3882" = Unicorn artifact of global memory
  hooks (also breaks the VFP-double fallback); snapshot diff instead: EFX writes stay in 0x20001394..0x200014ab.
- Dry gain: FUN_14a56 sets par+0x14 for MOD/DLY/RVB, not EFX → xslot writes it for MOD too; lane-B wet-only rule = router.c
  has_dry (MOD 4/10/11/15 and DLY 5 = 100 % processed; EFX always 100 % processed).
- MOD extra in the chain: bit-exact vs a separate original started one block later (first active block = MOD loader settle
  step, passes dry; inside the muted load phase anyway).
- Space: clone code 4 types × 2 slots = 6 448 B in ITCM 0x36000 (≤ 8 KB). **Model tables + initial ctl/par images = data pack**
  (17 224 B, header 'XSDT' + len + CRC32) in the flash gap at stream 0x530000 (flash 0x60570000), copied to SDRAM 0x80660000
  by `xslot_data_init()` from the preset-load hook (main context; the audio IRQ never reads XIP, which the stock code
  programs during saves). Until copied/valid: no extra and no spill (xslot_prepare gate). Harness: RT.make calls it.
- UI: extra types 3/4 shown with stock icons EFX 850/851, MOD 860/861 (icon table 0x28e70 = (off,on) per block id `[STATIC]`),
  editor chips EFX2/MOD2, type cycle OFF→DLY→RVB→EFX→MOD, params from the scene's own block (EFX 20+7, MOD 54+7).
  mg30ed: `X1=EFX:3@AMP`, `X2=MOD:12@DLY`. Weights: measured EFX/MOD tables (weights.h types 2/3).
- Not done: 'alt range' bit +0x5d per extra (extras use the stock block's bit through the fake live copy); CPU cost of
  EFX/MOD clones whose stock work RAM is OCRAM (clone work = uncached SDRAM) is not measured → guard S2 + first `dev.py cpu`.

## 2026-12-20 (late) editor pages + T1 + core7 build `[EMULATED]`
- On-unit editor (ui_edit.c): 4 pages cycled by ENC3: CHAIN (+ row 7 **S/R MODE** LOOP/MIX, F7, rows 30 px), BUTTONS,
  **STOMP+** (F2: DOWN/UP TOGGLE|MOMENTARY, LONG PRESS 200..2500 ms (600 = 0), DOWN-long / UP-long grids), **EXP** (F1: per pedal
  3 × {target, min, max}; targets NONE, A/B BLEND, LANE A, LANE B, 65 block params "DLY P3"; range resets when the kind changes;
  cursor skips min/max of empty entries). F5: with FEAT_STOMP2 the grids/modes/ctrl mode edit the **current scene**; a scene
  without own lists shows scene 1's, first edit copies them (lists, modes, long lists) then applies the change. Header: 4
  tabs (FONT_S), scene chip 462, STALE chip 512. Extras: model names for EFX/MOD. Screenshots work/p9/ui/m7_{chain_sr,stomp2,exp}.png.
  fw_ui_tests page_tests (+12 checks).
- **T1** tools/fw_t1_tests.py: stomp+F2 lists, F1 maps, F7, X1/X2 EFX/MOD, saved flags → mg30ed backup (READ ×768 through the
  SysEx hook) → restore into a fresh image → all 4 valid tails identical + VALID. Fix: `mg30ed backup` now keeps only VALID
  tails (a STALE one would have been re-signed = resurrected by restore). QuickTone export/import = owner check (tails → STALE).
- mg30ed tests (fw_mg30ed_tests.py) + T1 in `dev.py regress`. **core7** built: info CRC expect **A387C3F6**, 53 227 B differ,
  all intended. Device checklist: notes/core7_tests.md.

## 2026-12-20 (evening) core7 on the unit: COMMIT lock-up → root cause + core7b flash guard
- `[HW]` core7 flashed with the Linux flasher, postflash OK. `mg30ed xslot 0 0 X1=off` = tail write (ACK) + COMMIT → full
  lock-up (screen frozen, no audio, no USB reply). After power cycle: **1A sector erased (0xFF), never programmed**.
- Root cause `[STATIC]` + `[EMULATED]`: audio IRQ1 → FUN_12758 → 1b370 → FUN_8288 (every 8-sample block) → FUN_8408 calls
  page[cur].encoder fn unconditionally; page 0 = `xg_hk_enc0` → `hk_enc0` in XIP. core7, flags off: **46 XIP instruction
  fetches per audio block** (emulator). Stock flash erase/program (FUN_af88 / afd0 / b018 → FUN_e656 FlexSPI IP command,
  chip-table wrappers b1b2 WREN / b1d4 poll) never masks IRQs → an I-cache miss on the XIP code during the erase fetches
  from busy flash → lock-up. core6 survived 2 COMMITs on I-cache luck (same thunk). Stock rule: nothing reached from IRQs
  runs from flash — our XIP thunks broke it.
- Fix **core7b** = core7 + `flashguard` (not flagged, safety net; fw_build refuses XIP code without it):
  `flashguard.c` entry hooks on af88/afd0/b018 → `flash_busy` up while each runs (each waits for the chip inside);
  thunks call `xip_gate(mask, slot)` (xip.c, ITCM): no XIP if flash_busy, XIP image bad, or the hook's flags are off
  (render0 mask UI|EDIT|HOME|THEME, enc0 mask EDIT; one extra entry after a flag goes off for cleanup);
  `xslot_data_init` (data pack in XIP) defers while flash_busy. Veneer area now FULL (0 B; 16 hooks).
- Test `tools/fw_flashguard_tests.py` (in dev.py regress): flags off → 0 XIP fetches; editor open → XIP; flash_busy →
  0 fetches; flag-off cleanup entry closes the editor then 0; af88/afd0/b018/persist(0): every FlexSPI IP command under
  flash_busy. ALL OK on core7b `[EMULATED]`.
- Residual risk: an XIP *data* read from a context that preempts an erase — only XIP-code readers exist (UI rodata via XIP
  code; xslot pack, now guarded). Saves on the unit stay forbidden on core7 until core7b is flashed.

## 2026-12-20 (night) core7b on the unit `[HW]`
- Flashed core7b (CRC A2550414). postflash --restore 0: 1A rewritten by 3 stock persist writes, read-back == REF -> **flashguard fix
  confirmed `[HW]`** (+ 3 COMMITs via `feat --save`, all replied). Clone windows still free (winscan, same as core7).
- Bootloader dumped read-only: work/bootloader/bl_20261220.bin (256 KiB, 2 passes equal, sha 519332b9; FCFB @0, IVT @0x1000,
  strings "m_boot", RT1052). B7 analysis (chunk index vs sequential) = offline TODO.
- S1/boot fix `[HW]`: saved default `ui` survives quick power cycle; RAM-only `ui,edit` does not; CTRL held at power-on -> flags
  none + escaped. Saved default back to none.
- Editor `[HW]`: opens, 4 pages look OK, BUT (1) knob map: firmware encoder index k -> physical knob (left->right) =
  k-to-knob map in ui_map.md "Physical knob map" (knob1=k1, knob2=k3, knob3=k0, knob4=k2) (owner: knob 4 opens/pages, knob 2 closes). ui_map.md "ENC1..4" = firmware indices, not panel order.
  (2) **constant refresh** while open: ed.hash stable over 10 samples (editor draws once) -> stock renderer repaints over it
  `[HW]`; cause `[HYPOTHESIS]`: emptied ELEM slots vs PREV copies -> stock erase every frame. Fix = core7c (multi-frame emulator
  test of ui_edit_render first) + ergonomic knob remap (cursor/value/page/exit by physical position).
- F1 exp `[HW]`: EXP1 -> EFX.3 (T SCREAM level) smooth + audible; DLY.3 "snaps" = stepped param, not a bug. BUT works only
  while the toe switch has WAH engaged (hook 0x117ee is inside the stock EXP-mode branch) and then WAH gets no sweep.
  **Owner decision 12-20: mapping works ALWAYS and REPLACES the stock EXP1 target** while the scene has an entry -> core7c:
  hook the pedal value upstream of the toe-switch branch (find the read in FUN_11348), skip stock write when mapped.
- F2 `[HW]`: momentary (DOWN held = DLY on) OK, scene 2 falls back to scene 1 lists (F5) OK; long-press in toggle mode OK
  (momentary ignores long lists by design, stomp.c:56).
- F7 srmix `[HW]`: dry + return mixed (octave pedal in the loop), unplugging RETURN: no level dip. (A "dead return" during the
  test = plug not fully in; stock S/R showed return gain 0 = not detected.)
- **xslot `[HW]` 2026-12-20 18:35, preset 22C (light, load 71 216): flag on -> no hang, but S2 guard shed X1 at once (events 1,
  then 6 after reloads; threshold = budget 85 001). Budget raised to 92 000 in RAM (guard follows) + scene reselect -> UI
  FROZEN, audio crackling, USB dead = overload lock-up.** => the "cycle-bounded" first load (core7wb4) overruns the block
  period on HW; the guard at 85 001 was masking it. Hang rule: xslot (and spill, same clone/load path) OFF the HW until the
  load phase is explained in the emulator with HW-like timing (CYCCNT incl. SDRAM/cache stalls; the emulator counts instrs).
  After power cycle: CRC A2550414, flags none, presets intact except 22C (below).
- COMMIT side effect `[HW]`/`[HYPOTHESIS]`: after the 22C xslot COMMITs, 22C's stored scenes differ from the 17:53 backup in
  EFX model/params, g92 (73->93), CTRL assign (1->42), all scenes -> COMMIT (FW_PERSIST) saves the CURRENT RAM preset incl.
  unsaved edits. Check with the owner whether those were their edits; mg30ed COMMIT should warn (or only commit when the
  edit buffer is clean). Backup backups/presets/20261220_after_xslot_freeze.mg30patch.

## 2026-12-20 (late) core7c offline (queue item 2) — build `core7c` (in progress: test image core7c1)
- **(b) editor "constant refresh"** `[EMULATED]` tools/fw_edit_frames.py: page-0 draw run 8 frames with the editor open
  (FUN_23196 -> hk_render0 -> ui_edit_render): editor draws ONCE, stock renderer FUN_103b6 draws nothing afterwards (list
  and both copies empty), framebuffers identical frame to frame. `[STATIC]`: page 0 draws only through the element list
  (FUN_22998/214f4/23312/2349c/2303c/22ece/22f44 make no direct blits); flips only after a render that drew (0x2001478c =
  render counter, +0x84 of 0x20014708); FUN_10300 then copies front -> back. LCD IRQ42 only sets the frame tick 0x20014a18.
  => the unit's repaint source is outside the page-0 path (not reproduced). Diagnostic added: ed.ndraw / ed.nrender counters
  + `dev.py edprobe [s]` (read-only PEEKs: editor draws/s, stock renderer draws/s, page byte, filled element slots) -> one
  run with the editor open tells which source repaints. Owner step in core7c tests.
- **(c) knob map** (owner 12-20) `[EMULATED]` fw_ui_tests knob_tests: knob1 (k1) cursor, knob2 (k3) value, knob3 (k0) /
  knob4 (k2) turn = page (cw next / ccw previous), knob4 turn opens, **knob4 click (key 7) closes**. Veneer area is full ->
  no keys hook: `[STATIC]` FUN_4a2 (key scan + FUN_4ea state: down 0x2000354c+k, pending-press 0x2000356c+k set on the
  press edge) and FUN_8288 -> FUN_8408 (encoders) run back to back in the audio IRQ (FUN_1b370); the main-loop key handlers
  (FUN_eb8 via FUN_c2b0) consume the pending flag. hk_enc0 clears pending[7] while open (stock never sees the click) and
  closes on release; held while opening -> that release ignored. Footer hints updated (K1/K2/K3/K4, PUSH K4).
- **(d) F1 EXP1 always + replaces** `[EMULATED]` fw_exp_tests: raw NOPs at 0x117d8 (`bne` toe state != 1) and 0x117de
  (`bne` unchanged) -> the hooked `bl` at 0x117ee runs on every FUN_11348 pass. hk_exp1 unmapped/flag off = exact replay of
  the skipped stock branches (toe off: EXPS[0x15] = 1; toe on + changed: stock mg_exp1_assign). Mapped: map driven by the
  pedal position 0x2000000e (0..100, before the stock preset range), no stock write (no WAH sweep), toe off: stock volume
  G18[0x12] pinned to its full-travel value (live[0x0b] bit6 ? 100 : 51 + 0.49*live[0x58]; integer form equal to the stock
  float math for all 65 536 inputs incl. lo = live[0x57]/2). Live writes only on change (re-applied after a scene reload).
  Risk `[HYPOTHESIS]`: stock stores the pedal volume at 0x117cc ~20 instructions before the pin; if an audio-side reader
  sees that value in between -> rare one-block volume dip while the pedal moves (listen in the HW test). Veneer fallback
  path (blob missing) would call mg_exp1_assign every pass (image already broken in that case).
- **(e) mg30ed COMMIT guard** `[HW]` 2026-12-20: before a live COMMIT of the SELECTED preset, edit buffer (op 0x0c read) is
  compared with the stored flash page (PEEK 0x61f00000 + n*0x1000, 3 x 0x100); differences -> refuse (unless
  --commit-anyway). On stomp/exp/srmix/xslot/restore/feat --save + TUI write. Unit test: 1-byte unsaved edit detected
  ("s0:63(15->16)"), edit buffer restored, re-check clean.
- **(a) xslot first load / lock-up** — HW re-read `[STATIC]`: the 12-20 lock-up came AFTER the guard had shed X1 at 85 001;
  budget + guard were raised to 92 000 over USB and the scene reselect re-activated the already-loaded X1 directly (no load
  phase). 92 000 leaves ~7.6k cycles/block for the IRQ outside the executor + main loop + USB (resident ~20k measured) ->
  overload. The guard was also BLIND during staging/first load (rs.xa = 0 until active). Fixes in xslot.c/router.c:
  (1) guard threshold capped at W_BUDGET whatever USB sets; (2) prepare bit 0x40 while staging/loading -> router times those
  blocks, guard sheds after 4 over-budget load blocks (levels count loading slots); (3) load work per block bounded by
  MEASURED time: room = W_BUDGET - 4000 - (previous executor time - its own load work), no work until one block was measured
  (first block after a change), loader chunk scaled to the room (cycles/256 B estimate, >= 16 B), stage pieces 64 B
  (SG_STEPS 128) with their own estimate; no progress for 12 000 blocks (2 s) -> slot refused (over bit, CPU LIMIT) until
  the next preset/scene change. `[EMULATED]` tools/fw_xslot_loadtime_tests.py: cycle model = uncached SDRAM cost per access
  (xslot regions as MMIO) + calibrated chain cost K inside the timed window; light / heavy (12k under budget) / no room /
  guard cap at 92 000 — ALL OK for SDRAM costs 40/30 and 80/60 cycles; at 20/10 only a "slower" assertion was wrong
  (both capped by 1 KB/block) -> relaxed. Load-phase overhead without steps: 2.4k / 6.0k / 12.0k cycles per block for the
  three cost models; one 256 B step 670 / 2 000 / 4 750 cycles.
- **Emulator finding** `[EMULATED]` 2026-12-20: Unicorn mis-tracks the Thumb IT state when code/block hooks OR memory
  hooks are installed: after `itett hi` in xslot_prepare (0x32b94) the IT bits were still set at the following `bl ld_done`
  and ld_done's first two instructions were skipped (CYCCNT never read). Without hooks the same code runs correctly.
  Consequence: suites that count cycles with UC_HOOK_CODE (fw_cpum_tests.dwt -> fw_guard_tests, fw_xslot_memcost) can
  mis-execute IT blocks before calls; their passes are weaker evidence than assumed. New cycle-model tests use MMIO
  (CYCCNT and SDRAM regions) instead of hooks. TODO (optional): move dwt() to the MMIO scheme.

### 2026-12-21 core7d — slow UI redraw (owner: home + editor visibly slow on every change; home+theme now saved default)
Profile `[EMULATED]` tools/fw_draw_prof.py core7c home (one forced redraw, hm.hash flipped): 4.54 M instructions,
628 k framebuffer writes (> 384 k = full 800x480 once + text), 303 XIP data reads. g_text/glyph 54.7 % (~10 instr/px,
per-pixel blend + per-glyph alpha prep), stock rect fill FUN_10264 43.2 % (~5 instr/px, 16-bit stores). Editor: same
primitives, draw(0)+draw(1) = 2 full pages per change. On HW the UI task only gets the CPU left by the audio IRQ
(chain load 60-80k of 99.6k cycles/period) and FB stores go to SDRAM -> visible paint `[HYPOTHESIS]`.
Plan (all behind existing flags; measure first):
 1. HW timer: DWT CYCCNT around home draw / editor draw -> hm.cyc / ed.cyc (last, max), PEEK via dev.py (edprobe ext.).
 2. Dirty regions: home + editor keep per-field content hashes, repaint only changed fields (background of that field
    only, no full-screen fill); full repaint only on page change / theme change / stock buffer reset (hm.done logic).
 3. Own fill g_fill: 32-bit (2 px) + STM bursts per column instead of FUN_10264 (column-major FB, x*0x1e0+y).
 4. Glyph: cache alpha table per (font, char) in SDRAM (small LRU), blend via precomputed fg/bg ramp (65 entries per
    colour pair) -> no per-pixel multiply.
 5. Editor draws only the back buffer + stock flip (as home does), never the shown buffer.
 Target `[EMULATED]`: field change <= 5 % of today's instructions; full page <= 50 %. Then HW cycles via step 1.
Result 2026-12-21 (core7d1 interim) `[EMULATED]`: steps 1-5 done in ui_gfx.c/ui_home.c/ui_edit.c (flags unchanged: HOME/EDIT).
 - Dirty tiles (128x16 px, 7x30): page draw runs RECORD (op params hashed into covered tiles) then CLIP (ops only inside
   changed tiles, same order) -> pixel-identical to a full draw by construction. Per framebuffer tile state; stock sync
   (FB buf -> 1-buf copy when SYNCF 0x200026f8 == 1 and no flip, FUN_23196 tail) mirrored.
 - Back buffer only (1-buf = the renderer's target) + flip: home perturbs the front element copy so the renderer runs
   (kept slots 6/12/48..77 repaint on top) and flips; editor bumps the flip counter 0x2001478c; editor skips painting
   the 2nd buffer when the stock sync will copy it. Editor clears ALL element fields (y/w/h differences caused stray flips).
 - Own fill (32-bit stores), glyph colour cache (64 x (glyph, fg, bg) -> 64 colours), run-based glyph writer (-O2).
 - g_prof (DWT cycles last/max per home/editor, tiles, flips) for dev.py uiprof.
 tools/fw_draw_tests.py: 19 actions home+editor, shown frame pixel-identical to core7c code (core7d0), buffers synced,
 0 writes into the shown buffer: ALL OK. tools/fw_draw_prof2.py (4 frames, incl. stock 768 KB sync copy ~388k instr):
   home CTRL change 5.01M -> 0.85M; editor open 7.46M -> 2.82M (38 %); cursor 7.06M -> 1.00M; value 7.06M -> 0.70M;
   shown-buffer writes 313k-547k -> 0. Own work excl. stock copy: value ~3 %, cursor ~7 %, home ~8 % (2 buffers).
core7d rest 2026-12-21 `[EMULATED]`: (a) big-knob editor input (ui_edit.c hk_enc0: TURN k1 value, tilt 21/18 cursor, 9/6 page,
push 1 close on release; pending flags of these keys cleared each pass while open; k0/k2/k3 + knob-4 click -> stock
FUN_8e78) fw_ui_tests bigknob ALL OK; footer "UP/DOWN select TURN change L/R page PUSH exit". (b) mg30ed commit_check
ignores scene bytes driven by an F1 EXP map (stored or RAM tail; type-1 entries), tools/mg30ed_guard_tests.py ALL OK.
(c) xslot first-load trace `xl` (xslot.c, 1.9 KB bss): per phase stats + first 96 blocks + 8 blocks before a shed;
armed on a new slot type; read with dev.py xtrace (tools/xtrace.py); fw_xslot_loadtime_tests checks it. (d) FEAT_MOVE9
(bit 9): veneer area full -> 'edit' ptr hook fn = ITCM dispatcher move9.c hk_encx, page 9's encoder pointer 0x276a4
aliased to the same stub (fw_build hook key 'alias'); page 9 selection = block id G18[0x18] (page-9 draw puts its marker
there [EMULATED]); TURN steps it along the page-9 order 0x20003bfc (clamped), tilt = stock move (owner's "simpler" option).
Risk [STATIC]: blob missing -> veneer fallback = FUN_8e78 for page 9 too (blob loaded by the bootloader, tboot2 [HW]).
tools/fw_move9_tests.py ALL OK. Checklist notes/core7d_tests.md.

## Slow redraw on the unit — cause + fix (2026-12-22)
- `[HW]` core7d/7e: themed home repaints ALL 210 tiles after every stock copy reset (preset/scene change, page return,
  editor close: copies x = 0xffff -> slot-16 mismatch, `dev.py homedbg`, tools/homemon.py), each 0.4–1.2 s (uiprof;
  loop stalls 400+ ms, tools/loop_rtt.py; stock all-off stalls 62 ms). Idle: 0 paints, 60 fps. Morning "endless
  repaint" = repeated resets while switching presets/scenes (no bug loop found; level meter slot 13 changes every frame
  on HW but causes 0 paints `[EMULATED]` fw_blink_tests.py).
- Cause `[STATIC]`: flash gap (XIP) + SDRAM are device/uncached under the stock MPU (firmware.md I2); ui_gfx ran from XIP.
  Emulator counts instructions only -> invisible offline.
- core7f fix: hot gfx path (rec, fill, glyph, g_rect, g_paint, g_text, gimg, g_font, g_width, blend) in ITCM
  (section .itcm.gfx, blob; fw_build .blob rule `*(.itcm .itcm.*)`); XIP callers already use register calls (no
  direct BL across). Full repaint `[EMULATED]` tools/fw_xip_share.py: XIP instr 1 152 806 -> 14 465 (35% -> 0%);
  remaining uncached traffic = FB writes ~326k (fw_sdram_share.py), like stock. Blob free 7332 -> 4948 B.
- Instrumentation kept (hdbg, ui_dbg_f/ch, `dev.py homedbg`).

## 2026-12-27 Issue #2 (flexible WAH/GATE) — static pass `[STATIC]`
Sources: work/fw_1.0.5/ghidra/dec_t4_slots.c (FUN_14ae0), dec_t4_blk.c (FUN_274b0), firmware.md "B4"/loader notes.
- WAH (block-table entry 0, `mg_slot_wah` 0x14ae0) = a normal overlay slot: same loader as EFX/MOD/DLY/RVB (`FUN_ee3c`
  records of 0x3c B x 6 models, `FUN_edac` state machine, then calls the model fn ptr at ctl+0x40). On/off = live byte 0
  bit6 (set = off), checked inside the slot fn; the toe switch/EXP auto-engage (`FUN_11348`) writes that byte, not the
  table entry -> a replacement fn at entry 0 can read the same bit = toe-switch-engaged replacement `[HYPOTHESIS]`.
- Models are position-dependent (linked per slot) -> EFX/MOD records cannot be loaded into the WAH windows as they are.
  Hosting another type in WAH = running an xslot-style relocated clone instead of `mg_slot_wah` (same swap as srmix entry 10).
  That is functionally an xslot extra anchored at WAH with WAH bypassed. Real gains over plain xslot: (a) WAH's own
  ITCM/DTCM/work windows could become a 3rd extra slot (memory, not CPU); (b) toe-switch control. CPU gain only the WAH
  weight (1.4k-2.9k cycles `[HW]`); BYPASS (model 0) frees it today.
- GATE (entry 5, `mg_block_gate` 0x274b0, 232 B) = fixed resident routine, not an overlay: live+5 bit6 on/off, +0x32
  threshold index into a table, +0x33 release, detector `FUN_275b0`. No model windows -> nothing to host; swapping its fn
  only removes the gate, and its cycles are inside the ~20k resident (not measured separately). Not worth it.
- Dependency correction: the issue says "after the xslot first-load fix", but the core7d trace `[HW]` 12-22 showed first load
  is fine and the RUNNING extra costs ~29k vs its weight -> #2 depends on the extra-slot weight/cost fix (queue).
- Recommendation: GATE dropped. WAH: fold into xslot as (1) anchor @WAH (+ optional toe-switch engage), (2) later a 3rd
  extra using WAH's windows; only after the extra-cost fix. Next check (emulator): xslot anchor at block 0 + WAH bypass
  bit-exact vs EFX at the same position.

## 2026-12-27 Issue #2 step 1 — extra in WAH's place `[EMULATED]` (build `xw` = router, ext, xslot; not flashed, not in Scissors)
- X descriptor byte +3 (was reserved, 0): bit0 **REPLACE** (anchor WAH only): while the extra is active the router skips the stock
  WAH call (in -> out, router.c run()) and WAH's weight leaves the load (xslot.c rep_wah, also in xslot_eval); bit1 **TOE**: the
  clone's on/off bit = live byte 0 bit 6 (WAH on/off, written by the EXP toe switch / auto-engage) -> stock off/run-out of the model.
  While the extra is still loading (first load, ~64 ms) or refused, WAH runs stock. Flags 0 = old behaviour.
- tools/fw_xwah_tests.py (8, in dev.py regress after fw_xslot_tests): replace == "WAH off + extra" bit-exact; differs from
  "WAH on + extra" (1.16); load = chain - WAH weight + extra (82 540 vs 84 142); toe off == stock chain with WAH off (0);
  toe on before the note == replace from start (0). fw_xslot_tests + fw_router_tests on xw: ALL OK.
  Note: EFX 12 (hard clipper) makes anything before it inaudible (WAH on/off diff 1e-33) -> tests use EFX 3.
- mg30ed: `xslot P S X1=EFX:3@WAH+replace+toe` (options only with @WAH; budget subtracts WAH weight, also for a stored other slot).

## 2026-12-27 Issue #2 step 2 — WAH memory as a 3rd extra slot (X3): feasibility `[EMULATED]` / design
- WAH slot windows (model records, tools/fw_workfoot.py): ITCM 0x38000 (4K), DTCM 0x20028000 (4K), OCRAM 0x20204000 (16K work).
  EFX/MOD stock: same 4K+4K + OCRAM 32K window; DLY/RVB need 128K/256K OCRAM (+384K SDRAM DLY) -> X3 = EFX/MOD only.
- Footprint per model (400 blocks pluck, highest offset read/written + record copies; work/p7/workfoot_efx_mod.txt):
  **EFX 29/35 and MOD 29/35 fit 16K** with no other OCRAM/SDRAM access. Not fitting: EFX 8, 12, 24, 30, 32, 35; MOD 4, 10, 12,
  15, 23, 27 (some only touch the shared page 0x20200000/0x20201000, as for X1/X2). Caveat: footprint may grow with params
  (depth/time) -> X3 needs a per-model allow-list + param sweep before use. Unicorn: hook only address ranges (global mem hooks
  break IT blocks -> EFX crashed at 0x3886 with a global hook).
- Gain over X1/X2: work RAM in on-chip OCRAM (bufferable) instead of uncached SDRAM -> cheaper per access `[HYPOTHESIS]`;
  related: X1/X2 EFX/MOD clone work = uncached SDRAM vs stock OCRAM is a candidate cause of the extra running cost (~29k
  vs weight, core7d xtrace) — test with an emulator access count + one HW cpu measure before the weight fix.
- Design (not built): X3 exists only while REPLACE@WAH is active; descriptor 11 B at PL 0x59..0x63 (type 3/4, model, flags,
  7 param bytes); clones for slot "8" with XWIN 0x38000/0x20028000, work rebased to 0x20204000 (len 0x4000; models outside the
  allow-list refused); on X3 exit force a WAH reload (ctl loaded = 0xff -> stock FUN_edac reloads, WAH windows overwritten).
  Space: ITCM assets 0x36000..0x38000 have ~1.4K left, X3 EFX+MOD clones ~2K -> fixed section in the blob (xw blob free 12K;
  full builds less). fw_slot_clone.py: Clone(typ, x) + xaddr() per X slot -> add x = 8 with OCRAM work mapping.

## 2026-12-27 Issue #2 step 2 — X3 built `[EMULATED]` (build `xw`; also links in a full image `x3full`: blob free 1 772 B; not flashed)
- **X3 = 3rd extra slot in WAH's own windows** (ITCM 0x38000, DTCM 0x20028000, OCRAM work 0x20204000 16 KiB). EFX/MOD only,
  allow-listed models (29 + 29, fw_slot_clone.py X3_OK from tools/fw_workfoot.py). Payload PL_X3 0x59..0x62: type (3 EFX, 4 MOD),
  model, flags (bit1 TOE), 7 params. X3 always replaces WAH (its weight freed once, shared with X1/X2 +replace).
- fw_slot_clone.py: slot 8 (XWIN/XWORK/XAUX 0x80668000), work-dst records clamped to 16 KiB, clones for EFX/MOD only,
  ASSETS_LO 0x36000 -> 0x35800 (blob -2 KiB), data pack max 0x8000 (SDRAM home must end below XAUX[8]); header XS2_*, XS3_OK_*.
  `fw_slot_clone.py test EFX|MOD - 8`: all allow-listed models bit-exact vs the original slot, also with the original slot's
  memory garbled (work/p7/x3_clone_efx.txt, x3_clone_mod.txt).
- xslot.c NX = 3 (state layout keeps the test offsets typ +4, active +10, over +11, load +12, model +16). X3 lifecycle:
  admitted = **armed** -> xs.x3own, prepare returns bit 5 -> router executor runs and skips WAH (also while X3 stages/loads,
  muted); first load writes WAH's windows only once router_is_active() (router executor owns the chain, not pending).
  Not armed any more (descriptor gone, refused, shed level 1, flag off) -> x3_release(): WAH ctl 0x20002460 loaded = 0xff,
  phase 0, load progress (state 0x200023e8 +0x2c/+0x30) 0, fade counter (+0x54) = 0x7f -> FUN_edac skips the fade-out (which
  would run model code from the window) and reloads WAH muted. Guard: X3 sheds at level 1 with the spill tails.
- Release sounds like a stock WAH model change: the stock builder sees WAH reloading -> whole-chain stock fade (tails dip)
  for ~70 blocks, then rebuild [EMULATED]. Known limitation (X1 +replace has no dip: WAH never reloads).
- tools/fw_xwah_tests.py now 17 checks ALL OK: X3 EFX 3 == X1 EFX 3 @WAH+replace bit-exact; CMP OCRAM untouched; load equal;
  MOD 3 audible; EFX 8 refused (over bit 2) == stock; X1 DLY + X3 both active (budget raised); release: 0 instructions in
  WAH's window until WAH reloaded, WAH ctl back to wanted == loaded, output converges to the X1 path.
- mg30ed: `xslot P S X3=EFX:3[+toe] | X3=MOD:5 | X3=off` (allow-list read from xslot_assets.h; stored X3 counts in the budget).
- Param sweep `[EMULATED]` tools/fw_x3_sweep.py (work/p7/x3_sweep.txt): all 58 allow-listed models with params all 0 / all 100 /
  each 100 alone, 1200 blocks: max footprint 0x3060 (EFX 4, MOD 19) <= 16 KiB, no outside access -> allow-list unchanged.
- Not done: UI (ui.c / ui_gfx.c / ui_edit.c / TUI only know X1/X2 -> X3 invisible on the unit and in the TUI); unit test. HW only after the extra-cost fix (queue 2c) — X3 work RAM is on-chip, so a
  cost measure of X3 vs X1 for the same EFX model on the unit would also test the uncached-SDRAM hypothesis directly.

## 2026-12-27 Issue #2 step 2 — REWORK (owner): no X3, only X1/X2; one at a time `[EMULATED]` (build xw, not flashed)
- Owner: "just X1, X2 using the WAH memory", then "one at a time: X1 in the WAH slot before X2". Supersedes the X3/PL_X3
  design above (PL_X3 removed, payload 0x59.. free again; mg30ed `X3=` removed).
- Rule: **X1** with EFX/MOD **@WAH+replace** and an allow-listed model runs in WAH's own memory (internal physical slot 2,
  same machinery as the X3 build: clones, 16 KiB clamp, arming/router skip, safe WAH release). Any other X1/X2 setting runs
  in its own memory as before. `WAH_MEM_SLOTS 1` (xslot.c) = X1 only; 2 would allow X2 too (code handles it, untested).
  X1's own memory stays free meanwhile (spill DLY may use it). xslot_active/xslot_over (UI, XINFO) and the guard shed levels
  report logical X1/X2; router/anchors use physical slots. Switching X1's placement (e.g. model to a non-listed one)
  releases WAH's windows first (WAH reloads safely; then runs stock during the new model's first load, step-1 rule).
- tools/fw_xwah_tests.py rewritten (18 checks ALL OK): X1 in WAH memory == X2 same descriptor in own memory == "WAH off +
  extra" (bit-exact); CMP OCRAM untouched; load; MOD 3; EFX 8 -> own memory; toe off/on; X1 (WAH mem) + X2 DLY; X1 + X2 both
  @WAH+replace (only X1 in WAH memory, WAH weight once); release safe (0 instructions in WAH's window before reload) and WAH
  plays again; placement switch safe.
- mg30ed: `X1=EFX:3@WAH+replace[+toe]` reports "(runs in WAH's memory)" when it qualifies. TUI/unit UI: no change needed
  (still X1/X2).
- HW plan (after the extra-cost fix): one test, X1 EFX 3 @WAH+replace on a light preset, guard on; then the CPU measure
  WAH memory vs own memory (X1 EFX 8 vs EFX 3 is not comparable -> use X2 for the own-memory reference). X2 only after that.

## 2026-12-27 Extra-cost fix (X1/X2 running cost) — cause + fix `[EMULATED]`, HW pending
- MPU decoded `[EMULATED]` tools/fw_mpu_dump.py (runs FUN_f020, decodes RBAR/RASR): ITCM 0..0x1ffff + DTCM normal WB;
  SDRAM 0x80000000 (1 GiB), flash, OCRAM 0x20200000 = device (uncached); ITCM above 0x20000 also device (TCM: no effect).
- **Unicorn memory hooks miss VFP loads/stores** (a DLY model runs 399 vldr per block, ~1 read hooked) -> every earlier
  access count (fw_xslot_memcost.py, fw_sdram_share.py) undercounted reads. tools/fw_xcost.py counts accesses from a code
  hook (capstone decode + effective address from registers).
- Cause: X1 = DLY 1 @AMP (core7d HW case, +29k cycles/block measured vs weight 8 480): estimate (CPI 1.76, uncached read 40,
  write 30) **+24.1k** = instructions 6.4k + delay line 1.4k + **clone hot state in SDRAM** (fakeptr/fakelive/out/ctl/par,
  246 accesses, ~8.5k) + DLY 'extra' region (0.6k) + **blob .bss in SDRAM** (rs 97, xs 45, ext 17 reads..., ~6.6k).
  Stock keeps the same state in DTCM.
- Free DTCM `[STATIC]`: stock init ranges (fw_initemu) 0x20000000-0x2000b12e, ZI 0x2000b800-0x20020b6b, 0x20020b80-0x200214bf,
  stack top 0x20027000 (MSP), 0x20027000-0x200270bf, 0x200273a0-0x20027ac7, 0x20030000-0x20030bff (copied); **no literal
  load into 0x200270c0-0x2002739f, 0x20027ac8-0x20027fff, 0x20030c00-0x2003ffff** (fw_litref). **[HW] 2026-12-27 (Scissors
  195D6B95): 0x20030c00-0x2003ffff content = power-on noise (entropy ~5.4 bits/B like the unused X windows; in-use ZI shows
  floats), tools/mg30_dtcmsnap.py snapshots before/after owner use (presets, scenes, DLY/RVB, EXP + toe, editor, unsaved
  edit): 0 of 62 464 bytes changed (work/p7/dtcm_A.bin, dtcm_B.bin). Gap 0x200270c0: 1 sample changed = IN USE (not used
  by the fix). Not exercised: QuickTone/USB preset writes, flash saves, IR/NAM upload.** Earlier plan:
  `mg30_winscan.py --live --dtcm` (read-only PEEK, two passes while the unit is used; random power-on TCM content is
  normal, CHANGING content = in use).
- Fix (build convention: no new flag needed, placement only): fw_slot_clone XHOT 0x20031000/0x20032000/0x20033000 (fakeptr,
  fakelive, out, ctl/par per type, 0xc00 each), XEXTRA 0x20034000/0x20035000 (DLY OCRAM part); staging stays SDRAM (cold).
  fw_build RAM 0x20037000 len 0x9000 (blob .bss; x3full 24.5 KiB) — rt_init's ITCM boot token works unchanged.
  Result fw_xcost.py: **extra DLY 1 = +8.2k cycles/block (was 24.1k) ~= its weight 8 480**; base chain -2.4k (router state).
  Tests updated for the layout: fw_xslot_loadtime_tests (MMIO model drops .bss when it is in DTCM), fw_warmboot_tests
  (blob RAM from link.ld).
- Not changed: clone WORK RAM stays SDRAM (DLY: same as stock; RVB/EFX/MOD stock work is OCRAM = also device -> similar
  class, cost unknown until HW). HW plan: DTCM scan -> flash a test image -> `dev.py xtrace` with X1 DLY 1 @AMP on 26A
  (12-22 case) -> running cost should be ~weight; then per-type measure (EFX/MOD/RVB extras) to correct the weights.

## 2026-12-27 Home page scene bug (themed home, FEAT_HOME) — in released Scissors too `[HW]` cause, fix `[EMULATED]`
- Owner [HW] on xcost1: footswitch scene change works (CC 80 sent, sound changes), the pedal display keeps showing scene 1.
  mg30_hmpeek.py (read-only): after the change one home paint happened but hm.scene stayed 0, hash unchanged; stock element
  slot 11 = 0xffff. Cause: ui_home.c collect() read the scene from slot 11 (image 384 + scene), which HIDE overwrites with
  0xffff every frame; the stock UI does not rewrite it on a scene change on the unit (the emulator's stock render does ->
  fw_homescene_tests cannot reproduce; it now drives G18[0x36] only). Same code in Scissors beta1 = released firmware bug.
- Fix: hm.scene = G18[0x36] (0..2) [HW verified: G18[0x36] = 1 on scene 2]. Build xcost2 = xcost1 + fix (CRC see DIFF.txt).
  fw_homescene_tests.py added to dev.py regress (ui builds).
- **[HW] 2026-12-27 extra-cost fix CONFIRMED** (xcost1, 26A scene 1, X1 DLY 1 @AMP, xslot flag RAM only): extra active, no shed,
  guard events 0. dev.py xtrace (executor cycles/block): staging mean 47 683 / max 48 792, load mean 56 196 / max 64 793,
  RUNNING mean 51 762 / max 53 210, 0 blocks over 85 001 (12-22 core7d same case: running mean 92 355 / max 94 857, 69/75 over,
  shed). Base chain also cheaper (router/xslot state in DTCM). Weights (instr/1.15 model) now OVERestimate: admission load
  72 151 vs measured ~52k -> next: re-measure weights on the new layout (dev.py cpu sweep) so admission matches reality.
  Flags back to ui,edit,home,theme,exp.

## 2026-12-27 On-board editing of the extras in the stock BLOCK PAGE (owner request) — design start
Owner: long-press a block button opens the block page; big knob tilt L/R = previous/next block, turn = model, small knobs =
params. The extras X1/X2 are not reachable there -> make them appear in that sequence right after their anchor, edit them
like a normal block (turn = extra model, knobs = extra params), with an "EFX2"/"MOD2"-style title.
- [HW] 2026-12-27: that page = **page 1** (byte 0x20003680 = 1 while open). Selection = **G18[4] = block id** (0x20014ac8;
  AMP open -> 3), not the chain position. G18 = *(u32*)(0x20003688 + 0x18) = 0x20014ac4.
- Page table 0x2760c entry 1: keys 0x148c (mg_ui_page1_switch: DOWN/UP + tilt step the selection), encoders 0x8d68, draw
  0x205d4. Encoder handler [STATIC]: descriptor table *(0x9400) + sel*0x28 {u8 live byte index, u32 +4 count, +8, +0xc};
  model via FUN_91ec(0, live + id, ...) (9 = IR FUN_90ee, 3 = AMP FUN_9172) then mg_model_defaults_copy(id, model, .., 0)
  + mg_amp_model_fixup; params via FUN_9252(G18[4], G18[3]) then mg_model_defaults_copy(.., 1); all through the live
  pointer *(0x20003688) (G0).
- Constraint: encoder handlers run inside the audio IRQ (FUN_8408 via FUN_8288/1b370) -> a temporary swap of the live
  pointer to a shadow buffer (extra's type byte = extra model, params = extra params) around the stock handler is safe
  there (no audio block runs concurrently) [HYPOTHESIS: confirm the IRQ nesting]. Draw (FUN_10d4c -> 0x205d4) runs in the
  main loop and can be preempted by audio -> NO pointer swap in draw: draw the extra page ourselves (XIP, like ui_edit) or
  find a draw path that takes the buffer as an argument.
- Also needed: keys hook on page 1 (tilt L/R at the extra's chain position -> virtual selection 12/13 instead of the next
  stock block), model change for an extra must only write the payload (never the real block's live byte / ctl), keep
  payload in RAM tail + pedal SAVE path (ext hk_save), budget check on model change (xslot_eval), own USB flag (new
  FEAT bit) per build convention. Tests: emulator page-1 key/encoder/draw with an extra (fw_ui_tests style).
- Open questions for the owner: title text for extras on that page; what tilt does at an extra whose anchor is moved.

## 2026-12-27 FEAT_XED — X1 edited on the stock block page in WAH's place `[EMULATED]` (build xed1 = xcost2 + xed; not flashed)
- Owner 12-27: X1 takes the WAH entry of the block page (page 1); choice **(a)**: only when X1 is already EFX/MOD
  **@WAH+replace** (set from the PC); otherwise the WAH entry stays stock. Replaces the "virtual selection after the anchor"
  plan for X1 (no keys hook, no tilt-order change). X2 / other anchors: not covered.
- Active iff FEAT_XED (0x400, new USB flag) + FEAT_XSLOT, G18[4] = 0, X1 type 3/4, anchor 0, XF_REPLACE, model != 0.
- Hook: page-1 encoder ptr 0x27624 (stock FUN_8d68) + draw ptr 0x27628 (stock 0x205d4) = aliases of the hk_encx stub
  (fw_build `alias_to`, veneer full). move9.c hk_encx: return address 0x10db1 (FUN_10d4c blx 0x10dae) = draw, else page
  byte. Blob-missing fallback = stub stock target FUN_8e78 for these too (same accepted risk as page 9).
- Draw `[STATIC]` stock 0x205d4 = memset elements, FUN_2133c(&G) (EFX: FUN_20a92(0x80180000+0x1800+m*0x60, live+0x14,
  G18[3]); MOD +0x2580, live+0x36), FUN_21300, FUN_214f4(&G) (block row), shared tail 0x2068a (dirty compare, render,
  flip). xed.c: same calls with X1's descriptor (+4 = param block) and a jump into the stock tail (frame push {r3-r9,lr},
  r4 0, r5 0x600, r6 0x20014a1c).
- Encoders (IRQ): k0 = model via stock FUN_91ec on X1's model byte + mg_model_defaults_copy(id, m, x+4, 0) (stride
  D+0x1c = 7 B for EFX/MOD, guarded <= 20); knobs = FUN_9252 logic on X1 bytes (FUN_3ffc start, FUN_9004, order {1,3,4,2},
  max table D+0x20/0x24); knob-2 click (key 4) = page 2 when the model has > 4 params (max-table count); xslot_eval over
  -> descriptor restored. Never writes the live chunk, WAH or the stock per-model memory (mode 1). Descriptor table
  D = 0x2000aa74 + id*0x28 (EFX id 2, MOD id 6).
- tools/fw_xed_tests.py (in dev.py regress): per type EFX/MOD: elements outside the block row == stock EFX/MOD page with the
  same model/params; block row == stock with WAH selected; 6 encoder sequences == stock results on live, live chunk
  untouched; page-2 click + draw + knob == stock; budget refusal; stock cases (not @WAH, no +replace, xslot off, other
  block selected); page 0 editor still reachable. Shots work/p9/ui/xed_*.png (X1 page == stock MOD page pixels, only the
  row marker sits on WAH; the row icon still says WAH).
- Open for HW: knob-click page keys on the unit `[HYPOTHESIS]` (key 4 = knob-2 click, ui_map); X1 on/off on that page
  (none: toe switch with +toe / PC); MIDI/QuickTone page-state message (mg_ui_page_state) not sent for X1 edits.
- **[HW] 2026-12-27 xed1 flashed (CRC 1A50B324, no backup/IR restore by owner choice; scene UI OK).** 26A scene 2, X1 = MOD 3
  @WAH+replace written RAM-only (new `mg30ed xslot ... --ram` = tail write, no COMMIT), flags +xed in RAM: block page WAH
  entry shows the X1 page, owner "works"; counters draw 1248, enc 21652, model changes 3, param steps 45, refused 0, page 0.
  (First try showed WAH: unit was on scene 1, X1 only on scene 2 = correct stock fallback.) Owner then moved X1's anchor to
  DLY in the chain editor (anchor 7) -> WAH entry stock again, as designed. Knob-2 page click not exercised yet.

## 2026-12-27 FEAT_XED part A — extras as own entries on the block page `[EMULATED]` (build xed2, not flashed)
- Owner option 1: X1/X2 (any type DLY/RVB/EFX/MOD) get an entry right after their anchor in the page-1 tilt order; an
  extra @WAH+replace stays in WAH's own entry. Keys handled in the IRQ before the stock page-1 handler (FUN_148c acts on
  tilt 9/6 when pending + down + hold ms (u32 0x20014d38+4k) > 80; push key 1 at release = block on/off): RIGHT anchor ->
  X1 -> X2 -> stock step; LEFT X2 -> X1 -> anchor; LEFT onto a block with extras = stock step then land on its last extra;
  push on an extra = its on/off bit; footswitch/other selection change or page left -> stock block.
- Types: DLY id 7 desc T+0x3ba0 params live+0x3d (stock also draws a TIME text line: not drawn for an extra), RVB id 8
  T+0x3f00 live+0x46, EFX 2 / MOD 6 as before. Model step limited to xslot_model_count (clones).
- xed.c now XIP (ITCM blob was at 52 B free; now 1528 B) through xip_gate(FEAT_XED, 2) from move9.c hk_encx; move9.c clears
  the selection when page 1 is left (plain RAM write).
- fw_xed_tests.py + entries: all 4 types page == stock page of that type (DLY: only the stock TIME line missing), 3 knob
  sequences == stock each, push on/off, X1+X2 navigation both ways, short tilt, footswitch change, page leave, flag off.

## 2026-12-27 Page 9 (chain move, tilt UP) with extras + lanes — DESIGN (owner 12-27), not built
- Stock page-9 draw 0x28cbe `[STATIC]`: FUN_10e12 (clear element list + back prev copy), FUN_28c9c (bg element 16 = line
  image 155 at 0,117), FUN_216a4(&G) (icons slots 17..28: 2 rows x 6, x 36+124c, y 66/309; marker slot 31 = white bar
  under the selected block, e.g. x 160 y 216), tail FUN_10de2(0x21) (render n elements + flip). Icon ids per block
  (emulator, order [5,0,1,2,3,9,4,10,6,7,8,11]): GATE 141, WAH 158, CMP 131, EFX 137, AMP 130, IR 144, EQ 139, S/R 153,
  MOD 147, DLY 134, RVB 151, VOL 157; on/off = id pair (+1 = other state, mockup used id+1 for 'on').
  Page-9 draw pointer = table 0x2760c + 9*16 + 12 = 0x276a8 -> alias of the hk_encx stub too (LR 0x10db1 + PAGE 9).
- Owner decisions: extras named **XT1 / XT2** (tag on their icon); **7 icons per row** when extras exist (mockup
  work/p9/ui/p9_mock7.png: pitch 108, x0 22, fits with the stock line image); **white selection bar must follow the
  re-spaced layout** (mock showed it at the stock x); **replace = an option** (not dropped silently): XT right after WAH can
  toggle 'replace WAH'.
- Owner idea, to build: **parallel chain on this page**: knob 1 turn = split point (start of lane B), knob 2 turn = merge
  point (end), click on the selected block = move it to lane B / back (bytes 131/132 lane mask, 133 split|merge<<4,
  132 bit4 routing on; same rules as ui_edit.c change_chain; AUTO = 15). Needs a lane-B look on page 9 (e.g. pink bar on
  lane-B icons + split/merge marks, as on the play page) -> mockup first.
- Open (decide before building): which click toggles replace (proposal: knob-3 click, key 16) and which click is the lane
  toggle (owner: 'click on a block' -> big-knob push key 1? check what the stock page 9 does with push/knob clicks:
  keys FUN_12ec); how replace looks (proposal: XT icon drawn in WAH's place, tag 'XT1').

## 2026-12-27 Page 9 with extras + lanes — BUILT `[EMULATED]` (build **xed3** = xed2 + xp9.c, flag `xed`, not flashed)
- Static pass `[STATIC]` stock page-9 keys FUN_12ec (main loop): tilt L/R (9/6) = stock move of G18[0x18]; push (1), key 15,
  key 3 = leave the page; **knob-3 click (16) / knob-4 click (7) = live b93 bit0 / bit1** (stock parallel joins, shown by
  FUN_216a4 as image 150 in slots 29/30 after the MOD / DLY position; struct 0x20014f04 = positions of MOD/DLY/RVB, bit4 =
  join shown, from FUN_114c). Encoders FUN_8e66 = clear events only. Free on page 9: knob-1 click (13), knob-2 click (4),
  all four knob turns. Redraw request = u8 0x20014a18 (FUN_10d4c, throttled). Icon table u16 0x200024c0[0x5a + 2*id + on].
- Input map (chosen 12-27; the owner's 'click on the block' = big-knob push is stock 'leave page' -> not taken):
  big-knob turn = select previous/next item (blocks + XT entries; replaces move9's turn on page 9 while `xed` is on) ·
  tilt L/R on an XT = move it (anchor = previous/next block, XF_REPLACE dropped); on a block = stock move (its XTs follow) ·
  **knob-2 click = replace WAH toggle** (XT after WAH -> WAH's place; on the WAH place -> back after WAH; one at a time;
  budget-checked) · **knob-1 click = lane B toggle** of the selected block (XT: its anchor); first B block turns routing on
  (split/merge AUTO when 133 = 0), removing the last turns routing off · **knob 1 turn = split, knob 2 turn = merge**
  (AUTO, then blocks in chain order, clamped; routing on only). Push / knob-3 / knob-4 clicks stay stock.
- Draw: stock FUN_216a4 first, then re-placed: 7 per row (pitch 108, x0 22) when > 12 items, XT icons slots 32/33 (stock
  icon of the type, on/off from x[1] bit6), tags 'XT1'/'XT2' (FUN_1087a, y-34), marker slot 31 follows the item, join
  marks re-placed after their position's last item, lane-B pink bars (C_LANEB) under icons, split mark BEFORE the split
  position / merge mark AFTER the merge position (router.c semantics; the mockup had them one block off), header
  'A|B  SPLIT x  MERGE y' at y 2. Black rects slots 0/1 over y 0..116 / 363..479 (bg image 155 covers only 117..362).
  Layout hash change -> both previous copies invalidated for TWO draws (bug found in the emulator: one invalidation left
  the other framebuffer with the old layout, shown after the next flip).
- Code tools/fwpatch/xp9.c (XIP via xip_gate(FEAT_XED, 2)); move9.c hk_encx: page-9 draw (LR 0x10db1 + PAGE 9) -> xp9_draw,
  page-9 encoder -> xp9_enc then move9 if not consumed; selection cleared when page 9 is left. features.py 'xed' alias_to
  + 0x276a8 (page-9 draw ptr). ITCM blob free 1416 B.
- Tests tools/fw_p9_tests.py (in dev.py regress): flag off = stock elements + pixels; flag on + nothing active = stock
  pixels; 7/row layout, XT icons/tags; turn walk + clamp; tilts move the XT (order/live untouched) and stock move on a
  block; replace on/off, one-at-a-time, budget refusal, tilt drops replace; lanes click on/off, split/merge turns, bars,
  marks, header; layout -> nothing active = clean pixels on both redraws; page leave; flag off = move9 + no lane change.
  Shots work/p9/ui/p9_{tags,replace,lanes}.png (real code).
- HW open `[HYPOTHESIS]`: knob-1/knob-2 click pending flags on page 9 (key ids from ui_map, clicks on the unit not yet seen
  on this page); redraw after a click (we set 0x20014a18); stock page-9 second-buffer behaviour (emulator has no vsync).

## 2026-12-27 xed3 on the unit `[HW]` (owner video work/.. ~/Downloads WhatsApp 20.09.05) -> key race -> build **xed4** `[EMULATED]`
- 26A scene 1, X1 = MOD 7 (PHASE 90) after MOD, flags +xed (RAM). Page 9: 7/6 layout, XT1 tag, marker, lane bars + split/merge
  marks + header all match the unit state read back (lane B = MOD, DLY, RVB; split DLY, merge MOD) `[HW]`.
- **Bug `[HW]`** block page, 5 fps classification of the page shown: MOD -> XT1 -> RVB OK several times, but RVB -> MOD
  (LEFT skipped XT1) at 11 s and MOD -> RVB (RIGHT skipped XT1) at 15 s. Page 9: at the end the stock MOD block sat after
  RVB with XT1 selected (likely a tilt meant for XT1 moved its anchor block). p9 counters: move 18, lane 15, split 31, merge 59.
- **Cause `[STATIC]`**: FUN_1b370 (audio IRQ) runs the key tick FUN_4a2 (scan, pending, hold-ms +1) and FUN_8288 ->
  encoder dispatcher FUN_8408 on SEPARATE 1 ms counters; the stock key handlers run in the MAIN LOOP (FUN_eb8 -> table
  page*16 + 4: page 1 FUN_148c acts on tilt held > 80 ms, page 9 FUN_12ec acts on pending at once). Our tilt handling
  sat in the encoder path -> whenever the main loop ran between the tick and the next dispatcher pass, stock won.
- **Fix (xed4)**: page 1 / page 9 KEY pointers (0x27620 / 0x276a0) alias the hk_encx stub too; key calls return to
  0xeea (FUN_eb8 blx 0xee8). move9.c: page 9 -> xp9_keys() then stock FUN_12ec; page 1 -> xed_keys(0), stock FUN_148c,
  xed_keys(1) (LEFT landing on the last extra in the same pass). Encoders (turns) stay in the IRQ path. All tilt/click
  handling (xed nav, push on/off, knob-2 page click; xp9 XT move, replace, lane click) now in the main loop.
  Blob-missing fallback for the key pointers = stub stock target FUN_8e78 (same accepted risk as the other aliases).
- Tests: fw_xed_tests / fw_p9_tests drive keys through the real dispatcher (FUN_eb8 from 0xeca); new race checks: main loop
  handles a held RIGHT/LEFT before any encoder pass -> XT entry reached / landed. fw_xed_tests draw compare ignores
  id-0xffff slots (stock text leftovers, never drawn).
- Seen, not changed (owner to decide): block page bottom row has no XT icon (marker stays on the anchor while the XT page
  shows); XT page title = the type name ('MOD'), not 'XT1'.

## 2026-12-27 XT icons everywhere (owner: "XT1 icon when possible"; page 9 option B) — build **xed5** `[EMULATED]`
- Shared helper ui_gfx.h g_xt_label(): black rect over the icon's baked type label + 'XT1'/'XT2' glyph elements (font
  base, advance from bank C table 0x801b0000 + id*12 + 4), centred. Smallest font in the unit = 21 px (scan of bank C: 38,
  62, 48, 38, 28, 47, 21 px); small row icons are 56x84 (box y 388..443, label 454..467) -> label band y 446..471 fits.
- Page 9 (xp9.c): label 'XT1' replaces the type name under the big icon (rect y+108 h 34, 28 px glyphs y+114); no tag.
- Home row (ui.c chain_row): label slots 81..88 (rect + 3 glyphs per extra); lane rects now 89..95 (was 81..95).
- Block page strip (xed.c row_fix): the page-1 draw is ours whenever the strip holds extras (plain stock path only:
  memset, FUN_2133c, FUN_21300, FUN_214f4, tail 0x2068a; IR selected / EQ model 4 stay stock); strip re-spaced like the
  home row (> 12 items), XT icons + labels, marker (slot 29, bank-B 268 at x+21 y 373) on the item being edited.
  **Limit `[STATIC]`**: the stock tail renders slots 0..63 only (movs r0, #0x40 at 0x2068c; 64-entry dirty array) and the
  only never-drawn slots after the strip bg are 30, 31, 60..63 (emulated scan over all blocks/models/pages) -> first extra
  = icon 30 + label 31/60..62; a second extra = icon 63 with its stock type label. Strip layout change -> slots 16..31 +
  60..63 invalidated for 2 draws; after the extras go away our path draws until the stock strip is repainted (rhash).
- Tests: fw_xed_tests strip section (page == stock outside the strip, 13-item spacing, icon + label, marker on stock block
  / XT entry, IR untouched, XT removed -> clean pixels on both redraws); fw_p9_tests label checks. Shots work/p9/ui/
  xt_blockpage.png, xt_home.png, p9_tags.png (now labels).


## 2026-12-27 F2 mode 2 "tap+hold" (owner) — build **xed6** = xed5 + this `[EMULATED]`
- Owner: DOWN tap = toggle EFX, DOWN hold = CMP momentary, independent. New per-switch mode value 2 in PL_SWMODE (byte 7,
  bits 0-1 DOWN / 2-3 UP): tap (< threshold) = short list toggled at release (as toggle mode); held >= threshold (PL_LONGT,
  default 600 ms) = LONG list via mom_on (forced ON, previous state saved), restored at release (mom_restore); a hold never
  toggles the short list. Combo / scene change / stomp-mode exit: same rules as momentary. Dormant unless a scene sets 2.
  Extras in a long list: mom_on only forces DLY/RVB extras (existing momentary rule).
- stomp.c pair_stomp2; STOMP+ page: DOWN/UP rows cycle TOGGLE -> MOMENTARY -> TAP+HOLD; mg30ed stomp down=/up=tap+hold;
  mg30tui cycle. Tests: fw_stomp_tests (tap toggles DLY only; hold: RVB off -> ON at 600 ms -> off at release, DLY untouched;
  already-on RVB stays on; next tap independent), fw_mg30ed_tests encoding, fw_ui_tests STOMP+ cycle.
- Partial flashing: not possible (update protocol = full image only; raw sector writes are outside the verified DFU path).

## 2026-12-28 xed7 (owner): one build = xed6 + XT1 WAH-memory slot + editors + home menus — IN PROGRESS
Owner rules 12-28: XT1 = the WAH-memory slot (drive/mod only: allow-listed EFX/MOD; WAH off while used), XT2 = the spare
slot (delay/reverb, own memory); both ALWAYS present as entries on page 9 + block page; model scrolling only offers what
fits (memory + free CPU); an extra keeps its place when a block is moved; footswitch lists switch XT1 too; home-page
knob-click menus visible again. Everything behind flag `xed` (except the home-menu fix, which is under ui/home).
- **(1) XT1 independent position `[EMULATED]`** (xslot.c x3_desc, tools/fw_xpos_tests.py): flag xed on -> X1 EFX/MOD with an
  allow-listed model runs in WAH's memory at ANY anchor (AMP, MOD, DLY, WAH); WAH skipped + its weight freed wherever XT1
  is; EFX bit-exact vs the same descriptor in X2's own memory after a WAH that is off; MOD = same level (RMS 0.998/1.000),
  not bit-exact: WAH memory engages 16 blocks earlier (block 154 vs 170) -> LFO phase. X1 EFX/MOD NOT in the list is
  refused with xed on (own memory = the xed3 overload case). Flag off: step-2 rule unchanged (checked).
- **(2) footswitch lists switch EFX/MOD extras** `[EMULATED]` (stomp.c xtype_ok, flag xed; was DLY/RVB only = M6
  leftover); fw_stomp_tests new check. mg30ed stomp lists accept X1/X2 (bits 12/13); route lanes keep block ids only.
- **(3) home knob-click menus `[STATIC]`/`[EMULATED]`**: FUN_240c knob clicks set the page-0 sub-mode G18[6] (13 -> 1,
  4 -> 2 BPM/tap, 16 -> 3; knob-4 click: mode 1 = volume reset, mode 0 = toggles G18[0x3c]); FUN_23196 draws the menu
  instead of the name. Hidden by ui_home (HIDE + direct paint) AND by ui.c (clears overlay slots 79..127 every frame,
  BPM menu elements live there). Fix: while G18[6] != 0 ui.c/ui_home leave the stock page untouched (full repaint on
  open and close). tools/fw_homemenu_tests.py: modes 1/2/3 == stock picture (0 px) with home and with ui only; home
  picture back after close. Limitation: during the menu the chain row is the stock one (no XT icons).
- **(4) editors `[EMULATED]`** (new tools/fwpatch/xt7.c shared rules, xed.c block page, xp9.c page 9; flag xed):
  XT1 + XT2 always entries (empty: XT1 after WAH, XT2 after RVB; descriptor byte +3 bit2 XF_POS = anchor chosen, also
  when empty). Big-knob turn on an entry = list NONE -> XT1: EFX then MOD models in WAH's allow-list | XT2: DLY then RVB;
  skips models over the free CPU (room = budget - load with the entry empty; XT1 adds back the WAH weight). One
  xslot_eval per step (block-page encoder = audio IRQ). New xslot exports: xslot_cost / xslot_wahmem_ok / xslot_wah_w.
  Empty entry page = black rect (slot 0) + 'XTn EMPTY' / 'TURN TO ADD' (slots 32..51). Block-page strip: XT2 icon + label
  in 5 slots of 32..59 the page left free (found per draw; ascending = draw order), else icon 63 without label. Page 9:
  WAH icon OFF while XT1 holds a WAH-memory model; knob-2 replace removed (legacy replace payloads still displayed);
  stock block move -> xp9_post (move9.c, after STOCK_KEY9): moved group = selected block + neighbours still glued on the
  same side (AMP+IR pair), entries on it re-anchor on the nearest block before the group (they keep their place).
  Tests: fw_xed7_tests.py (new), fw_xed_tests/fw_p9_tests adapted (X7 branches), all OK on xed7a.
- Audio-IRQ safety: the block-page encoder (audio IRQ) only counts big-knob steps (xed.pend, clamp +-8); the model walk
  (XIP, up to ~70 models, uncached flash on HW) runs in xed_keys (main loop). fw_xed7_tests checks it.
- Build **xed7** = xed6 + (1)-(4), CRC 44A6DCE9, blob free 1016 B. Full regress: see history.
- Known limits: during a stock knob-click menu the chain row is the stock one; WAH's own block page stays editable (inert
  while XT1 holds its memory); mg30ed xslot's budget estimate does not know the xed7 rule (X1 EFX/MOD away from WAH
  frees WAH's weight on the unit).
