# Questions (stop and report after each)

## Track A — preset/protocol level
A1. What is the preset format (QuickTone export files, on-device storage)?
    Which bytes hold block order, block on/off, model ID, parameters?
A2. Is the model ID per block a global ID or a per-category index?
A3. Where is the "which models are allowed in which block" rule enforced:
    QuickTone app, device UI, firmware preset loader, or the DSP dispatch?
    → `[STATIC]`: QuickTone UI lists + device UI ranges (byte-93 alt flags, `FUN_3738`); transport (0b/0c/CC) has no
      checks; the real limit is the per-slot DSP model table (each slot only has its own + its official alt pair).
A4. Can a hand-edited preset with a foreign model in a block be sent to the unit,
    and what happens (rejected / ignored / works / crash)? — needs hardware
    → prediction `[STATIC]`: official pairs (MOD↔EFX, drive→CMP, delay→RVB) work via one CC or 0x0c; other foreign
      models have no table entry in that slot → out-of-range index (junk/crash risk). Tests: notes/p5_plan.md.
    → `[HW]` 2026-12-17 (display only, no audio yet): all four alt pairs accepted via one CC, fw sets the byte-93 alt bit
      itself and loads model defaults: EFX←0x15 shows CE-1, RVB←0x08/0x09 show DIGI-DLY/MOD-DLY (first view was a stale
      screen), CMP←0x09 shows a drive, MOD←0x14 shows T SCREAM; op 0x0c path same (T06). Sound: pending.
    → `[HW]` 2026-12-18 AUDIO (owner, guitar; A/B on↔off every 5 s, logs work/p9/audio1218/): CE-1 chorus in EFX (T02),
      DIGI-DLY echoes in RVB = two delays at once (T03), drive in CMP (T04), T SCREAM in MOD (T05) all audible ✅.
      T14: AMP off + IR on = cab-only sound (IR on↔off audible with AMP off) ✅ → IR without amp possible.
A5. Where are footswitch/CTRL/EXP assignments stored (per preset, per scene,
    global settings)? List every action the stock assignment fields allow.
    → `[STATIC]` 2026-12-13: per scene chunk (×3): 122 CTRL, 123/124 EX.KEYA/B (action table 0x29424: none, TAP,
      CMP, GATE, EFX, EQ, S/R, MOD, DLY, RVB, scene step, 0xd, WAH, 0x10, 0x11), 125/126 EXP1/EXP2 target (6 blocks × 2 params).
      Main footswitches hard-coded. Details: firmware.md "Assignment bytes 122..126".
A6. Does the assignment field take values outside what the editor/UI offers
    (other block IDs, multiple blocks, scene numbers)? Same diff-and-test method
    as A4. Also map the MIDI CC table QuickTone can customise — which CCs
    toggle blocks / select scenes. — needs hardware to test
    → `[STATIC]` 2026-12-13: CC map = global 86-B table, remappable via SysEx op 0x0f, identity by default,
      raw writes, no range checks, one CC → one target. Details: firmware.md "MIDI CC map".
    → `[HW]` 2026-12-17: CC 80 selects scenes (no echo); unit sends CC 80 (0-based) on footswitch scene change; remap op 0x0f
      works (CC 20→DLY, CC 7 ignored), survives power cycle, identity restored + read back. CTRL action 13 = scene up,
      14 = scene down (not offered by UI). EXP1 target 0x07 = none (pedal only sends CC 79).
A7. Do delay/reverb tails survive a SCENE change (vs a preset change)?
    Which parameters can a scene change (amp model? block on/off? models?) —
    if scenes cover most needs, spillover may already be solved. — needs hardware
    → `[STATIC]`: a scene = full 142-B chunk (models, on/off, params, routing byte 93, assigns); only order + name are
      preset-global. Scene and preset change use the same path (`FUN_6300`, no DSP reset); a DLY/RVB tail survives when
      that block's model id is unchanged, is cut when it changes. Test: p5_plan.md T10 (+ add a scene variant).
    → `[HW]` 2026-12-18 AUDIO (owner): preset 14A↔14B tails kept; 6A↔6B (different DLY model) reverb kept, delay cut;
      scene 1→2→3 on 14A (same DLY model) tails kept; scene 1↔2 with scene 2 DLY = ANALOG (0x0c edit) reverb kept, delay cut.
      = exactly the [STATIC]/[EMULATED] rule: a tail survives (preset OR scene change) iff that block's model id stays the same.
      Goal 4 partly solved without a patch: keep the same DLY/RVB model across presets/scenes; only model changes cut tails (M8).

## Track B — firmware
B1. Is the firmware update encrypted or signed?
    → `[STATIC]` 2026-12-13: not encrypted, no signature; the updater checks only the magic/version and streams the
      540-B records unchanged over HID. Two u32 in the header record are unexplained and only the bootloader can check them.
    → `[STATIC]` 2026-12-18: those two u32 are the slave/master image lengths (BE), not a checksum (firmware.md "B1 answer").
      Patched images are accepted on the unit `[HW]` (core, core3). Only the bootloader's own checks stay unknown (B7).
B2. How does the firmware dispatch blocks: per-slot function tables, a model ID
    lookup, or something else? Is processing for a block pinned to one of the two
    processors?
B3. What per-block resources are preallocated (delay-line RAM, IR buffers,
    CPU budget)? A delay model in a slot without delay memory is the most likely
    reason the type restriction exists.
B4. Where is the routing graph defined and how general is the post-FX parallel
    mechanism? Could it be pointed at other blocks?
B5. How does the firmware handle switch events: GPIO/IRQ → debounce → action
    lookup? Is the action lookup a table (patchable data) or hard-coded branches?
    Do footswitch actions share action IDs with the MIDI CC handler?
B6. Preset-change path: what happens step by step (output mute? all blocks
    re-initialised? delay/reverb buffers zeroed? memory re-allocated?).
    Do DLY/RVB run on a different processor than AMP/IR? Candidate patches,
    easiest first: (a) skip clearing DLY/RVB buffers when the next preset uses
    the same model; (b) keep the old DLY/RVB running with input muted until the
    tail decays (needs DSP headroom for two instances); (c) crossfade.
B7. Smallest patch set for goals 1–4, and its risks.
