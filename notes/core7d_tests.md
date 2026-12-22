# core7d on the unit — test checklist (OWNER = physical steps; everything else scripted)

core7d = core7c + (1) fast UI redraw (back buffer + flip, only changed tiles), (2) big-knob editor controls,
(3) COMMIT guard ignores EXP-mapped params (host side, mg30ed.py), (4) xslot first-load trace (read-only),
(5) page 9 chain-move: big-knob turn selects the block (new flag `move9`). All `[EMULATED]`, regress ALL OK.
Rules as core7c_tests.md: one flag at a time, xslot LAST; any freeze → power off ≥ 10 s, power on, stop and report;
CTRL held at power-on = all flags off for that boot.

0. (now core7e = core7d + big-knob turn fix) `dev.py flash-prep core7e --linux` → OWNER: DFU flash → `dev.py postflash core7e` (CRC expect: see DIFF.txt).
   Saved default flags (home, theme, edit, exp) should come back by themselves after the power cycle (12-21 save).
1. Redraw (home + edit on): OWNER: switch preset 2B → 2C → 2B and scenes 1/2/3: does the main page change at once
   (no visible painting top to bottom)? (yes/no). Open the editor (knob 4 turn). Big knob: tilt DOWN/UP = row,
   TURN = change value, tilt LEFT/RIGHT = page, PUSH = exit. Knobs 2–4 do their normal job (BPM etc.).
   OWNER: any visible slow redraw left? (yes/no); does PUSH exit without opening the block page? (yes/no).
   Then `dev.py uiprof` → paint cycles home/editor (last/max, ms). Expectation: editor value change well under 1 ms.
2. EXP guard: preset 2B scene 1 (EXP1 → DLY LEVEL). OWNER: move the pedal to the middle. Then
   `mg30ed.py exp 5 0 e1=DLY.1:0-100 --live` (rewrites the same map + COMMIT) → expect "ignoring EXP-mapped bytes", no refusal.
3. Page 9 (`dev.py feat home,theme,edit,exp,move9`): OWNER: hold the big knob UP → chain-move page. TURN the big knob:
   the marker goes block to block (both directions, stops at the ends). Tilt LEFT/RIGHT: the marked block moves (stock).
   Leave the page as usual. OK? (yes/no). Flag off again (`dev.py feat home,theme,edit,exp`): TURN does nothing (stock).
4. xslot LAST (`dev.py feat home,theme,edit,exp,xslot`): preset 26A (scene 1 X1 = DLY after AMP, 12-21 case). Wait 10 s,
   `dev.py xtrace` → per phase (staging / load / running): blocks, executor max/mean, blocks over the threshold, load work;
   if the guard shed: the 8 blocks before it. Also `mg30ed.py xinfo --live`. Then xslot off. Freeze → stop (power off).
   This is measurement only: no fix yet (next_session: decide the xslot first-load fix from these numbers).
