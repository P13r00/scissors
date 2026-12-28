# Porting Zoom ZDL effects to the MG-30: feasibility (2026-12-28)

Question: can effects written for Zoom MS-series pedals (ZDL modules) run on the MG-30's effects processor
(master RT1052, Cortex-M7 600 MHz, FPv5 FPU)? This is a study only. Nothing here is in a firmware build.

Tags as in the rest of the project: `[STATIC]` from the firmware or code, `[EMULATED]` measured in Unicorn,
`[HYPOTHESIS]` not verified. Cycle figures are **estimates**. They come from the project's cost model: 1.76 cycles per
instruction (stock code, measured on the unit) + uncached SDRAM 40 cycles per read / 30 per write. Expect about ±30 %
for FP-heavy code until it is measured on the unit with the cpum counter.

## Verdict
- **Binary .ZDL files (stock Zoom or community builds) are not portable** `[STATIC]`. They are TI C674x VLIW machine
  code linked against the Zoom runtime. Translating or emulating that on a Cortex-M7 would cost far more than 20× and
  is not realistic. Stock Zoom effects are also Zoom's copyrighted code.
- **From C source, porting is feasible.** Both platforms process **float audio in 8-sample blocks**: ZDL uses `fxBuf`,
  planar L[0..7], R[8..15]; the MG-30 block functions take float* in/out. The glue is a planar ↔ pointer copy, and
  parameters map as 0..100 bytes → 0..1 floats.
- Things a port must change: hard-coded 44.1 kHz constants (the MG-30 runs at 48 kHz), and the buffer clear in the
  first blocks (see Hazard).

## MG-30 resources per effect `[STATIC]` (firmware tables, notes/firmware.md)
| Stock block | Code (ITCM window 4 KB) | Coef/state page (DTCM) | Work RAM | Measured CPU per block, median / max |
|---|---|---|---|---|
| WAH | 1.4 KB | 4 KB | 7–16 KB OCRAM | 1.6k / 3.3k |
| CMP / drives | 1.2–2.3 KB | 4 KB | 0–30 KB OCRAM | 6.7k / 14.8k |
| EFX / MOD | 3.2–4 KB | 4 KB | 0–35 KB OCRAM | ~5k / 15–22k |
| DLY | 4 KB | 4 KB | up to 512 KB SDRAM (uncached) | 8.0k / 18.6k |
| RVB | 4 KB | 4 KB | 256–300 KB OCRAM | 13.6k / 23.9k |

- Budget: 85 001 cycles per block (85 % of the measured period); always-running firmware ~23 096.
  A full chain of median stock models leaves **~22k**. With the lightest model in every block it leaves ~51k.
- Code must run from ITCM, because XIP flash and SDRAM are uncached under the stock MPU. The free ITCM blob is small
  (~1 KB in xed7), so a ported effect would load into a slot's 4 KB code window at model selection, as stock
  overlays do.
- An effect's state must stay in TCM: the same code with its state in uncached SDRAM measured ~5× slower.

## Community pack measured `[EMULATED]`
Source: the public MIT pack ZoomMultistompZDL. 22 of 27 effects compile unchanged with arm-none-eabi-gcc
(-mcpu=cortex-m7 -mfpu=fpv5-d16 -O2). The other 5 need their screen-visual code removed. State and buffers were
placed in SDRAM (worst case). Input: sine plus noise, knobs at 0.5.

| Effect | Code B | est. cycles / block | | Effect | Code B | est. cycles / block |
|---|---|---|---|---|---|---|
| Arrakis | 1568 | 6.7k | | Mangle | 2048 | 6.1k |
| Corrupt | 1124 | 2.2k | | Microloom | 1428 | 6.8k |
| Dissolve | 1584 | 5.2k | | OTT | 3652 | 13.4k |
| Dustbox | 1484 | 2.7k | | Reel | 600 | 0.9k |
| Flower | 928 | 2.1k | | Rewire | 3382 | 26.4k |
| GenLoss | 1360 | 3.8k | | Rooms | 3469 | 30.3k |
| Gyre | 2264 | 4.9k | | Scorch | 1260 | 2.6k |
| Howl | 1064 | 1.5k | | Shatter | 924 | 2.4k |
| Hydra | 1700 | 3.6k | | Spiral | 2529 | 4.2k |
| Klang | 1268 | 2.6k | | Stasis | 2121 | 2.5k |
| Taffy | 2036 | 2.8k | | Tonic | 3692 | 15.8k |

All of them fit a 4 KB code window. Most cost less than a median stock DLY. Rooms and Rewire cost about as much as the
heaviest stock reverb.

**Hazard `[EMULATED]`:** these effects clear their delay buffers lazily in 4096-sample steps. That costs ~145k cycles
in the first block, 1.45× the whole period. Hydra and Spiral clear 512 KB in one block: ~4.6M cycles, ~46 periods.
This is the same failure class as the xslot first-load overload. A port must clear at most ~512 samples per block, or
use the stock loader's clear step.

## Where a ported effect could live (design options, not built)
1. **New extra-slot type** (xslot "custom"): code from the flash gap into an X window, state in the X DTCM window,
   buffers in SDRAM. Admitted by the existing measured-weight budget and runtime guard. Behind a USB enable flag.
2. **Replace a DLY/RVB model** (extend the XF_REPLACE route, today WAH only): runs in the slot's own windows, and the
   stock model's CPU share is freed. The stock model byte stays valid, so with the flag off the preset plays stock.
   The RVB slot work RAM is on-chip OCRAM (faster than SDRAM).
3. **New entries in the stock DLY/RVB model lists:** needs the loader tables, the display name lists, the default-param
   table and the stock edit-page layout (not mapped yet) extended. **Risk:** DLY ≥ 9 / RVB ≥ 14 are out-of-range indices
   that cause wild copies on stock firmware (notes/firmware.md "Out-of-table model indices"). A stored preset holding
   one is dangerous after a stock reflash. RVB indices ≥ 7 also set the alt-range flag automatically.
   QuickTone cannot show or edit such models.

Rule of thumb: an effect whose worst block is no heavier than the slot's heaviest stock model keeps the worst chain
within what stock firmware already runs `[HYPOTHESIS: the stock worst chain fits the period]`.

## Harness (`harness/`)
- `genhdr.py <pack root> <outdir>`: generates the pack's `*_params.h` from its manifests (the pack's build.py does this).
- `cost.py <list>`: list line = `name func_symbol hex_addr` (from `arm-none-eabi-nm`). Loads `<name>.bin` (objcopy
  .text+.rodata at 0x1000, `link.ld`), feeds the ctx[] API (params, desc {base, end, span} in SDRAM, fxBuf, magic
  shuttle), runs 1500 blocks, reports instructions, SDRAM reads/writes and est. cycles over the last 500.
- `initcost.py <list>`: worst single block from block 0 (the clear hazard).
- `shim.c`: memset/memcpy for freestanding builds.
Requires the project venv (unicorn 2.1).
