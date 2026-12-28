# Scissors CLI reference

Command-line reference for the Scissors firmware (v0.1.0-beta.1) on the NUX MG-30 Gen2. Use it with the unit on USB, in normal mode. For the unit controls, read [USER_GUIDE.md](USER_GUIDE.md). For installing, read [README.md](../README.md).

Run every command from the repository root, for example `python3 tools/mg30ed.py info`.

## Dry run by default

Every `tools/mg30ed.py` command is a **dry run** unless you add `--live`. A dry run writes and prints the message it would send. Nothing reaches the unit.

Add `--live` to send the message over USB. `--port DEV` selects the serial device if the tool does not find the unit.

The commands only work on a unit running the Scissors image. On stock firmware they have no effect.

## Preset and scene numbers

The tool takes a **slot number** from 0 to 127. The unit shows a bank number and a letter, for example `2B`.

    slot = (bank - 1) * 4 + letter      letter: A=0  B=1  C=2  D=3

| Unit name | Slot (tool argument) |
|---|---|
| 1A | 0 |
| 1D | 3 |
| 2B | 5 |
| 26A | 100 |
| 32D | 127 |

Scenes on the unit are numbered 1 to 3. The tool takes 0 to 2.

| Unit scene | Tool argument |
|---|---|
| 1 | 0 |
| 2 | 1 |
| 3 | 2 |

So scene 2 of preset 2B is `preset 5, scene 1`.

## Block and list names

Block names used in the arguments: `WAH CMP EFX AMP EQ GATE MOD DLY RVB IR SR`. Names are case-insensitive. `SR` is the S/R (send and return) mix.

## Commands

### info

Shows the state of the patched firmware. Add `--live` to ask the unit.

    python3 tools/mg30ed.py info --live

### read

Shows the extension data for one preset, and optionally one scene.

    python3 tools/mg30ed.py read 5 0 --live

### stomp

Sets the footswitch lists for a preset: which blocks DOWN, UP and CTRL toggle. The arguments are written to the preset's extension data and then committed, so the change is stored on the unit at once. This is a stored-slot write (see the warning below).

    python3 tools/mg30ed.py stomp 5 L=DLY,RVB M=MOD C=AMP,IR ctrl=toggle down=mom --live

- `L=`, `M=`, `C=`: the block lists for DOWN, UP and CTRL.
- `ctrl=stock|toggle|scene`: the CTRL mode.
- `scene=0..2`: which scene the lists belong to. Lists are per scene.
- `down=toggle|mom|tap+hold` and `up=toggle|mom|tap+hold`: `toggle` latches each press. `mom` is momentary, on only while the switch is held. `tap+hold` (development builds, [EMULATED]): a tap toggles the short list (`L=`, `M=`), a hold switches the long list (`longD=`, `longU=`) on while held. The default is `toggle`.
- `longD=` and `longU=`: the blocks that a long press of DOWN or UP toggles, for example `longD=DLY,RVB`.
- `longt=600`: the long-press time in milliseconds. The tool accepts 10 to 2550 ms in steps of 10.

Example with a long press on DOWN:

    python3 tools/mg30ed.py stomp 5 L=DLY,RVB longD=MOD longt=600 --live

### exp

Maps the expression pedal to block parameters for one scene. Each pedal drives up to 3 targets. Each target has a range.

    python3 tools/mg30ed.py exp 5 0 e1=DLY.3:0-99,router.blend:0-100 e2=off --live

- `e1=` and `e2=`: the mapping for each pedal. `off` clears it.
- `BLOCK.param:min-max`: the block, the parameter number, and the minimum and maximum values. Parameter numbers are 1-based within the block. The release docs do not list the unit names of the parameters, so use the numbers as the tool shows them.
- `router.blend:min-max`: the lane blend (lane A against lane B). The tool also accepts `router.a` and `router.b`.

The mapping is committed to the preset, the same way as `stomp`.

### srmix

Turns the send and return mix mode on or off for one scene. The dry signal keeps passing through, and the return is added to it.

    python3 tools/mg30ed.py srmix 5 0 on --live

The change is committed to the preset.

### route

Sets lane B for one scene: which blocks run in parallel, where the split and merge are, and the level of each lane. The four routing bytes go to the **edit buffer** of the unit, not to the stored preset.

    python3 tools/mg30ed.py route 5 0 B=DLY,RVB split=AMP merge=RVB levelA=0 levelB=-6 --live

- `B=`: the blocks on lane B.
- `split=` and `merge=`: the block where lane B starts and ends. Leave them out to let the unit choose the window.
- `levelA=` and `levelB=`: the lane levels in dB, from 0 down to -40. `mute` mutes a lane. The tool rounds to the nearest step.
- `off`: routing off for this scene.

**Save on the unit after `route`.** The change lives in the edit buffer until you press SAVE on the unit. If you switch presets first, the change is lost.

### xslot (development builds)

Sets the extra effects XT1 / XT2 of one scene: type, model and the block they follow. Needs a development build with
the `xslot` feature (see the [changelog](CHANGELOG.md)).

    python3 tools/mg30ed.py xslot 100 0 X1=MOD:7@MOD --live
    python3 tools/mg30ed.py xslot 100 0 X1=DLY:5@AMP X2=RVB:1@RVB --live
    python3 tools/mg30ed.py xslot 100 0 X1=off --live

- `X1=TYPE:model@BLOCK`: TYPE is DLY, RVB, EFX or MOD; the model is a number or a name; the extra runs right after BLOCK.
  X1 is the drive / mod slot: an EFX or MOD model from its list runs in WAH's memory after any BLOCK (with flag `xed`).
  X2 is the delay / reverb slot.
- `@WAH+replace`: the extra takes WAH's place (WAH is skipped).
- The tool checks the CPU budget first and refuses an extra that does not fit. Its estimate does not count the freed CPU
  of WAH when X1 runs away from WAH, so it can refuse an X1 that would fit on the unit.
- The change is committed to the preset; `--ram` writes it to the unit's memory only (gone after a preset change).

### feat

Turns Scissors features on or off for the current boot. No argument shows the current state.

    python3 tools/mg30ed.py feat theme,exp,srmix,move9,stomp2 --live
    python3 tools/mg30ed.py feat --live

Feature names (the list you give is the complete new set; names left out are switched off):

| Name | What it switches |
|---|---|
| `ui` | status line on the stock main page (when `home` is off) |
| `edit` | chain editor (knob 4) |
| `home` | themed main page |
| `theme` | the Scissors colours for the main page and the editor |
| `stomp2` | stomp-list extras: momentary switches, long press, per-scene lists |
| `exp` | EXP mapping |
| `srmix` | S/R mix |
| `move9` | chain-move page: TURN selects the block |

The change lasts for this boot only. Add `--save` to keep it after power-off. The release default is all eight:

    python3 tools/mg30ed.py feat ui,edit,home,theme,stomp2,exp,srmix,move9 --live --save

`none` switches everything off. A unit with no saved flags starts with the release default.

`--save` stores the flags as the power-on default in the extension data of preset 127 (tool number), scene 0. That is a stored-slot write. Back up first.

**Power-on escape.** Power the unit off, then on again while holding CTRL. All patch features stay off for that boot, and the saved flags are skipped. The next normal power-on brings them back.

### backup

Reads the extension data of all presets and saves it to a file. It needs `--live`.

    python3 tools/mg30ed.py backup presets-ext.bin --live

### restore

Writes a backup file back to the unit and commits every preset that has valid extension data. This is a stored-slot write for every preset in the file.

    python3 tools/mg30ed.py restore presets-ext.bin --live

## Stored changes and backups

Some commands write to presets stored on the unit:

- `stomp`, `exp`, `srmix`: write the preset's extension data and commit it at once.
- `feat --save`: writes preset 127, scene 0.
- `restore`: writes every preset in the file.

`route` writes only the edit buffer. You still have to press SAVE on the unit.

Back up all presets before you write to stored slots:

    python3 tools/dev.py backup NAME

Change one preset at a time, and check the result on the unit before the next change.

## Picture at power-on: tools/bootpic.py

`bootpic.py` uploads a picture that the unit shows at power-on, in place of the NUX logo. The picture is stored in the unit and kept across power cycles. A firmware flash erases it.

Run it from the repository root, with the unit on USB and on the main page.

**Default: the Scissors logo.** Dry run first, then send:

    python3 tools/bootpic.py
    python3 tools/bootpic.py --live --yes

**Your own picture.** The tool converts the image to 800 x 480 and writes a preview PNG next to it. The dry run sends nothing.

    python3 tools/bootpic.py PICTURE.png
    python3 tools/bootpic.py PICTURE.png --fill --live --yes

- `--fit` (default): the whole picture, with black bars where it does not fill the screen.
- `--fill`: fills the screen and crops the edges.
- `--out PREVIEW.png`: where to write the preview.

**Back to the NUX logo:**

    python3 tools/bootpic.py --off --live --yes

Without `--live --yes`, the tool only converts the picture and writes the preview. Nothing is sent.

The upload sends about 6000 messages. It takes a few minutes. The unit shows a progress page during the upload. When it finishes, power-cycle the unit to see the new picture.

A firmware flash erases the picture. `tools/dev.py postflash` puts the Scissors logo back, unless you pass `--no-logo`.

## Not in this release

Developer commands (peek, dumpram, lat, xinfo, budget) are not covered here; spillover is not in this release, and the
extra slots (`xslot` above) are in development builds only.

## The terminal editor (mg30tui)

A full-screen editor in the terminal that shows a preset the way the pedal does and lets you change it with the arrow
keys — no command syntax to remember.

    python3 tools/mg30tui.py

- Left: the preset list (Tab or Left to get there, Up/Down to choose; `/` jumps to a preset, e.g. `12B`).
- Middle: the chain of the selected scene (`1` `2` `3` or `[` `]` switch scenes). Per block: LANE (A/B), SPLIT/MERGE
  marks, the DOWN/UP/CTRL stomp lists and the long-press lists — move to a cell and press **Space**.
- Below: CPU estimate, ROUTING levels, SWITCHES modes, EXP PEDALS, S/R LOOP, **FEATURES** (Space toggles a feature,
  then *apply now* or *save as default*) and **BOOT IMAGE** (Scissors logo, your own picture, or back to the NUX logo).
- **Mouse:** click selects a preset, scene tab or cell; a double-click does what Space/Enter does; the wheel scrolls.
- **MODEL / ON columns:** `+`/`−` steps a block's model, Enter types one, Space toggles on/off — live on the pedal
  (MIDI CC 0–11 to the preset and scene shown; the editor switches the pedal there first if needed). SAVE on the pedal keeps it.
- **Reorder:** Shift+↑/↓ (or Alt+↑/↓, Ctrl+↑/↓, `<` `>`) moves the selected block in the chain (op 0x0d, live); AMP+IR move together, PATCH LEVEL stays last.
- The bottom line always says what Space will do. `?` shows all keys.

It starts in **DRY-RUN**: edits are collected and `w` only writes the message files. Press `l` and type `live` to talk
to the unit, then:

| Key | Does |
|---|---|
| `i` | read the unit: firmware info and which features are on |
| `r` | read the selected preset's Scissors data from the unit |
| `b` | back up all presets (do this before storing anything) |
| `w` | send the edits of the selected preset (stomp/EXP/S-R are stored; routing goes to the edit buffer — SAVE on the pedal) |
| `u` | undo the unsent edits of the selected preset |
| `q` | quit (asks if edits are unsent) |

Storing needs a backup from the same day and a typed `yes`. The editor reads the presets from the newest backup file
(`--from FILE` to choose another).

## Backup and restore

```
scissors backup                                          # all presets + user IRs + Scissors data -> ~/Scissors/backups/presets/
scissors restore BACKUP.mg30patch 2B                     # dry run: what would be written
scissors restore BACKUP.mg30patch 2B,5A --live --yes     # write those presets back
scissors restore BACKUP.mg30patch all --live --yes       # write all 128 presets back
```

(From the repository: `python3 tools/mg30_backup.py full` / `python3 tools/mg30_backup.py restore …`.)
A live restore always: takes a **safety backup** of what is in the pedal now, writes the chosen presets the same way
QuickTone's import does (including each preset's user IR), writes the Scissors data back if the backup has a
`.tails.bin` next to it, then **reads everything back** and reports whether the restored presets match.
The backup files are in QuickTone's format, so QuickTone can import them too.
In the editor: the **BACKUP** row (*back up all presets now*, *restore presets from a backup…*).

## NAM captures (USER AMP slots)

```
scissors nam list --live                          # what is in the 10 USER AMP slots
scissors nam MyAmp.nam 3                          # dry run: checks the file
scissors nam MyAmp.nam 3 --live                   # load it into USER AMP 3, then read it back and compare
scissors nam MyAmp.nam 3 --name "My 5150" --live  # own display name (max 32 characters)
```

(From the repository: `python3 tools/mg30_nam.py load FILE SLOT [--live]` / `python3 tools/mg30_nam.py list --live`.)
The MG-30 runs **NAM A2** captures (`.nam` files whose architecture is *SlimmableContainer*); it uses their *Lite*
part. Older (A1) files are refused with a message. Free A2 captures: [TONE3000](https://www.tone3000.com), filter A2.
Loading replaces what is in that slot. In the pedal, pick the model in the AMP block as USER AMP 1–10.
In the editor: the **NAM** row.

## Cab IRs (COLLECTION slots)

```
scissors ir MyCab.wav 6                 # dry run: shows the conversion (length, level)
scissors ir MyCab.wav 6 --live          # load it into COLLECTION slot 6, read it back and compare
scissors ir select 6 --live             # the current preset's CAB block uses COLLECTION slot 6
scissors ir read 6 --live               # check what is in slot 6
```

(From the repository: `python3 tools/mg30_ir.py load|select|read …`.)
Any WAV works (16/24/32-bit, float, mono or stereo, any sample rate). It is converted the way QuickTone does it:
48 kHz, the first 2048 samples (42.7 ms), and the same level normalisation. `select` changes the preset in the edit
buffer — press SAVE on the pedal to keep it. In the editor: the **CAB IR** row.
