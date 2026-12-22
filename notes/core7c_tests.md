# core7c on the unit — test checklist (owner steps marked OWNER; everything else scripted)

Rules as core7_tests.md: one flag at a time; xslot LAST; any freeze → power off ≥ 10 s, power on, stop and report;
CTRL held at power-on = all flags off for that boot. Saves on the unit are OK again since core7b (flashguard `[HW]`).

0. `dev.py flash-prep core7c --linux` → OWNER: DFU flash → `dev.py postflash core7c` (CRC expect **040A1E07**; DIFF.txt / dev.py
   status). Flags none. Before any COMMIT: mg30ed refuses when the selected preset has unsaved edits (new guard).
1. Editor (`feat ui,edit`): OWNER turns knob 4 one step → editor opens. Knob 1 = cursor, knob 2 = value, knob 3 or knob 4
   turn = page (clockwise next, counter-clockwise previous), PUSH knob 4 = exit (stock action of that push must NOT fire).
   While open: `dev.py edprobe 3` → prints who repaints (editor / stock renderer / page not drawn / other). OWNER: still
   flickering? (yes/no) + the edprobe verdict line.
2. EXP (`feat ui,edit,exp`): `mg30ed.py exp 5 0 e1=EFX.3:0-100 --live` → OWNER: toe switch OFF: EXP1 moves EFX.3 (screen),
   volume stays full (no volume swell); toe switch ON: EXP1 still moves EFX.3, WAH does not sweep. Listening: any brief
   volume dips while moving the pedal with the toe OFF? (yes/no). Then `e1=off`: stock volume / WAH back.
3. xslot LAST (`feat ...,xslot`, NO budget/guard raise — the guard is capped at 85 001 anyway): light preset
   `X1=DLY:1@AMP` → `mg30ed.py xinfo --live` every few s: loading → active, events 0. Then 22C X1 (12-20 case): expect
   either active or refused (over bit, CPU LIMIT), never a freeze. Any freeze → stop.
