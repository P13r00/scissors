# Changelog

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
