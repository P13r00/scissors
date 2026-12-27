# MG-30 master UI map (fw V1.0.5, t4) — M7-off, 2026-12-14

Tools: `tools/fw_images.py export` (all UI images → `work/p9/ui/bank_*.png` + `index.tsv`), `tools/fw_screen.py <page>`
(emulated screenshot of a page, stock or patched build), `tools/fw_ui_tests.py [build]` (overlay + editor tests),
`tools/decfn.py <addr|name>` (one function from the full decompile `work/fw_1.0.5/ghidra/dec_t4_all.c`, 939 functions,
exported once with `tools/ghidra_scripts/FwDecompAll.java`), `tools/fw_lits.py <entry>` (pc-relative literal loads).

## Display `[STATIC]`, confirmed by emulated screenshots `[EMULATED]`
- eLCDIF, 800×480 RGB565, two framebuffers at **0x80000000 + buf×0xbb800**, column-major: pixel (x, y) at
  `+ x*0x3c0 + y*2` (x 0..799 outer, y 0..479 inner).
- **Element list** 0x20013488: 128 × 12 B `{u16 x, y, type, id, w, h}`; previous-frame copies 0x20013a88 + k×0x600 (k=0,1).
  Unused slot = 0xffff. Pages fill fixed slots; `FUN_10e12` clears both copies.
- **Renderer** `FUN_103b6(buf, n)`: memcmp the list against copy[buf] (nothing to do if equal); for each of n slots that
  differs from copy[1-buf] in (x, y, id) and has x < 800, y < 480, draws into framebuffer 1-buf, then copies the list.
  → Only changed elements are repainted; removed elements leave pixels unless something is drawn over them.
  `FUN_10de2(n)` = render + buffer flip (generic pages); page 0 calls `FUN_103b6(buf, 0x78)` at **0x232a2** itself.
- Element types: **0** image bank A (flash 0x60d40000, 1466 images: backgrounds, dB labels, knob rings, block icons…),
  **1** bank B (0x605c0000, 2745 images, palette colour 0xF8FF = transparent), **3** filled rect (w = y extent,
  h = x extent, id = RGB565 colour), **4** bank C = **fonts** (0x604c0000, 871 glyphs: printable ASCII 0x20–0x7e per font,
  ~9 fonts; 12-B entries {?, advance, offset}), **5** full-screen raw from pointer (w:h = address).
- Image format: header `{u16 mode, u16 n_inner(y), u16 n_outer(x), u16 n_pal, u32 n_words}` + palette (RGB565) + data;
  mode 0 = raw; mode m = RLE words, palette index = v & (2^m − 1), run = (v >> m) + 1.
- SDRAM copies of the bank tables (0x801b8bc0 A, 0x801b6000 B, 0x801b0000 C) + counts (0x20014a00/04/08) are filled at
  boot; the filler was not located → the emulator copies the flash bank headers (`fw_screen.fill_tables`, ASSUMPTION;
  screenshots look exactly like the unit's home page).
- Draw primitives (callable from patch code): `FUN_1087a(x, y, maxw, str, first_slot)` text → one type-4 element per
  char (font glyph = ch + 0x22a, ≤ 29 chars); `FUN_10264(x, y, ny, nx, colour, buf)` rect into a framebuffer;
  `FUN_10028(x, y, img_ptr, buf)` image blit into a framebuffer (bank A/C decoder; `FUN_10138` = bank B with
  transparency).

## Pages and input `[STATIC]`
- Page table **0x2760c**: 7 × `{id, keys fn, encoder fn, draw fn}`; current page = byte **0x20003680**. Dispatchers:
  keys `FUN_eb8`, encoders `FUN_8408`, draw `FUN_10d4c` (each calls `table[page*16 + 4/8/12]`). Page 0 = play page
  (`FUN_240c` keys, `FUN_8e78` encoders, `FUN_23196` draw).
- Encoder events: u8 at **0x20014a98 + 8 + k** (k = ENC1..ENC4; 2 = clockwise, 1 = counter-clockwise), cleared by the
  page handler (`mg_encoder_step`). Page 0 uses ENC1, ENC2 (volume, live +0x59), ENC4 (BPM, +0x5b/0x5c); **ENC3 unused**.
- Keys: footswitches 0x1a DOWN, 0x19 UP, 0x18 CTRL (key table 0x2000354c, events `FUN_8b4/952/9f6/ad6`, firmware.md B5).
  Panel key ids (COMP…SAVE, KEY.1–4, KEY.N/S/W/E, ENC push) not mapped (factory-test list op 70 entry 1 gives the names).
- Factory test op 70 table 0x20008aec (20-B entries {names, len, value ptr, value2 ptr, count}): entry 3 = LED test
  values (16 B at 0x20008d5e: COMP…SAVE, DOWN.R/G, UP.R/G, CTRL.R/G). Consumer = LED driver **not found** (stuck.md).

## Patch features (M7-off) `[EMULATED]`
- **ui** (hook call 0x232a2 → `hk_render0`): status line on the play page, slots 96..127, y 236 (black band under the
  preset name): `EXT? STOMP A|B +DLY +RVB! nn%CPU` — only the parts that apply; nothing active = **pixel-identical to
  stock** (both framebuffers). Content change → both previous copies of our slots invalidated (no stale pixels).
- **edit** (hook ptr 0x27614 = page-0 encoder fn → `hk_enc0`): chain editor. ENC3 on the play page opens it; ENC1 cursor,
  ENC2 value, ENC4 close; footswitches keep playing. Rows: ROUTING, SPLIT, MERGE, LEVEL A/B, LANE B (12 block toggles),
  EXTRA 1/2 (type / model / anchor; params from the scene's own DLY/RVB), STOMP DN/UP/CTRL lists, CTRL MODE, title with
  CPU %. Over-budget extra → edit reverted + "CPU LIMIT". Drawn directly into both framebuffers (element list too small:
  1 element per glyph), only on content change; closing invalidates all element copies → stock page repaints fully
  (emulated: back to stock pixels). Storage: routing bytes in the scene chunk (edit buffer), extras/stomp in the extension
  payload (`ext_payload_edit`) → stock SAVE persists both (hk_save re-signs).
- Screenshots: `work/p9/ui/page0.png` (stock), `m7_overlay.png`, `m7_editor.png`, `m7_editor_edited.png`,
  `m7_editor_limit.png`.
- Not done: footswitch LEDs (driver unknown), stomp-mode LED feedback, model names in the editor (numbers only; names are in
  the SDRAM block lists 0x80186450, firmware.md), editing on pages other than page 0, panel-key shortcuts.

## M7 round 2 (2026-12-18) `[EMULATED]` — colour, BUTTONS page, lanes on the stock chain row
- `tools/fwpatch/ui_gfx.c`: own glyph decoder → **tinted text** from the stock fonts (28 px = glyph ch+0x22a, **21 px =
  ch+0x2e8**, bank C ids 776–870 `[STATIC]`), palette + block colours, `g_lanes()` = router plan() lane rule on chain order
  (live 94..105).
- Editor = 2 pages (ENC3 switches, ENC4 exits): **CHAIN** (lane diagram in chain order, ENC2 on a block = lane A↔B; routing,
  split/merge with AUTO + resolved block, levels with bars, extras with model names) and **BUTTONS** (CTRL / EXT KEY A/B
  stock actions = low 5 bits of 122..124, stepping 0,1,12,2..9,13,14; stomp grid 3 switches × 12 blocks; CTRL MODE).
- Play page: lane B fork drawn on the **stock chain row** with rect elements in free slots 80..95 (page 0 uses ≤ 78):
  pink line in the band above the icons (bg image slot 16 from y 358), legs into the icon gaps, pink bars over lane-B icons,
  orange/red bar under an extra's anchor label. On change slots 16..28 are invalidated → stock repaints first. Routing off
  → chain row pixels == stock (test). Stock star icon (y≈205) changes when live bytes are written = stock edit marker.
- Shots: `tools/fw_ui_shots.py` → work/p9/ui/review_*.png. Review page: https://claude.ai/artifact/DPoVuvpWXFszAYcT3Vrews
- Open: editing on the stock block page (page 1) needs its key/encoder map on the unit; LED feedback in stomp mode.

## M7 round 3 (2026-12-18) `[EMULATED]` — extra slots as real blocks, EXP on BUTTONS (owner review round 2)
- Shared row layout `g_row()` (ui_gfx.c): 12 blocks in chain order + each extra right after its anchor, on its lane.
- Play page: extras = stock icons in slots 79/80 (DLY off/on 848/849, RVB 866/867; every block icon id: off = base,
  on = base+1 `[EMULATED]`), stock icons 17..28 moved to x = 3 + k·(794−56)/(n−1) when n > 12 (n = 12 → stock x
  3+67k exactly). Lane rects in 81..95. Tests: extra icon + re-spacing, off icon, removed → chain row == stock.
- Editor CHAIN: extras as chips DLY2/RVB2 (orange foot), EXTRA rows get ON/OFF (fields 17..20 / 21..24).
- BUTTONS: EXP 1/2 rows (125/126 target + param), stomp grid over row items, mask bits 12/13 = extra 1/2;
  stomp.c toggles extra byte +1 bit6 (test in fw_stomp_tests).
- Stock block page (page 1) `[STATIC]`: keys `mg_ui_page1_switch` 0x148c (DOWN/UP step the selected block 0..11),
  encoders `FUN_8d68`: ENC1 = model (FUN_91ec/9172/90ee), ENC2..4 = params (FUN_9252, encoder order {1,3,4,2}) → no free
  knob. Lane control there needs a free push/panel key → on-unit key map (owner Q4 round 3).

## Themes (2026-12-18) — Red Wedge round 1
- Palette from ~/Documents/red_wedge_theme (colors/RedWedgeDark.colors; wallpaper red sampled = (210,42,30)). Compile-time
  switch `-DUI_THEME_RW` (ui_gfx.h palette + BLK_COL all cream, C_LANEA cream2) via env `MG30_EXTRA_CFLAGS` (fw_build.py);
  build `uirw` + firmware renders work/p9/ui/rw_*.png `[EMULATED]`.
- Main-page redesign = **mockups only** (`tools/ui_mock.py`, system python3 + PIL): A ink / B paper / C red wedge band
  (Bebas Neue + Barlow Condensed from the theme) / D ink with stock fonts. Stock fonts (bank C): bases 744 (21 px),
  554 (28), 459 (38), 649 (47), 364/269/174 (48; 174 variant has a grey glyph box), 79 (62, irregular). No condensed face.
- Bigger type needs an embedded font: candidate free flash = zero runs in stream_t4, e.g. 0x4cef85–0x580000 (~700 KB after
  bank C, before bank B) and 0x400000–0x480000 `[HYPOTHESIS: unused]` → needs xref check + fw_build intended region.
- A custom main page = replacing the page-0 draw (live data: preset no./name, scene, BPM, CTRL/EXP, chain) — not built.
- Review page: https://claude.ai/artifact/Pb56p8a1EUBMfwzYRXcHFY

## Themes round 2 (2026-12-18) `[EMULATED]` — owner: A·Ink + stock coloured icons, stock fonts, editor RW base + coloured blocks
- `tools/fwpatch/ui_home.c` (only with -DUI_THEME_RW for now): page-0 area y 0..357 drawn directly; data read from the
  stock element list (name glyphs slots y=122 base 269, BPM slots 8..10 base 554, scene = slot 11 image 384+s, preset
  G18[1] → bank n/4+1 letter A+n%4 `[EMULATED]`). Hides stock slots 0,2..5,7..11,35..47,64,78; moves lock (6) and star (12).
  Per-framebuffer redraw when its copy of slot 16 is out of sync (page entry, editor close, chain-row invalidation).
- Stock 62 px bold font = bank C base **63** (table block 111.. is offset by 16); glyph boxes non-black → tint subtracts
  the first pixel's brightness (ui_gfx.c). FONT_XL 0x3f, FONT_ML 0x289 (47 px), FONT_M 0x1cb (38 px).
- BLK_COL coloured in both themes. Blob free: uirev 4876 B, uirw 3200 B → ITCM nearly full.
- Font space `[STATIC]`: stream gap 0x4cef85–0x580001 (flash 0x6050ef85–0x605c0001, 708 KB zeros): no ldr-literal or
  movw/movt ref in master code, no boot copy, all 1416 update records present (updater writes it). Gap 0x3df3d6–0x480000
  overlaps the boot copy 0x200000–0x400000 → only 0x400000–0x480000 candidate. Bebas 110/64/40 + Barlow Cond 22 in
  stock RLE ≈ 59 KB. Open: on-unit marker test; fw_build data region; optional XIP code there.

## Font pack in the flash gap (2026-12-18) `[EMULATED]` — owner: embed Bebas/Barlow, marker test first
- `tools/fw_fontgen.py` (system python3+PIL): **marker** pack (header 'MG3XDATA' kind 1 + 3 × 4 KiB xorshift blocks at stream
  0x4f0000 / 0x528000 / 0x57f000, CRCs in the header) and **fonts** pack (kind 2, 63.5 KB: Bebas 110/64/40 + Barlow
  Condensed SemiBold 22, stock bank-C table + RLE mode-4 grey images). Both at stream 0x4d0000 = flash 0x60510000.
- fw_build.py: feature key `data=[(stream_off, file)]`, only inside DATA 0x4d0000..0x580000 (zero-checked, overlap-checked);
  diff check allows it. Features `marker`, `fonts` (features.py). Info CRC changes (gap is inside stream[:0x1940000]).
- Build **core5m** = core5 + marker (CRC bfbe44f9): emulated op 0x5A PEEK reads header + test block byte-exact.
  `dev.py datacheck` = same over USB after flashing (read-only).
- ui_gfx.c: FONT_BIG/NUM/VAL/LAB = pack fonts 0..3 if the pack's magic/kind/crc32 (stock FW_CRC32, once) check out,
  else stock fallback (XL/ML/M/S); ui_home.c has two layouts (pack / stock). Build `uirwf` (theme + fonts) renders
  Bebas on the main page; bg pure black (stock icons/chain image are black-boxed).
- **2026-12-18 owner: stock fonts only.** Font-pack code removed from ui_gfx.c (FONT_BIG/NUM/VAL/LAB = semantic roles mapped to
  stock XL 62 px / ML 47 / M 38 / S 21), ui_home.c single stock layout, feature `fonts` removed (fw_fontgen.py `fonts`
  kept as a tool only). Marker test (core5m) kept: same proof is needed before moving UI code into the flash gap (XIP).

## M7 review round 3 — owner answers (2026-12-19)
- Play page with extras as real blocks (stock icon, re-spaced row): **good** (no extra marking).
- CHAIN page with DLY2/RVB2 chips + ON/OFF: **good**.
- BUTTONS page with EXP rows + extra-slot columns: **good**; with F1 (core7) each EXP row opens a **sub-page** per pedal:
  3 targets (block, param, min, max) for the current scene.
- Lane A/B on the stock block page: **push of a knob** → on core6, find which encoder pushes are free on the block page
  (stock key map on the unit), then add to core7 (FEAT_EDIT).

## Physical knob map `[HW]` 2026-12-20 (tools/mg30_inputmap.py, work/inputmap/inputmap_20261220_184835.txt)
Panel knobs numbered 1..4 left -> right. Raw quadrature state u8 at 0x20014a99 + r (mirror/previous at +0x28); click = debounced
key u16 at 0x20014d00 + 2*key (255 idle -> 0 pressed, shift-register debounce).
| knob | raw r | event k (ENC_EV, 0x20014aa0+k) | click key |
| 1 | 0 | 1 `[HW]` (stock volume) | 13 |
| 2 | 2 | 3 `[HW]` (editor exit, stock BPM) | 4 |
| 3 | 3 | 0 `[HW]` (by elimination) | 16 |
| 4 | 1 | 2 `[HW]` (editor open/page) | 7 |
Event k = raw r + 1 mod 4 fits both `[HW]` anchors. "ENC1..4" elsewhere in these notes = event index k+1, NOT panel order.
**CORRECTION 2026-12-22 `[HW]`:** the mapping is raw byte 0x20014a98+i -> event 0x20014aa0+i (5 encoders). Big knob = raw +0x00
(bigknob_live.log: only +0x00 changes on turn) = **event k0** (stock FUN_8e78: k0 turn -> page 15 preset selector, owner saw it).
Panel knobs: knob 1 raw +1 = k1, knob 4 +2 = k2, knob 2 +3 = k3, knob 3 +4 = **k4** (not k0; the 'by elimination' guess was wrong).
Editor tilts (keys 18/21, down 0x2000354c / pending 0x2000356c) move the cursor on the unit `[HW]` (work/inputmap/edkeys_20261222_101343.log).

## Big knob (joystick encoder) `[HW]` 2026-12-21 (work/inputmap/bigknob_{live,tilt,down}.log, core7c)
~~Owner: the panel "knob 1" ... IS the big knob (turn = raw r 0 / event k 1)~~ WRONG: big knob turn = raw +0x00 / event k0 (see correction above). It also pushes and tilts 4 ways;
each is a debounced key (u16 at 0x20014d00 + 2*key):
| action | key | evidence |
| push | 1 | 1 press (bigknob_live 29.5 s) |
| tilt UP | 21 | 2/2 |
| tilt DOWN | 18 | 2/2 |
| tilt LEFT | 9 | 2/2, stock selection index 0x20014ac8 -1 |
| tilt RIGHT | 6 | 1/1, stock selection index 0x20014ac8 +1 |
Free-running counters in the enc block +0x14..+0x27 and key +0x3c/+0x3d (u16, keeps counting after the push) = not inputs.

## Page 9 = stock chain-move page (big knob tilt UP) `[HW]` 2026-12-21
Page byte 0x20003680 = 9 while open (dev.py edprobe). Table 0x2760c + 9*16 (read live): keys FUN_12ec, encoders FUN_8e66,
draw FUN_28cbe. Stock: tilt LEFT/RIGHT (keys 9/6) move the selected block along the chain; big-knob TURN does nothing
(owner), no way to change the selection.
Owner request (core7d, own USB flag) FINAL 12-21: tilt L/R (keys 9/6) = select previous/next block (as on the main page);
big-knob TURN (event k1) = move the selected block left/right (= stock tilt action). Idea: in the page-9 hook swap the
inputs: turn ccw/cw -> arm stock pending key 9/6 (stock move runs unchanged); tilt press -> clear pending 9/6, step the
selection byte, redraw. Owner: either mapping is fine -> pick the simpler one (fallback: tilt = stock move,
turn = select; then only the turn needs handling).
Approach `[HYPOTHESIS]`: hook the page-9 encoder pointer (0x2769c+8, as page 0 -> hk_enc0) -> on k1 step the selection
variable used by FUN_12ec (owner 12-21: the selection is the MAIN-page selected block; lead `[HW]`: main-page tilt L/R
changed u8 0x20014ac8 by -1/+1 in bigknob_tilt/down.log -> confirm FUN_12ec reads it, then step it 0..chain len-1), clear ENC_EV(1), force a page-9 redraw; else call FUN_8e66.

### Page 9 selection `[EMULATED]` 2026-12-21 (core7d, tools/fw_move9_tests.py)
Selected block = block id **G18[0x18]** (*(0x20003688+0x18) + 0x18; descriptor table 0x2000aa74 + id*0x28, desc[0] = id).
Page-9 draw FUN_28cbe: 12 icons slots 17..28 (2 rows of 6, x 36+124i, y 66/309), marker = slot 31 under the selected
block's position. Stock move FUN_1270 (left) / FUN_11f0 (right): FUN_3028(G18[0x18]) -> position into u8 0x20003c0c, swap
in the working order 0x20003bfc (AMP 3 + IR 9 move as a pair), FUN_3bfe copies it to live+94 and sends the change.
Page table entries: 6/9/11 share encoder FUN_8e66 (ldr r0, table 0x9088; b FUN_6284); page 9 at 0x2769c.
Page-9 keys FUN_12ec `[STATIC]` 2026-12-27: 9/6 tilt = move, 1 push / 15 / 3 = leave page, 16 knob-3 click = b93 bit0,
7 knob-4 click = b93 bit1 (parallel joins; marks = image 150, slots 29/30); 13 knob-1 click + 4 knob-2 click unused (xed3 uses
them: lane B / replace WAH). Redraw request u8 0x20014a18.
