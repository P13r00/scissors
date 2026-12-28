#!/usr/bin/env python3
"""mg30ed — command-line editor for the patched MG-30 firmware features (M4). Works only with a patched image
(op 0x5A + extension tail, notes/fw_spec.md). DRY-RUN by default: writes the .syx it would send and prints it;
--live sends through tools/mg30_send.py (which logs replies) and parses the 0x5A replies.

  mg30ed.py info
  mg30ed.py read  <preset> [scene]                     extension tail state + payload
  mg30ed.py stomp <preset> L=DLY,RVB M=MOD C=AMP,IR [ctrl=stock|toggle|scene] [scene=0..2] [down=toggle|mom|tap+hold] [up=toggle|mom|tap+hold]
            [longD=DLY,RVB] [longU=MOD] [longt=600]   (F2/F5; then COMMIT)
  mg30ed.py exp <preset> <scene> [e1=DLY.3:0-99,router.blend:0-100] [e2=off]   F1 EXP maps (max 3 targets per pedal)
  mg30ed.py srmix <preset> <scene> on|off              F7 S/R return-mix mode
  mg30ed.py route <preset> <scene> B=DLY,RVB [split=AMP] [merge=RVB] [levelA=0] [levelB=-6] [off]
        -> emits the 4 routing bytes 131/132/133/135 as an op 0x0c edit of the EDIT buffer for that preset/scene
           (save on the unit afterwards) — routing lives in the 0x8e chunk, so it also travels with QuickTone exports.
  mg30ed.py xslot <preset> <scene> [X1=DLY:5@AMP|EFX:3@AMP|MOD:12@DLY] [X2=RVB:1@RVB] [X1=off] [p1=<hex>] [p2=<hex>] [budget=N] [--from F] [--tails T] [--force]
        -> extra slots X1/X2 (M6): TYPE:model@anchor (runs right after the anchor block, on its lane; model may be a name).
           @WAH+replace = the extra takes WAH's place (WAH skipped, its CPU weight freed); +toe = on/off follows the WAH toe switch.
           X1=EFX|MOD:m@WAH+replace with an allow-listed model runs in WAH's own memory (faster, frees X1's own memory).
           Params = that scene's own DLY/RVB/EFX/MOD params (from --from F, default the AllPatch backup) unless p1/p2=hex.
           Refuses when the provisional CPU weight sum exceeds the budget (firmware enforces the same, newest extra off).
  mg30ed.py xinfo | budget <instr>                    extra-slot state + load/budget (RAM) | set budget (M5 tuning)
  mg30ed.py feat [ui,edit,xslot,home,theme,spill,stomp2,exp,srmix | none | all] [--save]   USB enable flags (op 0x5A sub 10, RAM; no arg = read);
        --save also stores them as the power-on default in preset 127 scene 0's extension tail (payload 0x6c/0x6d = 'F',
        flags) + COMMIT (stored-slot write: dev.py feat --save takes a backup first)
  mg30ed.py lat <samples>                              router AMP-latency compensation (RAM only, for T-lat tuning)
  mg30ed.py peek <addr> <len<=64>
  mg30ed.py dumpram <addr> <len> <out.bin>   (batched read-only peeks, op 0x5A sub 5)
  mg30ed.py backup <out.bin>                           read all 128x3 tails (needs --live)
  mg30ed.py restore <in.bin>                           write back + COMMIT every preset that has a valid tail
Common: --live [--port DEV]   presets are 1-based on the unit display? -> here 0-based slot numbers (0..127)."""
import sys, os, struct, json, subprocess, time
sys.path.insert(0, os.path.dirname(__file__))
import mg30_sysex as SX

XS_FLAGS = {'replace': 1, 'toe': 2}                 # X descriptor byte +3 (issue #2)
IDS = {'WAH': 0, 'CMP': 1, 'EFX': 2, 'AMP': 3, 'EQ': 4, 'GATE': 5, 'MOD': 6, 'DLY': 7, 'RVB': 8, 'IR': 9, 'SR': 10, 'S/R': 10, 'PATCH': 11}
NAMES = {v: k for k, v in IDS.items() if k != 'S/R'}
LEVEL_DB = [0, -1, -2, -3, -4, -5, -6, -8, -10, -12, -15, -18, -24, -30, -40, None]
CTRL = {'stock': 0, 'toggle': 1, 'scene': 2}
import scissors_env as ENV
OUT = os.path.join(ENV.WORK, 'mg30ed') + os.sep


def nib(b): return bytes(x for v in b for x in (v >> 4, v & 15))
def unnib(b): return bytes(b[2 * i] << 4 | b[2 * i + 1] for i in range(len(b) // 2))
def m5a(mode, sub, body=b''): return SX.msg(0x5A, mode, bytes([sub]) + bytes(body))


LIST_IDS = dict(IDS, X1=12, X2=13, XT1=12, XT2=13)   # stomp lists: bits 12/13 = extra slots XT1/XT2 (stomp.c)
def ids(s):
    m = 0
    for x in filter(None, s.split(',')):
        m |= 1 << LIST_IDS[x.upper()]
    return m


def level_idx(db):
    if db in ('mute', '-inf'): return 15
    db = float(db)
    return min(range(15), key=lambda i: abs(LEVEL_DB[i] - db))


def route_bytes(args):
    kv = dict(a.split('=', 1) for a in args if '=' in a)
    if 'off' in args: return bytes([0, 0, 0, 0])
    mask = sum(1 << IDS[b.upper()] for b in filter(None, kv.get('B', '').split(',')))   # blocks only (no XT bits)
    sp = IDS[kv['split'].upper()] if 'split' in kv else 0xF
    mp = IDS[kv['merge'].upper()] if 'merge' in kv else 0xF
    la, lb = level_idx(kv.get('levelA', 0)), level_idx(kv.get('levelB', 0))
    return bytes([mask & 0xFF, (mask >> 8) | 0x10, sp | mp << 4, la | lb << 4])


def describe_route(b):
    b131, b132, b133, b135 = b
    if not b132 & 0x10: return 'routing off (stock)'
    mask = b131 | (b132 & 0xF) << 8
    f = lambda v: 'auto' if v == 0xF else NAMES.get(v, v)
    lv = lambda i: 'mute' if i == 15 else '%d dB' % LEVEL_DB[i]
    return 'B={%s} split=%s merge=%s A %s, B %s' % (','.join(NAMES[i] for i in range(12) if mask >> i & 1), f(b133 & 15), f(b133 >> 4),
                                                   lv(b135 & 15), lv(b135 >> 4))


MODE = {'toggle': 0, 'mom': 1, 'momentary': 1, 'tap+hold': 2, 'taphold': 2}
def stomp_payload(args):
    kv = dict(a.split('=', 1) for a in args if '=' in a)
    modes = MODE[kv.get('down', 'toggle')] | MODE[kv.get('up', 'toggle')] << 2          # F2: byte 7 bits 0-1 DOWN, 2-3 UP
    return struct.pack('<HHHBB', ids(kv.get('L', '')), ids(kv.get('M', '')), ids(kv.get('C', '')), CTRL[kv.get('ctrl', 'stock')], modes)


def long_payload(args):
    """F2 payload 0x38: u16 DOWN-long list, u16 UP-long list, threshold in 10 ms units (0 = 600 ms); None if not asked."""
    kv = dict(a.split('=', 1) for a in args if '=' in a)
    if not any(k in kv for k in ('longD', 'longU', 'longt')): return None
    t = int(kv.get('longt', 0)) // 10
    assert 0 <= t <= 255, 'longt in ms, 10..2550'
    return struct.pack('<HHB', ids(kv.get('longD', '')), ids(kv.get('longU', '')), t)


CNT = {'WAH': 12, 'CMP': 15, 'EFX': 20, 'AMP': 27, 'EQ': 36, 'GATE': 49, 'MOD': 54, 'DLY': 61, 'RVB': 70, 'IR': 75, 'SR': 82, 'S/R': 82, 'PATCH': 86}
ROUTER_P = {'blend': 0, 'a': 1, 'b': 2}
def exp_entries(spec):
    """F1: 'DLY.3:0-99,router.blend:0-100' -> 12 B (3 x {type, p, min, max}); 'off' -> zeros. Block params are 1-based
    (DLY.1 = scene byte count+1); 'live.<byte>' = raw scene byte 0x0c..0x5a; router targets blend / a / b (0..100)."""
    out = b''
    if spec != 'off':
        for e in spec.split(','):
            tgt, rng = e.rsplit(':', 1); lo, hi = (int(v) for v in rng.split('-'))
            blk, prm = tgt.split('.', 1)
            if blk.lower() == 'router': typ, p = 2, ROUTER_P[prm.lower()]
            elif blk.lower() == 'live': typ, p = 1, int(prm, 0)
            else: typ, p = 1, CNT[blk.upper()] + int(prm)
            if typ == 1: assert 0x0c <= p <= 0x5a, 'param byte %#x outside 0x0c..0x5a' % p
            assert 0 <= lo <= 127 and 0 <= hi <= 127
            out += bytes([typ, p, lo, hi])
    assert len(out) <= 12, 'max 3 targets per pedal'
    return out + bytes(12 - len(out))


def write_tail(n, s, off, data):
    return [m5a(1, 2, bytes([n, s, off + i, len(data[i:i + 64])]) + nib(data[i:i + 64])) for i in range(0, len(data), 64)]


def backup_msgs():
    return [m5a(0, 1, [n, s, off, 57]) for n in range(128) for s in range(3) for off in (0, 57)]


def backup_image(rx):
    """READ replies -> 128x3 raw tails (0x72 B each). T1: only VALID tails are kept; a STALE one (scene changed after
    signing, e.g. QuickTone) would be re-signed as valid by a restore -> stored as empty instead."""
    img = bytearray(128 * 3 * 0x72); bad = set()
    for r in rx:
        if r[0] == 1:
            k = r[1] * 3 + r[2]; o = k * 0x72 + r[3]; img[o:o + r[4]] = unnib(r[6:6 + 2 * r[4]])
            if r[5] != 1: bad.add(k)
    for k in bad: img[k * 0x72:(k + 1) * 0x72] = bytes(0x72)
    return bytes(img)


def restore_msgs(img):
    msgs = []
    for n in range(128):
        used = False
        for s in range(3):
            t = img[(n * 3 + s) * 0x72:(n * 3 + s + 1) * 0x72]
            if t[0] == 0xE7: msgs += write_tail(n, s, 4, t[4:]); used = True
        if used: msgs.append(m5a(1, 3, [n]))
    return msgs


def send(msgs, name, live, port=None):
    os.makedirs(OUT, exist_ok=True)
    f = OUT + '%s_%s_%06d.syx' % (name, time.strftime('%Y%m%d_%H%M%S'), int(time.time() * 1e6) % 1000000)
    open(f, 'wb').write(b''.join(msgs))
    if not live:
        print('DRY-RUN: %d messages -> %s' % (len(msgs), f))
        for m in msgs[:12]: print('  ', m.hex(' '))
        return []
    log = f[:-4] + '.jsonl'
    import mg30_send as MS                                   # in-process (also inside the packaged program)
    MS.send_messages(msgs, True, port, log, label=[f])
    return [bytes.fromhex(j['msg']) for j in map(json.loads, open(log)) if j['dir'] == 'in'] if os.path.exists(log) else []


def replies(rx, sub):
    return [r[6:-1] for r in rx if r[:5] == b'\xf0\x43\x58\x70\x5a' and r[6] in (sub, 0x7F)]


TAILS = None   # newest backups/presets/*.tails.bin (mg30ed backup) = stored tails for the budget check; --tails F overrides
a_tails = None
def tail_payload(n, s):
    import glob
    f = a_tails or TAILS or max(glob.glob(os.path.join(ENV.BACKUPS, '*.tails.bin')) or [None], key=lambda x: os.path.getmtime(x) if x else 0)
    if not f: return None
    t = open(f, 'rb').read()[(n * 3 + s) * 0x72:(n * 3 + s + 1) * 0x72]
    return t[4:] if t[0] == 0xE7 else None


XS_TYPES = {'DLY': (1, 61, 9), 'RVB': (2, 70, 5), 'EFX': (3, 20, 7), 'MOD': (4, 54, 7)}   # payload type code, scene param offset, param bytes (F6)
PL_X = (0x08, 0x20)
WAH_MEM_SLOTS = 1   # issue #2 step 2: X1 EFX/MOD @WAH+replace (allow-listed) runs in WAH's own memory (firmware WAH_MEM_SLOTS)


def x3_ok():
    """allow-listed X3 models per type (generated header: work RAM footprint fits WAH's 16 KiB) -> {'EFX': set, 'MOD': set}"""
    import re
    h = open(os.path.join(os.path.dirname(os.path.realpath(__file__)), 'fwpatch', 'xslot_assets.h')).read()
    return {t: {m for m in range(64) if int(re.search(r'XS3_OK_%s (0x[0-9a-f]+)' % t, h).group(1), 16) >> m & 1} for t in ('EFX', 'MOD')}
XS_CODE_T = {1: 'DLY', 2: 'RVB', 3: 'EFX', 4: 'MOD'}
ALLPATCH = os.path.join(ENV.BACKUPS, '20261213_gen2_v105_MG30AllPatch.mg30patch')
a_from = None


def weights():
    if ENV.IN_REPO and os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fwpatch', 'gen_tables.py')):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/fwpatch')
        import gen_tables as GT                                  # development: computed from the measurements
        return GT
    import json, types                                           # packaged / outside the repo: exported table
    return types.SimpleNamespace(**json.load(open(ENV.data('weights.json'))))


def scene_chunk(n, s, src=None):
    import preset as PR
    recs = PR.records(open(src or ALLPATCH, 'rb').read())
    r = next((x for x in recs if struct.unpack_from('<I', x, 0)[0] == n), None)
    if r is None: raise SystemExit('preset %d not in %s' % (n, src or ALLPATCH))
    return r[4 + s * PR.CHUNK:4 + (s + 1) * PR.CHUNK]


def model_num(typ, v):
    if v.isdigit(): return int(v)
    import preset as PR
    cat = PR.MODELS.get(PR.CATEGORY[typ], {})
    hit = [k for k, name in cat.items() if name.upper().replace(' ', '') == v.upper().replace(' ', '')]
    if not hit: raise SystemExit('%s model %r unknown (%s)' % (typ, v, ', '.join('%d=%s' % kv for kv in sorted(cat.items()))))
    return hit[0]


def chain_load(chunk, GT):
    w = lambda t, m: GT.W[t][m if m < len(GT.W[t]) else 0]
    return GT.RESIDENT + sum(w(t, chunk[GT.W_BYTE[t]] & 0x3f) for t in GT.W_TYPES), w


def xslot_payload(n, s, args, src=None, force=False, count_other=True):
    """-> ([(payload offset, 24 B)], report). Model number = stock catalog index (0 = BYPASS in the catalog lists)."""
    kv = dict(x.split('=', 1) for x in args if '=' in x)
    GT = weights(); budget = int(kv.get('budget', GT.BUDGET))
    chunk = scene_chunk(n, s, src)
    load, w = chain_load(chunk, GT)
    out, rep = [], ['preset %d scene %d: chain weight %d (%s)' % (n, s, load, GT.NOTE.split(' (')[0])]
    wah_free = False                                # WAH's weight comes off once (+replace or X3)
    for i, key in enumerate(('X1', 'X2')):        # the slot NOT named here stays as stored -> counts in the budget too
        if key in kv or not count_other: continue
        try: other = tail_payload(n, s)
        except Exception: other = None
        if other and other[PL_X[i]] in XS_CODE_T:
            t_ = XS_CODE_T[other[PL_X[i]]]; wx = w(t_, other[PL_X[i] + 1]) + GT.XS_OVH
            if other[PL_X[i] + 3] & 1 and other[PL_X[i] + 2] == 0 and not wah_free: wx -= w('WAH', chunk[0] & 0x3f); wah_free = True   # stored +replace
            load += wx
            rep.append('%s stays %s model %d (from %s), weight %d -> load %d' % (key, t_, other[PL_X[i] + 1], os.path.basename(a_tails or TAILS), wx, load))
    for i, key in enumerate(('X1', 'X2')):
        if key not in kv: continue
        if kv[key] == 'off':
            out.append((PL_X[i], bytes(24))); rep.append('%s off' % key); continue
        typ, rest = kv[key].split(':'); typ = typ.upper()
        mdl, anc = rest.split('@') if '@' in rest else (rest, 'PATCH')
        anc, *opts = anc.split('+')                     # issue #2: @WAH+replace(+toe)
        bad = [o for o in opts if o.lower() not in XS_FLAGS]
        if bad: raise SystemExit('unknown option %s (options: %s)' % ('+'.join(bad), '+'.join(XS_FLAGS)))
        flags = sum(XS_FLAGS[o.lower()] for o in set(opts))
        code, poff, plen = XS_TYPES[typ]
        m = model_num(typ, mdl); anc_id = IDS[anc.upper()]
        if flags and anc_id != 0: raise SystemExit('+replace / +toe only with anchor WAH (@WAH)')
        if typ in ('EFX', 'MOD') and m == 0: raise SystemExit('%s model 0 = bypass: not usable as an extra' % typ)
        par = bytes.fromhex(kv['p%d' % (i + 1)]) if 'p%d' % (i + 1) in kv else chunk[poff:poff + plen]
        assert len(par) == plen, '%s params need %d bytes' % (typ, plen)
        wx = w(typ, m) + GT.XS_OVH
        if flags & 1 and not wah_free: wx -= w('WAH', chunk[0] & 0x3f); wah_free = True   # replaces WAH (firmware: rep_wah)
        load += wx
        out.append((PL_X[i], bytes([code, m, anc_id, flags]) + par + bytes(20 - plen)))
        wm = i < WAH_MEM_SLOTS and flags & 1 and anc_id == 0 and typ in ('EFX', 'MOD') and m in x3_ok()[typ]
        rep.append('%s = %s model %d %s %s%s%s, params %s, weight %d -> load %d / budget %d' % (key, typ, m, 'in place of' if flags & 1 else 'after',
                   anc.upper(), ''.join(' +' + o for o, b in XS_FLAGS.items() if flags & b), ' (runs in WAH\'s memory)' if wm else '', par.hex(), wx, load, budget))
    if load > budget:
        rep.append('OVER BUDGET (%d > %d): the firmware would keep the newest extra bypassed%s' % (load, budget, '' if force else ' -> refused (--force to send anyway)'))
        if not force: return None, '\n'.join(rep)
    return out, '\n'.join(rep)


def describe_xinfo(r):
    if r[0] == 0x7F: return 'error sub %d code %d' % (r[1], r[2])
    ld = r[3] << 14 | r[4] << 7 | r[5]; bu = r[6] << 14 | r[7] << 7 | r[8]
    s = 'extras active %s, refused (budget) %s, load %d / budget %d (%.0f %%)' % (
        bin(r[1]), bin(r[2]), ld, bu, 100.0 * ld / bu if bu else 0)
    if len(r) > 10:                      # core7 S2 runtime guard
        s += ' | overrun guard: shed level %d (%s), events %d%s' % (r[9], ('none', 'tails off', 'X2 off', 'X2+X1 off')[r[9] & 3],
                                                                  r[10], '+' if r[10] == 127 else '')
    return s


def commit_guard(ns, live):
    """core7c (e): COMMIT (op 0x5A sub 3 -> stock FW_PERSIST) stores the CURRENT RAM preset incl. unsaved edits [HW 12-20, 22C].
    Before a live COMMIT of the selected preset: compare its edit buffer (op 0x0c read) with the stored flash page
    (0x61f00000 + n*0x1000, 3 x 0x100: chunk 0x8e + tail; read-only PEEK) -> differences = unsaved edits -> refuse unless
    --commit-anyway. Other presets: nothing to check (their RAM image = flash)."""
    if not live or '--commit-anyway' in sys.argv: return
    err = commit_check(ns)
    if err: sys.exit(err + '\nSave or reselect the preset first, or re-run with --commit-anyway.')


def exp_mapped(tail):
    """core7d: scene bytes an F1 EXP map drives (type 1 entries) in a stored/RAM extension tail (0x8e.. of a scene slot)."""
    if len(tail) < 4 + 0x58 or tail[0] != 0xE7: return set()
    pl = tail[4:]
    return {pl[0x41 + 4 * i] for i in range(6) if pl[0x40 + 4 * i] == 1}


def commit_check(ns, unit=None):
    """-> None if no preset in ns is the selected one with unsaved edits, else a one-line description (TUI uses this).
    core7d: bytes driven by an EXP map of that scene (F1, stored or RAM tail) are ignored: the pedal moves them in the
    edit buffer, so they differ from flash without being an edit (owner 12-21)."""
    sys.path.insert(0, os.path.dirname(__file__)); import mg30_cpu as C
    u = unit or C.Unit(); cur = u.info()['preset']
    rd = lambda a, n: b''.join(u.peek(a + i, min(64, n - i)) for i in range(0, n, 64))
    def done():
        if unit is None:
            try: (u.port.close() if hasattr(u, 'port') else os.close(u.fd))   # 12-27: Unit holds a port object since the
            except Exception: pass                                            # raw/rtmidi port layer (os.close(u.fd) failed silently -> COMMIT EBUSY)
    for n in sorted(set(ns)):
        if n != cur: continue
        ed = u.edit_read(n); diffs = []; ign = []
        for sc in range(3):
            fl = rd(0x61f00000 + n * 0x1000 + sc * 0x100, 0x8e + 4 + 0x58)
            mp = exp_mapped(fl[0x8e:]) | exp_mapped(rd(0x80190000 + n * 0x300 + sc * 0x100 + 0x8e, 4 + 0x58))
            for k in range(0x8e):
                if fl[k] == ed[sc][k]: continue
                (ign if k in mp else diffs).append('s%d:%d(%d->%d)' % (sc, k, fl[k], ed[sc][k]))
        if ign: print('commit guard: ignoring EXP-mapped bytes %s' % ' '.join(ign), file=sys.stderr)
        if diffs:
            done()
            return ('preset %d (selected) has UNSAVED edits in the edit buffer: %s%s -> COMMIT would store them' %
                    (n, ' '.join(diffs[:12]), ' ...' if len(diffs) > 12 else ''))
    done()
    return None


def main():
    a = sys.argv[1:]
    live = '--live' in a; port = a[a.index('--port') + 1] if '--port' in a else None
    global a_from, a_tails
    a_from = a[a.index('--from') + 1] if '--from' in a else None
    a_tails = a[a.index('--tails') + 1] if '--tails' in a else None
    a = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--port', '--from', '--tails'))]
    if not a: sys.exit(__doc__)
    cmd = a[0]
    if cmd == 'info':
        for r in replies(send([m5a(0, 0)], 'info', live, port), 0):
            print('blob v%d features %#x ext v%d amp_lat %d preset %d scene %d' % (r[1], r[2] | r[3] << 7, r[4], r[5] << 7 | r[6], r[7], r[8]))
    elif cmd == 'read':
        n = int(a[1]); scenes = [int(a[2])] if len(a) > 2 else [0, 1, 2]
        msgs = [m5a(0, 1, [n, s, off, 57]) for s in scenes for off in (0, 57)]
        rx = replies(send(msgs, 'read', live, port), 1)
        for s in scenes:
            mine = [r for r in rx if r[0] == 1 and r[1] == n and r[2] == s]
            parts = sorted((r[3], unnib(r[6:])) for r in mine)
            if parts:
                t = b''.join(p for _, p in parts); st = mine[0][5]          # this scene's own state (was rx[0]: scene 0's for all)
                print('preset %d scene %d: %s  payload %s' % (n, s, ['NONE', 'VALID', 'STALE'][st], t[4:16].hex()))
    elif cmd == 'stomp':
        n = int(a[1]); kv = dict(x.split('=', 1) for x in a[2:] if '=' in x); s = int(kv.get('scene', 0))   # F5: per-scene lists
        pl = stomp_payload(a[2:]); lp = long_payload(a[2:])
        print('stomp payload scene %d' % s, pl.hex(), '(L,M,C masks LE, ctrl mode, F2 modes)' + (', long lists %s' % lp.hex() if lp else ''))
        msgs = write_tail(n, s, 4, pl) + (write_tail(n, s, 4 + 0x38, lp) if lp else [])
        commit_guard([n], live); send(msgs + [m5a(1, 3, [n])], 'stomp%d' % n, live, port)
    elif cmd == 'exp':                                   # F1: mg30ed.py exp <preset> <scene> e1=DLY.3:0-99,router.blend:0-100 e2=off
        n, s = int(a[1]), int(a[2]); kv = dict(x.split('=', 1) for x in a[3:] if '=' in x); msgs = []
        for i, key in enumerate(('e1', 'e2')):
            if key in kv:
                d = exp_entries(kv[key]); print('%s: %s' % (key.upper(), d.hex(' '))); msgs += write_tail(n, s, 4 + 0x40 + 12 * i, d)
        if not msgs: sys.exit('give e1=... and/or e2=...')
        commit_guard([n], live); send(msgs + [m5a(1, 3, [n])], 'exp%d' % n, live, port)
    elif cmd == 'srmix':                                 # F7: mg30ed.py srmix <preset> <scene> on|off
        n, s, v = int(a[1]), int(a[2]), a[3]
        commit_guard([n], live); send(write_tail(n, s, 4 + 0x58, bytes([1 if v == 'on' else 0])) + [m5a(1, 3, [n])], 'srmix%d' % n, live, port)
    elif cmd == 'route':
        n, s = int(a[1]), int(a[2]); rb = route_bytes(a[3:])
        print('scene bytes 131/132/133/135 =', rb.hex(' '), '->', describe_route(rb))
        print('NOTE: write these 4 bytes into the 0x8e chunk of preset %d scene %d with tools/mg30_sysex.py edit_sequence '
              '(op 0x0c edit buffer) or a full 0x0b preset write; then save on the unit.' % (n, s))
        rec_edit = {131: rb[0], 132: rb[1], 133: rb[2], 135: rb[3]}
        print('edit_sequence patches:', ' '.join('%d:%d:%#04x' % (s, k, v) for k, v in rec_edit.items()))
    elif cmd == 'xslot':
        n, s = int(a[1]), int(a[2])
        pl, rep = xslot_payload(n, s, a[3:], src=a_from, force='--force' in sys.argv)
        print(rep)
        if pl is None: sys.exit(1)
        msgs = []
        for off, d in pl: msgs += write_tail(n, s, 4 + off, d)
        if '--ram' in sys.argv:          # 12-27: RAM image only (no COMMIT = no flash write; gone at power-off, kept by SAVE on the unit)
            send(msgs, 'xslot%d_%d_ram' % (n, s), live, port)
        else: commit_guard([n], live); send(msgs + [m5a(1, 3, [n])], 'xslot%d_%d' % (n, s), live, port)
    elif cmd in ('xinfo', 'budget'):
        if cmd == 'budget':
            v = int(a[1]); assert 1000 <= v < 1 << 21
            m = m5a(1, 7, [v >> 14 & 127, v >> 7 & 127, v & 127])
        else: m = m5a(0, 6)
        for r in replies(send([m], cmd, live, port), cmd == 'budget' and 7 or 6): print(describe_xinfo(r))
    elif cmd == 'feat':
        F = {'ui': 1, 'edit': 2, 'xslot': 4, 'home': 8, 'theme': 16, 'spill': 32, 'stomp2': 64, 'exp': 128, 'srmix': 256, 'move9': 512, 'xed': 1024}
        if len(a) < 2: v = None
        elif a[1] == 'none': v = 0
        elif a[1] == 'all': v = sum(F.values())
        else: v = sum(F[x] for x in a[1].split(','))
        # write = 2 data bytes (bits 0..6, 7..13; core6 firmware reads the first only); read = old 1-byte 0x7f form
        msgs = [m5a(1, 10, [0x7f] if v is None else [v & 127, v >> 7 & 127])]
        if '--save' in sys.argv and v is not None:
            msgs += write_tail(127, 0, 4 + 0x6b, bytes([v >> 7 & 127, ord('F'), v & 127])) + [m5a(1, 3, [127])]
        if '--save' in sys.argv and v is not None: commit_guard([127], live)
        for r in replies(send(msgs, 'feat', live, port), 10):
            if r[0] == 0x7F: print('error sub %d code %d' % (r[1], r[2])); continue
            fl = r[1] | (r[4] << 7 if len(r) > 4 else 0); lk = r[2] | (r[5] << 7 if len(r) > 5 else 0)
            print('flags %s | linked %s%s' % (','.join(k for k, b in F.items() if fl & b) or 'none', ','.join(k for k, b in F.items() if lk & b),
                  ' | POWER-ON ESCAPE active (CTRL held at boot: saved flags skipped)' if len(r) > 3 and r[3] else ''))
    elif cmd == 'lat':
        v = int(a[1]); assert 0 <= v < 512
        send([m5a(1, 4, [v >> 7, v & 127])], 'lat', live, port)
    elif cmd == 'peek':
        ad, ln = int(a[1], 0), int(a[2]); assert ln <= 64
        for r in replies(send([m5a(0, 5, [ad & 127, ad >> 7 & 127, ad >> 14 & 127, ad >> 21 & 127, ad >> 28, ln])], 'peek', live, port), 5):
            print('%#x: %s' % (ad, unnib(r[1:]).hex(' ')))
    elif cmd == 'dumpram':
        ad, ln = int(a[1], 0), int(a[2], 0)
        msgs = [m5a(0, 5, [x & 127, x >> 7 & 127, x >> 14 & 127, x >> 21 & 127, x >> 28, min(64, ad + ln - x)]) for x in range(ad, ad + ln, 64)]
        rx = replies(send(msgs, 'dumpram', live, port), 5)
        if live:
            out = b''.join(unnib(r[1:]) for r in rx if r[0] == 5)
            assert len(out) == ln, 'got %d of %d B' % (len(out), ln)
            open(a[3], 'wb').write(out); print('wrote', a[3], len(out), 'B')
    elif cmd == 'backup':
        rx = replies(send(backup_msgs(), 'backup', live, port), 1)
        if live:
            img = backup_image(rx); open(a[1], 'wb').write(img)
            print('wrote', a[1], len(img), 'B,', sum(img[k * 0x72] == 0xE7 for k in range(384)), 'valid tails')
    elif cmd == 'restore':
        img = open(a[1], 'rb').read()
        commit_guard([n for n in range(128) if any(img[(n * 3 + s_) * 0x72] == 0xE7 for s_ in range(3))], live)
        send(restore_msgs(img), 'restore', live, port)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
