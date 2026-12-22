#!/usr/bin/env python3
"""Startup picture (boot image) upload for the MG-30 Gen2, stock firmware path [STATIC 2026-12-22, notes/firmware.md
"Startup picture"]: op 0x14 (global settings, 26 B) byte 5 = 1 selects the custom picture at power-on; op 0x61 W =
{u32 offset LE, 128 B} chunks of a raw 800x480 RGB565 image, ROW-major (y*800 + x; the boot code transposes it into the
column-major framebuffer [EMULATED fw_bootpic_tests.py]), stored by the
firmware at flash 0x61b5d000 (4 KB erase + 256 B program per chunk pair); the last chunk (offset 0xbb780) completes the
upload and the firmware then saves the global settings itself.
  bootpic.py [IMAGE] [--fit|--fill] [--out PREVIEW.png]  dry run: convert, build the 6000 messages, write a preview
  bootpic.py [IMAGE] ... --live --yes                      upload + select it (unit on USB, normal mode)
  bootpic.py --off --live --yes                            back to the stock logo (re-sends the default picture with byte 5 = 0,
                                                           so the unit's end-of-upload save stores the switch)
IMAGE defaults to the Scissors logo (assets/bootlogo/bootlogo-800x480-dark.png). Settings are only saved by the unit at
the end of an upload [STATIC 0x2020], hence --off uploads too.
Needs Pillow (system python3 has it)."""
import sys, os, struct, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mg30_sysex as SX
W, H, NB = 800, 480, 800 * 480 * 2
DEFAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'bootlogo', 'bootlogo-800x480-dark.png')
CHUNK = 128

def convert(path, mode='fit'):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    if mode == 'fill':                                       # cover the screen, crop the overflow
        s = max(W / im.width, H / im.height); im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2; im = im.crop((l, t, l + W, t + H))
    else:                                                    # fit inside, black bars
        s = min(W / im.width, H / im.height); r = im.resize((max(1, round(im.width * s)), max(1, round(im.height * s))), Image.LANCZOS)
        im = Image.new('RGB', (W, H)); im.paste(r, ((W - r.width) // 2, (H - r.height) // 2))
    px = im.load(); out = bytearray(NB)
    for x in range(W):
        for y in range(H):
            r, g, b = px[x, y]; v = (r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)
            struct.pack_into('<H', out, 2 * (y * W + x), v)
    return bytes(out), im

def preview(raw, path):
    from PIL import Image
    im = Image.new('RGB', (W, H)); px = im.load()
    for x in range(W):
        for y in range(H):
            v = struct.unpack_from('<H', raw, 2 * (y * W + x))[0]
            px[x, y] = ((v >> 11) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3)
    im.save(path)

def chunk_msgs(raw):
    assert len(raw) == NB
    return [SX.msg(0x61, 1, SX.pack(struct.pack('<I', o) + raw[o:o + CHUNK])) for o in range(0, NB, CHUNK)]

def settings_read_msg(): return SX.msg(0x14, 0)
def settings_write_msg(g): assert len(g) == 26; return SX.msg(0x14, 1, SX.pack(g))

def main():
    a = sys.argv[1:]; live = '--live' in a and '--yes' in a
    off = '--off' in a
    args = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] != '--out')]
    img = DEFAULT if off or not args else args[0]
    mode = 'fill' if '--fill' in a else 'fit'
    raw, _ = convert(img, mode); msgs = chunk_msgs(raw)
    pv = a[a.index('--out') + 1] if '--out' in a else os.path.join(os.getcwd() if img == DEFAULT else os.path.dirname(os.path.abspath(img)), os.path.splitext(os.path.basename(img))[0] + '_mg30_preview.png')
    if not off: preview(raw, pv)
    print('%s -> 800x480 RGB565 row-major (%s), %d messages of %d B%s' % (img, mode, len(msgs), len(msgs[0]), '' if off else ', preview ' + pv))
    if not live: print('DRY RUN (nothing sent). Add --live --yes to upload.'); return
    import mg30_cpu as C
    u = C.Unit()
    want = lambda op: (lambda x: x[:4] == b'\xf0\x43\x58\x70' and x[4] in (op, 0x7f))
    def io(m, op, tmo=3.0):
        r = u._io(m, want(op), tmo)
        if r is None or r[4] == 0x7f: sys.exit('no/negative reply to op %02x: %s' % (op, r.hex() if r else None))
        return r
    G8 = 0x2000a2cc                                          # global settings RAM (op 0x14 R/W copies 26 B)
    g = bytearray(u.peek(G8, 26))                            # read via the Scissors peek (op 0x5A sub 5)
    print('global settings before: %s (byte 5 = %d)' % (g.hex(' '), g[5]))
    g[5] = 0 if off else 1
    io(settings_write_msg(bytes(g)), 0x14)
    g2 = u.peek(G8, 26)
    if g2 != bytes(g): sys.exit('settings read-back mismatch: %s' % g2.hex(' '))
    print('global settings byte 5 = %d (RAM; saved by the firmware at the end of the upload)' % g[5])
    t0 = time.time()
    for k, m in enumerate(msgs):
        r = io(m, 0x61, 5.0)
        if k % 300 == 0 or k == len(msgs) - 1: print('  %5d / %d  %.0f s' % (k + 1, len(msgs), time.time() - t0), flush=True)
    print('upload done (last reply %s). Wait ~5 s (the unit saves its settings), then power-cycle: %s at power-on.' % (r[4:-1].hex(' '), 'NUX logo' if off else 'this picture'))

if __name__ == '__main__':
    main()
