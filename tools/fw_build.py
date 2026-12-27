#!/usr/bin/env python3
"""MG-30 patched-firmware build chain (M1). Master image (stream_t4) only; slave stream untouched.

  fw_build.py <name> <feature> [<feature>...]     -> work/fw_patched/<name>/
  fw_build.py --roundtrip                          -> repack the unmodified stream, must equal the official file

Layout [STATIC] (notes/firmware.md I2, fw_spec.md M1):
  veneers   ITCM 0x2c0-0x3fb  (vector entries for IRQ >= 160: do not exist on RT1052, all = DefaultISR 0x29659)
  blob      ITCM 0x30400-0x37fff (zero padding after app code 0x30213; 0x38000+ = overlay slot windows)
  blob RAM  DTCM 0x20037000-0x2003ffff (NOLOAD, self-initialised by rt_init; was SDRAM 0x81fb0000 until 2026-12-27)
Every hook goes through a guarded veneer: blob magic at ITCM 0x30400 -> blob fn; else blob magic in XIP flash
(0x60070400) -> copy blob flash->ITCM once (header version bit31 set = self-copied) -> blob fn; else -> stock target.
Outputs: MG-30_EN_GEN2_V1.0.5_<name>.bin (NUX DFU container), stream_t4.bin, master_t4_code.bin, blob.elf/.map,
DIFF.txt (every changed byte range must be an intended region; anything else aborts the build)."""
import sys, os, re, struct, subprocess, hashlib, importlib.util, zlib
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

ROOT = _REPO + '/'
ORIG_BIN = ROOT + 'work/fw_1.0.5/NUX_MG30_Firmware_EN_Gen2_V1.0.5_Windows/MG-30_EN_GEN2_V1.0.5.bin'
ORIG_SHA = None
SRC = ROOT + 'tools/fwpatch/'
OUT = ROOT + 'work/fw_patched/'
VEN_LO, VEN_HI = 0x2c0, 0x3fc
BLOB_LO, BLOB_HI = 0x30400, 0x38000
BLOB_ALL = BLOB_HI - BLOB_LO
RAM_LO, RAM_LEN = 0x20037000, 0x9000   # 2026-12-27: blob .bss in free DTCM (was SDRAM 0x81fb0000, uncached)
APP_END = 0x30214
DEFAULT_ISR = 0x29659
MAGIC = 0x4D473358
DATA_LO, DATA_HI = 0x4d0000, 0x580000   # flash gap after bank C (708 KB zeros, no code refs, all records present) [STATIC ui_map.md]
DATA_DIR = ROOT + 'work/fw_patched/data/'
FLASH_BASE = 0x60040000      # stream_t4 offset 0 in XIP flash
XIP_LO, XIP_HI = 0x500000, 0x528000   # code in the flash gap (feature 'xip' sources), below the marker test block 0x528000
XIP_MAGIC = 0x5049584d       # 'MXIP' header {magic, ver, len, crc32 of the rest} checked by xip.c before any XIP call
CROSS = 'arm-none-eabi-'
CFLAGS = ['-mcpu=cortex-m7', '-mthumb', '-mfpu=fpv5-d16', '-mfloat-abi=hard', '-Os', '-ffreestanding',
          '-fno-common', '-ffunction-sections', '-fdata-sections', '-Wall', '-Werror', '-nostdlib', '-g'] + \
         os.environ.get('MG30_EXTRA_CFLAGS', '').split()     # e.g. -DUI_THEME_RW (UI theme previews)


# ---------- container ----------
def parse_container(f):
    assert f[:7] == b'NUX DFU' and struct.unpack_from('<I', f, 8)[0] == len(f)
    toc, o = {}, 0x224
    while any(f[o:o + 4]):
        tag = f[o:o + 4].decode(); ln, off = struct.unpack_from('<II', f, o + 4); toc[tag] = (off, ln); o += 12
    return toc


def t4_records(f):
    """[(file offset of record, chunk position in stream)] for type-4 records."""
    boff, blen = parse_container(f)['BINA']
    recs = []
    for i in range(blen // 540):
        o = boff + i * 540
        if f[o + 3] == 4:
            recs.append((o, struct.unpack_from('>I', f, o + 12)[0]))
    n = len(recs)
    return [(o, n - 1 if idx == 0xffffffff else idx) for o, idx in recs]


def extract_t4(f):
    recs = t4_records(f)
    st = bytearray(len(recs) * 512)
    for o, k in recs: st[k * 512:(k + 1) * 512] = f[o + 0x1c:o + 540]
    return bytes(st)


def repack(f, stream):
    out = bytearray(f)
    recs = t4_records(f)
    assert len(stream) == len(recs) * 512
    for o, k in recs: out[o + 0x1c:o + 540] = stream[k * 512:(k + 1) * 512]
    return bytes(out)


# ---------- thumb helpers ----------
def bl_decode(b, addr):
    h1, h2 = struct.unpack_from('<HH', b, addr)
    if (h1 & 0xf800) != 0xf000 or (h2 & 0xd000) != 0xd000: return None
    s = (h1 >> 10) & 1; j1 = (h2 >> 13) & 1; j2 = (h2 >> 11) & 1
    i1 = 1 - (j1 ^ s); i2 = 1 - (j2 ^ s)
    off = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3ff) << 12) | ((h2 & 0x7ff) << 1)
    if s: off -= 1 << 25
    return addr + 4 + off


def bl_encode(addr, target, link=True):
    off = target - (addr + 4)
    assert -(1 << 24) <= off < (1 << 24) and off % 2 == 0
    off &= (1 << 25) - 1
    s = off >> 24; i1 = (off >> 23) & 1; i2 = (off >> 22) & 1
    j1 = 1 - (i1 ^ s); j2 = 1 - (i2 ^ s)
    h1 = 0xf000 | (s << 10) | ((off >> 12) & 0x3ff)
    h2 = (0xd000 if link else 0x9000) | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7ff)
    r = struct.pack('<HH', h1, h2)
    return r


def pc_relative(insns):
    return [i for i in insns if 'pc' in i.op_str or i.mnemonic.startswith(('b', 'cb', 'adr', 'it', 'tb'))]


# ---------- build ----------
def load_features():
    spec = importlib.util.spec_from_file_location('features', SRC + 'features.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m.FEATURES


def gen_asm(hooks, stream, xipfns=()):
    """veneers.S (.veneer @0x2c0) + hdr.S (.blobhdr @0x30400; XIP guard thunks + .xiphdr when xipfns)."""
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    v = ['.syntax unified', '.thumb', '.section .veneer,"ax"', '.align 1']
    stock, tramp = [], []
    for i, h in enumerate(hooks):
        v += [f'.global hk_stub_{i}', '.type hk_stub_{0},%function'.format(i), f'hk_stub_{i}:',
              f'    mov.w ip, #{i}', '    b hk_common']
        if h['kind'] in ('call', 'ptr'):
            stock.append('0x%x' % (h['stock'] | 1))
            v += [f'.global stock_{h["fn"]}', f'.set stock_{h["fn"]}, 0x{h["stock"]:x}']
        else:  # entry: displaced bytes + branch back
            n = h['n']; code = stream[h['site']:h['site'] + n]
            ins = list(md.disasm(code, h['site']))
            assert sum(x.size for x in ins) == n, 'entry hook must displace whole instructions'
            assert not pc_relative(ins), 'displaced instructions are pc-relative: %s' % [(x.mnemonic, x.op_str) for x in ins]
            v += [f'.global stock_{h["fn"]}', f'.set stock_{h["fn"]}, hk_tramp_{i}']
            tramp += ['.thumb_func', f'hk_tramp_{i}:'] + ['    .byte ' + ','.join('0x%02x' % c for c in code)] + \
                     [f'    ldr.w ip, =0x{(h["site"] + n) | 1:x}', '    bx ip']
            stock.append(f'hk_tramp_{i}+1')
    v += ['.align 1', 'hk_common:',
          '    push {r0, r1, r2, r3}',
          f'    ldr r0, =0x{BLOB_LO:x}', '    ldr r1, [r0]', f'    ldr r2, =0x{MAGIC:x}', '    cmp r1, r2', '    beq 2f',
          # blob not in ITCM (bootloader copied less than 0x40000?) -> copy it from XIP flash once, magic word last
          f'    ldr r1, =0x{FLASH_BASE + BLOB_LO:x}', '    ldr r3, [r1]', '    cmp r3, r2', '    bne 3f',
          '    ldr r2, =__blob_len__', '4:  subs r2, #4', '    beq 5f', '    ldr r3, [r1, r2]', '    str r3, [r0, r2]', '    b 4b',
          '5:  ldr r3, [r1, #4]', '    orr r3, r3, #0x80000000', '    str r3, [r0, #4]',     # version bit31 = self-copied
          '    dsb', '    isb', '    ldr r3, [r1]', '    str r3, [r0]', '    dsb', '    isb',
          f'2:  ldr r0, =0x{BLOB_LO + 12:x}', '    ldr ip, [r0, ip, lsl #2]', '    pop {r0, r1, r2, r3}', '    bx ip',
          '3:  ldr r0, =hk_stock', '    ldr ip, [r0, ip, lsl #2]', '    pop {r0, r1, r2, r3}', '    bx ip',
          '.ltorg', '.align 1'] + tramp + ['.ltorg', '.align 2', 'hk_stock:'] + [f'    .word {s}' for s in stock]
    hdr = ['.syntax unified', '.thumb', '.section .blobhdr,"a"', '.align 2', '.global blob_hdr', 'blob_hdr:',
           f'    .word 0x{MAGIC:x}', '    .word 1', f'    .word {len(hooks)}'] + \
          [f'    .word {"xg_" + h["fn"] if h["fn"] in xipfns else h["fn"]}' for h in hooks]
    for h in hooks:                     # ITCM guard: XIP image verified (xip_ok) -> XIP fn, else the stock target
        if h['fn'] not in xipfns: continue
        f = h['fn']
        slot = [x['fn'] for x in hooks if x['fn'] in xipfns].index(f)
        assert 'gate' in h, 'XIP hook %s needs a gate flag mask (features.py)' % f
        hdr += ['.section .text.xg_%s,"ax"' % f, '.align 1', '.thumb_func', 'xg_%s:' % f, '    push {r0, r1, r2, r3, r4, lr}',
                f'    ldr r0, =0x{h["gate"]:x}', f'    movs r1, #{slot}', '    bl xip_gate', '    mov ip, r0', '    pop {r0, r1, r2, r3, r4, lr}', '    cmp ip, #0', '    beq 1f',
                f'    ldr ip, ={f}', '    bx ip', f'1:  ldr ip, =stock_{f}', '    orr ip, ip, #1', '    bx ip', '.ltorg']
    if xipfns:
        hdr += ['.section .xiphdr,"a"', '.align 2', '.global xip_hdr', 'xip_hdr:', f'    .word 0x{XIP_MAGIC:x}', '    .word 1',
                '    .word __xip_len__', '    .word 0']
    return '\n'.join(v) + '\n', '\n'.join(hdr) + '\n'


LDS_T = '''
MEMORY {{
  VEN (rx)  : ORIGIN = 0x{VEN_LO:x}, LENGTH = 0x{VEN_LEN:x}
  BLOB (rx) : ORIGIN = 0x{BLOB_LO:x}, LENGTH = 0x{BLOB_LEN:x}
  XIP (rx)  : ORIGIN = 0x{XIP_ADDR:x}, LENGTH = 0x{XIP_LEN:x}
  RAM (rw)  : ORIGIN = 0x{RAM_LO:x}, LENGTH = 0x{RAM_LEN:x}
}}
SECTIONS {{
  .veneer : {{ KEEP(*(.veneer)) }} > VEN
  .xip : {{ KEEP(*(.xiphdr)) {XIP_IN} . = ALIGN(4); __xip_end__ = .; }} > XIP
  __xip_len__ = __xip_end__ - 0x{XIP_ADDR:x};
  .blob : {{ KEEP(*(.blobhdr)) *(.text .text.*) *(.itcm .itcm.*) *(.rodata .rodata.*) *(.data .data.*) . = ALIGN(4); __blob_end__ = .; }} > BLOB
  __blob_len__ = 0x{BLOB_ALL:x};   /* self-copy covers blob + clone assets */
  .bss (NOLOAD) : {{ KEEP(*(.rammagic)) . = ALIGN(4); __bss_start__ = .; *(.bss .bss.* COMMON) . = ALIGN(4); __bss_end__ = .; }} > RAM
  /DISCARD/ : {{ *(.ARM.exidx*) *(.ARM.attributes) *(.comment) }}
}}
ENTRY(blob_hdr)
'''


def lds(blob_hi, xip_objs=()):
    xin = ' '.join('*%s(.text .text.* .rodata .rodata.*)' % o for o in xip_objs)
    return LDS_T.format(XIP_ADDR=FLASH_BASE + XIP_LO, XIP_LEN=XIP_HI - XIP_LO, XIP_IN=xin, VEN_LO=VEN_LO, VEN_LEN=VEN_HI - VEN_LO, BLOB_LO=BLOB_LO, BLOB_LEN=blob_hi - BLOB_LO, RAM_LO=RAM_LO, RAM_LEN=RAM_LEN, BLOB_ALL=BLOB_ALL)


def sh(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode: sys.exit('FAILED: %s\n%s%s' % (' '.join(cmd), r.stdout, r.stderr))
    return r.stdout


def build(name, feats):
    F = load_features()
    orig = open(ORIG_BIN, 'rb').read()
    stream0 = extract_t4(orig)
    assert repack(orig, stream0) == orig
    st = bytearray(stream0)
    od = OUT + name + '/'; os.makedirs(od, exist_ok=True)
    srcs, hooks, raws, need_blob, assets, xsrc = [], [], [], False, False, []
    for fe in feats:
        d = F[fe]; srcs += d['src']; xsrc += d.get('xip', []); raws += d['raw']; need_blob |= d.get('blob', True); assets |= d.get('assets', False)
        for h in d['hooks']: hooks.append(dict(h, feature=fe))
    for fe in feats:       # 12-27: a feature may add table pointers to another feature's ptr stub (veneer area full)
        for fn, als in F[fe].get('alias_to', {}).items():
            hs = [h for h in hooks if h['fn'] == fn and h['kind'] == 'ptr']
            assert len(hs) == 1, '%s: alias_to %s needs that ptr hook in the build' % (fe, fn)
            hs[0]['alias'] = list(hs[0].get('alias', [])) + list(als)
    intended = []          # (lo, hi, label)
    blob_hi = BLOB_HI
    if assets:             # M6 slot clones at fixed ITCM addresses (position-dependent code)
        sys.path.insert(0, ROOT + 'tools'); import fw_slot_clone as SC
        rows, n = SC.emit_assets(od + 'xassets.bin', SRC + 'xslot_assets.h')
        data = open(od + 'xassets.bin', 'rb').read()
        assert not any(stream0[SC.ASSETS_LO:SC.ASSETS_LO + len(data)]), 'assets area not zero'
        st[SC.ASSETS_LO:SC.ASSETS_LO + len(data)] = data; intended.append((SC.ASSETS_LO, SC.ASSETS_LO + len(data), 'slot clones (M6)'))
        dd = open(od + 'xassets_data.bin', 'rb').read()           # F6: tables + ctl/par images -> flash gap (copied to SDRAM at run time)
        assert DATA_LO <= SC.DATA_STREAM and SC.DATA_STREAM + len(dd) <= DATA_HI and not any(stream0[SC.DATA_STREAM:SC.DATA_STREAM + len(dd)])
        st[SC.DATA_STREAM:SC.DATA_STREAM + len(dd)] = dd; intended.append((SC.DATA_STREAM, SC.DATA_STREAM + len(dd), 'data xslot tables (F6)'))
        blob_hi = SC.ASSETS_LO
    if need_blob:
        assert not xsrc or 'flashguard' in feats, 'XIP code needs the flashguard feature (2026-12-20 lock-up, flashguard.c)'
        srcs = ['rt.c'] + (['xip.c'] if xsrc else []) + [s for s in dict.fromkeys(srcs)]
        xsrc = list(dict.fromkeys(xsrc))
        assert all(x in srcs for x in xsrc)
        for h in hooks:
            if h['kind'] == 'call':
                t = bl_decode(stream0, h['site']); assert t is not None, 'no bl at %#x' % h['site']
                h['stock'] = t
            elif h['kind'] == 'ptr':                 # function pointer in a const table (e.g. UI page table)
                t = struct.unpack_from('<I', stream0, h['site'])[0]
                assert t & 1 and t < 0x40000, 'no thumb code pointer at %#x' % h['site']
                h['stock'] = t & ~1
            else:
                h.setdefault('n', 4)
        # hook fns defined in XIP sources (found after compiling: nm of the object)
        objs = []
        for s in [SRC + x for x in srcs]:
            o = od + os.path.basename(s) + '.o'
            xf = ['-mlong-calls'] if os.path.basename(s) in xsrc else []        # XIP <-> ITCM are far apart
            sh([CROSS + 'gcc', *CFLAGS, *xf, '-I', SRC, '-c', s, '-o', o], od); objs.append(o)
        xipfns = set()
        for x in xsrc:
            for line in sh([CROSS + 'nm', x + '.o'], od).splitlines():
                p = line.split()
                if len(p) == 3 and p[1] == 'T' and any(p[2] == h['fn'] for h in hooks): xipfns.add(p[2])
        ven, hdr = gen_asm(hooks, stream0, xipfns)
        open(od + 'veneers.S', 'w').write(ven); open(od + 'hdr.S', 'w').write(hdr)
        open(od + 'link.ld', 'w').write(lds(blob_hi, [x + '.o' for x in xsrc]))
        for s in ['veneers.S', 'hdr.S']:
            o = od + s + '.o'; sh([CROSS + 'gcc', *CFLAGS, '-I', SRC, '-c', s, '-o', o], od); objs.insert(0, o)
        sh([CROSS + 'gcc', *CFLAGS, '-T', 'link.ld', '-Wl,-Map,blob.map', '-Wl,--gc-sections', '-o', 'blob.elf', *objs,
            '-lgcc'], od)
        syms = {}
        for line in sh([CROSS + 'nm', 'blob.elf'], od).splitlines():
            p = line.split()
            if len(p) == 3: syms[p[2]] = int(p[0], 16)
        for sec, lo, hi in (('.veneer', VEN_LO, VEN_HI), ('.blob', BLOB_LO, blob_hi)):
            sh([CROSS + 'objcopy', '-O', 'binary', '--only-section=' + sec, 'blob.elf', sec[1:] + '.bin'], od)
            data = open(od + sec[1:] + '.bin', 'rb').read()
            assert len(data) <= hi - lo
            if sec == '.veneer':
                for a in range(lo, lo + ((len(data) + 3) & ~3), 4):
                    assert struct.unpack_from('<I', stream0, a)[0] == DEFAULT_ISR, 'veneer area not DefaultISR at %#x' % a
            else:
                assert not any(stream0[lo:lo + len(data)]), 'blob area not zero'
            st[lo:lo + len(data)] = data
            intended.append((lo, lo + len(data), sec))
        if xsrc:                                       # XIP image -> flash gap, header CRC filled here
            sh([CROSS + 'objcopy', '-O', 'binary', '--only-section=.xip', 'blob.elf', 'xip.bin'], od)
            xb = bytearray(open(od + 'xip.bin', 'rb').read())
            assert struct.unpack_from('<III', xb, 0) == (XIP_MAGIC, 1, len(xb)), 'xip header %s' % xb[:12].hex()
            struct.pack_into('<I', xb, 12, zlib.crc32(bytes(xb[16:])))
            open(od + 'xip.bin', 'wb').write(xb)
            assert len(xb) <= XIP_HI - XIP_LO and not any(stream0[XIP_LO:XIP_LO + len(xb)]), 'xip area not zero / too big'
            st[XIP_LO:XIP_LO + len(xb)] = xb; intended.append((XIP_LO, XIP_LO + len(xb), 'data xip code (%d B)' % len(xb)))
            # ITCM code must never branch straight into XIP (only the guard thunks / weak address checks may refer to it)
            dis = sh([CROSS + 'objdump', '-d', '-j', '.blob', 'blob.elf'], od)
            far = [l for l in dis.splitlines() if re.search(r'\b(bl|b\.w|b)\s+([0-9a-f]+)', l) and
                   int(re.search(r'\b(?:bl|b\.w|b)\s+([0-9a-f]+)', l).group(1), 16) >= 0x60000000]
            assert not far, 'ITCM -> XIP direct branches: %s' % far[:3]
        sz = sh([CROSS + 'size', '-A', 'blob.elf'], od)
        for i, h in enumerate(hooks):
            stub = syms['hk_stub_%d' % i]
            if h['kind'] == 'call':
                st[h['site']:h['site'] + 4] = bl_encode(h['site'], stub)
                assert bl_decode(st, h['site']) == stub
                intended.append((h['site'], h['site'] + 4, 'hook %d call %s -> %s (stock %#x)' % (i, hex(h['site']), h['fn'], h['stock'])))
            elif h['kind'] == 'ptr':
                st[h['site']:h['site'] + 4] = struct.pack('<I', stub | 1)
                intended.append((h['site'], h['site'] + 4, 'hook %d ptr %s -> %s (stock %#x)' % (i, hex(h['site']), h['fn'], h['stock'])))
                for al in h.get('alias', []):          # core7d: more table pointers -> the same stub (fn dispatches itself)
                    t = struct.unpack_from('<I', stream0, al)[0]
                    assert t & 1 and t < 0x40000, 'alias: no thumb code pointer at %#x' % al
                    st[al:al + 4] = struct.pack('<I', stub | 1)
                    intended.append((al, al + 4, 'hook %d ptr alias %s -> %s (stock %#x)' % (i, hex(al), h['fn'], t & ~1)))
            else:
                n = h['n']; b = bl_encode(h['site'], stub, link=False) + b'\x00\xbf' * ((n - 4) // 2)   # b.w + nops
                st[h['site']:h['site'] + n] = b
                intended.append((h['site'], h['site'] + n, 'hook %d entry %s -> %s' % (i, hex(h['site']), h['fn'])))
    for fe in feats:                                   # data packs into the flash gap (fonts, marker test)
        for a, fn in F[fe].get('data', []):
            blob = open(DATA_DIR + fn, 'rb').read()
            assert DATA_LO <= a and a + len(blob) <= DATA_HI, 'data outside the gap: %#x' % a
            assert not any(stream0[a:a + len(blob)]), 'data area not zero at %#x' % a
            assert not any(lo < a + len(blob) and a < hi for lo, hi, l in intended if l.startswith('data')), 'data overlap at %#x' % a
            st[a:a + len(blob)] = blob; intended.append((a, a + len(blob), 'data %s (%s)' % (fn, fe)))
    for a, old, new in raws:
        assert bytes(stream0[a:a + len(old)]) == old, 'raw patch mismatch at %#x' % a
        st[a:a + len(new)] = new; intended.append((a, a + len(new), 'raw'))
    st = bytes(st)
    # ---- diff: every changed byte must be inside an intended range; no change in bootloader/HW cfg (not in stream)
    diffs, a = [], 0
    while a < len(st):
        if st[a] != stream0[a]:
            b = a
            while b < len(st) and st[b] != stream0[b]: b += 1
            diffs.append((a, b)); a = b
        else: a += 1
    bad = [(x, y) for x, y in diffs if not any(lo <= x and y <= hi for lo, hi, _ in intended)]
    assert not bad, 'UNINTENDED DIFFS %s' % bad
    assert all(y <= 0x40000 or (DATA_LO <= x and y <= DATA_HI) for x, y in diffs), 'change outside ITCM image / data gap'
    newbin = repack(orig, st)
    assert extract_t4(newbin) == st
    # container-level diff: only data bytes of type-4 records
    rec_data = set()
    cdiff = [i for i in range(len(orig)) if orig[i] != newbin[i]] if len(diffs) else []
    recs = {o: k for o, k in t4_records(orig)}
    boff = parse_container(orig)['BINA'][0]
    for i in cdiff:
        ro = boff + (i - boff) // 540 * 540
        assert ro in recs and i - ro >= 0x1c, 'container diff outside t4 data at %#x' % i
    fn = od + 'MG-30_EN_GEN2_V1.0.5_%s.bin' % name
    open(fn, 'wb').write(newbin); open(od + 'stream_t4.bin', 'wb').write(st); open(od + 'master_t4_code.bin', 'wb').write(st[:0x40000])

    rep = ['# %s  features=%s' % (name, ','.join(feats)),
           'base %s sha256 %s' % (os.path.basename(ORIG_BIN), hashlib.sha256(orig).hexdigest()),
           'out  %s sha256 %s' % (os.path.basename(fn), hashlib.sha256(newbin).hexdigest()),
           'container: same length %s, header u32s unchanged %s, %d bytes differ, all inside type-4 record data' % (
               len(newbin) == len(orig), newbin[:0x224 + 0x100] == orig[:0x224 + 0x100], len(cdiff)),
           'info-page CRC32(stream[:0x1940000]): stock %08x -> new %08x' % (zlib.crc32(stream0[:0x1940000]), zlib.crc32(st[:0x1940000])),
           'stream diff ranges (all intended):']
    for x, y in diffs:
        lab = [l for lo, hi, l in intended if lo <= x and y <= hi][0]
        rep.append('  %#07x-%#07x %5d B  %s' % (x, y, y - x, lab))
    if need_blob:
        rep.append('blob sizes:\n' + '\n'.join('  ' + l for l in sz.splitlines() if l.startswith('.')))
        rep.append('free: veneer %d B, blob %d B' % (VEN_HI - VEN_LO - len(open(od + 'veneer.bin', 'rb').read()),
                                                      blob_hi - BLOB_LO - len(open(od + 'blob.bin', 'rb').read())))
    open(od + 'DIFF.txt', 'w').write('\n'.join(rep) + '\n')
    open(od + 'CFLAGS.txt', 'w').write(os.environ.get('MG30_EXTRA_CFLAGS', '') + '\n')   # beta: -DFEAT_DEFAULT=... (tests read it)
    print('\n'.join(rep[:5] + rep[5:]))
    return od


if __name__ == '__main__':
    if sys.argv[1:] == ['--roundtrip']:
        f = open(ORIG_BIN, 'rb').read(); s = extract_t4(f)
        ref = open(ROOT + 'work/fw_1.0.5/unpacked/stream_t4.bin', 'rb').read()
        print('extract == fw_unpack stream_t4:', s == ref, '| repack(unmodified) == official file:', repack(f, s) == f)
    else:
        build(sys.argv[1], sys.argv[2:])
