# User guide

This guide uses the names shown on the unit: knob 4, the big knob (tilt UP, DOWN, LEFT, RIGHT; TURN; PUSH), the footswitches DOWN, UP and CTRL, and preset names such as 2B. The other knobs keep their normal jobs.

## Chain editor

Turn **knob 4** on the main page to open the editor.

- **Big knob tilt UP / DOWN**: move the cursor between rows.
- **Big knob TURN**: change the value under the cursor.
- **Big knob tilt LEFT / RIGHT**: change page.
- **Big knob PUSH**: exit the editor.

The editor has four pages: CHAIN, BUTTONS, STOMP+ and EXP. The page names are shown as tabs at the top.

### CHAIN page

Rows, from top to bottom:

- **ROUTING**: on or off. Lane B works only when ROUTING is ON.
- **SPLIT before**: where lane B starts. Set it to AUTO or to a block.
- **MERGE after**: where lane B ends. Set it to AUTO or to a block.
- **LEVEL A**: lane A level, from 0 dB down to mute.
- **LEVEL B**: lane B level, from 0 dB down to mute.
- **The blocks** in the chain diagram at the top: keep tilting DOWN past LEVEL B and the cursor steps through the blocks in chain order. TURN moves the highlighted block between lane A (series) and lane B (parallel).
- **S/R MODE**: send and return mode. See "S/R mix" below.

### BUTTONS page

- **CTRL / EXT KEY A / EXT KEY B**: the action each of these keys performs.
- **Stomp grid**: for each of DOWN, UP and CTRL, choose which blocks it toggles.
- **CTRL MODE**: how CTRL behaves.

### STOMP+ page

Footswitch behaviour for the stomp lists: momentary or latching per switch, the long-press time, and the blocks a long press toggles. Since v0.3.0 there is also **tap+hold** per switch (see "Stomp lists").

### EXP page

Each scene has its own EXP mapping. Each expression pedal can drive up to 3 targets. For each target, set:

- the block,
- the parameter,
- the minimum and maximum values.

## Lanes

- ROUTING must be ON before lanes do anything.
- A block marked **lane B** runs in parallel. It runs in parallel only between SPLIT and MERGE.
- A lane-B block outside the SPLIT-MERGE window runs in series, like a normal block.
- With SPLIT and MERGE set to AUTO, the window covers all lane-B blocks.
- If lane B is empty, the lane B path is a clean (dry) blend.

## Changes and saving

- Changes take effect at once on the sound you are playing.
- Use the unit's normal SAVE to store them with the preset.

## Chain-move page

Hold the **big knob UP** on the main page to open the chain-move page.

- **TURN** selects a block. A marker shows the selected block.
- **Tilt LEFT / RIGHT** moves the selected block along the chain.

With the extra-effects feature on (flag `xed`, on by default since v0.3.0), this page also shows the extras and the lanes:

- Extras appear right after their block, labelled **XT1** / **XT2**, even when empty. With more than 12 items the rows
  hold 7 icons.
- **TURN** also stops on the extras.
- **Tilt LEFT / RIGHT** on an extra moves it to the block before / after (on a block it moves the block, and its extras
  keep their place).
- While XT1 uses WAH's memory, WAH's icon is grey (off).
- **Knob-1 click** puts the selected block on lane B, or back on lane A. The first lane-B block switches ROUTING on, and
  removing the last one switches it off again. Pink bars mark lane-B blocks, pink lines mark SPLIT and MERGE, and the top
  line shows `A|B SPLIT … MERGE …`.
- **Knob 1 / knob 2 TURN** move SPLIT / MERGE (AUTO, then the blocks in chain order).
- PUSH leaves the page as usual; knob-3 / knob-4 clicks keep their stock jobs.

## Extra effects (XT1 / XT2)

Two extra effect slots. **XT1** is a drive or modulation; it runs in WAH's memory, so it can sit after any block.
**XT2** is a delay or reverb. They need the flags `xslot` (sound) and `xed` (editing on the pedal), and are stored per
scene with the preset.

- **Icons**: an extra shows as the icon of its type with the label **XT1** / **XT2**: in the main page's chain row, in
  the block page's bottom strip, and on the chain-move page.
- **Always there**: XT1 and XT2 are always entries on the block page, even when empty ("XT1 EMPTY / TURN TO ADD").
  Tilt RIGHT past WAH for XT1, past RVB for XT2.
- **Adding a model**: TURN the big knob on an empty entry. XT1 offers drives, then modulations; XT2 offers delays, then
  reverbs. Models that the pedal's free processing power cannot carry are skipped, so some numbers do not appear.
- **Edit on the pedal**: the extra's page looks like the stock page of its type: TURN = model, knobs = parameters,
  knob-2 click = second page (models with more than 4 parameters), PUSH = on/off. Tilt LEFT / RIGHT goes on to the
  neighbouring blocks.
- **Footswitches**: stomp lists can include XT1 (and XT2), like any block.
- **From the computer**: `tools/mg30ed.py xslot <preset> <scene> X1=MOD:7@MOD --live` (see [CLI.md](CLI.md)).
- **CPU**: an extra that would not fit in the pedal's processing budget is refused (it stays silent). A guard switches
  extras off if the pedal runs short anyway.
- Use the unit's normal SAVE to keep changes made on the pedal.

## Themed main page

The main page has a new layout and new colours. It redraws only the parts that changed, so the display updates faster after a preset or scene change.

To use the stock main page with the status line instead, switch the themed page off. See "Switching features" in [README](../README.md).

## Stomp lists

The footswitches DOWN, UP and CTRL toggle the block sets you chose on the BUTTONS page. Each press switches the chosen blocks on or off.

Since v0.3.0, DOWN or UP can be set to **tap+hold** on the STOMP+ page. A tap toggles the short list. Holding the
switch turns the long list on while it is held, and off again on release. Status: [EMULATED] (tested in the emulator).

## EXP mapping

The expression pedal drives the parameters you chose on the EXP page, between their minimum and maximum values. The mapping belongs to the current scene.

## S/R mix

Send and return mode. The dry signal keeps passing through, and the return signal is added to it.

## Power-on escape

If a patch feature gets in the way, power the unit off. Then power it on again while holding **CTRL**. All patch features stay off for that boot only. The unit then behaves like stock firmware. The next normal power-on brings the features back.

## Switching features from a computer

Use `tools/mg30ed.py` from the repository root (Linux, unit on USB).

- `tools/mg30ed.py feat ui,edit,xslot,home,theme,exp,move9,stomp2,srmix,xed --live` turns the listed features on for this
  boot only (this list = the v0.3.0 defaults; `xslot` = extra effects, `xed` = extras on the block page and the
  chain-move page). Leave a name out to switch that feature off.
- Add `--save` to keep the change after power-off.
- `tools/mg30ed.py feat --live` shows which features are on.

Saved flags override the built-in defaults.

## Boot picture

Scissors can show your own picture at power-on instead of the NUX logo. It uses the unit's own startup-picture
function; the picture is stored in the unit and kept across power cycles (a firmware update erases it).

From the repository root, unit on USB and on the main page:

- `python3 tools/bootpic.py --live --yes` — uploads the **Scissors logo** (the default picture) and selects it.
  6000 messages, a few minutes; the unit shows a progress page. Power-cycle to see it.
- `python3 tools/bootpic.py PICTURE.png` — dry run with your own picture: converts it to 800×480 and writes a preview PNG
  next to it. `--fit` (default) keeps the whole picture with black bars; `--fill` fills the screen and crops.
  Add `--live --yes` to upload it.
- `python3 tools/bootpic.py --off --live --yes` — back to the NUX logo at the next power-on.

Any firmware flash erases the picture; `tools/dev.py postflash` puts the Scissors logo back automatically
(`--no-logo` to skip). The logo files are in `assets/bootlogo/`: `bootlogo-800x480-dark.png` (default), `bootlogo-800x480.png`
(cream version), `scissors-logo.svg` (source, Red Wedge colours).
