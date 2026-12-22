#!/usr/bin/env python3
"""Build a Scissors patch (.scp) = only the bytes Scissors changes in the official NUX update file (no NUX content
except where a changed byte replaces one), plus the sha256 of the official input and of the tested output.
Usage: make_patch.py BUILD [OUT.scp]   (BUILD = work/fw_patched/<BUILD>, must have a passing REGRESS_OK)
Format (little-endian): b'SCISSORS-PATCH\\0\\1' | name (32 B, NUL-padded) | base sha256 (32) | result sha256 (32) |
u32 base length | u32 result length | u32 n ranges | n x {u32 offset, u32 length, bytes}."""
import sys, os, struct, hashlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OFFICIAL = os.path.join(ROOT, 'work/fw_1.0.5/NUX_MG30_Firmware_EN_Gen2_V1.0.5_Windows/MG-30_EN_GEN2_V1.0.5.bin')
MAGIC = b'SCISSORS-PATCH\0\1'

def ranges(a, b):
    out, i, n = [], 0, len(b)
    while i < n:
        if i < len(a) and a[i] == b[i]: i += 1; continue
        j = i
        while j < n and not (j < len(a) and a[j] == b[j]): j += 1
        out.append((i, b[i:j])); i = j
    return out

def main():
    build = sys.argv[1]; bd = os.path.join(ROOT, 'work/fw_patched', build)
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, 'release', 'scissors-v' + build.split('scissors-')[-1], build + '.scp')
    newf = [f for f in os.listdir(bd) if f.startswith('MG-30_EN_GEN2_V1.0.5_') and f.endswith('.bin')][0]
    a = open(OFFICIAL, 'rb').read(); b = open(os.path.join(bd, newf), 'rb').read()
    sb = hashlib.sha256(b).hexdigest()
    if open(os.path.join(bd, 'REGRESS_OK')).read().strip() != sb: sys.exit('no passing regress for this image')
    rs = ranges(a, b)
    blob = MAGIC + build.encode()[:32].ljust(32, b'\0') + hashlib.sha256(a).digest() + bytes.fromhex(sb) + struct.pack('<III', len(a), len(b), len(rs))
    blob += b''.join(struct.pack('<II', o, len(d)) + d for o, d in rs)
    os.makedirs(os.path.dirname(out), exist_ok=True); open(out, 'wb').write(blob)
    print('%s: %d ranges, %d changed bytes, patch %d B -> result sha256 %s' % (out, len(rs), sum(len(d) for _, d in rs), len(blob), sb[:16]))

if __name__ == '__main__':
    main()
