#!/usr/bin/env python3
"""Make the Scissors firmware image from the OFFICIAL NUX MG-30 EN Gen2 V1.0.5 update file and a Scissors patch (.scp).
Standard Python 3 only. Checks the official file (sha256), applies the patch, checks the result (sha256 of the tested
image) and writes it next to the input.
  scissors_patch.py MG-30_EN_GEN2_V1.0.5.bin [PATCH.scp] [-o OUT.bin]
PATCH defaults to the newest release/*/*.scp next to this tool."""
import sys, os, struct, hashlib, glob
MAGIC = b'SCISSORS-PATCH\0\1'

def load(path):
    p = open(path, 'rb').read()
    if not p.startswith(MAGIC): raise ValueError('%s is not a Scissors patch' % path)
    o = len(MAGIC); name = p[o:o + 32].rstrip(b'\0').decode(); o += 32
    base, res = p[o:o + 32], p[o + 32:o + 64]; o += 64
    blen, rlen, n = struct.unpack_from('<III', p, o); o += 12
    rs = []
    for _ in range(n):
        off, ln = struct.unpack_from('<II', p, o); o += 8; rs.append((off, p[o:o + ln])); o += ln
    if o != len(p): raise ValueError('patch file truncated or corrupt')
    return name, base, res, blen, rlen, rs

def apply(official, patch):
    name, base, res, blen, rlen, rs = load(patch)
    a = open(official, 'rb').read()
    if len(a) != blen or hashlib.sha256(a).digest() != base:
        raise ValueError('this is not the official NUX MG-30 EN Gen2 V1.0.5 update file (sha256 mismatch) — download it from NUX')
    b = bytearray(a[:rlen].ljust(rlen, b'\0'))
    for off, d in rs: b[off:off + len(d)] = d
    if hashlib.sha256(b).digest() != res: raise ValueError('result does not match the tested Scissors image — patch file damaged?')
    return name, bytes(b), res.hex()

def main():
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'): sys.exit(__doc__)
    out = a[a.index('-o') + 1] if '-o' in a else None
    args = [x for i, x in enumerate(a) if x != '-o' and (i == 0 or a[i - 1] != '-o')]
    official = args[0]
    here = os.path.dirname(os.path.abspath(__file__))
    found = glob.glob(os.path.join(here, '..', 'release', '*', '*.scp')) + glob.glob(os.path.join(here, '*.scp')) + \
            glob.glob(os.path.join(getattr(sys, '_MEIPASS', here), 'data', 'release', '*', '*.scp'))     # packaged program
    if len(args) < 2 and not found: sys.exit('ERROR: no Scissors patch (.scp) found — pass its path')
    patch = args[1] if len(args) > 1 else max(found, key=os.path.getmtime)
    try: name, img, sha = apply(official, patch)
    except (ValueError, OSError) as e: sys.exit('ERROR: %s' % e)
    out = out or os.path.join(os.path.dirname(os.path.abspath(official)), 'MG-30_EN_GEN2_V1.0.5_%s.bin' % name)
    open(out, 'wb').write(img)
    print('OK  %s\n    sha256 %s (matches the tested release)\nFlash it with the NUX Device Updater (Windows/macOS) or tools/mg30_flash.py (Linux).' % (out, sha))

if __name__ == '__main__':
    main()
