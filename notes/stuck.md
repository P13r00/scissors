# Stuck items

## B1: the two u32 in the type-1 update record (0x01586eed, 0x000ce2ba) — 2026-12-13
Tried (no match, also low 16/24/28/31 bits): byte/u16/u32 (LE+BE) sums, XOR32, CRC32 (zlib), Adler32 over t3, t4,
t3+t4, zero/FF-trimmed streams, BINA raw, BINA data-only, record headers, whole file, and all of these bit-inverted;
CRC32C, CRC-32/MPEG2, CRC-32/BZIP2 over t3 and t4; size ratios (not record/chunk counts).
Not tried, needs steering (cost): (a) Ghidra on `NUX Device Updater.exe` → find the code reading record offset
0x15/0x19 (or the ~NOT header decode) and see whether the updater checks them or only forwards them; (b) search the
app images (t3/t4) for a self-check that reads its own flash range and compares against a stored word; (c) treat as
bootloader-only (not in the update) → answer only by owner-side experiment, which is a B7 risk.
Package installs (crcmod etc.) were denied; pure-Python CRC works but is slow (~1 min per 45 MB pass).

**Update 2026-12-13 (owner-approved Ghidra run on the updater):** option (a) done — the updater does no integrity
check and streams records unchanged (firmware.md "B1 — updater side resolved"). The values matter only to the
bootloader. Remaining options: (b) app self-check search; (c) learn bootloader behaviour on the unit (B7 risk).

## M7: footswitch LED driver — RESOLVED 2026-12-17 (firmware.md "Footswitch / block LED driver")
Tried (3 approaches, stopped per CLAUDE.md): (1) factory-test op 70 table 0x20008aec entry 3 = LED test values 16 B at
0x20008d5e (DOWN.R/G, UP.R/G, CTRL.R/G at +10..+15): no code references that block except through the table (only
op 70 R/W use it); (2) literal-pool scan for GPIO1–9 register addresses: the few hits are I2C/EEPROM bit-bang
(FUN_ab60/acb4/ad90) or mis-attributed pools; (3) users of the base 0x20008d44 (FUN_11cd4 = preset param routing,
FUN_2cc6 = timer). Not tried: slave (t3) as LED owner; LEDs via the 8-bit serial FUN_15f14/15ef2 (542 callers);
FlexPWM/QTimer users. Cheapest way: on the unit, op 70 W mode 2 (test flag) + write the LED test values and see whether
the LEDs follow (then trace the consumer in the emulator with that flag set), or PEEK candidate RAM while pressing a
footswitch. Patch side is ready (`stomp_led(sw)` in stomp.c).
**Update 2026-12-17 (unit, Option B tried) `[HW]`:** op 70 R is read-only (`FUN_9ca2`): byte6 = entry 0..29, byte7 0 = label
list, byte7 1 = value buffer (entry+8, len entry+0x10). Entry 3 labels = COMP..GLOBAL, SAVE, DOWN.R/G, UP.R/G, CTRL.R/G; values
all 0 at idle. Snapshots of all 30 value entries (work/p9/led/{idle0,idle1,ctrl1}.jsonl, tools: work/p9/led/snap.sh + diff.py):
idle stable, CTRL press → no diff in any entry. Owner: footswitch LEDs all off before and after the CTRL press (CTRL probably
unassigned in this preset). So the test buffers are not live outside test mode, and stock firmware has no generic RAM read
→ Option B is not possible on stock firmware. Remaining: (A) op 70 W mode 2 + LED values (needs an owner exception to the
mg30_send block), or (C) after the M4 ext image is flashed, op 0x5A PEEK on candidate RAM while pressing footswitches.

## (2026-12-18) Slave audio emulation, IR stage: output stays 0 after 3 attempts — STOPPED, needs steering
Goal (owner "do all" list, item 8): emulate the slave (t3) cab/IR stage so AMP-lane tests need less `[HW]`.
Harness `tools/fw_slave_emu.py` (Unicorn, slave code @0, ram_t3 dumps, stream_t3 @0x30040000) works for: boot IR bank copy
(`FUN_2d23c`: flash 0x30080000 → SDRAM 0x80000000, 0x320000 B `[STATIC]`), IR index `FUN_2a40e`, load `FUN_2a3ea`
(SDRAM 0x80000000 + idx×0x2000 → IR struct 0x20002bb4 +0x4c), process `FUN_2a11c(in, out)` per 8 samples.
- IR **off** (byte 9 bit6) → output == input `[EMULATED]` (matches the T14 cab-only/IR-off reading).
- IR **on** → output 0 in all three attempts: (1) faked "loaded" indices, (2) firmware's own handshake (request → 0x7f-block
  fade-out → main-loop load → indices equal, `[EMULATED]` OK), (3) + assumed equal-power table for the crossfade
  `FUN_455e` (state IRS+0x20 = {table ptr, len 256, pos}; table is filled at boot, not in the RAM dump).
- Next idea (not tried): trace `FUN_46d4` (partitioned FIR, 0x400 taps, coef +0x104c/+0x204c, state +0x304c) and the
  gain/EQ stages (+0x2c/+0x34 gains from `FUN_2a07c` level tables, `+0x3c` master factor) instruction by instruction on
  the first impulse block, to find which factor is 0 (likely another boot-filled table or a link-set gain such as +0x3c).
Question for the owner: worth continuing? (Amp models are a separate, larger step: 48-sample main-loop blocks + weights.)
**2026-12-20 — 4th attempt, clearly different method (owner: "check the emulation of the second"):** no more state
guessing. Backward data-flow trace on ONE impulse block with IR on: a per-instruction hook in FUN_2a11c and callees logs every
VFP/core load/store with address+value; start from the input sample (1.0 at IN) and follow it (taint by value != 0) through
the stages until the first operation whose result is 0 although an operand is nonzero (= multiply by a zero factor) or a
load from a never-written address. Report that instruction + the address of the zero factor + who should have written it
(static xrefs). If this does not end with a nonzero output or a named missing input: STOP (stays dropped, ask owner).
**Result 2026-12-20 (4th attempt) — UNSTUCK `[EMULATED]`, partial:** trace found two causes. (1) The IR-stage output smoother
`FUN_44e6` (state/target at 0x20005c74/78 = IRS+0x30c0/+0x30c4) had target 0: that gate is opened (1.0) by the **AMP main-loop
path** `FUN_13cc0` @0x13ef0 after its warm-up counter (+0x3c >= +0x40), zeroed in its other states `[STATIC]` → the IR stage is
muted until the amp path runs; harness now opens it. (2) My attempt-3 crossfade table was reversed (active signal weighted by
cos(pi/2)=6e-17). Now: IR 1 peak 0.38 @7, IR 9 peak 0.16 @12, decaying, finite; IR off = passthrough. Not yet validated against
HW or against bank IR ⊗ the stage's two 3-coef filter sections (DC-block-like 0.9987/-0.9987/-0.9974, LP-like 0.292/0.292/-0.415);
table shape still assumed (sin/cos). Next if wanted: model those filters and compare, then one [HW] cab-only recording.

## 2026-12-22 IR import gain (QuickTone WAV -> user IR level) — 3 approaches failed
Known `[HW capture]` (captures/20261222_ir_import_mesa.pcapng, 20261222_ir_import_tests.pcapng): device IR = g * reverse(first
2048 samples of the WAV) as float32 (op 0x6a, 64x128 B, addr7(slot, off, 2)); side block = 600 x u16 display curve,
max always 305 (op 0x6b, 10x128 B). g is level-normalising (x0.5 input -> 2g), ignores samples beyond 2048, takes the
first 2048 without peak alignment. g: mesa 0.281932, half 0.563864, +100 zeros 0.281204, 2048-only 0.281932,
synthetic noise (peak 0.8) 0.875644.
Failed: (1) linear metrics of the 2048 segment (peak, rms, sum|x|, energy, max|H|, mean/rms|H| in bands, |H(1k)|);
(2) max of fractional-octave smoothed |H| (N 2048..8192, 1/24..1 oct, mag/pow/dB, several ranges); (3) nonlinear
(cumsum/step response, |sum|, self-convolution). t2 metric is +0.26% vs original although it has less content ->
time-dependent weighting/window inside QuickTone.
Workaround (engineering, not exact): g = 10^(-11/20) / peak -> mesa-family within 0.02 dB; noise case +7.9 dB off.
Next (different method, written before trying): static RE of QuickTone's import path — xref from the op 0x6a sender
(build of F0 43 58 70 6A 01) back to the WAV->float conversion; decompile that function.
