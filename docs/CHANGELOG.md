# Changelog

## v0.3.0 (2026-12-28)

**New firmware** (CRC 9F9A3FB8, see `release/scissors-v0.3.0/CRC.txt`). Extra effects are now in the release image and
**on by default**: built-in default flags 0x7df = ui, edit, xslot, home, theme, stomp2, exp, srmix, move9, xed
(v0.1.0-beta.1 .. v0.2.2 had 0x3db, without xslot/xed). Switch features off with `mg30ed.py feat ... --save`.
The same code as development build xed7 (CRC 44A6DCE9), which was flashed and tested on a pedal on 2026-12-28; the
release image differs only in its name and default flags and was checked in the emulator (full regression), not
flashed separately. The editor (`mg30tui`) now shows the extra slots by default (`--no-extras` hides them).

- **Extra effects XT1 / XT2 (xed7).** XT1 is a drive or modulation that runs in WAH's memory, so it can sit after any
  block of the chain. XT2 is a delay or reverb with its own memory. [HW]
- **Empty extras are always shown.** XT1 and XT2 appear on the block page and on the chain-move page even when empty
  ("XT1 EMPTY / TURN TO ADD"). TURN on an entry scrolls through the models that fit: XT1 drives, then modulations; XT2
  delays, then reverbs. Models the pedal's free CPU cannot carry are skipped. [HW]
- **Extras keep their place** when other blocks are moved along the chain. [HW]
- **Footswitch lists switch the drive / mod extras** like any block. [HW]
- **Knob-click menus on the main page.** Clicking knob 1, 2 or 3 on the themed main page shows the stock small menu
  again (knob 2 = BPM); the themed page comes back by itself. [HW]
- **Tap+hold footswitch mode (xed6).** DOWN or UP can be set to tap+hold on the STOMP+ page: a tap toggles the short
  list, a hold switches the long list on while held. [EMULATED]

Known limits: see [KNOWN_ISSUES.md](KNOWN_ISSUES.md) ("Extra effects").

### Development build `xed5` (superseded by xed7)

Tested on a pedal (2026-12-27). Everything below stays off until switched on (flags `xslot` and `xed`).

- **Extra effects XT1 / XT2.** Two extra slots, each a DLY, RVB, EFX or MOD model, placed after any block of the chain
  (on that block's lane). Set them from the computer (`mg30ed.py xslot`) or on the pedal.
- **XT icons everywhere.** An extra shows as the icon of its type labelled **XT1** / **XT2**: in the chain row of the main
  page, in the bottom strip of the block page, and on the chain-move page.
- **Edit extras on the pedal (block page).** Tilt LEFT / RIGHT past a block to reach its extras. Each extra has its own
  page, like the stock page of its type: TURN = model, knobs = parameters, knob-2 click = second parameter page,
  PUSH = on/off.
- **Chain-move page with extras and lanes.** TURN selects blocks and extras; tilt LEFT / RIGHT on an extra moves it
  to another block; knob-2 click puts an extra in WAH's place ("replace WAH") and back; knob-1 click puts the selected
  block on lane B or back; knob 1 / knob 2 turns set SPLIT / MERGE.
- **Lower CPU cost of the extras** (their working state moved to fast memory) and a CPU guard that switches an extra
  off when the pedal runs out of processing time.
- Fix: a tilt on the block page or the chain-move page could skip an extra or move the wrong block (input timing).

Known limits: see [KNOWN_ISSUES.md](KNOWN_ISSUES.md) ("Extra effects").

## v0.2.2 (2026-12-27)

Firmware: unchanged (same beta image, CRC 195D6B95). Editor fix:

- **The editor follows the pedal** (fixes #1): scene changes made on the MG-30 (footswitches, CC 80) and preset changes
  (program change) now move the editor's selection. The editor keeps the pedal's MIDI port open while idle.
  [HW] for footswitch scene changes and preset changes; an external CTRL / EX.KEY scene switch is untested.

## v0.2.1 (2026-12-22)

Firmware: unchanged (same beta image, CRC 195D6B95). The editor got easier to use:

- **Mouse:** click to select a preset, scene tab or cell; double-click (or Space) to change it; the wheel scrolls.
- **Effects on/off and models** for every block: an ON cell and a MODEL cell (`+`/`−` steps, Enter types a name),
  live on the pedal like a MIDI controller — SAVE on the pedal keeps it. Dry-run shows a preview.
- **Reorder the chain:** Shift+↑/↓ (or Alt/Ctrl+↑/↓, `<` `>`) moves the selected block; AMP+IR move together,
  PATCH LEVEL stays last. Live on the pedal too.
- No hardcoded paths: the tools work from any folder; `scissors` can be linked into `~/.local/bin`.

Not yet confirmed on a pedal: sending on/off, model and order **live** (the messages are the documented MIDI CCs and
the same order message QuickTone uses, checked byte-for-byte in tests; the editor preview is tested).

## v0.2.0-beta.1 (2026-12-22)

Firmware: unchanged (same image as v0.1.0-beta.1, CRC 195D6B95). New in the tools and the editor:

- **NAM captures:** load NAM A2 `.nam` files into the 10 USER AMP slots, without QuickTone; list the slots;
  every upload is read back and checked. Same bytes as QuickTone sends.
- **Cab IRs:** load any WAV into QuickTone's COLLECTION slots, converted exactly like QuickTone (first 2048 samples
  at 48 kHz, same level rule); read back and checked; choose a COLLECTION slot for the current preset from the computer.
- **A/B compare** in the editor: flip between two NAM or two IR slots while you play.
- **Restore:** write presets back from a backup (all or some), with a safety backup first and a read-back check.
- **One program for Linux and Windows** (`scissors`), first-start backup, cross-platform MIDI; macOS from source.
- **Web patcher:** make the firmware from NUX's file in the browser, offline.

## v0.1.0-beta.1 (2026-12-22)

Base: NUX MG-30 Gen2 firmware EN V1.0.5.

### Included

- Free parallel joins: parallel DLY/RVB joins stay set when the blocks are not adjacent.
- Two-lane router: any block on lane B, split and merge points, a level per lane, AMP latency compensation.
- Chain editor, opened with knob 4 on the main page. Pages: CHAIN, BUTTONS, STOMP+ and EXP.
- Themed main page with a new layout and colours. Fast redraw of changed parts only.
- Status line on the stock main page, shown when the themed page is off.
- Stomp lists: DOWN, UP and CTRL toggle any set of blocks.
- EXP mapping per scene: up to 3 block parameters per pedal, with min and max.
- S/R mix: send and return with the dry signal passing through and the return added.
- Chain-move select: TURN selects the block, tilt LEFT/RIGHT moves it.
- Power-on escape: hold CTRL while powering on to turn patch features off for that boot.
- Scene copy keeps the editor data. The UI waits while the unit writes flash.
- Feature flags can be switched from a computer (`tools/mg30ed.py feat`).
- Boot picture upload from Linux (`tools/bootpic.py`, uses the unit's own startup-picture function) + Scissors logo.
- Built-in default flags: a unit with no saved flags starts with the features above switched on.

### Not included

- Extra DLY/RVB slots. They overload the CPU on the unit.
- Spillover across different models. It froze the unit in testing.

### Fixed since internal builds

- Turning the big knob in the editor no longer opens the preset selector.
- The main page redraws much faster after a preset or scene change. The drawing code now runs from fast internal memory.
- Editor keys are mapped to the big knob.
