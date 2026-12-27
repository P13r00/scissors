#!/usr/bin/env python3
"""M6 / R2: clone a block's slot code + model records into an extra slot (n = 6, 7). Offline (Python) half of the
extra-slot design; the blob carries the outputs. [STATIC] spec per type, verified by [EMULATED] A/B tests below.

Clone = contiguous copy of the slot function range (incl. helpers + literal pools) to a new address:
  - bl/b.w to targets outside the range re-encoded; bl into the slot's ITCM window -> the extra window
  - literal words inside the range rebased through REMAP (slot-private RAM, model table)
Model record (list of {dst, src, len}) for the extra slot: dst rebased through the window/work remap; the code and coef
pages are relocated copies (every aligned word inside the slot's ITCM window / DTCM coef window / work RAM rebased).
The ctl struct is copied and its window pointers rebased (e.g. +0x14/+0x18 = module entry 0x3c001).

Usage: fw_slot_clone.py test [TYPE]   -> emulator A/B: original slot vs clone on the same input, bit-exact."""
import sys, os, struct
import os as _os; _REPO = _os.path.dirname(_os.path.dirname(_os.path.realpath(__file__)))   # repository root (no hardcoded paths)
sys.path.insert(0, os.path.dirname(__file__))
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from fw_build import bl_decode, bl_encode

IMG = open(_REPO + '/work/fw_1.0.5/master_t4_code.bin', 'rb').read()
STREAM = open(_REPO + '/work/fw_1.0.5/unpacked/stream_t4.bin', 'rb').read()
# extra slot windows [STATIC, weak]: ITCM 0x3e000/0x3f000 + DTCM 0x2002e000/0x2002f000 (firmware.md B6 b)
XWIN = {6: (0x3e000, 0x2002e000), 7: (0x3f000, 0x2002f000), 8: (0x38000, 0x20028000)}
# X3 (slot "8", issue #2 step 2): WAH's own windows (ITCM 0x38000, DTCM 0x20028000, OCRAM work 0x20204000 16 KiB), used only
# while WAH is replaced. EFX/MOD only; work RAM clamped to 16 KiB -> allow-list of models whose footprint fits
# (tools/fw_workfoot.py, 2026-12-27 [EMULATED]: highest offset read/written + record copies, no other OCRAM/SDRAM access).
X3_TYPES = ('EFX', 'MOD')
X3_WORK_LEN = 0x4000
X3_OK = {'EFX': [1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 25, 26, 27, 28, 29, 31, 33, 34],
         'MOD': [1, 2, 3, 5, 6, 7, 8, 9, 11, 13, 14, 16, 17, 18, 19, 20, 21, 22, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35]}
# SDRAM gap 0x8057e000-0x8066dfff: no pointer references found [STATIC, weak] -> extra work RAM + staging
XWORK = {6: 0x80580000, 7: 0x805e0000, 8: 0x20204000}   # 0x60000 each (largest = DLY); X3: WAH's OCRAM work (16 KiB)
XAUX = {6: 0x80640000, 7: 0x80650000, 8: 0x80668000}    # staging (relocated code/coef pages, cold: model change only)
# Extra-cost fix (2026-12-27): the clone's HOT state lives in free DTCM (no literal loads point there [STATIC fw_litref],
# MPU normal memory; SDRAM/OCRAM are device = uncached [EMULATED fw_mpu_dump]). On the unit an extra DLY 1 cost ~29k cycles
# per block (core7d xtrace), ~16k of it uncached accesses to this state + blob .bss (tools/fw_xcost.py).
XHOT = {6: 0x20031000, 7: 0x20032000, 8: 0x20033000}     # fakeptr, fakelive, out, ctl/par per type (0xc00 each)
XEXTRA = {6: 0x20034000, 7: 0x20035000, 8: 0x20036000}   # type 'extra' private regions (DLY's OCRAM part, 0x1000); X3: none

# type: slot fn, code range [lo, hi), model table, stride, count, ITCM win, DTCM win, work (base, len),
#       private RAM ranges (lo, len) copied + rebased (ctl struct, param/state struct), extra private dst regions
TYPES = {
    'DLY': dict(fn=0x157e0, rng=(0x156d4, 0x159b0), tab=0x26690, stride=0x3c, n=9, itcm=0x3c000, dtcm=0x2002c000,
                work=(0x80200000, 0x60000), priv=[(0x20001300, 0x80), (0x20014840, 0x28)], byte=7,
                extra=[(0x20220000, 0x1000)]),
    'RVB': dict(fn=0x15a44, rng=(0x159b0, 0x15be6), tab=0x256c8, stride=0x48, n=14, itcm=0x3d000, dtcm=0x2002d000,
                work=(0x20240000, 0x40000), priv=[(0x20002314, 0x8c), (0x200148d4, 0x20)], byte=8, extra=[]),
    'MOD': dict(fn=0x1538c, rng=(0x15314, 0x156d4), tab=0x21dc8, stride=0x54, n=36, itcm=0x3b000, dtcm=0x2002b000,
                work=(0x20218000, 0x8000), priv=[(0x200021f8, 0x11c), (0x200148a8, 0x2c)], byte=6, extra=[]),
    'EFX': dict(fn=0x14ff4, rng=(0x14f80, 0x152d0), tab=0x200014e0, stride=0x54, n=36, itcm=0x3a000, dtcm=0x2002a000,
                work=(0x20210000, 0x8000), priv=[(0x20001394, 0x140), (0x2001486c, 0x14)], byte=2, extra=[]),
    'CMP': dict(fn=0x14c94, rng=(0x14c5c, 0x14f80), tab=0x2000094c, stride=0x6c, n=23, itcm=0x39000, dtcm=0x20029000,
                work=(0x20208000, 0x8000), priv=[(0x200008a4, 0x90), (0x20014804, 0x2c)], byte=1, extra=[]),
}


_DT = None
def tab_read(a, n):
    global _DT
    if a < 0x40000: return IMG[a:a + n]
    if _DT is None:
        import glob
        _DT = {int(os.path.basename(f)[4:12], 16): open(f, 'rb').read() for f in glob.glob(_REPO + '/work/fw_1.0.5/ram_t4/ram_*.bin')}
    for b, d in _DT.items():
        if b <= a and a + n <= b + len(d): return d[a - b:a - b + n]
    raise ValueError('table %#x not in RAM init dumps' % a)


def sdram_src(a, n):
    """Module/table sources live in SDRAM copies of the stream (boot copies, firmware.md)."""
    for base, so, ln in ((0x80260000, 0x90000, 0x150000), (0x803b0000, 0x52000, 0x8000), (0x803b8000, 0x5a000, 0x36000),
                         (0x8066e000, 0x200000, 0x200000)):
        if base <= a and a + n <= base + ln: return STREAM[so + a - base:so + a - base + n]
    raise ValueError('source %#x not in a boot copy' % a)


class PoolBeyond(Exception):
    def __init__(self, a): self.addr = a


class Clone:
    def __init__(self, typ, x, code_at, ctl_at, par_at, tab_at):
        self.t = t = TYPES[typ]; self.typ = typ; self.x = x
        self.code_at, self.tab_at = code_at, tab_at
        xi, xd = XWIN[x]
        self.win = [(t['itcm'], 0x1000, xi), (t['dtcm'], 0x1000, xd), (t['work'][0], t['work'][1], XWORK[x])]
        aux = XEXTRA[x]
        for lo, ln in t['extra']: self.win.append((lo, ln, aux)); aux += ln
        self.priv = [(t['priv'][0][0], t['priv'][0][1], ctl_at), (t['priv'][1][0], t['priv'][1][1], par_at)]
        self.staging = XAUX[x]                     # code page +0, coef page +0x1000 (per selected model)

    def rebase(self, v, ranges):
        for lo, ln, nb in ranges:
            if lo <= v < lo + ln: return nb + (v - lo)
            if lo <= (v & ~1) < lo + ln and v & 1: return (nb + ((v & ~1) - lo)) | 1
        return v

    def code(self):
        lo, hi = self.t['rng']
        while True:                                   # extend the range over literal pools placed after it
            try: return self._code(lo, hi)
            except PoolBeyond as ex:
                if ex.addr >= hi + 0x800: raise
                hi = (ex.addr + 4 + 3) & ~3

    def _code(self, lo, hi):
        b = bytearray(IMG[lo:hi]); d = self.code_at - lo
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB); md.skipdata = True
        data = set()                                  # literal-pool words: not instructions
        for _ in range(3):
            lits = set(); edits = []; n_bl = 0; bad = []
            for ins in md.disasm(IMG[lo:hi], lo):
                if any(w <= ins.address < w + 4 or w <= ins.address + ins.size - 1 < w + 4 for w in data): continue
                if ins.mnemonic == 'bl':
                    tgt = bl_decode(IMG, ins.address)
                    if tgt is not None and not (lo <= tgt < hi):
                        edits.append((ins.address, bl_encode(ins.address + d, self.rebase(tgt, self.win[:1])))); n_bl += 1
                elif ins.mnemonic == 'b.w' and ins.op_str.startswith('#') and not (lo <= int(ins.op_str[1:], 16) < hi):
                    edits.append((ins.address, bl_encode(ins.address + d, self.rebase(int(ins.op_str[1:], 16), self.win[:1]), link=False))); n_bl += 1
                elif ins.size == 4 and ins.mnemonic.startswith('b') and ins.op_str.startswith('#') and not (lo <= int(ins.op_str[1:], 16) < hi):
                    raise ValueError('conditional wide branch out of range at %#x: %s %s' % (ins.address, ins.mnemonic, ins.op_str))
                if ins.mnemonic.startswith('ldr') and '[pc' in ins.op_str:
                    imm = int(ins.op_str.split('#')[-1].rstrip(']'), 0) if '#' in ins.op_str else 0
                    a = ((ins.address + 4) & ~3) + imm
                    if not (lo <= a < hi): bad.append(a); continue
                    lits.add(a)
                    if ins.mnemonic == 'ldrd' or 'ldrd' in ins.mnemonic: lits.add(a + 4)
            if lits <= data: break
            data |= lits
        if bad: raise PoolBeyond(max(bad))
        for a, enc in edits: b[a - lo:a - lo + 4] = enc
        n_lit = 0
        for a in sorted(lits):
            v = struct.unpack_from('<I', IMG, a)[0]
            v2 = self.rebase(v, self.priv + [(self.t['tab'], self.t['stride'] * self.t['n'], self.tab_at)] + self.win)
            if v2 != v: struct.pack_into('<I', b, a - lo, v2); n_lit += 1
        self.stats = dict(bytes=len(b), bl=n_bl, literals=len(lits), rebased=n_lit)
        return bytes(b)

    def entry(self): return self.code_at + (self.t['fn'] - self.t['rng'][0])


    def record(self, m):
        """relocated triples for model m: (dst, src, len) with code/coef src -> staging (filled by page())."""
        e = tab_read(self.t['tab'] + m * self.t['stride'], self.t['stride'])
        out = []
        for k in range(0, self.t['stride'], 12):
            dst, src, ln = struct.unpack_from('<III', e, k)
            if not ln: continue
            nd = self.rebase(dst, self.win)
            assert nd != dst, 'unmapped dst %#x' % dst
            if self.x == 8 and XWORK[8] <= nd < XWORK[8] + self.t['work'][1]:     # X3: never write past WAH's 16 KiB
                ln = min(ln, XWORK[8] + X3_WORK_LEN - nd)
                if ln <= 0: continue
            if dst in (self.t['itcm'], self.t['dtcm']): src_new = self.staging + (0 if dst == self.t['itcm'] else 0x1000)
            else: src_new = src
            out.append((nd, src_new, ln, src))
        return out

    def page(self, src, ln=0x1000):
        """relocated copy of one module page (code or coef): aligned words inside the slot ranges rebased."""
        p = bytearray(sdram_src(src, ln)); n = 0
        for i in range(0, ln, 4):
            v = struct.unpack_from('<I', p, i)[0]; v2 = self.rebase(v, self.win)
            if v2 != v: struct.pack_into('<I', p, i, v2); n += 1
        return bytes(p), n

    def ctl(self, cur):
        """ctl struct copy with window pointers rebased."""
        c = bytearray(cur)
        for i in range(0, len(c) - 3, 4):
            v = struct.unpack_from('<I', c, i)[0]; v2 = self.rebase(v, self.win)
            if v2 != v: struct.pack_into('<I', c, i, v2)
        return bytes(c)


def table_bytes(cl):
    """relocated model table for the clone (same stride/layout as the stock table)."""
    out = bytearray()
    for m in range(cl.t['n']):
        e = bytearray(cl.t['stride'])
        for k, (d, s, ln, _o) in enumerate(cl.record(m)): struct.pack_into('<III', e, k * 12, d, s, ln)
        out += e
    return bytes(out)


# ------------------------------------------------------------------ emulator A/B test
REF = {}
REF0 = {}
def test(typ='DLY', models=None, nblk=6000, isolate=False, slot=6):
    from fw_audio import AudioEmu, SLOTS, LIVE
    from fw_render import pluck
    import math
    t = TYPES[typ]; blk = t['byte']
    CODE, CTL, PAR, TAB = 0x34000, 0x20070000, 0x20070180, 0x20070200   # ctl up to 0x140 B (MOD 0x11c)
    res = []
    if not isolate:
        for m in (models or range(t['n'])):
            if m in REF0: continue
            import fw_render
            a = AudioEmu(); fw_render.setup(a, 20); a.preload(typ, m)
            x = pluck(nblk * 8, t0=0.01, dur=0.3); REF0[m] = []
            for k in range(nblk):
                s = x[k * 8:k * 8 + 8]; REF0[m].append(a.block(t['fn'], s, s))
    for m in (models or range(t['n'])):
        import fw_render
        a = AudioEmu(); fw_render.setup(a, 20)                 # preset 6A: DLY/RVB params like the spillover renders
        cl = Clone(typ, slot, CODE, CTL, PAR, TAB)
        a.w8(CODE, cl.code()); a.w8(TAB, table_bytes(cl))
        a.preload(typ, m)
        for d, s, ln, s0 in cl.record(m):                     # what the loader does for a settled model
            if s == cl.staging or s == cl.staging + 0x1000:
                pg, npatch = cl.page(s0, ln); a.w8(d, pg)
            elif s: a.w8(d, a.r8(s, ln))
            else: a.w8(d, bytes(ln))
        for lo, ln, nb in cl.priv: a.w8(nb, a.r8(lo, ln))
        a.w8(CTL, cl.ctl(a.r8(t['priv'][0][0], t['priv'][0][1])))
        if isolate:                                           # original slot memory garbled: clone must not use it
            for lo, ln in ((t['itcm'], 0x1000), (t['dtcm'], 0x1000), t['work']): a.w8(lo, b'\x5a' * ln)
            for lo, ln in t['priv']: a.w8(lo, b'\x5a' * ln)
        x = pluck(nblk * 8, t0=0.01, dur=0.3)
        wet = 0.0; interf = 0.0
        err = 0.0; e1 = e2 = 0.0
        IN2 = (0x20066000, 0x20066040); OUT2 = (0x20066080, 0x200660c0)
        for k in range(nblk):
            s = x[k * 8:k * 8 + 8]
            o1 = REF[m][k] if isolate else a.block(t['fn'], s, s)
            if not isolate:
                REF.setdefault(m, []).append(o1)
                if o1 != REF0[m][k]: interf = max(interf, max(abs(p - q) for p, q in zip(o1[0] + o1[1], REF0[m][k][0] + REF0[m][k][1])))
            a.w8(IN2[0], struct.pack('<8f', *s)); a.w8(IN2[1], struct.pack('<8f', *s))
            a.call(cl.entry(), IN2[0], IN2[1], OUT2[0], OUT2[1], limit=2_000_000)
            o2 = struct.unpack('<8f', a.r8(OUT2[0], 32)), struct.unpack('<8f', a.r8(OUT2[1], 32))
            for p, q in zip(o1[0] + o1[1], o2[0] + o2[1]):
                err = max(err, abs(p - q)); e1 += p * p
            if k * 8 > 0.35 * 48000: wet += sum(v * v for v in o1[0])
        res.append((m, max(err, interf), math.sqrt(wet / (nblk * 8)), cl.stats))
        if interf: print('  INTERFERENCE: original output changes when the clone runs (max %.3g)' % interf)
        print('  %s model %2d: max |orig - clone| = %.3g  (rms after the pluck = wet tail %.4f)  clone %s' % (typ, m, err, res[-1][2], cl.stats))
    return res


if __name__ == '__main__':
    if sys.argv[1:2] == ['test']:
        typ = sys.argv[2] if len(sys.argv) > 2 else 'DLY'
        ms = [int(v) for v in sys.argv[3].split(',')] if len(sys.argv) > 3 and sys.argv[3] != '-' else None
        x = int(sys.argv[4]) if len(sys.argv) > 4 else 6                 # 8 = X3 (WAH windows): allow-listed models only
        if x == 8 and ms is None: ms = X3_OK[typ]
        r = test(typ, ms, slot=x)
        print('isolation (original slot ITCM/DTCM/work/ctl garbled, clone vs stored original output):')
        r += test(typ, [m for m, _, rms, _ in r if rms > 0][:2], isolate=True, slot=x)
        print('ALL BIT-EXACT (%d/%d models with wet signal)' % (sum(rms > 0 for _, _, rms, _ in r), len(r)) if all(e == 0 for _, e, _, _ in r) else 'DIFFERENCES')


# ------------------------------------------------------------------ build-time assets for the blob (M6)
ASSETS_LO, ASSETS_HI = 0x35800, 0x38000      # 2026-12-27: -2 KiB for the X3 clones (blob ends at ASSETS_LO)
XTYPES = ['DLY', 'RVB', 'EFX', 'MOD']   # payload type = index + 1 (F6 2026-12-20: EFX/MOD clones bit-exact, all models 1..35)
PARAM = {'DLY': (61, 9), 'RVB': (70, 5), 'EFX': (20, 7), 'MOD': (54, 7)}  # (count byte offset, count+params bytes) [STATIC]
# F6: model tables + initial ctl/par images do not fit ITCM with 4 types -> data pack in the flash gap (stream DATA_STREAM),
# copied once to SDRAM DATA_HOME by xslot_data_init() (preset-load hook, main context; never read from XIP in the IRQ)
DATA_STREAM, DATA_HOME, DATA_MAX = 0x530000, 0x80660000, 0x8000   # SDRAM home must end below XAUX[8]


def xaddr(x):
    a, h = XAUX[x], XHOT[x]
    return dict(staging=a, fakeptr=h, fakelive=h + 0x40, out=h + 0x100,
                ctl={t: h + 0x200 + i * 0x200 for i, t in enumerate(XTYPES)},           # ctl up to 0x140 B (EFX)
                par={t: h + 0x380 + i * 0x200 for i, t in enumerate(XTYPES)})         # par up to 0x2c B


def emit_assets(out_bin, out_h):
    """clones (code + relocated tables + initial ctl/par images) at fixed ITCM addresses 0x36000.."""
    import glob
    blob = bytearray(); hdr = ['/* generated by tools/fw_slot_clone.py emit - do not edit */', '#define XS_NTYPES %d' % len(XTYPES)]
    pos = ASSETS_LO
    def put(data, align=4):
        nonlocal pos, blob
        pad = (-pos) % align; blob += bytes(pad); pos += pad
        a = pos; blob += data; pos += len(data); return a
    dblob = bytearray(16)                               # data pack: header {magic, len, crc32 of the rest, 0} + tables/images
    def dput(data):
        nonlocal dblob
        dblob += bytes((-len(dblob)) % 4); a = DATA_HOME + len(dblob); dblob += data; return a
    rows = []
    for x in (6, 7, 8):
        ad = xaddr(x)
        for ti, typ in enumerate(XTYPES):
            t = TYPES[typ]
            if x == 8 and typ not in X3_TYPES: rows.append((x, typ, 0, 0, 0, 0, 0, 0, {})); continue
            code_at = (pos + 3) & ~3
            cl = Clone(typ, x, code_at, ad['ctl'][typ], ad['par'][typ], 0)
            tab_at = None
            code = cl.code()
            # literal 0x20003688 (live pointer table) -> this slot's fake pointer table
            cl2 = Clone(typ, x, code_at, ad['ctl'][typ], ad['par'][typ], 0)
            cl2.priv = cl.priv + [(0x20003688, 4, ad['fakeptr'])]
            tab_at = DATA_HOME + len(dblob) + ((-len(dblob)) % 4)
            cl2.tab_at = tab_at
            code = cl2.code()
            put(code)
            tab = table_bytes(cl2); a_tab = dput(tab)
            assert a_tab == tab_at, (hex(a_tab), hex(tab_at))
            ctl0 = cl2.ctl(tab_read(t['priv'][0][0], t['priv'][0][1])); a_ctl = dput(ctl0)
            par0 = tab_read(t['priv'][1][0], t['priv'][1][1]); a_par = dput(par0)
            rows.append((x, typ, cl2.entry(), a_tab, a_ctl, len(ctl0), a_par, len(par0), cl2.stats))
    assert pos <= ASSETS_HI, 'assets overflow %#x' % pos
    open(out_bin, 'wb').write(bytes(blob))
    import zlib
    dblob += bytes((-len(dblob)) % 4); assert len(dblob) <= DATA_MAX, 'data pack overflow %#x' % len(dblob)
    struct.pack_into('<III', dblob, 0, 0x54445358, len(dblob), zlib.crc32(bytes(dblob[16:])))     # 'XSDT'
    open(out_bin.replace('.bin', '_data.bin'), 'wb').write(bytes(dblob))
    hdr += ['#define XS_DATA_FLASH 0x%x' % (0x60040000 + DATA_STREAM), '#define XS_DATA_HOME 0x%x' % DATA_HOME,
            '#define XS_DATA_LEN 0x%x' % len(dblob), '#define XS_DATA_MAGIC 0x54445358u']
    hdr.append('struct xs_type { u32 entry, tab, ctl0, ctl_len, par0, par_len, ctl, par; };')
    hdr.append('/* [slot 6|7|8 (X3)][type]; entry 0 = type not available in that slot */')
    hdr.append('#define XS_TYPES_INIT { \\')
    for x in (6, 7, 8):
        ad = xaddr(x)
        hdr.append('  { ' + ', '.join('{ 0x%x, 0x%x, 0x%x, %d, 0x%x, %d, 0x%x, 0x%x }' % (r[2], r[3], r[4], r[5], r[6], r[7], ad['ctl'][r[1]], ad['par'][r[1]])
                                    for r in rows if r[0] == x) + ' }, \\')
    hdr.append('}')
    m64 = lambda l: sum(1 << m for m in l)
    hdr += ['#define XS3_OK_EFX 0x%xull' % m64(X3_OK['EFX']), '#define XS3_OK_MOD 0x%xull' % m64(X3_OK['MOD']),
            '#define XS3_WORK_LEN 0x%x' % X3_WORK_LEN]
    for x in (6, 7, 8):
        ad = xaddr(x); n = x - 6
        hdr += ['#define XS%d_STAGING 0x%x' % (n, ad['staging']), '#define XS%d_FAKEPTR 0x%x' % (n, ad['fakeptr']),
                '#define XS%d_FAKELIVE 0x%x' % (n, ad['fakelive']), '#define XS%d_OUT 0x%x' % (n, ad['out']),
                '#define XS%d_ITCM 0x%x' % (n, XWIN[x][0]), '#define XS%d_DTCM 0x%x' % (n, XWIN[x][1]),
                '#define XS%d_WORK 0x%x' % (n, XWORK[x]), '#define XS%d_AUX 0x%x' % (n, XEXTRA[x])]
    for typ in XTYPES:
        t = TYPES[typ]
        hdr += ['/* %s */' % typ]
    hdr.append('struct xs_orig { u32 tab, stride, n, itcm, dtcm, work, work_len, extra, extra_len; u8 byte, pcount, plen; };')
    hdr.append('#define XS_ORIG_INIT { ' + ', '.join('{ 0x%x, 0x%x, %d, 0x%x, 0x%x, 0x%x, 0x%x, 0x%x, 0x%x, %d, %d, %d }' % (
        TYPES[ty]['tab'], TYPES[ty]['stride'], TYPES[ty]['n'], TYPES[ty]['itcm'], TYPES[ty]['dtcm'], TYPES[ty]['work'][0], TYPES[ty]['work'][1],
        (TYPES[ty]['extra'] or [(0, 0)])[0][0], (TYPES[ty]['extra'] or [(0, 0)])[0][1], TYPES[ty]['byte'], PARAM[ty][0], PARAM[ty][1]) for ty in XTYPES) + ' }')
    open(out_h, 'w').write('\n'.join(hdr) + '\n')
    return rows, pos - ASSETS_LO


if __name__ == '__main__' and sys.argv[1:2] == ['emit']:
    rows, n = emit_assets(sys.argv[2], sys.argv[3])
    for r in rows: print('slot %d %s entry %#x tab %#x ctl0 %#x par0 %#x %s' % (r[0], r[1], r[2], r[3], r[4], r[6], r[8]))
    print('assets %d B at %#x' % (n, ASSETS_LO))
