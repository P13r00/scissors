#!/usr/bin/env python3
"""MG-30 Gen2 preset (.mg30patch) parser. Field names/tags: notes/preset_format.md.

Usage:
  preset.py summary FILE            one line per record (slot, name, scene-1 chain)
  preset.py show FILE [SLOT]        decoded fields of one record (default: first)
  preset.py diff A B [SLOTA SLOTB]  field-aware byte diff of two records
  preset.py stats FILE              value ranges per chunk offset over the whole bank (for mapping)
Record = u32 slot + 3 scene chunks of 142 B + IR part (flag/name, 8 KiB IR, 1200 B tail).
"""
import re, struct, sys, os, collections

REC, CHUNK = 9902, 142
BLOCKS = ['WAH', 'CMP', 'EFX', 'AMP', 'EQ', 'GATE', 'MOD', 'DLY', 'RVB', 'IR', 'S/R', 'PATCH']
CATEGORY = {'WAH': 'WAH', 'CMP': 'CMP', 'EFX': 'EFX (list A)', 'AMP': 'AMP', 'EQ': 'EQ', 'GATE': 'GATE',
            'MOD': 'MOD', 'DLY': 'DLY (list A)', 'RVB': 'RVB', 'IR': 'IR/CAB', 'S/R': 'S/R', 'PATCH': 'PATCH LEVEL'}
EXP_TARGETS = ['none', 'WAH', 'EFX', 'AMP', 'MOD', 'DLY', 'RVB']  # fw table 0x11e38; >6 -> none
FLAG93 = ['par2', 'par3', 'wah', 'cmpALT', 'efxALT', 'modALT', 'rvbALT']
CTRL_ACTIONS = ['none', 'TAP', 'CMP', 'GATE', 'EFX', 'EQ', 'S/R', 'MOD', 'DLY', 'RVB', 'scene step', '0xd', 'WAH',
                '0x10', '0x11']  # fw table 0x29424, notes/firmware.md B5

# Param area 12..88: per block (block-id order) 1 count byte + CAP[b] param slots `[STATIC]` (bank stats + CC echo)
CAP = [2, 4, 6, 8, 12, 4, 6, 8, 4, 6, 3, 2]
PAREA = {}  # block -> (count_off, first_param_off)
_o = 12
for _b, _n in zip(BLOCKS, CAP):
    PAREA[_b] = (_o, _o + 1)
    _o += 1 + _n
assert _o == 89


def cc_for(off):
    """MIDI CC the unit uses for chunk byte OFF (0..11 block bytes, params: off minus count bytes so far)."""
    if off < 12:
        return off
    k = sum(1 for b in BLOCKS if PAREA[b][0] <= off)
    return None if any(PAREA[b][0] == off for b in BLOCKS) else off - k


# chunk-relative field map; (start, length, name, tag)
FIELDS = [(i, 1, 'block.' + b, 'STATIC') for i, b in enumerate(BLOCKS)] + \
    [(PAREA[b][0], 1, b + '.nparams', 'STATIC') for b in BLOCKS] + \
    [(PAREA[b][1], n, b + '.param', 'STATIC') for b, n in zip(BLOCKS, CAP)] + [
    (89, 1, 'global89 (19..86)', 'HYP'), (90, 1, 'g90 (0/3)', 'HYP'), (91, 1, 'g91 (0/1)', 'HYP'),
    (92, 1, 'g92 (1..125, BPM?)', 'HYP'),
    (93, 1, 'flags: b0/b1 parallel member2/3, b2 WAH on, b3 CMP-alt, b4 EFX-alt, b5 MOD-alt, b6 RVB-alt', 'STATIC fw'),
    (94, 12, 'block order', 'STATIC'),
    (106, 16, 'name', 'STATIC'),
    (122, 1, 'CTRL assign (fw +0x7a)', 'STATIC fw'),
    (123, 1, 'EX.KEYA action (CTRL table)', 'STATIC fw'), (124, 1, 'EX.KEYB action (CTRL table)', 'STATIC fw'),
    (125, 1, 'EXP1 target (lo: blk, hi: param)', 'STATIC fw'), (126, 1, 'EXP2 target (lo: blk, hi: param)', 'STATIC fw'),
]


def field_of(off):
    for s, n, name, _ in FIELDS:
        if s <= off < s + n:
            return name + ('' if n == 1 else '[%d]' % (off - s))
    return '?'


def load_models():
    p = os.path.join(os.path.dirname(__file__), '..', 'notes', 'model_ids.md')
    cats, cur = {}, None
    for line in open(p, encoding='utf-8'):
        m = re.match(r'### (.+?) — catalog field', line)
        if m:
            cur = m.group(1)
            continue
        if cur and re.match(r'0=BYPASS', line):
            cats[cur] = {int(k): v for k, v in re.findall(r'(\d+)=([^,]+?)(?:,|$)', line.strip())}
            cur = None
    return cats


MODELS = load_models()
CAB_PERM = [0] + [v + 1 for v in list(range(0, 9)) + [21, 22, 23, 24] + list(range(9, 21))]  # UI idx -> device value [HYPOTHESIS]


def block_str(blk, v):
    model, off = v & 0x3F, bool(v & 0x40)
    if blk == 'IR':  # device value -> UI index via QuickTone permutation (model_ids.md "CAB is permuted")
        model = CAB_PERM.index(model) if model in CAB_PERM else model
    name = MODELS.get(CATEGORY[blk], {}).get(model, '#%d' % model)
    extra = ' b7' if v & 0x80 else ''
    return '%s:%s%s%s' % (blk, name, '' if not off else '(off)', extra)


def records(data):
    assert len(data) % REC == 0, 'size %d not a multiple of %d' % (len(data), REC)
    return [data[i:i + REC] for i in range(0, len(data), REC)]


def parse(rec):
    r = {'slot': struct.unpack_from('<I', rec, 0)[0], 'scenes': []}
    for s in range(3):
        c = rec[4 + s * CHUNK:4 + (s + 1) * CHUNK]
        order = list(c[94:106])
        r['scenes'].append({
            'raw': c,
            'blocks': {b: c[i] for i, b in enumerate(BLOCKS)},
            'amp_params': list(c[28:36]),
            'params': {b: list(c[PAREA[b][1]:PAREA[b][1] + c[PAREA[b][0]]]) for b in BLOCKS},
            'g89_92': list(c[89:93]),
            'routing': c[93],
            'order': [BLOCKS[i] if i < 12 else '#%d' % i for i in order],
            'name': c[106:122].split(b'\0')[0].decode('latin-1'),
            'ctrl': c[122],
            'fs2': c[126],
            'exk': (c[123], c[124]), 'exp': (c[125], c[126]),
        })
    r['ir_flag'] = struct.unpack_from('<I', rec, 0x1ae)[0]
    r['ir_name'] = rec[0x1b2:0x1d2].split(b'\0')[0].decode('latin-1')
    return r


def slotname(n):
    return '%d%s' % (n // 4 + 1, 'ABCD'[n % 4])


def cmd_summary(path):
    for rec in records(open(path, 'rb').read()):
        p = parse(rec)
        s = p['scenes'][0]
        chain = ' '.join(block_str(b, s['blocks'][b]) for b in s['order'] if not s['blocks'][b] & 0x40)
        print('%-3s %-16s r%d %s%s' % (slotname(p['slot']), s['name'], s['routing'], chain,
                                       '  IR=' + p['ir_name'] if p['ir_flag'] else ''))


def cmd_show(path, slot=None):
    recs = records(open(path, 'rb').read())
    rec = recs[slot] if slot is not None else recs[0]
    p = parse(rec)
    print('slot', p['slot'], slotname(p['slot']), '| IR flag', p['ir_flag'], p['ir_name'])
    for i, s in enumerate(p['scenes']):
        print('scene %d  name=%r routing=%d ctrl=%d(%s) fs2=%d' % (
            i + 1, s['name'], s['routing'], s['ctrl'],
            CTRL_ACTIONS[s['ctrl'] & 0x1f] if (s['ctrl'] & 0x1f) < len(CTRL_ACTIONS) else '?', s['fs2']))
        print('  order :', ' > '.join(s['order']))
        print('  blocks:', ', '.join(block_str(b, s['blocks'][b]) for b in BLOCKS))
        print('  params:', ' '.join('%s%s' % (b, s['params'][b]) for b in BLOCKS))
        act = lambda v: CTRL_ACTIONS[v & 0x1f] if (v & 0x1f) < len(CTRL_ACTIONS) else '?%d' % v
        expn = lambda v: '%s/p%d' % (EXP_TARGETS[v & 0xf] if (v & 0xf) < 7 else 'none', v >> 4)
        fl = [n for i, n in enumerate(FLAG93) if s['routing'] >> i & 1]
        print('  b93 flags:', fl or '-', '| EX.KEYA', act(s['exk'][0]), 'EX.KEYB', act(s['exk'][1]),
              '| EXP1', expn(s['exp'][0]), 'EXP2', expn(s['exp'][1]))
        print('  89..92:', s['g89_92'], ' 127..141:', list(s['raw'][127:142]))


def cmd_diff(a, b, sa=0, sb=0):
    ra, rb = records(open(a, 'rb').read())[sa], records(open(b, 'rb').read())[sb]
    diffs = [i for i in range(REC) if ra[i] != rb[i]]
    print('%d bytes differ' % len(diffs))
    for i in diffs[:80]:
        if 4 <= i < 4 + 3 * CHUNK:
            sc, off = divmod(i - 4, CHUNK)
            cc = cc_for(off) if off < 89 else None
            where = 'scene%d+%-3d %s%s' % (sc + 1, off, field_of(off), '' if cc is None else ' (CC%d)' % cc)
        elif i < 4:
            where = 'slot'
        elif i < 0x1fe:
            where = 'IR flag/name'
        elif i < 0x21fe:
            where = 'IR data'
        else:
            where = 'IR tail'
        print('  @%-5d %-44s %3d -> %3d' % (i, where, ra[i], rb[i]))
    if len(diffs) > 80:
        print('  ... (%d more)' % (len(diffs) - 80))


def cmd_stats(path):
    recs = records(open(path, 'rb').read())
    for off in range(CHUNK):
        vals = collections.Counter(r[4 + s * CHUNK + off] for r in recs for s in range(3))
        print('%3d %-36s n=%-3d min=%-3d max=%-3d top=%s' % (
            off, field_of(off), len(vals), min(vals), max(vals), vals.most_common(3)))


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == 'summary':
        cmd_summary(a[1])
    elif a[0] == 'show':
        cmd_show(a[1], int(a[2]) if len(a) > 2 else None)
    elif a[0] == 'diff':
        cmd_diff(a[1], a[2], *(int(x) for x in a[3:5]))
    elif a[0] == 'stats':
        cmd_stats(a[1])
