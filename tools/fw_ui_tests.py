#!/usr/bin/env python3
"""[EMULATED] M7 UI overlay on the play page (feature 'ui'), screenshots via the firmware's own page-0 draw + renderer.
Usage: fw_ui_tests.py [build=full]   -> checks + PNGs in work/p9/ui/m7_*.png"""
import sys, os, struct, subprocess
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'full'
P = _REPO + '/work/fw_patched/%s/' % B
import fw_screen as SCR
OUT = _REPO + '/work/p9/ui/'
DRAW0 = 0x23196
fails = 0
def check(c, m):
    global fails; fails += not c; print('  %-4s %s' % ('OK' if c else 'FAIL', m))

SYM = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P + 'blob.elf'], capture_output=True,
                                                                     text=True).stdout.splitlines() if len(l.split()) == 3}

def frames(e, n=2):
    for _ in range(n): e.call(DRAW0, limit=200_000_000)
    return e.r8(0x80000000, 2 * 0xbb800)

def text_of(e):
    """characters placed by the overlay (slots 97..127, font glyph id = ch + 0x22a)."""
    s = ''
    for k, x, y, t, i, w, h in SCR.elements(e):
        if k > 96 and t == 4 and i != 0xffff: s += chr(i - 0x22a)
    return s

def set_state(e, stomp=None, route=None, xs=None):
    if stomp is not None: e.w32(SYM['stomp'], 0x53544d50); e.w8(SYM['stomp'] + 4, [stomp])
    if route is not None:
        lv = e.r32(0x20003688); e.w8(lv + 132, [0x10 if route else 0])
    if xs is not None and 'xs' in SYM:                   # (active, over, load): fake an audio-side xslot state
        act, over, load = xs
        e.w32(SYM['xs'], 0x58534c54); e.w8(SYM['xs'] + 10, [act, over]); e.w32(SYM['xs'] + 12, load)
        ext = SYM['ext']; pl = ext + 4 + 4 + 4                  # struct ext_live: magic, preset, state[3]+dirty, payload[3][110]
        sc = e.r8(e.r32(0x20003688 + 0x18) + 0x36)[0] & 3
        e.w8(pl + sc * 110 + 0x08, [1 if act & 1 or over & 1 else 0]); e.w8(pl + sc * 110 + 0x20, [2 if act & 2 or over & 2 else 0])
        e.w8(ext + 8 + sc, [1])                                 # VALID

import fw_ext_tests as X
FEAT_ON = 0x07 if 'xs' in SYM else 0x03               # UI | EDIT | XSLOT (default palette; THEME/HOME tested separately); beta: no XSLOT
def feat(e, v):
    """op 0x5A sub 10 through the real SysEx hook; returns (flags, linked) from the reply ('feat' = no flags in build)."""
    if 'g_feat' not in SYM: return None
    X.send(e, X.op5a(1, 10, [v])); r = X.last_reply(e); return (r[2][1], r[2][2]) if r else None

ENC = 0x20014a98 + 8
ENC_DISPATCH = 0x8408                                  # stock: calls page[cur].fnB (page 0 -> hooked pointer)

# core7c knob map (owner 12-20): tests keep the old ROLE numbers 0 cursor, 1 value, 2 open/page, 3 close; NEWMAP translates
# them to the event indices (cursor k1 = knob 1, value k3 = knob 2, page k0/k2 = knob 3/4) and close = knob-4 click (key 7).
_SZ = {l.split()[3]: int(l.split()[1], 16) for l in subprocess.run(['arm-none-eabi-nm', '-S', P + 'blob.elf'], capture_output=True,
                                                                   text=True).stdout.splitlines() if len(l.split()) == 4}
NEWMAP = _SZ.get('ed', 0) > 16
KEY_DOWN, KEY_ARM = 0x2000354c, 0x2000356c

def ev(e, k, d, n=1):                                  # raw event index k (no role translation)
    for _ in range(n):
        e.w8(ENC + k, [2 if d > 0 else 1]); e.call(ENC_DISPATCH, limit=50_000_000)

def click(e, key=7):
    """press (scan sets down + pending, FUN_4ea) -> one encoder dispatch, release -> one dispatch (same IRQ order as on HW)."""
    e.w8(KEY_DOWN + key, [1]); e.w8(KEY_ARM + key, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    e.w8(KEY_DOWN + key, [0]); e.call(ENC_DISPATCH, limit=50_000_000)

BIGMAP = 'ed_take_key' in SYM                             # core7d: big knob (turn value, tilt U/D cursor, L/R page, push close)
def tilt(e, key):
    e.w8(KEY_DOWN + key, [1]); e.w8(KEY_ARM + key, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    e.w8(KEY_DOWN + key, [0]); e.call(ENC_DISPATCH, limit=50_000_000)

def enc(e, k, d, n=1):
    if BIGMAP:
        for _ in range(n):
            if k == 0: tilt(e, 18 if d > 0 else 21)
            elif k == 1: ev(e, 0, d)                    # big-knob turn = event k0 [HW] 12-22
            elif k == 2:
                if e.r8(SYM['ed'] + 8)[0]: tilt(e, 6 if d > 0 else 9)
                else: e.w8(KEY_DOWN + 1, [0]); ev(e, 2, d)      # emulator boot leaves down[0..3] = 1: push not held
            else: click(e, 1)
        return
    if NEWMAP and k == 3:
        for _ in range(n): click(e)
        return
    ev(e, {0: 1, 1: 3, 2: 2}[k] if NEWMAP else k, d, n)

def bigknob_tests(B):
    """core7d: big knob inside the editor; its keys consumed while open; knobs 2-4 + knob-4 click left to stock."""
    e = SCR.setup(B); frames(e); feat(e, FEAT_ON); ed = SYM['ed']; e.w8(KEY_DOWN, [0, 0, 0, 0])   # emulator boot junk
    print('== core7d big knob: knob4 turn opens, TURN value, tilt U/D cursor, L/R page, PUSH closes; keys consumed')
    ev(e, 0, +1); check(e.r8(ed + 8)[0] == 0 and e.r8(0x20003680)[0] == 15, 'closed: big knob turn (k0) -> stock preset selector (page %d)' % e.r8(0x20003680)[0])
    e.w8(0x20003680, [0])
    ev(e, 2, +1); check(e.r8(ed + 8)[0] == 1, 'knob4 turn (k2) opens')
    tilt(e, 18); tilt(e, 18); check(e.r8(ed + 9)[0] == 2, 'tilt DOWN x2 -> cursor 2 (cur %d)' % e.r8(ed + 9)[0])
    tilt(e, 21); check(e.r8(ed + 9)[0] == 1, 'tilt UP -> cursor 1')
    tilt(e, 6); check(e.r8(ed + 12)[0] == 1 and e.r8(ed + 9)[0] == 0, 'tilt RIGHT -> next page, cursor reset')
    tilt(e, 9); check(e.r8(ed + 12)[0] == 0, 'tilt LEFT -> previous page')
    tilt(e, 9); check(e.r8(ed + 12)[0] == 3, 'tilt LEFT wraps to the last page (%d)' % e.r8(ed + 12)[0])
    tilt(e, 6)
    lv = e.r32(0x20003688); b132 = e.r8(lv + 132)[0]
    ev(e, 0, +1); check((e.r8(lv + 132)[0] ^ b132) == 0x10 and e.r8(0x20003680)[0] == 0, 'big knob turn (k0) changes the value, no preset selector (ROUTING %#x -> %#x, page %d)' % (b132, e.r8(lv + 132)[0], e.r8(0x20003680)[0]))
    ev(e, 0, -1)
    e.w8(ENC + 1, [2]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1 and e.r8(ENC + 1)[0] == 0 and e.r8(lv + 132)[0] == b132, 'small knob 1 (k1) goes to stock, editor value unchanged')
    for k in (18, 21, 9, 6):
        e.w8(KEY_DOWN + k, [1]); e.w8(KEY_ARM + k, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
        ok = e.r8(KEY_ARM + k)[0] == 0; e.w8(KEY_DOWN + k, [0]); e.call(ENC_DISPATCH, limit=50_000_000)
        check(ok, 'open: key %d pending press consumed (stock page-0 key handler never sees it)' % k)
    tilt(e, 9)                                             # back to CHAIN
    vol = e.r8(ENC + 3)[0]; e.w8(ENC + 3, [2]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1 and e.r8(ENC + 3)[0] == 0 and e.r8(lv + 132)[0] == b132, 'knob2 (k3) goes to stock (event consumed by stock, editor value unchanged)')
    e.w8(KEY_DOWN + 7, [1]); e.w8(KEY_ARM + 7, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1 and e.r8(KEY_ARM + 7)[0] == 1, 'knob4 click left to stock while open')
    e.w8(KEY_DOWN + 7, [0]); e.w8(KEY_ARM + 7, [0])
    e.w8(KEY_DOWN + 1, [1]); e.w8(KEY_ARM + 1, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1 and e.r8(KEY_ARM + 1)[0] == 0, 'push pressed: still open, pending press consumed')
    e.w8(KEY_DOWN + 1, [0]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 0 and e.r8(KEY_ARM + 1)[0] == 0, 'push released: closed, stock sees no pending press')
    e.w8(KEY_DOWN + 1, [1]); e.w8(KEY_ARM + 1, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(KEY_ARM + 1)[0] == 1, 'closed: push left to stock')
    ev(e, 2, +1); e.w8(KEY_DOWN + 1, [0]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1, 'push held while opening: its release does not close')
    click(e, 1); check(e.r8(ed + 8)[0] == 0, 'next push closes')
    n0 = e.r32(ed + 16)
    ev(e, 2, +1)
    for _ in range(6): frames(e, 1)
    check(e.r32(ed + 16) - n0 == 1, 'multi-frame: one editor paint over 6 frames (stock sync copies the other buffer; ndraw +%d)' % (e.r32(ed + 16) - n0))

def knob_tests(B):
    """core7c: physical knob map + knob-4 click exit (consumed: stock never sees the pending press)."""
    if BIGMAP: return bigknob_tests(B)
    e = SCR.setup(B); frames(e); feat(e, FEAT_ON); ed = SYM['ed']
    print('== core7c knobs: knob4 turn (k2) opens, k1 cursor, k3 value, k0/k2 page, knob4 click (key 7) closes')
    ev(e, 1, +1); check(e.r8(ed + 8)[0] == 0, 'closed: knob1 (k1) does not open')
    ev(e, 2, +1); check(e.r8(ed + 8)[0] == 1, 'knob4 turn (k2) opens')
    ev(e, 1, +1, 2); check(e.r8(ed + 9)[0] == 2, 'knob1 (k1) moves the cursor (cur %d)' % e.r8(ed + 9)[0])
    ev(e, 0, +1); check(e.r8(ed + 12)[0] == 1 and e.r8(ed + 9)[0] == 0, 'knob3 cw (k0) -> next page, cursor reset')
    ev(e, 2, -1); check(e.r8(ed + 12)[0] == 0, 'knob4 ccw (k2) -> previous page')
    ev(e, 0, -1); check(e.r8(ed + 12)[0] == 3, 'knob3 ccw wraps to the last page (%d)' % e.r8(ed + 12)[0])
    ev(e, 2, +1)
    lv = e.r32(0x20003688); b132 = e.r8(lv + 132)[0]
    ev(e, 3, +1); check((e.r8(lv + 132)[0] ^ b132) == 0x10, 'knob2 (k3) changes the value (ROUTING byte 132 %#x -> %#x)' % (b132, e.r8(lv + 132)[0]))
    ev(e, 3, -1)
    e.w8(KEY_DOWN + 7, [1]); e.w8(KEY_ARM + 7, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1 and e.r8(KEY_ARM + 7)[0] == 0, 'knob4 pressed: still open, pending press consumed')
    e.w8(KEY_DOWN + 7, [0]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 0 and e.r8(KEY_ARM + 7)[0] == 0, 'knob4 released: closed, stock sees no pending press')
    e.w8(KEY_DOWN + 7, [1]); e.w8(KEY_ARM + 7, [1]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(KEY_ARM + 7)[0] == 1, 'closed: knob4 click left to stock')
    ev(e, 2, +1); e.w8(KEY_DOWN + 7, [0]); e.call(ENC_DISPATCH, limit=50_000_000)
    check(e.r8(ed + 8)[0] == 1, 'knob4 held while opening: its release does not close')
    click(e); check(e.r8(ed + 8)[0] == 0, 'next click closes')
    n0 = e.r32(ed + 16)
    ev(e, 2, +1)
    for _ in range(6): frames(e, 1)
    check(e.r32(ed + 16) - n0 == 1, 'multi-frame: editor drawn once over 6 frames (ndraw +%d)' % (e.r32(ed + 16) - n0))

def page_tests(B):
    """core7 editor pages: F7 S/R row (CHAIN), STOMP+ (F2 modes/threshold/long lists, F5 per-scene copy-on-edit), EXP (F1)."""
    e = SCR.setup(B); frames(e)
    X.send(e, X.op5a(1, 10, [0x43, 0x03]))                # UI | EDIT | STOMP2 | EXP | SRMIX (9-bit form)
    ed = SYM['ed']; g18 = e.r32(0x20003688 + 0x18); ext = SYM['ext']; PLB = ext + 12
    pl = lambda s_: e.r8(PLB + s_ * 110, 110)
    e.w8(g18 + 0x36, [0])
    enc(e, 2, +1); frames(e)
    print('== CHAIN: S/R MODE row (F7) toggles payload 0x58 of the current scene')
    enc(e, 0, +1, 25 if 'xs' in SYM else 17);   # beta: EXTRA rows (17..24) skipped
    check(e.r8(ed + 9)[0] == 25, 'cursor on S/R MODE (cur %d)' % e.r8(ed + 9)[0])
    enc(e, 1, +1); frames(e); SCR.fb_png(e, OUT + 'm7_chain_sr.png')
    check(pl(0)[0x58] == 1, 'S/R MIX set (payload 0x58 = %d)' % pl(0)[0x58])
    print('== STOMP+ page (F2): DOWN momentary, long threshold 700 ms, DOWN-long list first item')
    enc(e, 2, +1); enc(e, 2, +1); check(e.r8(ed + 12)[0] == 2, 'page STOMP+ (page %d)' % e.r8(ed + 12)[0])
    enc(e, 1, +1)                                          # cur 0: DOWN mode
    enc(e, 0, +1, 2); enc(e, 1, +1)                        # cur 2: threshold 600 -> 700
    enc(e, 0, +1); enc(e, 1, +1)                           # cur 3: DOWN-long grid, first row item
    frames(e); SCR.fb_png(e, OUT + 'm7_stomp2.png')
    lv = e.r32(0x20003688); first = e.r8(lv + 94)[0]
    p0 = pl(0)
    check(p0[7] & 3 == 1 and p0[0x3c] == 70 and (p0[0x38] | p0[0x39] << 8) == 1 << first,
          'modes %#x, threshold %d (x10 ms), DOWN-long %#x (want item %d)' % (p0[7], p0[0x3c], p0[0x38] | p0[0x39] << 8, first))
    print('== F5: scene 2 has no own lists -> first edit copies scene 1 lists, then toggles; scene 1 unchanged')
    e.w8(g18 + 0x36, [1]); frames(e)
    enc(e, 0, -1, 3); enc(e, 1, +1)                        # cur 0: DOWN mode on scene index 1 (copy, then next mode: momentary -> tap+hold, 12-27)
    p1, p0b = pl(1), pl(0)
    check(p1[0x38:0x3d] == p0[0x38:0x3d] and p1[7] & 3 == 2 and p0b[7] & 3 == 1, 'scene 2 got the long lists %s, its DOWN mode stepped to tap+hold, scene 1 kept momentary' % p1[0x38:0x3d].hex())
    e.w8(g18 + 0x36, [0])
    print('== EXP page (F1): EXP1 target 1 = DLY P3 (scene byte 64), min 5, max 127')
    enc(e, 2, +1); check(e.r8(ed + 12)[0] == 3, 'page EXP')
    enc(e, 1, +1, 48)                                      # NONE, blend, A, B (0..3), then 42 params before DLY: DLY P3 = 4 + 42 + 2
    enc(e, 0, +1); enc(e, 1, +1, 5)                        # min +5
    frames(e); SCR.fb_png(e, OUT + 'm7_exp.png')
    check(pl(0)[0x40:0x44] == bytes([1, 64, 5, 127]), 'EXP1 entry %s' % pl(0)[0x40:0x44].hex())
    enc(e, 0, +1); enc(e, 0, +1); check(e.r8(ed + 9)[0] == 3, 'cursor skips min/max of empty entries (cur %d)' % e.r8(ed + 9)[0])
    enc(e, 2, +1); check(e.r8(ed + 12)[0] == 0, 'ENC3 wraps to CHAIN')
    enc(e, 3, +1); check(e.r8(ed + 8)[0] == 0, 'ENC4 closes')

def edit_tests(B, fs):
    e = SCR.setup(B); frames(e); feat(e, FEAT_ON)
    ed = SYM['ed']; lv = e.r32(0x20003688); sc = e.r8(e.r32(0x20003688 + 0x18) + 0x36)[0] & 3
    print('== editor: ENC3 opens it (page 0), screen drawn directly into both framebuffers')
    enc(e, 2, +1); frames(e)
    check(e.r8(ed + 8)[0] == 1, 'editor open after ENC3')
    SCR.fb_png(e, OUT + 'm7_editor.png')
    print('== ENC2 on ROUTING toggles scene byte 132 bit 4; ENC1 moves the cursor')
    enc(e, 1, +1); check(e.r8(lv + 132)[0] & 0x10 and e.r8(lv + 133)[0] == 0xff, 'routing ON (byte 132 = %#x), split/merge AUTO (133 = %#x)' % (e.r8(lv + 132)[0], e.r8(lv + 133)[0]))
    dpos = list(e.r8(lv + 94, 12)).index(7)            # chain position of DLY (lane fields = chain positions)
    enc(e, 0, +1, 5)                                   # cursor -> lane field of chain position 0
    enc(e, 0, +1, dpos); enc(e, 1, +1)                 # DLY on lane B
    check(e.r8(lv + 131)[0] == 0x80, 'lane B mask byte 131 = %#x (DLY)' % e.r8(lv + 131)[0])
    pl = SYM['ext'] + 12 + sc * 110
    if 'xs' not in SYM:                                # beta: no xslot -> EXTRA rows skipped by the cursor
        enc(e, 0, +1, 17 - (5 + dpos)); check(e.r8(ed + 9)[0] == 25, 'no xslot: cursor skips EXTRA rows (lane DLY -> S/R row 25, cur %d)' % e.r8(ed + 9)[0])
    else:
        print('== EXTRA 1: type DLY (params copied from the scene), model +2, anchor')
        enc(e, 0, +1, 17 - (5 + dpos))                     # lane field of DLY -> X1 type (field 17)
        check(e.r8(ed + 9)[0] == 17, 'cursor at X1 type (cur %d)' % e.r8(ed + 9)[0])
        enc(e, 1, +1); enc(e, 0, +1); enc(e, 1, +1, 2)
        x1 = e.r8(pl + 8, 13)
        check(x1[0] == 1 and x1[1] == 2 and x1[2] == 11 and x1[4:13] == e.r8(lv + 61, 9), 'X1 desc %s (params = scene 61..69)' % x1.hex())
        frames(e); SCR.fb_png(e, OUT + 'm7_editor_edited.png')
        print('== CPU budget refuses an extra: budget below chain + X2 -> X2 stays OFF, CPU LIMIT shown')
        e.w32(SYM['xs_budget'], 33000)
        enc(e, 0, +1, 3); enc(e, 1, +1)                    # X1 model -> X2 type (21), + -> DLY (refused)
        check(e.r8(pl + 0x20)[0] == 0 and e.r8(ed + 10)[0] == 1, 'X2 type %d, msg %d' % (e.r8(pl + 0x20)[0], e.r8(ed + 10)[0]))
        frames(e); SCR.fb_png(e, OUT + 'm7_editor_limit.png')
        e.w32(SYM['xs_budget'], 0)
        print('== revert everything, ENC4 closes -> stock page pixels again')
        enc(e, 0, -1, 4); enc(e, 1, -1)                    # X1 type: DLY -> OFF
    e.w8(lv + 131, [0]); e.w8(lv + 132, [0]); e.w8(lv + 133, [0])
    for k in range(3): e.w8(pl + k * 2, [0, 0])
    q = 520 * 0x3c0 + 22 * 2; f0 = frames(e, 2)                 # STALE chip (x 512..568 since the 4-tab header)
    st0 = e.r8(SYM['ext'] + 8 + sc)[0]; e.w8(SYM['ext'] + 8 + sc, [2]); f1 = frames(e, 2)
    check(f1[q:q + 2] != f0[q:q + 2], 'editor: STALE chip in the header')
    e.w8(SYM['ext'] + 8 + sc, [st0]); frames(e, 2)
    enc(e, 3, +1); check(e.r8(ed + 8)[0] == 0, 'editor closed after ENC4')
    fp = frames(e, 3)
    check(fp == fs, 'framebuffers = stock (%d differing bytes)' % sum(a != b for a, b in zip(fp, fs)))

if __name__ == '__main__':
    print('== stock image vs patched image, nothing active: identical framebuffers')
    es = SCR.setup(None); fs = frames(es)
    import re as _re
    _cf = open(P + 'CFLAGS.txt').read() if os.path.exists(P + 'CFLAGS.txt') else ''
    _m = _re.search(r'-DFEAT_DEFAULT=(0x[0-9a-fA-F]+|\d+)u?', _cf); FDEF = int(_m.group(1), 0) if _m else 0
    e = SCR.setup(B); fp = frames(e)
    if 'g_feat' in SYM and FDEF:                       # beta: built-in default flags when nothing is saved
        g = e.r32(SYM['g_feat']); check(g == FDEF & 0x3fff, 'power-on, nothing saved: built-in default flags %#x (expect %#x)' % (g, FDEF))
        X.send(e, X.op5a(1, 10, [0, 0])); fp = frames(e, 3)      # all off = stock (both buffers repainted)
    check(fs == fp, 'framebuffers identical (2 frames, both buffers)')
    if 'g_feat' in SYM:
        print('== USB flags OFF (power-on): stomp + routing + extras + ENC3 -> still stock pixels, editor stays closed')
        ef2 = SCR.setup(B); frames(ef2); X.send(ef2, X.op5a(1, 10, [0, 0])); frames(ef2); ef2.w32(SYM['stomp'], 0x53544d50); ef2.w8(SYM['stomp'] + 4, [1])
        ff2 = frames(ef2, 3); check(ff2 == fs, 'flags off + stomp active -> stock pixels (%d differing bytes)' % sum(a != b for a, b in zip(ff2, fs)))
        if 'ed' in SYM:
            enc(ef2, 2, +1); check(ef2.r8(SYM['ed'] + 8)[0] == 0, 'flags off: ENC3 does not open the editor')
        lk = (1 | 16 if 'hk_render0' in SYM else 0) | (2 | 16 if 'hk_enc0' in SYM else 0) | (4 | 32 if 'xslot_prepare' in SYM else 0) | (8 if 'ui_home_prepare' in SYM else 0)
        r = feat(ef2, 0x7f); check(r[0] == 0 and r[1] & 0x3f == lk & 0x3f, 'sub 10 read: flags %s linked %s (expect linked %s)' % (r + (lk & 0x3f,)))
        if len(X.last_reply(ef2)[2]) > 4:                  # core7 protocol: 9 flags, 2 data bytes -> bits beyond FEAT_ALL
            X.send(ef2, X.op5a(1, 10, [0, 0x7f])); check(X.last_reply(ef2)[2][0] == 0x7f, 'sub 10 rejects unknown bits (hi 0x7f)')
        else:
            r = feat(ef2, 0x40); check(X.last_reply(ef2)[2][0] == 0x7f, 'sub 10 rejects unknown bits (0x40)')
        print('== XIP guard: corrupt XIP image (CRC mismatch) + flags on -> stock pixels, no jump into XIP')
        eg = SCR.setup(B); frames(eg); xa = 0x60540000 + 0x100; eg.w8(xa, [eg.r8(xa)[0] ^ 0xff])
        eg.w8(SYM['xip_state'], [0]) if 'xip_state' in SYM else None
        feat(eg, FEAT_ON); eg.w32(SYM['stomp'], 0x53544d50); eg.w8(SYM['stomp'] + 4, [1]); fg = frames(eg, 3)
        check(fg == fs and eg.r8(SYM['xip_state'])[0] == 2, 'guard -> stock (%d differing bytes, xip_state %d)' % (
            sum(a != b for a, b in zip(fg, fs)), eg.r8(SYM['xip_state'])[0]))
    feat(e, FEAT_ON); frames(e)
    check(frames(e) == fs, 'flags on, nothing active -> still stock pixels')
    print('== stomp + routing + extras (X2 refused by the budget): overlay line')
    set_state(e, stomp=1, route=1, xs=(1, 2, 45000)); frames(e)
    t = text_of(e); SCR.fb_png(e, OUT + 'm7_overlay.png')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/fwpatch'); import gen_tables as GT; pct = 45000 * 100 // GT.BUDGET   # % depends on the weight table's budget
    check(t == ('STOMP A|B +DLY +RVB! %d%%CPU' % pct if 'xs' in SYM else 'STOMP A|B'), 'overlay text %r' % t)
    print('== chain row lanes: lane B = DLY+RVB drawn, then routing off -> stock pixels again')
    e2 = SCR.setup(B); feat(e2, FEAT_ON); f0 = frames(e2); lv2 = e2.r32(0x20003688)
    e2.w8(lv2 + 131, [0x80]); e2.w8(lv2 + 132, [0x11]); e2.w8(lv2 + 133, [0xff]); f1 = frames(e2)
    px = lambda fb, x, y: fb[x * 0x3c0 + y * 2:x * 0x3c0 + y * 2 + 2]
    pos = list(e2.r8(lv2 + 94, 12)).index(7)
    check(f1 != f0 and px(f1, 3 + 67 * pos + 20, 379) != px(f0, 3 + 67 * pos + 20, 379), 'pink bar above DLY drawn (pos %d)' % pos)
    e2.w8(lv2 + 132, [0x00]); e2.w8(lv2 + 131, [0]); f2 = frames(e2)
    row = lambda fb: b''.join(fb[b * 0xbb800 + x * 0x3c0 + 340 * 2:b * 0xbb800 + x * 0x3c0 + 480 * 2] for b in (0, 1) for x in range(800))
    nd = sum(a != b for a, b in zip(row(f2), row(f0)))      # chain row y 340..479 (the star at y~205 = stock edit marker)
    check(nd == 0, 'routing off -> chain row pixels == before on both buffers (%d differing bytes)' % nd)
    print('== extra slot shown as a real block on the chain row: DLY icon after RVB, row re-spaced; removed -> stock')
    e3 = SCR.setup(B); feat(e3, FEAT_ON); g0 = frames(e3); lv3 = e3.r32(0x20003688); sc3 = e3.r8(e3.r32(0x20003688 + 0x18) + 0x36)[0] & 3
    ext3 = SYM['ext']; e3.w8(ext3 + 8 + sc3, [1]); px3 = ext3 + 12 + sc3 * 110
    e3.w8(px3 + 8, [1, 2, 8, 0]); frames(e3)
    els = {k: (x, y, i) for k, x, y, t, i, w, h in SCR.elements(e3)}
    rpos = list(e3.r8(lv3 + 94, 12)).index(8)
    if 'xs' not in SYM:                                    # beta (no xslot): extra descriptors in the payload stay invisible
        g1 = frames(e3); nd = sum(a != b for a, b in zip(g1, g0)); check(79 not in els and nd == 0, 'no xslot linked: extra in payload not shown (slot 79 %s, %d differing bytes)' % (els.get(79), nd))
    else:
        check(els[79][2] == 849 and els[79][1] == 388 and els[79][0] > els[17 + rpos][0], 'slot 79 = DLY icon (on) at x %d after RVB x %d' % (els[79][0], els[17 + rpos][0]))
        check(els[28][0] + 56 <= 800 and els[17][0] == 3, 'row fits: first x %d, last x %d' % (els[17][0], els[28][0]))
        e3.w8(px3 + 9, [0x42]); frames(e3); check({k: i for k, x, y, t, i, w, h in SCR.elements(e3)}[79] == 848, 'extra off -> off icon 848')
        for ty, ico in ((3, 850), (4, 860)):                     # F6: EFX / MOD extras use the stock EFX / MOD icons (table 0x28e70)
            e3.w8(px3 + 8, [ty, 3, 8, 0]); frames(e3)
            check({k: i for k, x, y, t, i, w, h in SCR.elements(e3)}[79] == ico + 1, 'extra type %d -> stock icon %d (on)' % (ty, ico + 1))
        e3.w8(px3 + 8, [0, 0, 0, 0]); g2 = frames(e3)
        row = lambda fb: b''.join(fb[b * 0xbb800 + x * 0x3c0 + 340 * 2:b * 0xbb800 + x * 0x3c0 + 480 * 2] for b in (0, 1) for x in range(800))
        nd = sum(a != b for a, b in zip(row(g2), row(g0)))
        check(nd == 0, 'extra removed -> chain row pixels == stock (%d differing bytes)' % nd)
    print('== stale extension warning')
    sc = e.r8(e.r32(0x20003688 + 0x18) + 0x36)[0] & 3; e.w8(SYM['ext'] + 8 + sc, [2]); frames(e)
    check(text_of(e).startswith('EXT? STOMP'), 'line starts with EXT?: %r' % text_of(e))
    e.w8(SYM['ext'] + 8 + sc, [0])                     # stale state off again
    print('== everything off again -> stock pixels on both buffers')
    set_state(e, stomp=0, route=0, xs=(0, 0, 0)); fp2 = frames(e, 3)
    check(fp2 == fs, 'framebuffers back to stock (%d differing bytes)' % sum(a != b for a, b in zip(fp2, fs)))
    if 'g_feat' in SYM:
        print('== flags on (stomp shown) -> flags off -> stock pixels again')
        set_state(e, stomp=1); fx = frames(e); feat(e, 0); fo = frames(e, 3)
        check(fx != fs and fo == fs, 'overlay gone after flags off (%d differing bytes)' % sum(a != b for a, b in zip(fo, fs)))
        print('== THEME + HOME flags: themed main page drawn; off again -> stock pixels')
        feat(e, FEAT_ON | 0x18); fh = frames(e, 3); SCR.fb_png(e, OUT + 'm7_home_flag.png')
        nd = sum(a != b for a, b in zip(fh, fs)); check(nd > 100000, 'home page differs from stock (%d bytes)' % nd)
        sc = e.r8(e.r32(0x20003688 + 0x18) + 0x36)[0] & 3; ofs = lambda fb, x, y: x * 0x3c0 + y * 2
        st0 = e.r8(SYM['ext'] + 8 + sc)[0]; e.w8(SYM['ext'] + 8 + sc, [2]); fst = frames(e, 3); SCR.fb_png(e, OUT + 'm7_home_stale.png')
        check(fst[ofs(0, 210, 29):ofs(0, 210, 29) + 2] != fh[ofs(0, 210, 29):ofs(0, 210, 29) + 2], 'STALE -> warning chip on the themed page')
        e.w8(SYM['ext'] + 8 + sc, [st0]); fh2 = frames(e, 3); check(fh2 == fh, 'not stale -> chip gone (page == before)')
        feat(e, 0); fo2 = frames(e, 3)
        check(fo2 == fs, 'home off -> stock pixels (%d differing bytes)' % sum(a != b for a, b in zip(fo2, fs)))
    if 'g_block_model' in SYM:
        print('== model names = the firmware display lists (SDRAM 0x80186450 / 0x80186828) for every listed model')
        exp = [l.rstrip('\n').split('\t') for l in open(_REPO + '/work/fw_1.0.5/block_models.tsv')]
        bid = {'WAH': 0, 'EFX': 2, 'AMP': 3, 'MOD': 6, 'DLY': 7, 'RVB': 8}; bad = []
        for blk, _, k, name, _ in exp:
            p_ = e.call(SYM['g_block_model'] & ~1, bid[blk], int(k)); got = e.r8(p_, 10).split(b'\0')[0].decode() if p_ else None
            if got != name: bad.append((blk, k, name, got))
        p_ = e.call(SYM['g_block_model'] & ~1, 1, 3)
        check(not bad and p_ == 0, '%d names match, CMP (no list) -> none; mismatches %s' % (len(exp), bad[:3]))
    if 'ed' in SYM:
        edit_tests(B, fs)
    if 'ed' in SYM and NEWMAP:
        knob_tests(B)
    if 'ed' in SYM and 'srmix' in open(_REPO + '/work/fw_patched/%s/DIFF.txt' % B).readline() and 'NPAGES' in open(_REPO + '/tools/fwpatch/ui_edit.c').read():
        page_tests(B)
    print('ui tests: %s' % ('ALL OK' if not fails else '%d FAILED' % fails)); sys.exit(1 if fails else 0)
