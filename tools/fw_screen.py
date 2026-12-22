#!/usr/bin/env python3
"""[EMULATED] UI screenshots: run a page draw function in the emulator (stock or patched image) and save the framebuffer
(800x480 RGB565 at 0x80000000 + buf*0xbb800, column-major x*0x3c0 + y*2) as PNG, plus the element list.
Usage: fw_screen.py <page 0..6> [out.png] [build]"""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from fw_images import write_png, rgb
PAGES = 0x2760c
ELEM = 0x20013488


def setup(build=None):
    sys.argv[1:] = [build or 'ext']
    import fw_ext_tests as X
    if build:
        P = _REPO + '/work/fw_patched/%s/' % build
        os.environ['MG30_T4_IMAGE'] = P + 'master_t4_code.bin'; os.environ['MG30_T4_STREAM'] = P + 'stream_t4.bin'
    else:
        os.environ['MG30_T4_IMAGE'] = _REPO + '/work/fw_1.0.5/master_t4_code.bin'
        os.environ['MG30_T4_STREAM'] = _REPO + '/work/fw_1.0.5/unpacked/stream_t4.bin'
    e = X.setup(); fill_tables(e); return e


def fill_tables(e):
    """ASSUMPTION (boot loader of these tables not located): SDRAM image tables = copies of the flash bank headers,
    counts = last valid id. A: u32 offsets -> 0x801b8bc0, count 0x20014a00; B -> 0x801b6000, 0x20014a04;
    C: 12-B entries -> 0x801b0000, 0x20014a08."""
    import fw_images as FI
    for name, tab, cnt, ent in (('A', 0x801b8bc0, 0x20014a00, 4), ('B', 0x801b6000, 0x20014a04, 4), ('C', 0x801b0000, 0x20014a08, 12)):
        b = FI.Bank(name); o = b.base - FI.FLASH
        e.w8(tab, FI.stream()[o:o + ent * len(b.offs)]); e.w32(cnt, len(b.offs) - 1)


def fb_png(e, path, buf=None):
    if buf is None: buf = e.r32(0x20014708 + 0) if False else None
    best = None
    for b in (0, 1):
        raw = e.r8(0x80000000 + b * 0xbb800, 0xbb800)
        nz = sum(1 for i in range(0, len(raw), 997) if raw[i])
        if best is None or nz > best[0]: best = (nz, b, raw)
    _, b, raw = best
    px = struct.unpack('<%dH' % (800 * 480), raw)
    rows = [[rgb(px[x * 480 + y]) for x in range(800)] for y in range(480)]
    write_png(path, 800, 480, rows)
    return b


def elements(e, n=128):
    out = []
    for k in range(n):
        x, y, t, i, w, h = struct.unpack('<6H', e.r8(ELEM + 12 * k, 12))
        if x != 0xffff: out.append((k, x, y, t, i, w, h))
    return out


if __name__ == '__main__':
    A = sys.argv[1:]; pg = int(A[0]); out = A[1] if len(A) > 1 else _REPO + '/work/p9/ui/page%d.png' % pg
    e = setup(A[2] if len(A) > 2 else None)
    fn = struct.unpack_from('<I', open(os.environ.get('MG30_T4_IMAGE', _REPO + '/work/fw_1.0.5/master_t4_code.bin'), 'rb').read(), PAGES + 16 * pg + 12)[0]
    e.call(fn & ~1, limit=200_000_000)
    b = fb_png(e, out)
    els = elements(e)
    print('page %d draw %#x: framebuffer %d -> %s, %d elements' % (pg, fn, b, out, len(els)))
    for el in els[:200]: print('  slot %3d x %3d y %3d type %d id %5d w %d h %d' % el)
