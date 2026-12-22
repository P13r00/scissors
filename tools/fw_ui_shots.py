#!/usr/bin/env python3
"""M7 review screenshots (emulated, real firmware draw code + blob): stock play page, play page with lanes on the chain row,
editor CHAIN and BUTTONS pages in a filled-in realistic state. Usage: fw_ui_shots.py [build=uirev] -> work/p9/ui/review_*.png"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
B = sys.argv[1] if len(sys.argv) > 1 else 'uirev'
sys.argv = [sys.argv[0], B]
import fw_ui_tests as U
SCR, SYM, OUT = U.SCR, U.SYM, U.OUT

def filled(e):
    lv = e.r32(0x20003688); sc = e.r8(e.r32(0x20003688 + 0x18) + 0x36)[0] & 3
    # routing on, lane B = DLY + RVB (ids 7, 8), split before AMP(3), merge after RVB(8), A -6 dB, B -3 dB
    e.w8(lv + 131, [0x80]); e.w8(lv + 132, [0x10 | 0x01]); e.w8(lv + 133, [0x83]); e.w8(lv + 135, [0x36])
    for b in (6, 7, 8): e.w8(lv + b, [e.r8(lv + b)[0] & ~0x40 & 0xff])     # MOD/DLY/RVB on
    e.w8(lv + 122, [8]); e.w8(lv + 123, [13]); e.w8(lv + 124, [14])          # CTRL = DLY, EXT A/B = scene up/down
    e.w8(lv + 125, [0x01]); e.w8(lv + 126, [0x15])                          # EXP1 = WAH param 1, EXP2 = DLY param 2
    e.call(SYM['xslot_set_budget'], 200000)                                 # preview: no refusal
    ext = SYM['ext']
    for s in range(3): e.w8(ext + 8 + s, [1])
    m = lambda *ids: sum(1 << i for i in ids)
    st = m(7, 12).to_bytes(2, 'little') + m(6, 8).to_bytes(2, 'little') + m(3).to_bytes(2, 'little') + bytes([1, 0])
    e.w8(ext + 12 + 0 * 110, st)
    x1 = bytes([1, 4, 8, 0]) + e.r8(lv + 61, 9)                             # EXTRA 1 = TAPEECHO after RVB (lane B)
    e.w8(ext + 12 + sc * 110 + 0x08, x1)
    x2 = bytes([2, 3, 2, 0]) + e.r8(lv + 70, 5)                             # EXTRA 2 = PLATE after EFX (lane A)
    e.w8(ext + 12 + sc * 110 + 0x20, x2)
    return e

if __name__ == '__main__':
    es = SCR.setup(None); U.frames(es); SCR.fb_png(es, OUT + 'review_stock_play.png')
    e = filled(SCR.setup(B)); U.frames(e); SCR.fb_png(e, OUT + 'review_play_lanes.png')
    U.enc(e, 2, +1); U.frames(e); SCR.fb_png(e, OUT + 'review_chain.png')
    U.enc(e, 0, +1, 5 + 9); U.frames(e); SCR.fb_png(e, OUT + 'review_chain_cursor.png')
    U.enc(e, 2, +1); U.frames(e); SCR.fb_png(e, OUT + 'review_buttons.png')
    U.enc(e, 0, +1, 7 + 14 + 9); U.frames(e); SCR.fb_png(e, OUT + 'review_buttons_cursor.png')
    print('ok')
