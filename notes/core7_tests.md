# core7 on the unit — test checklist (owner steps marked OWNER; everything else = `dev.py` / mg30ed, scripted)

Rules: one flag at a time; xslot LAST; after any freeze: power off ≥ 10 s, power on (boot fix: flags back to the saved
default = none), then stop and report. Escape: hold CTRL while powering on → all flags off for that boot (S1).

0. Before: `dev.py flash-prep core7` (regress stamp, backups, ISO) → OWNER: DFU flash → `dev.py postflash core7`
   (CRC expect **A387C3F6**, IR restore, datacheck). Flags none.
1. Read-only, flags off: `mg30_winscan.py --live` (clone windows free on HW?) · bootloader dump (queue item 3, B7) ·
   `mg30ed.py xslot 0 0 X1=off` (tidy the old 1A tail).
2. Boot fix + S1 `[HW]`: `feat ui --save` → OWNER power cycle (quick, < 3 s off) → `feat` shows ui (saved default, not stale
   RAM); `feat ui,edit` (RAM only) → OWNER quick power cycle → `feat` shows ui only. OWNER: power on with CTRL held →
   `feat` shows 0 + escaped=1. Then `feat none --save`.
3. UI + editor (`feat ui,edit`): OWNER opens editor by TURNING ENC3 one step (rotation events; a CLICK opens the stock ENC3 menu), each further ENC3 turn = next page (CHAIN, BUTTONS, STOMP+, EXP), an ENC4 TURN exits;
   screen = stock after exit. One photo per page if anything looks off.
4. stomp2 (`feat ui,edit,stomp2`): `mg30ed.py stomp 5 L=DLY M=MOD scene=0 down=mom --live` → OWNER: CTRL hold
   (stomp mode), DOWN held = DLY on while held (momentary ignores long lists, stomp.c:56); then `down=toggle longD=RVB`: DOWN long ≥ 600 ms = RVB toggles; scene 2 without own lists uses scene 1's.
5. exp (`feat ...,exp`): `mg30ed.py exp 5 0 e1=DLY.3:0-99 --live` → OWNER moves EXP1: DLY param 3 follows (screen value).
   Router target needs routing on: `e1=router.blend:0-100` → A/B blend audible (listening test, A/B flips).
6. srmix (`feat ...,srmix`): `mg30ed.py srmix 5 0 on --live` → OWNER: something into RETURN (phone/synth): heard mixed with
   the guitar; unplug RETURN: no level dip.
7. xslot LAST (`feat ...,xslot` + `dev.py cpu` running): light preset, `X1=DLY:1@AMP` → audio OK, cpu log shows the load
   phase under the period (≤ ~95k cycles) → then EFX (`X1=EFX:3@AMP`), MOD (`X2=MOD:12@DLY`), then 1A's X1 (the 12-20 freeze
   case). Any freeze → stop, report, power cycle (flags come back none).
8. spill (`feat ...,spill`): DLY model change in a scene → old tail rings out (listening test).
