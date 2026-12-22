#!/usr/bin/env python3
"""[STATIC] UI image banks of the master firmware (renderer FUN_103b6, decoders FUN_10028 / FUN_10138).
Element types: 0 -> bank A (flash 0x60d40000, u32 offset table), 1 -> bank B (0x605c0000, u32 offsets, palette colour
0xF8FF = transparent), 4 -> bank C (0x604c0000, 12-B entries {?, ?, offset}), 3 = filled rect (w, h, colour), 5 = full
screen raw. Image: header {u16 mode, u16 n_inner, u16 n_outer, u16 n_pal, u32 n_words} + palette (n_pal u16 RGB565) +
data. mode 0 = raw RGB565; mode m > 0 = RLE words: palette index = v & ((1 << m) - 1), run = (v >> m) + 1.
Framebuffer: 800x480 RGB565, address = base + x*0x3c0 + y*2 (x 0..799 outer, y 0..479 inner); an image's inner
dimension runs along screen y, outer along x.
Usage: fw_images.py export [outdir]     -> index.tsv + contact sheets bank_{A,B,C}_*.png
       (as a module) Bank(name).image(id) -> (w_x, h_y, pixels[x][y] RGB565 or None = transparent)"""
import sys, os, struct, zlib
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
STREAM = _REPO + '/work/fw_1.0.5/unpacked/stream_t4.bin'
FLASH = 0x60040000
BANKS = {'A': (0x60d40000, 'u32', False), 'B': (0x605c0000, 'u32', True), 'C': (0x604c0000, 'c12', False)}
TYPE_BANK = {0: 'A', 1: 'B', 4: 'C'}
_S = None


def stream():
    global _S
    if _S is None: _S = open(os.environ.get('MG30_T4_STREAM', STREAM), 'rb').read()
    return _S


class Bank:
    def __init__(self, name):
        self.name = name; self.base, self.kind, self.transp = BANKS[name]
        S = stream(); o = self.base - FLASH; self.offs = []
        if self.kind == 'u32':
            first = struct.unpack_from('<I', S, o)[0]
            for i in range(first // 4):
                v = struct.unpack_from('<I', S, o + 4 * i)[0]
                if v < first or v >= 0x1000000: break
                self.offs.append(v)
        else:
            first = struct.unpack_from('<I', S, o + 8)[0]
            for i in range(first // 12):
                v = struct.unpack_from('<I', S, o + 12 * i + 8)[0]
                if v < first or v >= 0x1000000: break
                self.offs.append(v)

    def header(self, i):
        o = self.base - FLASH + self.offs[i]
        return struct.unpack_from('<HHHHI', stream(), o)

    def image(self, i):
        S = stream(); o = self.base - FLASH + self.offs[i]
        mode, ni, no, npal, nw = struct.unpack_from('<HHHHI', S, o)
        if ni == 0 or no == 0 or ni > 480 or no > 800: return None
        pal = struct.unpack_from('<%dH' % npal, S, o + 12)
        d = o + 12 + 2 * npal
        px = [[0] * ni for _ in range(no)]
        if mode == 0:
            v = struct.unpack_from('<%dH' % (ni * no), S, d)
            for x in range(no): px[x] = list(v[x * ni:(x + 1) * ni])
            return no, ni, px
        mask = (1 << mode) - 1; xi = yi = 0
        words = struct.unpack_from('<%dH' % nw, S, d)
        for w in words:
            c = pal[w & mask] if (w & mask) < npal else 0
            if self.transp and c == 0xF8FF: c = None
            for _ in range((w >> mode) + 1):
                if xi < no: px[xi][yi] = c
                yi += 1
                if yi >= ni: yi = 0; xi += 1
        return no, ni, px


def rgb(c):
    if c is None: return (255, 0, 255)
    return ((c >> 11) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31)


def write_png(path, w, h, rows):
    raw = b''.join(b'\0' + bytes(v for p in r for v in p) for r in rows)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) +
                           chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def sheet(bank, ids, path, cell=(120, 90), cols=10):
    """contact sheet: each image scaled down (nearest) into a cell, id written as a small tick row of pixels (index.tsv has ids)."""
    rows_n = (len(ids) + cols - 1) // cols
    W, H = cols * cell[0], rows_n * cell[1]
    img = [[(40, 40, 40)] * W for _ in range(H)]
    for k, i in enumerate(ids):
        r = bank.image(i)
        if not r: continue
        w, h, px = r; sc = max(1, -(-w // (cell[0] - 4)), -(-h // (cell[1] - 4)))
        ox, oy = (k % cols) * cell[0] + 2, (k // cols) * cell[1] + 2
        for y in range(0, h, sc):
            for x in range(0, w, sc):
                img[oy + y // sc][ox + x // sc] = rgb(px[x][y])
    write_png(path, W, H, img)


if __name__ == '__main__' and sys.argv[1:2] == ['export']:
    out = sys.argv[2] if len(sys.argv) > 2 else _REPO + '/work/p9/ui'
    os.makedirs(out, exist_ok=True)
    with open(out + '/index.tsv', 'w') as f:
        f.write('bank\tid\ttype\tmode\tw_x\th_y\tnpal\tsheet\n')
        for name, (base, kind, tr) in BANKS.items():
            b = Bank(name); t = [k for k, v in TYPE_BANK.items() if v == name][0]
            for s0 in range(0, len(b.offs), 100):
                ids = list(range(s0, min(s0 + 100, len(b.offs))))
                p = '%s/bank_%s_%04d.png' % (out, name, s0); sheet(b, ids, p)
                for i in ids:
                    mode, ni, no, npal, nw = b.header(i)
                    f.write('%s\t%d\t%d\t%d\t%d\t%d\t%d\t%s\n' % (name, i, t, mode, no, ni, npal, os.path.basename(p)))
            print('bank %s (element type %d): %d images' % (name, t, len(b.offs)))
