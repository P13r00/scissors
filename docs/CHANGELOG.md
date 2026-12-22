# Changelog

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
