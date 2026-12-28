<p align="center"><img src="assets/bootlogo/social-preview-1280x640.png" alt="Scissors" width="720"></p>

# Scissors

**Custom firmware for the NUX MG-30 Gen2.** Scissors cuts the fixed signal chain open: put any block in parallel,
make every footswitch do what you want, point your expression pedal at any knob — all from the pedal itself,
no computer needed while you play.

> **v0.3.0.** Unofficial, not made or supported by NUX. Every feature here was tested on a real MG-30
> (except the editor's newest live controls — on/off, model, reorder — and the tap+hold footswitch mode; see the changelog), but use it at your own risk and back up your presets first. Going back to the official firmware is always possible
> (see [Setting it up](#setting-it-up)).

---

## What's new

**Sound**
- **Parallel paths anywhere.** Split the signal into two lanes (A and B) at any point of the chain and merge them back
  later, with a volume for each lane. Delay in parallel with drive, a clean blend under a high-gain amp — your call.
- **Parallel delay/reverb joins stay put.** The stock parallel option no longer switches itself off when the blocks are
  not next to each other.
- **Send/return mix.** Use the effects loop with your dry signal still passing through, the return added on top.

**Control**
- **Stomp lists.** Each footswitch (DOWN, UP, CTRL) can switch any set of blocks on and off, like a real pedalboard.
  Momentary or latching, plus a different set on a long press.
- **Expression pedal mapping.** Each scene can send EXP 1 and EXP 2 to up to three parameters each, with your own
  minimum and maximum.
- **Pick blocks by turning.** On the chain-move page, turn the big knob to choose the block to move.

**Screen**
- **A new main page** with its own layout and colours, and a fast redraw when you change presets or scenes.
- **A chain editor on the pedal** to set all of the above — open it with one knob.
- **A full-screen editor on your computer** (Linux terminal) that shows a whole preset at once — see
  [Editing from your computer](#editing-from-your-computer-the-scissors-editor).
- **Your own boot picture.** The Scissors logo by default, or any picture you like.

**NAM & backups (from your computer)**
- **Load NAM captures** into the pedal's 10 USER AMP slots — no QuickTone needed. Use NAM **A2** files (e.g. from
  [TONE3000](https://www.tone3000.com) with the A2 filter); every upload is read back and checked.
- **Load cab IRs (WAV)** into QuickTone's COLLECTION slots and pick them for a preset — converted exactly like
  QuickTone does (level and all), read back after every upload.
- **Back up and restore** all presets with their IRs.

**Safety**
- **Escape hatch.** Hold **CTRL** while switching the pedal on, and it starts as a completely stock MG-30 for that session.

---

## Getting around on the pedal

### The chain editor

| To… | Do this |
|---|---|
| open the editor | turn **knob 4** on the main page |
| move up / down a row | tilt the **big knob** UP / DOWN |
| change the value | **turn** the big knob |
| go to the next / previous page | tilt the big knob RIGHT / LEFT |
| leave the editor | **push** the big knob |

Your footswitches keep working while the editor is open, and changes are heard right away.
Press the unit's normal **SAVE** to keep them with the preset.

The editor has four pages:

- **CHAIN** — the signal path. Switch ROUTING on, choose where lane B starts (SPLIT) and ends (MERGE), set the
  level of each lane, then tilt down into the row of blocks and turn the knob to put a block on lane B (parallel)
  or back on lane A (series). Also the S/R MODE for the effects loop.
- **BUTTONS** — what CTRL and the external switches do, and the **stomp grid**: which blocks DOWN, UP and CTRL switch.
- **STOMP+** — momentary or latching footswitches, the long-press time and the long-press block sets.
- **EXP** — where each expression pedal goes in this scene: block, parameter, minimum, maximum.

### Using the footswitches as stomp boxes

Once a preset has stomp lists, **hold CTRL for a second** to switch the footswitches into stomp mode: DOWN and UP now
switch their blocks instead of changing presets. Hold CTRL again to go back.

### Moving blocks around

Hold the big knob **UP** on the main page to open the chain-move page. **Turn** the big knob to pick a block, tilt
**LEFT / RIGHT** to move it along the chain.

### Three quick recipes

1. **Delay in parallel.** Editor → CHAIN → ROUTING: turn to ON → tilt down until the delay block is highlighted →
   turn: it moves up to lane B. Set LEVEL B to taste. SAVE.
2. **One switch for delay + reverb.** Editor → tilt RIGHT to BUTTONS → in the stomp grid, mark DLY and RVB on the
   DOWN row. Back on the main page, hold CTRL for a second: DOWN now switches both.
3. **Expression pedal on delay level.** Editor → tilt LEFT to EXP → EXP 1, first target: block DLY, the level
   parameter, minimum 0, maximum 100.

The full tour, page by page and row by row, is in the **[user guide](docs/USER_GUIDE.md)**.

---

## Editing from your computer: the Scissors editor

Everything above works on the pedal itself. If you'd rather see a whole preset at once, plug the MG-30 into your
computer and open the **Scissors editor** — a full-screen editor that runs in the terminal.

**Get it:** download the `scissors` file for your system from the [Releases](../../releases) page — one file, nothing
to install. Then in a terminal (PowerShell on Windows, Terminal on macOS):

```
scissors            # Linux/macOS: ./scissors-linux-x86_64 or ./scissors-macos-arm64 (chmod +x first)
                    # Windows:     .\scissors-windows-x86_64.exe
```

The first time, it reads all your presets from the pedal (about a minute) and keeps a backup in a `Scissors` folder in
your home directory. From the repository you can also run it as `python3 tools/mg30tui.py`.

```
 mg30tui  DRY-RUN   2B PeteT Plexi Lead  tail VALID   unsent: -
  SCENE 1   SCENE 2   SCENE 3   1 2 3 / [ ] scene   PgUp/PgDn preset
                                    ROUTING            SWITCH LISTS    LONG PRESS
   #  BLOCK  MODEL            ON    LANE SPLIT MERGE   DOWN UP  CTRL   DOWN UP
   1  WAH    CLYDE            off   A    ·     ·        ·   ·    ·      ·   ·
   2  CMP    K COMP           off   A    ·     ·        ·   ·    ·      ·   ·
   3  GATE   NOISE GATE       on    A    ·     ·        ·   ·    ·      ·   ·
   4  EFX    T SCREAM         on    A    ·     ·        ·   ·    ·      ·   ·
   5  AMP    1987 X 50        on    A    ·     ·        ·   ·    ·      ·   ·
   6  IR     GB412            on    A    ·     ·        ·   ·    ·      ·   ·
   7  EQ     6-BAND EQ        on    A    ·     ·        ·   ·    ·      ·   ·
   8  S/R    SEND/RETURN      off   A    ·     ·        ·   ·    ·      ·   ·
   9  MOD    FLANGER          off   A    ·     ·        ·   ●    ·      ·   ·
  10  DLY    DUOTIME          on    A    ·     ·        ●   ·    ·      ·   ·
  11  RVB    ROOM             off   A    ·     ·        ·   ·    ·      ●   ·
  12  PATCH  PATCH LEVEL      on    A    ·     ·        ·   ·    ·      ·   ·

 CPU         █████████████████████████████████████████████████░░░ 80893 / 85001 (95%)
 ROUTING     [ off (stock) ]  [ lane A 0 dB ]  [ lane B 0 dB ]
 SWITCHES    [ CTRL stock ]  [ DOWN toggle ]  [ UP toggle ]  [ long press 600 ms ]
 EXP PEDALS  [ EXP1 EFX.3:0-100 ]  [ EXP2 off ]
 S/R LOOP    [ return mix ON ]
 FEATURES    [ ✓ status line ]  [ ✓ editor ]  [ ✓ main page ]  [ ✓ colours ]
             [ ✓ stomp+ ]  [ ✓ EXP map ]  [ ✓ S/R mix ]  [ ✓ move select ]
   (unit: not read, i)   [ apply now ]  [ save as default ]
 BOOT IMAGE  [ Scissors logo ]  [ own picture… ]  [ NUX logo ]
```

- **Pick a preset** in the preset list on the left (shown cut off above; Tab or ← to get there, or `/` and type `12B`),
  and a scene with `1` `2` `3`.
- **Click with the mouse, or use the arrow keys.** Click to select a preset, a scene tab or a cell; **double-click**
  a cell (or press Space) to change it. The mouse wheel scrolls.
- **Effects on/off and models:** each block has an ON cell (double-click or Space toggles it) and a MODEL cell
  (`+`/`−` steps through the models, Enter or double-click lets you type one). These act live on the pedal —
  press SAVE on the pedal to keep them.
- **Reorder the chain:** select a block and press **Shift+↑/↓** (or Alt/Ctrl+↑/↓, or `<` `>` — whichever your terminal passes through); AMP and IR move together, PATCH LEVEL
  stays last. Live on the pedal too — SAVE keeps it.
- **Move to any cell and press Space.** The grid shows the whole chain: which lane each block is on, where the lanes
  split and merge, and which footswitch (DOWN / UP / CTRL, short or long press) switches it — a ● means yes.
- **Below the chain:** lane levels, footswitch modes, expression pedals, the effects loop, the Scissors
  **features** on/off, and the **boot picture** (Scissors logo, your own picture, or back to the NUX logo).
- **Cab IRs:** the CAB IR row loads a `.wav` into a COLLECTION slot and sets the current preset to use it.
- **NAM:** the NAM row loads a `.nam` into a USER AMP slot (1–10) and shows what is in the 10 slots.
- **Backups:** the BACKUP row saves all presets (with their IRs) and restores them later — the whole bank or just a
  few presets — with a safety backup first and a read-back check after.
- **Nothing reaches the pedal by accident.** The editor starts in *dry-run*; press `l` and type `live` to connect,
  `i` to read what the pedal has, `b` to back up your presets, `w` to send your changes. The bottom line always tells
  you what Space will do, and `?` shows every key.

Keys, safety rules and details: **[editor guide](docs/CLI.md#the-terminal-editor-mg30tui)**.

### Typed commands (advanced)

The same things are available as single commands — handy for scripts or setting up many presets at once
(`scissors ed …` with the downloaded program, or `python3 tools/mg30ed.py …` from the repository).
Nothing is sent unless you add `--live`:

```
python3 tools/mg30ed.py feat --live                                 # which Scissors features are on
python3 tools/mg30ed.py stomp 5 L=DLY,RVB M=MOD C=AMP --live        # stomp lists for preset 2B
python3 tools/mg30ed.py exp 5 0 e1=DLY.1:0-100 --live               # 2B, scene 1: EXP 1 -> delay level
python3 tools/bootpic.py my_picture.png --live --yes                # your own boot picture
python3 tools/mg30_nam.py load 5150.nam 3 --live                    # NAM capture into USER AMP 3
python3 tools/mg30_ir.py load MesaOS.wav 6 --live                   # cab IR into COLLECTION slot 6
```

Presets are numbered 0–127 (1A = 0, 2B = 5) and scenes 0–2. All commands: **[CLI reference](docs/CLI.md)**.

---

## Setting it up

No programming tools needed — three steps:

1. **Get NUX's official firmware** (MG-30 **EN Gen2 V1.0.5**) from the NUX website and unzip it.
2. **Make the Scissors file:** download `scissors-patcher.html` from the [Releases](../../releases) page, double-click
   it (it opens in your browser and works offline) and drop NUX's `.bin` on it. It checks the file, builds the
   Scissors firmware and checks that too. Nothing is uploaded. (Or: `scissors patch MG-30_EN_GEN2_V1.0.5.bin`.)
3. **Flash it** like a normal update: with NUX's own *Device Updater* on Windows or macOS, or `tools/mg30_flash.py` on
   Linux. The **[install guide](docs/INSTALL.md)** walks you through it, including the backup first and how to go
   back to the official firmware.

> The ready-made `scissors` program is tested on Linux with a real MG-30. The Windows build is made the same way but
> **not yet tested with a pedal** — feedback welcome. macOS: no ready-made build in this beta yet (build it on a Mac with
> `python3 tools/build_dist.py`, or run the tools from the repository).

Then the **[user guide](docs/USER_GUIDE.md)** explains every feature. (Developers who want to build the firmware from
source: [build guide](docs/BUILD.md).)

Good to know before you start: flashing takes about 30 minutes, resets your user IRs to factory, and works for the
**EN version of the MG-30 Gen2 on firmware V1.0.5** only.

Also worth a look: **[known issues](docs/KNOWN_ISSUES.md)** and the **[changelog](docs/CHANGELOG.md)**.
New in v0.3.0: **extra effects XT1/XT2**, on by default. XT1 is a drive or modulation that can sit after any block; XT2
is a delay or reverb. Both show as XT icons on every page and are editable on the pedal; see the
[changelog](docs/CHANGELOG.md). Spillover between different delay/reverb models is still too heavy for the pedal's
processor.

---

## What's in this repository

| Folder | Contents |
|---|---|
| `docs/` | install, build, user guide, CLI reference, changelog, known issues |
| `tools/` | firmware build, flasher, command-line editor, emulator tests |
| `tools/fwpatch/` | the firmware patch source (C) |
| `assets/bootlogo/` | the Scissors logo (SVG source + 800×480 boot pictures) |
| `release/` | per-release checksums and CRC |
| `notes/` | the reverse-engineering research log behind all of this (technical) |
| `zdl_porting/` | study: porting Zoom ZDL effects (from C source) to the MG-30, with the measurement harness |

## License

Copyright (C) 2026 P13r00. Scissors is free software: you can redistribute it and/or modify it under the terms of the
**GNU General Public License, version 3 or (at your option) any later version** ([LICENSE](LICENSE)). Anyone who
distributes Scissors, a modified version or a project that includes its code must publish the complete source under the
same licence. This applies to all versions of Scissors.

The licence covers this repository only. It does not cover NUX's firmware: the release ships a patch with Scissors'
own code, and each user applies it to the official NUX file themselves.

The pedal's screen glyphs are rendered from the fonts Bebas Neue and Barlow (SIL Open Font License 1.1).

Scissors is an independent project. NUX and MG-30 are trademarks of their owner; this project is not affiliated with
or endorsed by NUX.
