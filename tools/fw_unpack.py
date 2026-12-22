#!/usr/bin/env python3
"""Unpack a NUX MG-30 Gen2 firmware update (.bin, 'NUX DFU' container).

Container [STATIC]:
  0x000 'NUX DFU' magic, u8 ver(=2) @7, u32 LE total file length @8, u32 @0xC (=2),
  u16 VID @0x10, u16 PID @0x12 (DFU-mode ids), name @0x14
  0x214 version string, then TOC of (tag[4], u32 len, u32 off): TEXT, BINA, EXTR
  BINA = N records of 540 bytes: 0x1C header + 512 data
     hdr[0]  section id, hdr[3] type (1 = file header, 3/4 = target?),
     hdr[12:16] BE u32 chunk index within section (0xffff.... = special)
Usage: fw_unpack.py <fw.bin> <outdir>   -> writes sec_<id>_t<type>.bin + SUMMARY to stdout
"""
import sys, os, struct, collections, hashlib, math

def entropy(b):
    if not b: return 0.0
    c = collections.Counter(b); L = len(b)
    return -sum(v / L * math.log2(v / L) for v in c.values())

def main(path, out):
    f = open(path, 'rb').read()
    assert f[:7] == b'NUX DFU', 'bad magic'
    assert struct.unpack_from('<I', f, 8)[0] == len(f), 'length mismatch'
    toc = {}
    o = 0x224
    while any(f[o:o + 4]):
        tag = f[o:o + 4].decode(); ln, off = struct.unpack_from('<II', f, o + 4)
        toc[tag] = (off, ln); o += 12
    print('version', f[0x214:0x21d].decode().strip(), 'TOC', {k: (hex(a), hex(b)) for k, (a, b) in toc.items()})
    boff, blen = toc['BINA']
    assert blen % 540 == 0
    secs = collections.OrderedDict()
    special = []
    for i in range(blen // 540):
        r = f[boff + i * 540: boff + (i + 1) * 540]
        sid, typ = r[0], r[3]
        idx = struct.unpack_from('>I', r, 12)[0]
        if typ == 1:
            special.append((i, sid, typ, idx, r)); continue
        secs.setdefault(typ, []).append((idx, r[0x1c:]))
    os.makedirs(out, exist_ok=True)
    for (i, sid, typ, idx, r) in special:
        fn = os.path.join(out, f'special_{i:05d}_s{sid:02x}_t{typ}_{idx:08x}.bin')
        open(fn, 'wb').write(r)
        print(f'special rec {i} sid {sid:#x} type {typ} idx {idx:#x}')
    print(f'{"sec":>4} {"t":>1} {"chunks":>6} {"bytes":>9} {"gaps":>4} {"ent":>5}  sha256[:12]')
    for typ, ch in secs.items():
        sid = 0
        idxs = [x for x, _ in ch]
        gaps = sum(1 for a, b in zip(idxs, idxs[1:]) if b != a + 1 and b != 0xffffffff)
        data = b''.join(d for _, d in sorted(ch))  # idx 0xffffffff = last chunk
        # trim trailing zero padding
        fn = os.path.join(out, f'stream_t{typ}.bin')
        open(fn, 'wb').write(data)
        print(f'{sid:#04x} {typ} {len(ch):6d} {len(data):9d} {gaps:4d} {entropy(data[:1<<20]):5.2f}  '
              f'{hashlib.sha256(data).hexdigest()[:12]} first={idxs[0]:#x}')

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
