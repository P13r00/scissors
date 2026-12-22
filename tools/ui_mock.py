#!/usr/bin/python3
"""Main-page theme MOCKUPS (not firmware renders): Red Wedge palette (~/Documents/red_wedge_theme) on an 800x480 MG-30
screen. Fonts: Bebas Neue / Barlow Condensed from the theme (would need embedding in flash), or the unit's own stock font
glyphs decoded from the firmware image bank C (variant D = drawable with today's patch code).
Data = the review state of fw_ui_shots.py (preset 01A, scene 1, lanes, two extras). Run with system python3 (PIL).
Usage: ui_mock.py -> work/p9/ui/theme_*.png"""
import sys, os
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image, ImageDraw, ImageFont
from fw_images import Bank
OUT = _REPO + '/work/p9/ui/'
F = _os.environ.get('SCISSORS_FONTS', _os.path.expanduser('~/Documents/red_wedge_theme/fonts/'))
BEBAS = F + 'BebasNeue/BebasNeue_Regular.ttf'
BARLOW = F + 'Barlow/BarlowCondensed-SemiBold.ttf'
INK, PANEL, BTN, CREAM, CREAM2, GREY, RED, RED2 = (14, 15, 13), (25, 26, 23), (48, 48, 44), (244, 241, 225), (225, 223, 208), \
    (147, 145, 135), (210, 42, 30), (247, 54, 39)

# state (same as the round-3 review shots)
PRESET, NAME, SCENE, BPM, CTRL, EXP = '01A', 'CT-RECTOBEAST', 1, 98, 'DLY', 'WAH'
ITEMS = [('GATE', 1, 0, 0), ('WAH', 0, 0, 0), ('CMP', 0, 0, 0), ('EFX', 1, 0, 0), ('RVB2', 1, 0, 1), ('AMP', 1, 0, 0),
         ('IR', 1, 0, 0), ('EQ', 1, 0, 0), ('S/R', 0, 0, 0), ('MOD', 1, 0, 0), ('DLY', 1, 1, 0), ('RVB', 1, 1, 0),
         ('DLY2', 1, 1, 1), ('VOL', 1, 0, 0)]                      # label, on, lane B, extra
SPLIT, MERGE = 5, 12                                               # lane B leaves before item 5 (AMP), rejoins after 12

_stock = {}
def stock_text(img, xy, s, size, col, bg):
    """unit font glyphs (bank C), tinted like ui_gfx.c g_text()"""
    base = {21: 744, 28: 554, 38: 459, 47: 649, 48: 364}[size]
    C = _stock.setdefault('C', Bank('C'))
    x, y = xy; px = img.load()
    for ch in s:
        if ch != ' ':
            r = C.image(ord(ch) + base)
            if r:
                w, h, p = r
                vals = [v for col_ in p for v in col_ if v is not None]
                def br(c): return max((c >> 11) * 2, (c >> 5) & 63, (c & 31) * 2)
                peak = max([br(v) for v in vals] + [1]); b0 = br(p[0][0] or 0)   # glyph box colour = corner pixel
                for i in range(w):
                    for j in range(h):
                        a = max(0.0, (br(p[i][j] or 0) - b0) / max(1, peak - b0))
                        if a > 0 and 0 <= x + i < 800 and 0 <= y + j < 480:
                            px[x + i, y + j] = tuple(int(bg[k] + (col[k] - bg[k]) * a) for k in range(3))
        x += (C.image(ord(ch) + base)[0] if ch != ' ' else size // 3) + 2
    return x

def font(name, size): return ImageFont.truetype(name, size)

def page(theme):
    dark = theme != 'B'
    bg, fg, sub, chip_off, chip_off_fg = (INK, CREAM, GREY, BTN, GREY) if dark else (CREAM, INK, (110, 108, 100), CREAM2, (120, 118, 110))
    on_fill, on_fg = (CREAM, INK) if dark else (INK, CREAM)
    img = Image.new('RGB', (800, 480), bg); d = ImageDraw.Draw(img)
    stock = theme == 'D'
    def T(xy, s, f, size, col, anchor='la', bgc=None):
        if stock:
            sz = min((21, 28, 38, 47, 48), key=lambda v: abs(v - size * 0.62))
            if anchor == 'mm': sz = 21
            x, y = xy
            w = stock_text(Image.new('RGB', (800, 480)), (0, 0), s, sz, col, bg)
            if anchor[0] == 'r': x -= w
            if anchor[0] == 'm': x -= w / 2
            if anchor[1] == 'm': y -= sz / 2
            return stock_text(img, (int(x), int(y)), s, sz, col, bgc or bg)
        d.text(xy, s, font=font(f, size), fill=col, anchor=anchor)
    # --- header: preset number (small, red) + name (big) ---
    if theme == 'C':
        d.polygon([(0, 0), (300, 0), (250, 86), (0, 86)], fill=RED)        # red wedge band
        T((22, 6), PRESET, BEBAS, 84, CREAM, bgc=RED)
        T((330, 18), 'SCENE ' + str(SCENE) + '   ·   ' + str(BPM) + ' BPM', BARLOW, 34, sub)
        T((22, 96), NAME, BEBAS, 118, fg)
    else:
        T((24, 14), PRESET, BEBAS, 64, RED)
        d.rectangle([24, 84, 84, 89], fill=RED)
        T((22, 96), NAME, BEBAS, 118, fg)
    # --- right column: BPM / CTRL / EXP ---
    if theme != 'C':
        T((776, 14), 'BPM', BARLOW, 24, sub, 'ra')
        T((776, 34), str(BPM), BEBAS, 58, fg, 'ra')
    # --- info line: CTRL / EXP / status ---
    y = 222
    x = 24
    for lab, val, col in (('CTRL', CTRL, fg), ('EXP', EXP, fg), ('ROUTING', 'A | B', RED), ('STOMP', 'ON', RED)):
        T((x, y), lab, BARLOW, 22, sub); T((x, y + 20), val, BEBAS, 40, col); x += 122
    # --- scenes: parallelogram tabs, active = red ---
    for i in range(3):
        x0 = 520 + i * 90; act = i + 1 == SCENE
        poly = [(x0 + 14, 222), (x0 + 84, 222), (x0 + 70, 280), (x0, 280)]
        d.polygon(poly, fill=RED if act else None, outline=None if act else chip_off)
        if not act: d.line(poly + [poly[0]], fill=chip_off, width=3)
        T((x0 + 42, 230), str(i + 1), BEBAS, 52, CREAM if act else sub, 'ma')
    d.rectangle([24, 300, 776, 301], fill=chip_off)
    # --- chain row: flat chips, lane B in red ---
    n = len(ITEMS); w = 50; xs = [10 + k * (780 - w) / (n - 1) for k in range(n)]
    ya, yb, h = 410, 330, 46
    d.rectangle([0, ya + h // 2 - 1, 800, ya + h // 2 + 1], fill=sub)
    x0, x1 = xs[SPLIT] - 6, xs[MERGE] + w + 4
    d.rectangle([x0, yb + h // 2 - 2, x1, yb + h // 2 + 2], fill=RED)
    d.rectangle([x0 - 2, yb + h // 2 - 2, x0 + 2, ya + h // 2], fill=RED)
    d.rectangle([x1 - 2, yb + h // 2 - 2, x1 + 2, ya + h // 2], fill=RED)
    for k, (lab, on, lb, ex) in enumerate(ITEMS):
        x = xs[k]; y = yb if lb else ya
        d.rectangle([x, y, x + w, y + h], fill=on_fill if on else chip_off)
        cbg = on_fill if on else chip_off
        if ex: d.polygon([(x + w - 16, y), (x + w, y), (x + w, y + 16)], fill=RED)      # extra slot: red corner wedge
        T((x + w / 2, y + h / 2 + 1), lab, BARLOW, 22 if len(lab) < 4 else 19, on_fg if on else chip_off_fg, 'mm', bgc=cbg)
    return img

if __name__ == '__main__':
    for t in 'ABCD':
        page(t).save(OUT + 'theme_%s.png' % t)
    print('ok')
