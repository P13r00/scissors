#!/usr/bin/python3
"""Data packs for the flash gap (stream 0x4d0000.., flash 0x60510000; notes/ui_map.md "Font space"). System python3 (PIL).
  fw_fontgen.py marker  -> work/fw_patched/data/marker.bin   header + 3 test blocks (start / middle / end of the gap)
  fw_fontgen.py fonts   -> work/fw_patched/data/fonts.bin    header + font directory + glyphs (Red Wedge theme fonts)
Pack layout (all little endian, offsets relative to the pack start = stream 0x4d0000):
  +0  'MG3XDATA'  +8 u32 version 1  +12 u32 length  +16 u32 crc32(pack[32:length])  +20 u32 n_fonts  +24 u32 kind (1 marker, 2 fonts)
  +28 u32 0       +32 font directory n x 16 B {u32 table_off, u32 image_base_off, u16 first_char, u16 count, u16 height, u16 space_adv}
  table: count x 12 B {u32 0, u32 advance, u32 image offset rel. image_base} (= stock bank C entry layout)
  image: stock RLE format {u16 mode=4, u16 n_inner=height, u16 n_outer=width, u16 n_pal=16, u32 n_words} + 16 grey RGB565
         + words (idx | (run-1) << 4), column-major (x outer, y inner) -> drawn by ui_gfx.c glyph() with tint.
Marker test blocks: 4 KiB of xorshift32 bytes (seed = block stream offset) at stream 0x4f0000, 0x528000, 0x57f000; their crc32
is in the header area +0x100.. so dev.py can verify after flashing (op 0x5A PEEK)."""
import sys, struct, zlib
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
from PIL import Image, ImageDraw, ImageFont
OUT = _REPO + '/work/fw_patched/data/'
F = _os.environ.get('SCISSORS_FONTS', _os.path.expanduser('~/Documents/red_wedge_theme/fonts/'))
BASE = 0x4d0000
MARK_BLOCKS = (0x4f0000, 0x528000, 0x57f000)
FONTS = [  # (file, px, chars)   order = font index 0..3 used by ui_gfx.c (FONT_BIG, FONT_NUM, FONT_VAL, FONT_LAB)
    (F + 'BebasNeue/BebasNeue_Regular.ttf', 110, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-+/&'.!?#()"),
    (F + 'BebasNeue/BebasNeue_Regular.ttf', 64, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-+/|%.:"),
    (F + 'BebasNeue/BebasNeue_Regular.ttf', 40, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-+/|%.:"),
    (F + 'Barlow/BarlowCondensed-SemiBold.ttf', 22, ''.join(chr(c) for c in range(33, 127))),
]


def xorshift(seed, n):
    x = seed or 1; out = bytearray()
    while len(out) < n:
        x ^= (x << 13) & 0xffffffff; x ^= x >> 17; x ^= (x << 5) & 0xffffffff; out += struct.pack('<I', x)
    return bytes(out[:n])


def header(body, n_fonts, kind):
    return b'MG3XDATA' + struct.pack('<IIIIII', 1, 32 + len(body), zlib.crc32(body), n_fonts, kind, 0) + body


def glyph(font, ch, h, asc):
    adv = int(round(font.getlength(ch)))
    l, t, r, b = font.getbbox(ch)
    w = max(1, max(adv, r))
    im = Image.new('L', (w, h), 0); ImageDraw.Draw(im).text((0, asc), ch, font=font, fill=255, anchor='ls')
    px = im.load(); words = []; prev = None; run = 0
    for x in range(w):
        for y in range(h):
            v = px[x, y] >> 4
            if v == prev and run < 4096: run += 1
            else:
                if prev is not None: words.append(prev | (run - 1) << 4)
                prev, run = v, 1
    words.append(prev | (run - 1) << 4)
    pal = [((g * 31 // 15) << 11) | ((g * 63 // 15) << 5) | (g * 31 // 15) for g in range(16)]
    img = struct.pack('<HHHHI', 4, h, w, 16, len(words)) + struct.pack('<16H', *pal) + struct.pack('<%dH' % len(words), *words)
    return adv, img


def fonts_pack():
    dir_, blobs = [], b''
    body_off = 32 + 16 * len(FONTS)
    for fp, px, chars in FONTS:
        f = ImageFont.truetype(fp, px); asc, desc = f.getmetrics(); h = asc + desc
        first, last = ord(min(chars)), ord(max(chars)); count = last - first + 1
        tab = bytearray(12 * count); images = b''
        for c in range(first, last + 1):
            ch = chr(c)
            if ch not in chars: continue
            adv, img = glyph(f, ch, h, asc)
            struct.pack_into('<III', tab, 12 * (c - first), 0, adv, len(images))
            images += img + b'\0' * (-len(img) % 4)
        tab_off = body_off + len(blobs); blobs += bytes(tab)
        img_off = body_off + len(blobs); blobs += images
        dir_.append(struct.pack('<IIHHHH', tab_off, img_off, first, count, h, int(round(f.getlength(' ')))))
    body = b''.join(dir_) + blobs
    return header(body, len(FONTS), 2)


def marker_pack():
    crcs = b''.join(struct.pack('<II', o, zlib.crc32(xorshift(o, 4096))) for o in MARK_BLOCKS)
    return header(crcs, 0, 1)


if __name__ == '__main__':
    import os; os.makedirs(OUT, exist_ok=True)
    if sys.argv[1:2] == ['marker']:
        p = marker_pack(); open(OUT + 'marker.bin', 'wb').write(p)
        for o in MARK_BLOCKS: open(OUT + 'marker_%x.bin' % o, 'wb').write(xorshift(o, 4096))
        print('marker pack %d B + %d test blocks' % (len(p), len(MARK_BLOCKS)))
    elif sys.argv[1:2] == ['fonts']:
        p = fonts_pack(); open(OUT + 'fonts.bin', 'wb').write(p)
        print('font pack %d B (%.1f KB), crc %08x' % (len(p), len(p) / 1024, zlib.crc32(p[32:])))
    else: sys.exit(__doc__)
