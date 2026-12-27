#!/usr/bin/env python3
"""Offline tests for tools/mg30tui.py: drive the UI by keys, check the encoded payloads against mg30ed's builders."""
import sys, os, glob, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mg30tui as T, mg30ed as E, mg30_sysex as SX
T.EXTRAS = True                                   # these tests cover the extra-slot rows too (dev builds)

ok = 0
def check(c, what):
    global ok
    if not c: sys.exit('FAIL: ' + what)
    ok += 1

def fresh():
    ui = T.UI(T.Doc(T.BK + '20261220_post_core7.mg30patch', T.BK + '20261220_post_core7.tails.bin'))   # pinned: 1A intact, X1 tail
    ui.n, ui.s = 0, 0
    return ui

def press(ui, *keys):
    for k in keys:
        for kk in ([T.SNAP_KEYS[k]] if k in T.SNAP_KEYS else list(k)): ui.key(kk)

def goto(ui, kind, val, cell):
    for i, (k, v, cells) in enumerate(ui.rows()):
        if k == kind and (v == val or (isinstance(v, dict) and v.get('slot') == val)):
            ui.row, ui.col = i, cells.index(cell); return
    raise AssertionError((kind, val, cell))

ui = fresh()
st0 = ui.d.stomp(0, 0)
# switch lists: Space on DLY/CTRL adds DLY to the CTRL list -> same bytes as mg30ed stomp
goto(ui, 'blk', 'DLY', 'C'); press(ui, 'SPACE')
exp = E.stomp_payload(ui.stomp_args(dict(st0, C=st0['C'] | 1 << E.IDS['DLY'])))
check(ui.d.payload(0, 0)[:8] == exp, 'CTRL list toggle')
press(ui, 'SPACE'); check(ui.d.payload(0, 0)[:8] == E.stomp_payload(ui.stomp_args(st0)), 'toggle back')
# arrows: Right from LANE walks the columns in order
goto(ui, 'blk', 'AMP', 'lane'); cols = []
for _ in range(9): cols.append(ui.cell()[2]); press(ui, 'RIGHT')
check(cols == T.CHAIN_COLS + ['longU'], 'right walks the columns, clamps at the end')
goto(ui, 'blk', 'AMP', 'lane'); press(ui, 'LEFT', 'LEFT'); check(ui.cell()[2] == 'model', 'MODEL and ON sit left of LANE')
goto(ui, 'blk', 'DLY', 'on'); v0 = ui.d.chunk(0, 0)[E.IDS['DLY']]; press(ui, 'SPACE')
check(ui.log[-1][0].endswith(('b007%02x); LIVE with l' % (v0 ^ 0x40))) and 'DRY-RUN' in ui.log[-1][0] and ui.d.chunk(0, 0)[E.IDS['DLY']] == v0 ^ 0x40,
      'ON toggle in dry-run: preview shows it, CC 7 = %#x not sent (%s)' % (v0 ^ 0x40, ui.log[-1][0][-40:]))
press(ui, 'SPACE')
goto(ui, 'blk', 'DLY', 'model'); press(ui, '+'); nxt = ui.models('DLY')[(ui.models('DLY').index(v0 & 0x3f) + 1) % len(ui.models('DLY'))]
check(('b007%02x' % ((v0 & 0x40) | nxt)) in ui.log[-1][0] and ui.d.chunk(0, 0)[E.IDS['DLY']] & 0x3f == nxt, 'MODEL + steps to the next DLY model, preview shown (%s)' % ui.log[-1][0][-60:])
press(ui, '-'); check(ui.d.chunk(0, 0)[E.IDS['DLY']] & 0x3f == v0 & 0x3f, 'MODEL - steps back')
press(ui, 'TAB'); check(ui.focus == 'list', 'tab -> list'); press(ui, 'TAB')
# routing: lane B + split + levels via +/-
goto(ui, 'blk', 'DLY', 'lane'); press(ui, 'SPACE')
goto(ui, 'blk', 'AMP', 'split'); press(ui, 'SPACE')
goto(ui, 'set', 'ROUTING', 'levelB'); press(ui, '-', '-', '-')
check(ui.d.route(0, 0) == E.route_bytes(['B=DLY', 'split=AMP', 'levelA=0', 'levelB=-3']), 'route bytes %s' % ui.d.route(0, 0).hex())
press(ui, '+'); check(ui.route_kv()['levelB'] == '-2', 'level +')
goto(ui, 'set', 'ROUTING', 'route_on'); press(ui, 'SPACE'); check(ui.d.route(0, 0) == bytes(4), 'routing off')
# switch modes
goto(ui, 'set', 'SWITCHES', 'ctrl'); press(ui, 'SPACE'); check(ui.d.stomp(0, 0)['ctrl'] == (st0['ctrl'] + 1) % 3, 'ctrl cycle')
goto(ui, 'set', 'SWITCHES', 'up'); press(ui, 'SPACE'); check(ui.d.stomp(0, 0)['up'] == 1, 'UP momentary')
goto(ui, 'set', 'SWITCHES', 'longt'); press(ui, '+', '+'); check(ui.d.stomp(0, 0)['longt'] == 700, 'long press 700')
check(ui.d.payload(0, 0)[0x38:0x3d] == E.long_payload(['longt=700']), 'long payload bytes')
# text fields: EXP1, Esc cancels, Ctrl-U clears
goto(ui, 'set', 'EXP PEDALS', 'e1'); press(ui, 'ENTER', '\x15', 'DLY.3:0-99,router.blend:0-100', 'ENTER')
check(ui.d.payload(0, 0)[0x40:0x4c] == E.exp_entries('DLY.3:0-99,router.blend:0-100'), 'EXP1 bytes')
check(ui.d.exp(0, 0)[0] == 'DLY.3:0-99,router.blend:0-100', 'EXP1 decode round trip')
press(ui, 'ENTER', '\x15', 'off', 'ESC'); check(ui.d.exp(0, 0)[0] != 'off', 'Esc cancels')
# S/R
goto(ui, 'set', 'S/R LOOP', 'srmix'); press(ui, 'SPACE'); check(ui.d.payload(0, 0)[0x58] == 1, 'srmix on')
# extras: Del removes X1, add again via the + row, budget refusal counts the slot that stays
goto(ui, 'x', 'X1', 'extra'); press(ui, 'DEL'); check(ui.d.extras(0, 0) == [], 'X1 removed')
goto(ui, 'set', 'EXTRA SLOTS', 'xadd'); press(ui, 'ENTER', '\x15', 'DLY:1@AMP', 'ENTER')
check([(x['slot'], x['type'], x['model'], x['anchor']) for x in ui.d.extras(0, 0)] == [('X1', 'DLY', 1, 'AMP')], 'X1 added')
goto(ui, 'set', 'EXTRA SLOTS', 'xadd'); press(ui, 'ENTER', '\x15', 'RVB:2@IR', 'ENTER')
check(len(ui.d.extras(0, 0)) == 1 and ui.d.load(0, 0)[0] <= ui.d.load(0, 0)[1], 'X2 over budget refused, state unchanged')
# undo + write (dry-run) produce exactly the dirty sections + COMMIT
press(ui, 'u'); check(not ui.d.dirty(0), 'u undoes')
goto(ui, 'blk', 'DLY', 'L'); press(ui, 'SPACE')
tm, rm, desc = ui.d.messages(0)
check(len(tm) == 2 and rm == [] and tm[-1] == E.m5a(1, 3, [0]), 'one section + COMMIT')
press(ui, 'w'); check(ui.d.dirty(0), 'dry-run keeps edits unsent')
# scene keys, preset paging, quit guard
press(ui, '2'); check(ui.s == 1, 'scene 2'); press(ui, ']'); check(ui.s == 2, '] next scene'); press(ui, '[', '['); check(ui.s == 0, '[ prev')
press(ui, 'PGDN'); check(ui.n == 1, 'PgDn next preset'); press(ui, 'PGUP')
check(ui.key('q') is True and ui.prompt, 'quit asks with unsent edits'); press(ui, 'ESC')
check(not ui.live and ui.key('l') and ui.prompt, 'live needs typed confirm'); press(ui, 'nope', 'ENTER'); check(not ui.live, 'still dry-run')
# ---- mouse (2026-12-22): clicks map onto the drawn cells; second click on the selected cell = Space
ui = fresh()
def draw(u):
    cv = T.Canvas(T.MIN_H, T.MIN_W + 10); u.draw(cv); return cv
def at(u, tag):
    draw(u); h = [(y, x0) for y, x0, x1, t in u.hits if t == tag]; return h[0] if h else None
pos = at(ui, ('preset', 1)); ui.click(pos[0], pos[1]); check(ui.n == 1 and ui.focus == 'grid', 'click preset 1B selects it')
pos = at(ui, ('preset', 0)); ui.click(*pos)
pos = at(ui, ('scene', 2)); ui.click(*pos); check(ui.s == 2, 'click SCENE 3 tab'); ui.click(*at(ui, ('scene', 0)))
rows = ui.rows(); ri = next(i for i, (k, v, c) in enumerate(rows) if k == 'blk' and v == 'DLY'); ci = T.BLOCK_COLS.index('L')
before = bytes(ui.d.payload(0, 0)[:8])
y, x = at(ui, ('cell', ri, ci)); ui.click(y, x)
check(ui.row == ri and ui.col == ci and bytes(ui.d.payload(0, 0)[:8]) == before, 'first click on DLY/DOWN cell only moves the cursor')
ui.click(*at(ui, ('cell', ri, ci))); check(bytes(ui.d.payload(0, 0)[:8]) == before, 'a second single click still only selects')
ui.click(*at(ui, ('cell', ri, ci)), 'double'); check(bytes(ui.d.payload(0, 0)[:8]) != before, 'double click toggles DLY in the DOWN list (= Space)')
ui.click(*at(ui, ('cell', ri, ci)), 'double'); check(bytes(ui.d.payload(0, 0)[:8]) == before, 'double click again toggles it back')
r0 = ui.row; ui.click(0, 0, 'down'); check(ui.row == r0 + 1, 'wheel down moves the row cursor')
ui.ask('test prompt', '', lambda t: None); n0 = ui.n; ui.click(*at(ui, ('preset', 3))); check(ui.n == n0 and ui.prompt, 'clicks ignored while a prompt is open')
# ---- chain reorder (Shift+Up/Down / < >): dry-run preview, AMP+IR pair, PATCH last
ui = fresh(); press(ui, 'ESC')
o0 = list(ui.d.chunk(0, 0)[94:106])
goto(ui, 'blk', 'DLY', 'model'); i0 = o0.index(E.IDS['DLY'])
ui.key('KEY_SR'); o1 = list(ui.d.chunk(0, 0)[94:106])
check(o1.index(E.IDS['DLY']) == i0 - 1 and sorted(o1) == sorted(o0) and ui.rows()[ui.row][1] == 'DLY', 'Shift+Up moves DLY one place earlier, cursor follows')
ui.key('KEY_SF'); check(list(ui.d.chunk(0, 0)[94:106]) == o0, 'Shift+Down moves it back')
for up, dn in (('<', '>'), ('kUP3', 'kDN3'), ('kUP5', 'kDN5')): ui.key(up); ui.key(dn)
check(list(ui.d.chunk(0, 0)[94:106]) == o0, '< >, Alt+arrows, Ctrl+arrows work too')
goto(ui, 'blk', 'AMP', 'model'); ia = o0.index(E.IDS['AMP']); ui.key('<'); o2 = list(ui.d.chunk(0, 0)[94:106])
check(o2.index(E.IDS['AMP']) == ia - 1 and o2.index(E.IDS['IR']) == o2.index(E.IDS['AMP']) + 1, 'AMP + IR move together')
goto(ui, 'blk', 'PATCH', 'model'); o3 = list(ui.d.chunk(0, 0)[94:106]); ui.key('<'); check(list(ui.d.chunk(0, 0)[94:106]) == o3, 'PATCH LEVEL does not move')
m = [l for l in ui.log if 'not sent' in l[0]]; check(m and 'moved' in m[-1][0], 'dry-run says what it would do')
sent = []; T.send = lambda msgs, name, live, port=None: (sent.extend(msgs), ('f', [], 'ok'))[1]
ui.live = True; goto(ui, 'blk', 'DLY', 'model'); ui.key('<'); ui.live = False
o5 = list(ui.d.chunk(0, 0)[94:106]); want = SX.msg(0x0d, 1, bytes(o5 + [ui.d.chunk(0, 0)[93] & 0x7f]))
check(want in sent, 'live order message = raw 13 bytes like mg30_sysex build-order ([HW] T12)')
# GitHub #1 (2026-12-27): follow the unit's scene (CC 80, 0-based) and preset (program change)
ui = fresh(); n0 = ui.n
check(ui.on_midi(bytes([0xb0, 80, 2])) and ui.s == 2 and ui.log[-1][0].endswith('unit: scene 3'), 'CC 80 = 2 from the unit -> scene 3')
check(not ui.on_midi(bytes([0xb0, 80, 2])) and not ui.on_midi(bytes([0xb0, 80, 5])) and ui.s == 2, 'same scene / out-of-range value: no change')
check(ui.on_midi(bytes([0xb3, 80, 0])) and ui.s == 0, 'any MIDI channel')
other = next(k for k in sorted(ui.d.recs) if k != n0)
check(ui.on_midi(bytes([0xc0, other])) and ui.n == other, 'program change from the unit -> that preset')
check(not ui.on_midi(bytes([0xb0, 7, 100])) and not ui.on_midi(bytes.fromhex('f0435870000203f7')), 'other CC / SysEx replies ignored')
L = T.Listener(); L.pause(); check(L.poll() == [] and L.pt is None, 'listener paused while another port user holds the port')
print('mg30tui tests: %d checks OK' % ok)
