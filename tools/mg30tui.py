#!/usr/bin/env python3
"""mg30tui — terminal UI for the patched-firmware editor (front end over tools/mg30ed.py; same encodings, same .syx files).

  mg30tui.py [--from F.mg30patch] [--tails T.bin] [--port DEV]      interactive (curses)
  mg30tui.py --snapshot [--preset N] [--scene S] [--keys "..."]     print one rendered screen (tests / docs), no curses

State shown: chain of the selected preset/scene from the preset backup (--from, default newest backups/presets/*.mg30patch),
extension-tail payloads from a tail image (--tails, default newest *.tails.bin; mg30ed backup format) or read live (R).
Edits stay PENDING until `w`. Writing: DRY-RUN by default (.syx into work/mg30ed/, nothing sent). LIVE (key l, typed
confirmation) sends through mg30_send.py. Tail writes end in COMMIT = stored-slot write -> needs a preset backup from
today (key b runs `dev.py backup`) and a typed 'yes'. Routing bytes go as an op 0x0c EDIT-BUFFER write (not saved;
save on the unit). Keys: spreadsheet-style, `?` in the UI; snapshot --keys = '~'-separated
key names (UP DOWN LEFT RIGHT SPACE ENTER DEL TAB ESC PGUP PGDN BS) or literal text."""
import sys, os, io, json, glob, struct, subprocess, time, contextlib, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mg30ed as E
import mg30_sysex as SX
import preset as PR

import scissors_env as ENV
ROOT = ENV.USER + os.sep
BK = ENV.BACKUPS + os.sep
TL = 0x72                       # tail size (header 4 B + payload)
SECTIONS = {'stomp': (0x00, 8), 'x1': (0x08, 24), 'x2': (0x20, 24), 'long': (0x38, 5), 'exp': (0x40, 24), 'srmix': (0x58, 1)}
XS_CODE = {v[0]: k for k, v in E.XS_TYPES.items()}
EXTRAS = '--no-extras' not in sys.argv   # extra slots (xslot): in Scissors v0.3.0 and later; --no-extras hides them (older firmware)
FEATS = [('ui', 1, 'status line'), ('edit', 2, 'editor'), ('home', 8, 'main page'), ('theme', 16, 'colours'),
         ('stomp2', 64, 'stomp+'), ('exp', 128, 'EXP map'), ('srmix', 256, 'S/R mix'), ('move9', 512, 'move select'), ('xed', 1024, 'X1 on block page')]
FEAT_DEFAULT = 0x3db               # Scissors firmware built-in default (all eight)
PYSYS = '/usr/bin/python3'         # bootpic.py needs Pillow (system python)
STATUS = ['NONE', 'VALID', 'STALE']
HELP = """\
 Works like a spreadsheet: move to a cell, press Space. The bottom line says what Space will do.

 Arrows        move  (Left from the first column / Tab: preset list)
 Shift+↑/↓     move the selected block earlier/later in the chain (or Alt+↑/↓, Ctrl+↑/↓, < >);
               AMP+IR move together, PATCH stays last
 Mouse         click = select a preset, scene, row or cell; double-click a cell = Space/Enter; wheel scrolls
 Space, Enter  change the cell: toggle ● / ◆, cycle a mode, or open a text field
 + / -         step a value (lane levels, long-press time)
 Del           remove the extra slot under the cursor
 1 2 3  [ ]    scene            PgUp / PgDn   previous / next preset     /   go to preset (12B)

 w   write unsent edits of this preset (dry-run: .syx only)     u   undo all unsent edits of this preset
 l   DRY-RUN <-> LIVE      r   read this preset from the unit     i   unit info + CPU load
 b   full backup (needed today before a LIVE write)                 q   quit        ? / Esc  close help

 Text fields: Enter ok, Esc cancel, Ctrl-U clear."""


def newest(pat):
    f = sorted(glob.glob(pat), key=os.path.getmtime)
    return f[-1] if f else None


def model_name(blk, m):
    return PR.MODELS.get(PR.CATEGORY.get(blk, ''), {}).get(m, '#%d' % m)


def blist(mask):
    return ','.join(E.NAMES[i] for i in range(12) if mask >> i & 1)


# ---------------------------------------------------------------- data model
class Doc:
    """Preset backup + tail image + pending edits. Payload = tail[4:TL]; route = chunk bytes 131/132/133/135."""

    def __init__(self, src, tails):
        self.src, self.tails_src = src, tails
        self.recs = {}
        for r in PR.records(open(src, 'rb').read()):
            self.recs[struct.unpack_from('<I', r, 0)[0]] = bytearray(r)
        self.tails = bytearray(open(tails, 'rb').read()) if tails else bytearray(384 * TL)
        assert len(self.tails) == 384 * TL, 'tail image size %d' % len(self.tails)
        self.pend = {}            # n -> {'tails': {s: bytearray payload}, 'dirty': {(s, section)}, 'route': {s: 4 B}}
        self.GT = E.weights()

    # --- reads (pending view wins)
    def chunk(self, n, s):
        r = self.recs.get(n)
        if r is None: return None
        c = bytearray(r[4 + s * PR.CHUNK:4 + (s + 1) * PR.CHUNK])
        for (n2, s2, blk), v in getattr(self, 'live_blk', {}).items():
            if (n2, s2) == (n, s): c[blk] = v
        o = getattr(self, 'live_order', {}).get((n, s))
        if o: c[94:106] = o
        rt = self.pend.get(n, {}).get('route', {}).get(s)
        if rt: c[131], c[132], c[133], c[135] = rt
        return bytes(c)

    def status(self, n, s):
        t = self.tails[(n * 3 + s) * TL:(n * 3 + s + 1) * TL]
        return 'VALID' if t[0] == 0xE7 else 'NONE'

    def payload(self, n, s):
        p = self.pend.get(n, {}).get('tails', {}).get(s)
        if p is not None: return bytes(p)
        t = self.tails[(n * 3 + s) * TL:(n * 3 + s + 1) * TL]
        return bytes(t[4:]) if t[0] == 0xE7 else bytes(TL - 4)

    def name(self, n):
        c = self.chunk(n, 0)
        return c[106:122].split(b'\0')[0].decode('latin-1') if c else '-'

    def dirty(self, n=None):
        if n is None: return sorted(k for k, v in self.pend.items() if v['dirty'] or v['route'])
        p = self.pend.get(n)
        return bool(p and (p['dirty'] or p['route']))

    # --- edits
    def _p(self, n):
        return self.pend.setdefault(n, {'tails': {}, 'dirty': set(), 'route': {}})

    def set_section(self, n, s, sec, data):
        off, ln = SECTIONS[sec]
        assert len(data) == ln, (sec, len(data))
        p = self._p(n); pl = p['tails'].setdefault(s, bytearray(self.payload(n, s)))
        pl[off:off + ln] = data; p['dirty'].add((s, sec))

    def set_route(self, n, s, rb):
        self._p(n)['route'][s] = bytes(rb)

    def drop(self, n):
        self.pend.pop(n, None)

    # --- decode
    def stomp(self, n, s):
        pl = self.payload(n, s)
        L, M, C, ctrl, modes = struct.unpack_from('<HHHBB', pl, 0)
        ld, lu, t = struct.unpack_from('<HHB', pl, 0x38)
        return {'L': L, 'M': M, 'C': C, 'ctrl': ctrl, 'down': modes & 3, 'up': modes >> 2 & 3, 'longD': ld, 'longU': lu, 'longt': t * 10}

    def route(self, n, s):
        c = self.chunk(n, s)
        return bytes([c[131], c[132], c[133], c[135]])

    def extras(self, n, s):
        if not EXTRAS: return []
        pl, out = self.payload(n, s), []
        for i, off in enumerate(E.PL_X):
            code, m, anc = pl[off], pl[off + 1], pl[off + 2]
            if code in XS_CODE:
                typ = XS_CODE[code]; plen = E.XS_TYPES[typ][2]
                out.append({'slot': 'X%d' % (i + 1), 'type': typ, 'model': m, 'anchor': E.NAMES.get(anc, '#%d' % anc),
                            'params': pl[off + 4:off + 4 + plen]})
        return out

    def exp(self, n, s):
        pl, out = self.payload(n, s), []
        for i in range(2):
            ents = []
            for k in range(3):
                typ, p, lo, hi = pl[0x40 + 12 * i + 4 * k:0x40 + 12 * i + 4 * k + 4]
                if typ == 2: ents.append('router.%s:%d-%d' % ({v: k2 for k2, v in E.ROUTER_P.items()}.get(p, p), lo, hi))
                elif typ == 1:
                    blk = max((b for b in E.CNT if b != 'S/R' and E.CNT[b] < p), key=lambda b: E.CNT[b], default=None)
                    ents.append('%s.%d:%d-%d' % (blk, p - E.CNT[blk], lo, hi) if blk else 'live.%#x:%d-%d' % (p, lo, hi))
            out.append(','.join(ents) or 'off')
        return out

    def load(self, n, s):
        c = self.chunk(n, s)
        ld, w = E.chain_load(c, self.GT)
        for x in self.extras(n, s): ld += w(x['type'], x['model']) + self.GT.XS_OVH
        return ld, self.GT.BUDGET

    # --- write messages
    def messages(self, n):
        """-> (tail msgs incl. COMMIT, edit-buffer route msgs, description lines)."""
        p = self.pend.get(n)
        if not p: return [], [], []
        tm, rm, desc = [], [], []
        for s, sec in sorted(p['dirty']):
            off, ln = SECTIONS[sec]
            tm += E.write_tail(n, s, 4 + off, p['tails'][s][off:off + ln]); desc.append('scene %d %s' % (s + 1, sec))
        if tm: tm.append(E.m5a(1, 3, [n])); desc.append('COMMIT preset %d (stored slot)' % n)
        if p['route']:
            patches = [(s, o, rb[i]) for s, rb in p['route'].items() for i, o in enumerate((131, 132, 133, 135))]
            rm = SX.edit_sequence(bytes(self.recs[n]), n, patches)
            desc.append('routing scenes %s -> EDIT BUFFER (op 0x0c, all 3 scene chunks from %s)' %
                        (','.join(str(s + 1) for s in sorted(p['route'])), os.path.basename(self.src)))
        return tm, rm, desc

    def written(self, n, live):
        """After a successful write: fold pending into the base state (tails image + record) and clear."""
        p = self.pend.pop(n, None)
        if not p: return
        for s, pl in p['tails'].items():
            k = (n * 3 + s) * TL
            if self.tails[k] != 0xE7: self.tails[k:k + 4] = b'\xe7\x01\x00\x00'   # the unit signs it on COMMIT
            self.tails[k + 4:k + TL] = pl
        for s, rb in p['route'].items():
            for i, o in enumerate((131, 132, 133, 135)): self.recs[n][4 + s * PR.CHUNK + o] = rb[i]


# ---------------------------------------------------------------- unit I/O (no direct stdout: curses owns the terminal)
def send(msgs, name, live, port=None):
    """Like mg30ed.send but quiet: -> (syx path, replies, output text)."""
    os.makedirs(E.OUT, exist_ok=True)
    f = E.OUT + '%s_%s_%06d.syx' % (name, time.strftime('%Y%m%d_%H%M%S'), int(time.time() * 1e6) % 1000000)
    open(f, 'wb').write(b''.join(msgs))
    if not live: return f, [], 'DRY-RUN %d msgs' % len(msgs)
    log = f[:-4] + '.jsonl'
    out = quiet(lambda: __import__('mg30_send').send_messages(msgs, True, port, log, label=[os.path.basename(f)]))
    rx = [bytes.fromhex(j['msg']) for j in map(json.loads, open(log)) if j['dir'] == 'in'] if os.path.exists(log) else []
    return f, rx, out


# ---------------------------------------------------------------- follow the unit (GitHub #1, 2026-12-27)
# The unit sends CC 80 (scene 0..2) when its scene changes (footswitch, CTRL/EX.KEY switch) [HW 12-17] and a program change
# on preset change -> the editor moves its selection there. Raw ALSA / Windows MIDI ports are exclusive: the listener keeps
# the port open while idle and steps aside whenever anything in the editor opens the port (open_port wrapped below).
import mg30_port, mg30_send as _MS
_ORIG_OPEN = mg30_port.open_port


class Listener:
    def __init__(s, hint=None):
        s.hint, s.pt, s.held, s.retry, s.rx = hint, None, 0, 0.0, _MS.Rx()

    def pause(s):
        s.held += 1
        if s.pt:
            try: s.pt.close()
            except Exception: pass
            s.pt = None

    def resume(s): s.held = max(0, s.held - 1)

    def poll(s):
        """-> complete messages received since the last call ([] when no unit / port busy)."""
        if s.held: return []
        if not s.pt:
            if time.time() < s.retry: return []
            try: s.pt = quiet_open(s.hint)
            except (SystemExit, OSError, Exception): s.pt = None; s.retry = time.time() + 3; return []
        try: data = s.pt.read(0)
        except OSError:
            s.pause(); s.resume(); s.retry = time.time() + 3; return []
        s.rx.feed(data); out, s.rx.msgs = s.rx.msgs, []
        return out


def quiet_open(hint):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf): return _ORIG_OPEN(hint)


LISTEN = None


def _shared_open(hint=None):
    """open_port for everything else in the editor: the listener releases the port first, gets it back on close."""
    if LISTEN: LISTEN.pause()
    try: p = _ORIG_OPEN(hint)
    except BaseException:
        if LISTEN: LISTEN.resume()
        raise
    close = p.close
    def close_and_resume():
        try: close()
        finally:
            if LISTEN: LISTEN.resume()
    p.close = close_and_resume
    return p


def quiet(fn):
    """run fn with stdout/stderr captured (curses owns the terminal) -> last output line (or the error)."""
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf): fn()
    except SystemExit as e:
        if e.code not in (None, 0): buf.write('\n%s' % e.code)
    lines = buf.getvalue().strip().splitlines()
    return lines[-1] if lines else 'ok'


def today_backup():
    d = datetime.date.today().strftime('%Y%m%d')
    f = [x for x in glob.glob(BK + d + '_*.mg30patch')]
    return max(f, key=os.path.getmtime) if f else None


# ---------------------------------------------------------------- rendering (to a text canvas)
A_NORM, A_DIM, A_BOLD, A_REV, A_RED, A_GRN, A_YEL, A_CYN = range(8)


class Canvas:
    def __init__(self, h, w):
        self.h, self.w = h, w; self.ops = []; self.hits = []          # hits: (y, x0, x1, tag) clickable areas

    def hit(self, y, x, w, tag):
        if 0 <= y < self.h and x < self.w: self.hits.append((y, x, x + w, tag))

    def put(self, y, x, s, a=A_NORM):
        if 0 <= y < self.h and x < self.w: self.ops.append((y, x, s[:max(0, self.w - x)], a))

    def text(self):
        g = [[' '] * self.w for _ in range(self.h)]
        for y, x, s, _ in self.ops:
            for i, ch in enumerate(s):
                if 0 <= x + i < self.w: g[y][x + i] = ch
        return '\n'.join(''.join(r).rstrip() for r in g)


CHAIN_COLS = ['lane', 'split', 'merge', 'L', 'M', 'C', 'longD', 'longU']
BLOCK_COLS = ['model', 'on'] + CHAIN_COLS
MOVE_UP = ('KEY_SR', 'kUP2', 'kUP3', 'kUP5', '<')     # Shift/Alt/Ctrl+Up or <  (terminals differ in what they pass)
MOVE_DN = ('KEY_SF', 'kDN2', 'kDN3', 'kDN5', '>')        # 12-22: model + on/off live via MIDI CC 0..11
LIST_NAME = {'L': 'DOWN switch', 'M': 'UP switch', 'C': 'CTRL switch', 'longD': 'DOWN long-press', 'longU': 'UP long-press'}
CTRL_CYCLE = ['stock', 'toggle', 'scene']


class UI:
    """Spreadsheet model: arrows move a cursor over cells, Space/Enter changes the cell, +/- steps values.
    Rows = chain rows (blocks + extra slots) then setting rows; the bottom line always says what Space would do."""

    def __init__(self, doc, port=None):
        self.d, self.port = doc, port
        self.n, self.s = (0 if 0 in doc.recs else min(doc.recs)), 0
        self.row, self.col, self.focus, self.top = 0, 0, 'grid', 0
        self.live, self.help, self.log, self.prompt, self.quit = False, False, [], None, False
        self.flags, self.flags_known = FEAT_DEFAULT, False   # unit feature flags (read with i in LIVE)
        self.ab = {'nam': None, 'ir': None}                 # A/B compare: (slot a, slot b, current) per kind
        self.msg('source %s, tails %s' % (os.path.basename(doc.src), os.path.basename(doc.tails_src) if doc.tails_src else 'none (all NONE)'))

    def on_midi(self, m):
        """message from the unit -> follow its preset/scene. -> True if the view changed."""
        if len(m) == 3 and m[0] & 0xF0 == 0xB0 and m[1] == 80 and m[2] < 3 and m[2] != self.s:
            self.s = m[2]; self.msg('unit: scene %d' % (m[2] + 1)); return True
        if len(m) == 2 and m[0] & 0xF0 == 0xC0 and m[1] in self.d.recs and m[1] != self.n:
            self.n = m[1]; self.msg('unit: preset %s' % self.d.name(m[1])); return True
        return False

    def msg(self, s, a=A_NORM):
        for line in str(s).splitlines(): self.log.append((time.strftime('%H:%M:%S ') + line, a))
        self.log = self.log[-200:]

    # ------------------------------------------------------------ model of the grid
    def rows(self):
        """-> [(kind, data, [cell ids])]."""
        c = self.d.chunk(self.n, self.s)
        xs = self.d.extras(self.n, self.s); out = []
        for i in c[94:106]:
            if i >= 12: continue
            b = PR.BLOCKS[i]; out.append(('blk', b, BLOCK_COLS))
            out += [('x', x, ['extra']) for x in xs if x['anchor'] == b]
        placed = {x['slot'] for k, x, _ in out if k == 'x'}
        out += [('x', x, ['extra']) for x in xs if x['slot'] not in placed]
        out += [('set', 'ROUTING', ['route_on', 'levelA', 'levelB']), ('set', 'SWITCHES', ['ctrl', 'down', 'up', 'longt']),
                ('set', 'EXP PEDALS', ['e1', 'e2']), ('set', 'S/R LOOP', ['srmix'])]
        if EXTRAS and len(xs) < 2: out.append(('set', 'EXTRA SLOTS', ['xadd']))
        out += [('set', 'FEATURES', ['f_' + f for f, _, _ in FEATS[:4]]), ('set', '', ['f_' + f for f, _, _ in FEATS[4:]]),
                ('set', '', ['f_apply', 'f_save']), ('set', 'BOOT IMAGE', ['bp_logo', 'bp_file', 'bp_off']),
                ('set', 'NAM', ['nam_load', 'nam_list', 'nam_ab']), ('set', 'CAB IR', ['ir_load', 'ir_sel', 'ir_ab']), ('set', 'BACKUP', ['bk_now', 'bk_restore'])]
        return out

    def cell(self):
        rows = self.rows(); self.row = max(0, min(self.row, len(rows) - 1))
        k, v, cells = rows[self.row]
        return k, v, cells[min(self.col, len(cells) - 1)]

    def hint(self):
        """What Space/Enter (and +/-) would do on the current cell."""
        if self.focus == 'list': return 'Up/Down choose preset  ·  Tab back to the chain'
        k, v, c = self.cell()
        b = v if k == 'blk' else None
        rb = self.d.route(self.n, self.s); st = self.d.stomp(self.n, self.s)
        if c == 'model':
            return 'Shift+↑/↓ moves %s in the chain  ·  ' % b + '+/-: next/previous %s model (live)  ·  Enter: type a model name or number' % b
        if c == 'on':
            return 'Space: turn %s %s (live, SAVE on the pedal to keep)' % (b, 'on' if self.d.chunk(self.n, self.s)[E.IDS[b]] & 0x40 else 'off')
        if c == 'lane':
            return 'Space: move %s to lane %s' % (b, 'A' if self.lane(b) == 'B' else 'B (turns parallel routing on)' if not rb[1] & 0x10 else 'B')
        if c in ('split', 'merge'):
            return 'Space: %s the lanes at %s' % (c, b) + ('  (again = automatic)' if self.route_kv().get(c) == b else '')
        if c in LIST_NAME:
            on = st[c] >> E.IDS[b] & 1
            return 'Space: %s %s %s the %s list' % ('remove' if on else 'add', b, 'from' if on else 'to', LIST_NAME[c])
        return {'extra': 'Enter: change this extra slot  ·  Del: remove it',
                'route_on': 'Space: turn parallel routing off' if rb[1] & 0x10 else 'routing is off: set a block to lane B to turn it on',
                'levelA': '+/-: lane A level  ·  Enter: type dB', 'levelB': '+/-: lane B level  ·  Enter: type dB',
                'ctrl': 'Space: CTRL mode stock -> toggle (block list) -> scene (1>2>3)',
                'down': 'Space: DOWN switch toggle -> momentary -> tap+hold', 'up': 'Space: UP switch toggle -> momentary -> tap+hold',
                'longt': '+/-: long-press time 50 ms steps  ·  Enter: type ms',
                'e1': 'Enter: edit EXP1 targets (e.g. DLY.3:0-99,router.blend:0-100 or off)',
                'e2': 'Enter: edit EXP2 targets (e.g. RVB.2:20-80 or off)',
                'srmix': 'Space: S/R return mix on/off', 'xadd': 'Enter: add an extra slot (TYPE:model@after-block)',
                'f_apply': 'Enter: switch the unit to these features now (until power-off)',
                'f_save': 'Enter: switch now AND keep them as the power-on default (stored write, backup first)',
                'bp_logo': 'Enter: upload the Scissors logo as boot picture (a few minutes)',
                'bp_file': 'Enter: upload your own picture as boot picture (path to a PNG/JPG)',
                'bp_off': 'Enter: back to the NUX logo at power-on',
                'nam_load': 'Enter: load a NAM A2 capture (.nam) into USER AMP slot 1-10',
                'nam_list': 'Enter: read the names of the 10 NAM slots from the unit',
                'ir_load': 'Enter: load a cab IR (.wav) into a COLLECTION slot (converted like QuickTone, read back)',
                'ir_sel': 'Enter: the current preset\'s CAB uses a COLLECTION slot (SAVE on the pedal to keep)',
                'nam_ab': 'Space: switch the AMP between the two USER AMP slots (Enter on an unset A/B: choose them)',
                'ir_ab': 'Space: switch the CAB between the two COLLECTION slots (Enter on an unset A/B: choose them)',
                'bk_now': 'Enter: read all presets (+ IRs, Scissors data) from the unit into a new backup file',
                'bk_restore': 'Enter: write presets from a backup file back into the unit (safety backup + read-back check)'}.get(c, '') or (
                'Space: %s %s (then apply now / save as default)' % ('turn off' if self.flags & dict((f, b) for f, b, _ in FEATS)[c[2:]] else 'turn on',
                dict((f, t) for f, _, t in FEATS)[c[2:]]) if c.startswith('f_') else '')

    # ------------------------------------------------------------ drawing
    def draw(self, cv):
        d, n, s, W, H = self.d, self.n, self.s, cv.w, cv.h
        mode = ' LIVE ' if self.live else ' DRY-RUN '
        cv.put(0, 0, ' mg30tui ', A_REV); cv.put(0, 9, mode, A_RED if self.live else A_GRN)
        cv.put(0, 9 + len(mode), '  %s %-16s  tail %s   unsent: %s' % (PR.slotname(n), d.name(n), d.status(n, s),
                                                                     ' '.join(PR.slotname(k) for k in d.dirty()) or '-'), A_BOLD)
        LW = 21; list_h = H - 7
        keys = sorted(d.recs); sel = keys.index(n)
        if sel < self.top: self.top = sel
        if sel >= self.top + list_h: self.top = sel - list_h + 1
        cv.put(1, 0, ' PRESETS'.ljust(LW - 1), A_REV if self.focus == 'list' else A_BOLD)
        for i, k in enumerate(keys[self.top:self.top + list_h]):
            mark = '*' if d.dirty(k) else ('+' if any(d.status(k, x) == 'VALID' for x in range(3)) else ' ')
            a = (A_REV if self.focus == 'list' else A_BOLD) if k == n else (A_YEL if mark == '*' else A_NORM)
            cv.put(2 + i, 0, ('%s%-3s %-15s' % (mark, PR.slotname(k), d.name(k)))[:LW - 1].ljust(LW - 1), a); cv.hit(2 + i, 0, LW - 1, ('preset', k))
        x0 = LW + 1
        for i in range(3): cv.put(1, x0 + 10 * i, ' SCENE %d ' % (i + 1), A_REV if i == s else A_DIM); cv.hit(1, x0 + 10 * i, 9, ('scene', i))
        cv.put(1, x0 + 31, '1 2 3 / [ ] scene   PgUp/PgDn preset', A_DIM)
        # chain grid: cell x positions
        X = {'model': 13, 'on': 30, 'lane': 35, 'split': 40, 'merge': 46, 'L': 54, 'M': 59, 'C': 63, 'longD': 70, 'longU': 75}
        cv.put(2, x0 + 35, 'ROUTING', A_DIM); cv.put(2, x0 + 54, 'SWITCH LISTS', A_DIM); cv.put(2, x0 + 70, 'LONG PRESS', A_DIM)
        cv.put(3, x0, '  #  BLOCK', A_BOLD)
        _, _, ccur = self.cell()
        for c, t in (('model', 'MODEL'), ('on', 'ON'), ('lane', 'LANE'), ('split', 'SPLIT'), ('merge', 'MERGE'), ('L', 'DOWN'), ('M', 'UP'), ('C', 'CTRL'), ('longD', 'DOWN'), ('longU', 'UP')):
            cv.put(3, x0 + X[c], t, A_CYN if ccur == c and self.focus == 'grid' else A_BOLD)
        rows = self.rows(); y = 4; pos = 0
        st = d.stomp(n, s); rb = d.route(n, s); on = rb[1] & 0x10; c = d.chunk(n, s); kv = self.route_kv()
        for ri, (k, v, cells) in enumerate(rows):
            if k == 'set': break
            here = ri == self.row and self.focus == 'grid'
            if k == 'blk':
                pos += 1; b = v; val = c[E.IDS[b]]; lane = self.lane(b)
                base = A_DIM if val & 0x40 else (A_CYN if lane == 'B' else A_NORM)
                cur = min(self.col, len(cells) - 1)
                cv.put(y, x0, '%3d  %-5s ' % (pos, b), A_BOLD if here else base); cv.hit(y, x0, 12, ('row', ri))
                mname = ' %-16s' % PR.block_str(b, val).split(':', 1)[1].replace('(off)', '')[:16]
                cv.put(y, x0 + 12, mname, A_REV if here and cur == 0 else (A_BOLD if here else base)); cv.hit(y, x0 + 12, 17, ('cell', ri, 0))
                ontx = ' %-3s' % ('off' if val & 0x40 else 'on')
                cv.put(y, x0 + 29, ontx, A_REV if here and cur == 1 else (A_BOLD if here else base)); cv.hit(y, x0 + 29, 4, ('cell', ri, 1))
                txt = {'lane': ' %s ' % (lane if on else 'A'), 'split': ' ◆ ' if kv.get('split') == b else ' · ',
                       'merge': ' ◆ ' if kv.get('merge') == b else ' · '}
                for f in LIST_NAME: txt[f] = ' ● ' if st[f] >> E.IDS[b] & 1 else ' · '
                for ci, f in enumerate(cells):
                    if f in ('model', 'on'): continue
                    cv.put(y, x0 + X[f] - 1 + (1 if f in ('L', 'longD', 'C') else 0), txt[f],
                           A_REV if here and ci == min(self.col, len(cells) - 1) else base)
                    cv.hit(y, x0 + X[f] - 1 + (1 if f in ('L', 'longD', 'C') else 0), len(txt[f]), ('cell', ri, ci))
            else:
                cv.put(y, x0, '  +  %-5s  %-16s    after %s' % (v['slot'], ('%s %s' % (v['type'], model_name(v['type'], v['model'])))[:16], v['anchor']),
                       A_REV if here else A_YEL)
                cv.hit(y, x0, 60, ('cell', ri, 0))
            y += 1
        # CPU bar
        y += 1
        ld, bu = d.load(n, s); frac = ld / bu; bar_w = max(10, W - x0 - 36); fill = min(bar_w, int(bar_w * frac))
        cv.put(y, x0, 'CPU', A_BOLD); cv.put(y, x0 + 12, '█' * fill, A_RED if frac > 1 else (A_YEL if frac > .9 else A_GRN))
        cv.put(y, x0 + 12 + fill, '░' * (bar_w - fill), A_DIM)
        cv.put(y, x0 + 13 + bar_w, '%d / %d (%.0f%%)' % (ld, bu, 100 * frac), A_RED if frac > 1 else A_NORM); y += 1
        # setting rows
        lv = lambda i: 'mute' if i == 15 else '%d dB' % E.LEVEL_DB[i]
        e1, e2 = d.exp(n, s)
        val = {'route_on': 'parallel' if on else 'off (stock)', 'levelA': 'lane A ' + lv(rb[3] & 15), 'levelB': 'lane B ' + lv(rb[3] >> 4),
               'ctrl': 'CTRL ' + CTRL_CYCLE[st['ctrl']] if st['ctrl'] < 3 else 'CTRL ?', 'down': 'DOWN ' + ('toggle', 'momentary', 'tap+hold', 'toggle')[st['down'] & 3],
               'up': 'UP ' + ('toggle', 'momentary', 'tap+hold', 'toggle')[st['up'] & 3], 'longt': 'long press %d ms' % (st['longt'] or 600),
               'e1': 'EXP1 ' + e1, 'e2': 'EXP2 ' + e2, 'srmix': 'return mix ' + ('ON' if d.payload(n, s)[0x58] else 'off'),
               'xadd': '+ add extra slot', 'f_apply': 'apply now', 'f_save': 'save as default',
               'bp_logo': 'Scissors logo', 'bp_file': 'own picture…', 'bp_off': 'NUX logo',
               'bk_now': 'back up all presets now', 'bk_restore': 'restore from a backup…',
               'nam_load': 'load .nam into USER AMP…', 'nam_list': 'list slots',
               'ir_load': 'load .wav into COLLECTION…', 'ir_sel': 'use slot in preset…',
               'nam_ab': self.ab_label('nam'), 'ir_ab': self.ab_label('ir')}
        for f, b, t in FEATS: val['f_' + f] = ('✓ ' if self.flags & b else '· ') + t
        for ri, (k, v, cells) in enumerate(rows):
            if k != 'set': continue
            cv.put(y, x0, v or ('  (unit: %s)' % ('read' if self.flags_known else 'not read, i') if cells[0] == 'f_apply' else ''), A_BOLD if v else A_DIM); x = x0 + 12 + (12 if cells[0] == 'f_apply' else 0)
            for ci, f in enumerate(cells):
                t = '[ %s ]' % val[f]; here = self.focus == 'grid' and ri == self.row and ci == min(self.col, len(cells) - 1)
                cv.put(y, x, t, A_REV if here else (A_DIM if f in ('levelA', 'levelB') and not on else A_NORM)); cv.hit(y, x, len(t), ('cell', ri, ci)); x += len(t) + 2
            y += 1
        # log + hint line
        ly = max(y + 1, H - 4)
        cv.put(ly - 1, 0, '─' * W, A_DIM)
        nlog = H - 1 - ly
        for i, (t, a) in enumerate(self.log[-nlog:] if nlog > 0 else []): cv.put(ly + i, 0, t, a)
        if self.prompt:
            lab, txt, _ = self.prompt
            cv.put(H - 1, 0, (' %s: %s█' % (lab, txt)).ljust(W - 1), A_REV)
            cv.put(H - 1, W - 24, ' Enter ok · Esc cancel ', A_REV)
        else:
            keys_txt = ' w write  u undo  ? help  q quit '
            cv.put(H - 1, 0, (' ' + self.hint())[:W - len(keys_txt) - 1].ljust(W - len(keys_txt) - 1), A_CYN)
            cv.put(H - 1, W - len(keys_txt) - 1, keys_txt, A_REV)
        self.hits = cv.hits
        if self.help:
            hl = HELP.splitlines(); hy = max(1, (H - len(hl)) // 2 - 1)
            for i, l in enumerate([' KEYS'] + hl + ['']): cv.put(hy + i, 1, l.ljust(min(W - 3, 96)), A_REV)

    # ------------------------------------------------------------ routing / stomp helpers
    def lane(self, b):
        rb = self.d.route(self.n, self.s)
        return 'B' if rb[1] & 0x10 and (rb[0] | (rb[1] & 0xF) << 8) >> E.IDS[b] & 1 else 'A'

    def route_kv(self):
        rb = self.d.route(self.n, self.s)
        if not rb[1] & 0x10: return {}
        kv = {'B': blist(rb[0] | (rb[1] & 0xF) << 8)}
        if rb[2] & 15 != 15: kv['split'] = E.NAMES[rb[2] & 15]
        if rb[2] >> 4 != 15: kv['merge'] = E.NAMES[rb[2] >> 4]
        lv = lambda i: 'mute' if i == 15 else str(E.LEVEL_DB[i])
        kv['levelA'], kv['levelB'] = lv(rb[3] & 15), lv(rb[3] >> 4)
        return kv

    def set_route_kv(self, kv):
        rb = E.route_bytes(['%s=%s' % x for x in kv.items()]) if kv else bytes(4)
        self.d.set_route(self.n, self.s, rb); self.msg('scene %d routing: %s' % (self.s + 1, E.describe_route(rb)))

    def stomp_args(self, st, **over):
        a = {'L': blist(st['L']), 'M': blist(st['M']), 'C': blist(st['C']),
             'ctrl': CTRL_CYCLE[st['ctrl']] if st['ctrl'] < 3 else 'stock',
             'down': ('toggle', 'mom', 'tap+hold', 'toggle')[st['down'] & 3], 'up': ('toggle', 'mom', 'tap+hold', 'toggle')[st['up'] & 3],
             'longD': blist(st['longD']), 'longU': blist(st['longU']), 'longt': str(st['longt'])}
        a.update(over)
        return ['%s=%s' % kv for kv in a.items()]

    def apply_stomp(self, args):
        d, n, s = self.d, self.n, self.s
        new = E.stomp_payload(args); lp = E.long_payload(args); pl = d.payload(n, s)
        if new != pl[0:8]: d.set_section(n, s, 'stomp', new)
        if lp and lp != pl[0x38:0x3d]: d.set_section(n, s, 'long', lp)

    def ask(self, label, text, cb):
        self.prompt = (label, text, cb)

    # ------------------------------------------------------------ cell actions: op = 'act' (Space/Enter), 'inc', 'dec', 'del'
    def act(self, op):
        k, v, c = self.cell(); d, n, s = self.d, self.n, self.s
        st = d.stomp(n, s); kv = self.route_kv()
        if c == 'on' and op == 'act':
            return self.set_block(v, d.chunk(n, s)[E.IDS[v]] ^ 0x40)
        if c == 'model' and op in ('inc', 'dec'):
            b = self.rows()[self.row][1]; ids = self.models(b); cur = d.chunk(n, s)[E.IDS[b]]
            m = cur & 0x3f; i = ids.index(m) if m in ids else 0
            return self.set_block(b, (cur & 0x40) | ids[(i + (1 if op == 'inc' else -1)) % len(ids)])
        if c == 'model' and op == 'act':
            b = self.rows()[self.row][1]
            return self.ask('%s model (name or number; %s)' % (b, ', '.join(self.model_name(b, i) for i in self.models(b)[:6]) + ' …'), '',
                            lambda t: self.model_typed(b, t.strip()))
        if c == 'lane' and op == 'act':
            lst = [x for x in kv.get('B', '').split(',') if x]
            kv['B'] = ','.join([x for x in lst if x != v] if v in lst else lst + [v]); self.set_route_kv(kv)
        elif c in ('split', 'merge') and op == 'act':
            if not kv: return self.msg('routing is off: set a block to lane B first', A_YEL)
            if kv.get(c) == v: kv.pop(c)
            else: kv[c] = v
            self.set_route_kv(kv)
        elif c in LIST_NAME and op == 'act':
            st[c] ^= 1 << E.IDS[v]; self.apply_stomp(self.stomp_args(st))
            self.msg('scene %d %s list: %s' % (s + 1, LIST_NAME[c], blist(st[c]) or 'empty'))
        elif c == 'extra':
            if op == 'del': self.apply_xslot('%s=off' % v['slot'])
            elif op == 'act': self.ask('extra slot %s (TYPE:model@after-block, or off)' % v['slot'],
                                       '%s:%d@%s' % (v['type'], v['model'], v['anchor']), lambda t: self.apply_xslot('%s=%s' % (v['slot'], t.strip())))
        elif c == 'xadd' and op == 'act':
            used = {x['slot'] for x in d.extras(n, s)}; slot = 'X1' if 'X1' not in used else 'X2'
            self.ask('new extra slot %s (TYPE:model@after-block, TYPE = DLY RVB EFX MOD)' % slot, 'DLY:1@AMP',
                     lambda t: self.apply_xslot('%s=%s' % (slot, t.strip())))
        elif c == 'route_on' and op == 'act':
            if kv: self.set_route_kv({})
            else: self.msg('to turn routing on, move a block to lane B (LANE column)', A_YEL)
        elif c in ('levelA', 'levelB'):
            if not kv: return self.msg('routing is off: set a block to lane B first', A_YEL)
            if op == 'act': return self.ask('%s level in dB (0 .. -40, mute)' % c[-1], kv[c], lambda t: self.set_route_kv({**kv, c: t.strip()}))
            i = E.level_idx(kv[c]); i = max(0, min(15, i + (-1 if op == 'inc' else 1)))
            kv[c] = 'mute' if i == 15 else str(E.LEVEL_DB[i]); self.set_route_kv(kv)
        elif c == 'ctrl' and op in ('act', 'inc', 'dec'):
            i = (st['ctrl'] + (-1 if op == 'dec' else 1)) % 3
            self.apply_stomp(self.stomp_args(st, ctrl=CTRL_CYCLE[i])); self.msg('scene %d CTRL mode: %s' % (s + 1, CTRL_CYCLE[i]))
        elif c in ('down', 'up') and op in ('act', 'inc', 'dec'):
            CYC = ('toggle', 'mom', 'tap+hold'); m = CYC[((st[c] & 3) % 3 + (-1 if op == 'dec' else 1)) % 3]
            self.apply_stomp(self.stomp_args(st, **{c: m})); self.msg('scene %d %s switch: %s' % (s + 1, c.upper(), m))
        elif c == 'longt':
            cur = st['longt'] or 600
            if op == 'act': return self.ask('long-press time in ms (100..2550)', str(cur), lambda t: self.set_longt(int(t)))
            if op in ('inc', 'dec'): self.set_longt(cur + (50 if op == 'inc' else -50))
        elif c in ('e1', 'e2') and op == 'act':
            self.ask('EXP%s targets (BLOCK.param:min-max, router.blend|a|b:min-max, live.0xNN:min-max; max 3; off)' % c[1],
                     d.exp(n, s)[int(c[1]) - 1], lambda t: self.apply_exp('%s=%s' % (c, t.strip())))
        elif c.startswith('f_') and c[2:] in dict((f, b) for f, b, _ in FEATS) and op == 'act':
            self.flags ^= dict((f, b) for f, b, _ in FEATS)[c[2:]]
            self.msg('features (not sent yet): %s' % (','.join(f for f, b, _ in FEATS if self.flags & b) or 'none'))
        elif c == 'f_apply' and op == 'act': self.apply_flags(False)
        elif c == 'f_save' and op == 'act':
            if not self.live: return self.apply_flags(True)
            self.ask('store features %s as the power-on default (preset 127 tail; dev.py takes a backup). Type yes'
                     % (','.join(f for f, b, _ in FEATS if self.flags & b) or 'none'), '',
                     lambda t: self.apply_flags(True) if t.strip() == 'yes' else self.msg('cancelled'))
        elif c in ('bp_logo', 'bp_off') and op == 'act':
            if not self.live: return self.bootpic(['--off'] if c == 'bp_off' else [])
            self.ask('%s: about 6000 messages, a few minutes, the unit shows a progress page. Type yes'
                     % ('NUX logo at power-on' if c == 'bp_off' else 'upload the Scissors logo'), '',
                     lambda t: self.bootpic(['--off'] if c == 'bp_off' else []) if t.strip() == 'yes' else self.msg('cancelled'))
        elif c == 'bp_file' and op == 'act':
            self.ask('picture file (PNG/JPG; fitted to 800x480)', '', lambda t: self.bootpic_file(t.strip()))
        elif c == 'nam_load' and op == 'act':
            self.ask('.nam file (NAM A2, e.g. from TONE3000)', '', lambda f: self.ask('USER AMP slot (1-10)', '1', lambda sl: self.nam_load(os.path.expanduser(f.strip()), sl.strip())))
        elif c == 'nam_list' and op == 'act': self.nam_list()
        elif c in ('nam_ab', 'ir_ab') and op in ('act', 'del'):
            kind = c[:-3]
            if op == 'del' or not self.ab[kind]:
                what = 'USER AMP' if kind == 'nam' else 'COLLECTION'
                return self.ask('A/B: two %s slots, e.g. 1,6' % what, '1,2', lambda t: self.ab_set(kind, t))
            self.ab_flip(kind)
        elif c == 'ir_load' and op == 'act':
            self.ask('cab IR file (.wav)', '', lambda f: self.ask('COLLECTION slot', '1', lambda sl: self.ir_load(os.path.expanduser(f.strip()), sl.strip())))
        elif c == 'ir_sel' and op == 'act':
            self.ask('COLLECTION slot for the current preset', '1', lambda sl: self.ir_select(sl.strip()))
        elif c == 'bk_now' and op == 'act': self.backup()
        elif c == 'bk_restore' and op == 'act':
            nb = newest(BK + '*.mg30patch') or ''
            self.ask('backup file to restore from (Enter = newest)', nb, lambda f: self.ask(
                'which presets: all, or e.g. 1A,2B', 'all', lambda p: self.restore_ask(os.path.expanduser(f.strip()) or nb, p.strip())))
        elif c == 'srmix' and op == 'act':
            v2 = 0 if d.payload(n, s)[0x58] else 1
            d.set_section(n, s, 'srmix', bytes([v2])); self.msg('scene %d S/R return mix: %s' % (s + 1, 'ON' if v2 else 'off'))

    def apply_flags(self, save):
        names = ','.join(f for f, b, _ in FEATS if self.flags & b) or 'none'
        if not self.live:
            return self.msg('DRY-RUN: would send feat %s%s (switch to LIVE with l)' % (names, ' --save' if save else ''), A_DIM)
        if save:                                     # stored write (preset 127 tail): backup first, unsaved-edit check, COMMIT
            if not self.backup(): return
            try: err = E.commit_check([127])
            except SystemExit as x: err = 'commit check failed: %s' % x
            if err: return self.msg(err + ' -> save/reselect on the unit first', A_RED)
            v = self.flags
            msgs = [E.m5a(1, 10, [v & 127, v >> 7 & 127])] + E.write_tail(127, 0, 4 + 0x6b, bytes([v >> 7 & 127, ord('F'), v & 127])) + [E.m5a(1, 3, [127])]
            f, rx, out = send(msgs, 'tui_featsave', True, self.port)
            bad = [r for r in E.replies(rx, 2) + E.replies(rx, 3) if r[0] == 0x7F]
            if bad or not rx: return self.msg('save failed (%s)' % out, A_RED)
            self.flags_known = True; return self.msg('features saved as the power-on default: %s' % names, A_GRN)
        f, rx, out = send([E.m5a(1, 10, [self.flags & 127, self.flags >> 7 & 127])], 'tui_feat', True, self.port)
        rr = [r for r in E.replies(rx, 10) if r[0] != 0x7F]
        if not rr: return self.msg('no reply to feat (%s)' % out, A_RED)
        self.read_flags(rr[-1]); self.msg('features now: %s (until power-off)' % names, A_GRN)

    def read_flags(self, r):
        self.flags = r[1] | (r[4] << 7 if len(r) > 4 else 0); self.flags_known = True

    def nam_load(self, f, sl):
        import mg30_nam as NM
        if not os.path.isfile(f): return self.msg('no such file: %s' % f, A_RED)
        if not sl.isdigit() or not 1 <= int(sl) <= 10: return self.msg('NAM slots are 1..10', A_RED)
        try: ms, n, name = NM.load_msgs(f, int(sl) - 1)
        except SystemExit as e: return self.msg(str(e), A_RED)
        if not self.live: return self.msg('DRY-RUN: %s -> USER AMP %s (%d weights, %d messages); LIVE with l' % (name[:32], sl, n, len(ms)), A_DIM)
        def go(t):
            if t.strip() != 'yes': return self.msg('cancelled')
            f2, rx, out = send(ms, 'tui_nam', True, self.port)
            ok = sum(1 for r in rx if r[:6] == b'\xf0\x43\x58\x70\x58\x03') >= len(ms)
            if ok:
                wb, _ = NM.lite_weights(f); same = NM.read_item(int(sl) - 1, self.port) == wb + bytes(NM.ITEM - len(wb))
                return self.msg('NAM %s -> USER AMP %s: %s' % (name[:32], sl, 'done, read-back identical' if same else 'READ-BACK DIFFERS — load again'), A_GRN if same else A_RED)
            self.msg('NAM %s -> USER AMP %s: not confirmed (%s)' % (name[:32], sl, out), A_RED)
        self.ask('replace USER AMP %s with %s. Type yes' % (sl, name[:32]), '', go)

    def ir_load(self, f, sl):
        import mg30_ir as IRM
        if not os.path.isfile(f): return self.msg('no such file: %s' % f, A_RED)
        if not sl.isdigit() or int(sl) < 1: return self.msg('slots start at 1', A_RED)
        try: ms, g, info = IRM.load_msgs(f, int(sl) - 1)
        except SystemExit as e: return self.msg(str(e), A_RED)
        if not self.live: return self.msg('DRY-RUN: %s -> COLLECTION %s (gain %.2f dB, %d messages); LIVE with l' % (os.path.basename(f), sl, 20 * __import__('math').log10(g), len(ms)), A_DIM)
        def go(t):
            if t.strip() != 'yes': return self.msg('cancelled')
            f2, rx, out = send(ms, 'tui_ir', True, self.port)
            if sum(1 for r in rx if r[:6] in (b'\xf0\x43\x58\x70\x6a\x03', b'\xf0\x43\x58\x70\x6b\x03')) < len(ms): return self.msg('IR not confirmed (%s)' % out, A_RED)
            got, n = IRM.read_ir(int(sl) - 1, self.port); same = n == 64 and got.tobytes() == IRM.ms_ir(ms)
            self.msg('IR %s -> COLLECTION %s: %s' % (os.path.basename(f), sl, 'done, read-back identical' if same else 'READ-BACK DIFFERS — load again'), A_GRN if same else A_RED)
        self.ask('replace COLLECTION slot %s with %s. Type yes' % (sl, os.path.basename(f)), '', go)

    def ab_label(self, kind):
        ab = self.ab[kind]
        if not ab: return 'A/B compare…'
        a, b, cur = ab
        return 'A/B %s: %d|%d' % ('A' if cur == a else 'B', a, b)

    def ab_set(self, kind, t):
        try: a, b = (int(x) for x in t.replace(' ', '').split(','))
        except ValueError: return self.msg('two slot numbers, e.g. 1,6', A_RED)
        top = 10 if kind == 'nam' else 64
        if not (1 <= a <= top and 1 <= b <= top): return self.msg('slots 1..%d' % top, A_RED)
        self.ab[kind] = (a, b, b); self.ab_flip(kind)

    def ab_flip(self, kind):
        a, b, cur = self.ab[kind]; nxt = a if cur == b else b
        msgs = ([bytes([0xb0, 3, 54 + nxt - 1])] if kind == 'nam' else [bytes([0xb0, 9, 25]), bytes([0xb0, 66, nxt - 1])])
        if not self.live: self.ab[kind] = (a, b, nxt); return self.msg('DRY-RUN A/B: would switch to slot %d (LIVE with l)' % nxt, A_DIM)
        f, rx, out = send(msgs, 'tui_ab', True, self.port)
        self.ab[kind] = (a, b, nxt)
        self.msg('%s A/B -> %s slot %d (%s)' % ('NAM' if kind == 'nam' else 'CAB', 'A' if nxt == a else 'B', nxt, 'live edit, not saved'), A_GRN)

    def ir_select(self, sl):
        import mg30_ir as IRM
        if not sl.isdigit() or int(sl) < 1: return self.msg('slots start at 1', A_RED)
        if not self.live: return self.msg('DRY-RUN: CC 9 = 25, CC 66 = %d (LIVE with l)' % (int(sl) - 1), A_DIM)
        f, rx, out = send(IRM.select_msgs(int(sl) - 1), 'tui_irsel', True, self.port)
        self.msg('CAB -> COLLECTION %s (SAVE on the pedal to keep it)' % sl, A_GRN)

    def nam_list(self):
        if not self.live: return self.msg('reading the NAM slots needs LIVE (l)', A_YEL)
        import mg30_nam as NM
        f, rx, out = send(NM.list_msgs(), 'tui_namlist', True, self.port)
        names = {}
        for r in rx:
            if r[:6] == b'\xf0\x43\x58\x70\x58\x02':
                s, sub, rec = NM.parse_reply(r); names[s] = rec[:32].split(b'\0')[0].decode('ascii', 'replace') or '-'
        self.msg('NAM: ' + '  '.join('%d %s' % (s + 1, names.get(s, '?')) for s in range(10)) if names else 'no reply (%s)' % out)

    def restore_ask(self, f, presets):
        import mg30_backup as MB
        if not os.path.isfile(f): return self.msg('no such file: %s' % f, A_RED)
        try: MB.parse_presets(presets)
        except SystemExit as e: return self.msg(str(e), A_RED)
        if not self.live: return self.msg(quiet(lambda: MB.restore(f, presets, False)), A_DIM)
        self.ask('OVERWRITE presets %s in the unit with %s (a safety backup is taken first). Type yes' % (presets, os.path.basename(f)), '',
                 lambda t: self.restore_run(f, presets) if t.strip() == 'yes' else self.msg('cancelled'))

    def restore_run(self, f, presets):
        import mg30_backup as MB
        self.msg('restore running (safety backup, write, read-back: a few minutes) ...')
        res = {}
        out = quiet(lambda: res.update(ok=MB.restore(f, presets, True, self.port)))
        self.msg(out, A_GRN if res.get('ok') else A_RED)

    def bootpic(self, extra):
        import bootpic as BP
        if self.live: self.msg('boot picture upload running (a few minutes) ...')
        out = quiet(lambda: BP.main(extra + (['--live', '--yes'] if self.live else [])))
        self.msg(out, A_RED if 'rror' in out or 'no/negative' in out else A_GRN)

    def bootpic_file(self, path):
        path = os.path.expanduser(path)
        if not os.path.isfile(path): return self.msg('no such file: %s' % path, A_RED)
        if not self.live: return self.bootpic([path])
        self.ask('upload %s as boot picture (a few minutes). Type yes' % os.path.basename(path), '',
                 lambda t: self.bootpic([path]) if t.strip() == 'yes' else self.msg('cancelled'))

    # ---- block model / on-off, live via MIDI CC 0..11 (edit buffer of the selected preset + scene)
    def models(self, b):
        cat = PR.CATEGORY[b]; ids = sorted(PR.MODELS.get(cat, {}))
        if b == 'IR': ids = sorted(PR.CAB_PERM[i] for i in ids if i < len(PR.CAB_PERM))
        return [i for i in ids if i < 64] or [0]

    def model_name(self, b, m):
        return PR.block_str(b, m).split(':', 1)[1]

    def model_typed(self, b, t):
        ids = self.models(b)
        if t.isdigit() and int(t) in ids: m = int(t)
        else:
            hit = [i for i in ids if t.lower() in self.model_name(b, i).lower()]
            if not hit: return self.msg('no %s model matches %r' % (b, t), A_RED)
            m = hit[0]
        cur = self.d.chunk(self.n, self.s)[E.IDS[b]]; self.set_block(b, (cur & 0x40) | m)

    def set_block(self, b, val):
        d, n, s = self.d, self.n, self.s; blk = E.IDS[b]
        msgs = []
        if self.live:                                       # the pedal edits its CURRENT preset + scene: ask, switch only if needed
            f0, rx0, _ = send([E.m5a(0, 0)], 'tui_where', True, self.port)
            r0 = [r for r in E.replies(rx0, 0) if r[0] == 0]
            at = (r0[-1][7], r0[-1][8]) if r0 else None
            if at != (n, s): msgs += [SX.pc(n), bytes([0xb0, 80, s])]
        msgs.append(bytes([0xb0, blk, val & 0x7f]))
        desc = '%s -> %s %s' % (b, self.model_name(b, val & 0x3f), 'off' if val & 0x40 else 'on')
        if not self.live:                                   # preview: the grid shows it, nothing is sent
            if not hasattr(d, 'live_blk'): d.live_blk = {}
            d.live_blk[(n, s, blk)] = val & 0x7f
            return self.msg('DRY-RUN (not sent): %s (%s); LIVE with l' % (desc, ' '.join(m.hex() for m in msgs)), A_DIM)
        f, rx, out = send(msgs, 'tui_block', True, self.port)
        self.unit_at = (n, s)
        if not hasattr(d, 'live_blk'): d.live_blk = {}
        d.live_blk[(n, s, blk)] = val & 0x7f
        self.msg('%s %s: %s (live; SAVE on the pedal to keep)' % (PR.slotname(n), 'scene %d' % (s + 1), desc), A_GRN)

    def move_block(self, step):
        """move the selected block one place left/right in the chain (live op 0x0d = order[12] + byte 93).
        Stock rules kept: AMP + IR move together (IR right after AMP), PATCH LEVEL stays last."""
        d, n, s = self.d, self.n, self.s; c = d.chunk(n, s)
        order = list(c[94:106]); b = self.rows()[self.row][1]; bid = E.IDS[b]
        if bid == E.IDS['PATCH']: return self.msg('PATCH LEVEL stays at the end of the chain', A_YEL)
        unit = [E.IDS['AMP'], E.IDS['IR']] if bid in (E.IDS['AMP'], E.IDS['IR']) and abs(order.index(E.IDS['AMP']) - order.index(E.IDS['IR'])) == 1 else [bid]
        unit = sorted(unit, key=order.index)
        i = order.index(unit[0]); rest = [x for x in order if x not in unit]
        j = i + step
        last = len(rest) - (1 if rest and rest[-1] == E.IDS['PATCH'] else 0)
        if j < 0 or j > last: return self.msg('%s is already at the %s' % (b, 'start' if step < 0 else 'end'), A_YEL)
        new = rest[:j] + unit + rest[j:]
        msg = SX.msg(0x0d, 1, bytes(new) + bytes([c[93] & 0x7f]))       # op 0x0d = 13 RAW bytes (as mg30_sysex build-order, [HW] T12)
        self.send_live([msg], 'order', '%s moved %s: %s' % (b, 'left' if step < 0 else 'right', ' '.join(PR.BLOCKS[x] for x in new)),
                       lambda: setattr(d, 'live_order', {**getattr(d, 'live_order', {}), (n, s): bytes(new)}))
        self.row = next(r for r, (k, v, cells) in enumerate(self.rows()) if k == 'blk' and v == b)

    def send_live(self, core, tag, desc, apply):
        """live edit of the pedal's current preset + scene (switch to the shown one first if needed); dry-run = preview."""
        n, s = self.n, self.s
        if not self.live:
            apply(); return self.msg('DRY-RUN (not sent): %s; LIVE with l' % desc, A_DIM)
        f0, rx0, _ = send([E.m5a(0, 0)], 'tui_where', True, self.port)
        r0 = [r for r in E.replies(rx0, 0) if r[0] == 0]
        pre = [] if r0 and (r0[-1][7], r0[-1][8]) == (n, s) else [SX.pc(n), bytes([0xb0, 80, s])]
        f, rx, out = send(pre + core, 'tui_' + tag, True, self.port)
        bad = [r for r in rx if r[:4] == b'\xf0\x43\x58\x70' and r[4] == 0x7f]
        if bad: return self.msg('the unit refused it (%s)' % bad[0].hex(' '), A_RED)
        apply(); self.msg('%s %s: %s (live; SAVE on the pedal to keep)' % (PR.slotname(n), 'scene %d' % (s + 1), desc), A_GRN)

    def set_longt(self, ms):
        ms = max(100, min(2550, ms // 10 * 10)); st = self.d.stomp(self.n, self.s)
        self.apply_stomp(self.stomp_args(st, longt=str(ms))); self.msg('scene %d long press: %d ms' % (self.s + 1, ms))

    def apply_xslot(self, t):
        args = t.split()
        pl, rep = E.xslot_payload(self.n, self.s, args, src=self.d.src, force='--force' in args, count_other=False)
        for line in rep.splitlines()[1:]: self.msg(line, A_RED if 'OVER' in line else A_NORM)
        if pl is None: return
        # mg30ed checks the chain + the slots named in this edit only; the TUI also counts the slot that stays as it is
        d, n, s = self.d, self.n, self.s
        old = d.pend.get(n, {}).get('tails', {}).get(s); snap = (None if old is None else bytearray(old), set(d.pend.get(n, {}).get('dirty', ())))
        for off, data in pl: d.set_section(n, s, {0x08: 'x1', 0x20: 'x2'}[off], data)
        ld, bu = d.load(n, s)
        if ld > bu and '--force' not in args:
            p = d.pend[n]
            if snap[0] is None: p['tails'].pop(s, None)
            else: p['tails'][s] = snap[0]
            p['dirty'] = snap[1]
            self.msg('refused: total with both extras %d > budget %d (add --force to keep it anyway)' % (ld, bu), A_RED)

    def apply_exp(self, t):
        kv = dict(x.split('=', 1) for x in t.split())
        for i, key in enumerate(('e1', 'e2')):
            if key in kv:
                cur = bytearray(self.d.payload(self.n, self.s)[0x40:0x58]); cur[12 * i:12 * i + 12] = E.exp_entries(kv[key])
                self.d.set_section(self.n, self.s, 'exp', bytes(cur))
        self.msg('scene %d EXP: %s' % (self.s + 1, '  '.join('%s=%s' % x for x in zip(('EXP1', 'EXP2'), self.d.exp(self.n, self.s)))))

    # ------------------------------------------------------------ writes / unit
    def write(self, confirmed=False):
        d, n = self.d, self.n
        tm, rm, desc = d.messages(n)
        if not tm and not rm: return self.msg('nothing unsent for %s' % PR.slotname(n))
        if self.live and tm and not confirmed:
            bk = today_backup()
            if not bk: return self.msg('LIVE write stores into the preset slot: no backup from today -> press b first', A_RED)
            try: err = E.commit_check([n])                    # core7c (e): COMMIT stores unsaved edit-buffer changes too
            except SystemExit as x: err = 'commit check failed: %s' % x
            if err: return self.msg(err + ' -> save/reselect on the unit first', A_RED)
            return self.ask('STORE into %s (%s); backup %s. Type yes' % (PR.slotname(n), '; '.join(desc), os.path.basename(bk)), '',
                            lambda t: self.write(True) if t.strip() == 'yes' else self.msg('write cancelled'))
        for msgs, tag in ((tm, 'tui_tail%d' % n), (rm, 'tui_route%d' % n)):
            if not msgs: continue
            f, rx, out = send(msgs, tag, self.live, self.port)
            bad = [r for r in E.replies(rx, 2) + E.replies(rx, 3) if r[0] == 0x7F]
            self.msg('%s %s -> %s  %s' % ('SENT' if self.live else 'DRY-RUN', tag, os.path.relpath(f, ROOT), out),
                     A_RED if bad else (A_GRN if self.live else A_NORM))
            if bad: return self.msg('unit replied error %s: edits kept' % bad[0].hex(' '), A_RED)
        self.msg('; '.join(desc))
        if rm: self.msg('routing is in the EDIT BUFFER only: save on the unit to keep it', A_YEL)
        if self.live: d.written(n, True)
        else: self.msg('dry-run: edits stay unsent (u undoes them)', A_DIM)

    def read_unit(self):
        if not self.live: return self.msg('r reads from the unit: switch to LIVE first (l)', A_YEL)
        n = self.n
        f, rx, out = send([E.m5a(0, 1, [n, s, off, 57]) for s in range(3) for off in (0, 57)], 'tui_read%d' % n, True, self.port)
        rr = [r for r in E.replies(rx, 1) if r[0] == 1 and r[1] == n]
        if not rr: return self.msg('no READ replies (%s)' % out, A_RED)
        img = E.backup_image(rr)
        for s in range(3):
            k = (n * 3 + s) * TL; self.d.tails[k:k + TL] = img[k:k + TL]
        self.msg('read %s from unit: %s' % (PR.slotname(n), ' '.join(self.d.status(n, s) for s in range(3))), A_GRN)

    def info(self):
        if not self.live: return self.msg('i asks the unit: switch to LIVE first (l)', A_YEL)
        f, rx, out = send([E.m5a(0, 0), E.m5a(0, 6), E.m5a(1, 10, [0x7f])], 'tui_info', True, self.port)
        for r in E.replies(rx, 10):
            if r[0] != 0x7F: self.read_flags(r); self.msg('features on the unit: %s' % (','.join(f for f, b, _ in FEATS if self.flags & b) or 'none'))
        for r in E.replies(rx, 0):
            if r[0] == 0: self.msg('blob v%d features %#x ext v%d amp_lat %d preset %d scene %d' % (r[1], r[2] | r[3] << 7, r[4], r[5] << 7 | r[6], r[7], r[8]))
        for r in E.replies(rx, 6):
            if EXTRAS: self.msg(E.describe_xinfo(r))
        if not rx: self.msg('no reply (%s) — stock firmware or unit not connected?' % out, A_RED)

    def backup(self):
        if not self.live: return self.msg('b backs up the unit: switch to LIVE first (l)', A_YEL)
        import mg30_backup as MB
        res = {}
        out = quiet(lambda: res.update(r=MB.full_backup(port=self.port)))
        if 'r' not in res: self.msg('backup failed: %s' % out, A_RED); return False
        self.msg('backup -> %s (%d missing parts)' % (os.path.basename(res['r'][0]), len(res['r'][1])), A_GRN if not res['r'][1] else A_YEL)
        return True

    # ------------------------------------------------------------ mouse
    def click(self, y, x, btn='left'):
        """mouse: a click on a preset/scene/row/cell selects it; a DOUBLE click on a cell = Space/Enter (toggle, prompt).
        Wheel scrolls the list (over it) or moves the row cursor. Ignored while a prompt is open (typed confirmations stay)."""
        if self.prompt: return True
        if self.help: self.help = False; return True
        tag = next((t for (hy, hx0, hx1, t) in getattr(self, 'hits', []) if hy == y and hx0 <= x < hx1), None)
        if btn in ('up', 'down'):
            over_list = tag and tag[0] == 'preset'
            if over_list: self.focus = 'list'
            return self.key('KEY_UP' if btn == 'up' else 'KEY_DOWN')
        if tag is None: return True
        if tag[0] == 'preset': self.n = tag[1]; self.focus = 'grid'
        elif tag[0] == 'scene': self.s = tag[1]
        elif tag[0] == 'row': self.focus = 'grid'; self.row = tag[1]
        elif tag[0] == 'cell':
            self.focus, self.row, self.col = 'grid', tag[1], tag[2]
            if btn == 'double':                               # double click = Space/Enter on that cell
                try: self.act('act')
                except (Exception, SystemExit) as e: self.msg('error: %s' % e, A_RED)
        return not self.quit

    # ------------------------------------------------------------ keys
    def key(self, k):
        d = self.d
        if self.prompt:
            lab, txt, cb = self.prompt
            if k in ('\n', '\r', 'KEY_ENTER'):
                self.prompt = None
                try: cb(txt)
                except (Exception, SystemExit) as e: self.msg('error: %s' % e, A_RED)
            elif k == '\x1b': self.prompt = None
            elif k in ('KEY_BACKSPACE', '\x7f', '\b'): self.prompt = (lab, txt[:-1], cb)
            elif k == '\x15': self.prompt = (lab, '', cb)                       # Ctrl-U clears the line
            elif len(k) == 1 and k.isprintable(): self.prompt = (lab, txt + k, cb)
            return not self.quit
        if self.help:
            self.help = k not in ('?', '\x1b', 'q', 'KEY_F(1)', '\n', '\r', ' '); return True
        keys = sorted(d.recs)
        try:
            if k == 'q':
                if not d.dirty(): return False
                self.ask('unsent edits in %s — quit anyway? (yes)' % ' '.join(PR.slotname(x) for x in d.dirty()), '',
                         lambda t: setattr(self, 'quit', t.strip() == 'yes'))
            elif k in ('?', 'KEY_F(1)'): self.help = True
            elif k == '\t' or (k == 'KEY_LEFT' and self.focus == 'grid' and self.col == 0) or (k == 'KEY_RIGHT' and self.focus == 'list'):
                self.focus = 'list' if self.focus == 'grid' else 'grid'
            elif k in ('KEY_UP', 'KEY_DOWN', 'k', 'j'):
                st = -1 if k in ('KEY_UP', 'k') else 1
                if self.focus == 'list': self.n = keys[max(0, min(len(keys) - 1, keys.index(self.n) + st))]
                else: self.row = max(0, min(len(self.rows()) - 1, self.row + st))
            elif k in ('KEY_LEFT', 'KEY_RIGHT', 'h', 'l') and self.focus == 'grid' and not (k == 'l'):
                cells = self.cell()  # clamps row
                ncell = len(self.rows()[self.row][2])
                self.col = max(0, min(ncell - 1, min(self.col, ncell - 1) + (-1 if k in ('KEY_LEFT', 'h') else 1)))
            elif k in ('KEY_PPAGE', 'KEY_NPAGE'):
                self.n = keys[max(0, min(len(keys) - 1, keys.index(self.n) + (-1 if k == 'KEY_PPAGE' else 1)))]
            elif k in ('KEY_HOME', 'g'): self.row, self.col = 0, 0
            elif k in '123' and len(k) == 1: self.s = int(k) - 1
            elif k in ('[', ']'): self.s = (self.s + (1 if k == ']' else -1)) % 3
            elif k in (' ', '\n', '\r', 'KEY_ENTER'):
                if self.focus == 'list': self.focus = 'grid'
                else: self.act('act')
            elif k in MOVE_UP + MOVE_DN and self.focus == 'grid' and self.rows()[self.row][0] == 'blk':
                self.move_block(-1 if k in MOVE_UP else 1)                       # earlier / later in the chain
            elif k in ('+', '='): self.act('inc')
            elif k in ('-', '_'): self.act('dec')
            elif k in ('KEY_DC', 'KEY_BACKSPACE', '\x7f'): self.act('del')
            elif k == '/':
                def jump(t):
                    t = t.strip().upper()
                    v = (int(t[:-1]) - 1) * 4 + 'ABCD'.index(t[-1]) if t[-1:] in 'ABCD' and t[:-1].isdigit() else int(t)
                    if v not in d.recs: raise ValueError('preset %s not in source' % t)
                    self.n = v
                self.ask('go to preset (e.g. 12B)', '', jump)
            elif k == 'w': self.write()
            elif k == 'u':
                if d.dirty(self.n): d.drop(self.n); self.msg('undid all unsent edits of %s' % PR.slotname(self.n))
                else: self.msg('nothing to undo in %s' % PR.slotname(self.n))
            elif k == 'l':
                if self.live: self.live = False; self.msg('DRY-RUN: nothing is sent', A_GRN)
                else: self.ask('LIVE sends to the unit. Type live', '', lambda t: (setattr(self, 'live', t.strip() == 'live'),
                                                                                  self.msg('LIVE on' if t.strip() == 'live' else 'still DRY-RUN', A_RED if t.strip() == 'live' else A_NORM)))
            elif k == 'r': self.read_unit()
            elif k == 'i': self.info()
            elif k == 'b': self.backup()
        except (Exception, SystemExit) as e:
            self.msg('error: %s' % e, A_RED)
        return not self.quit


# ---------------------------------------------------------------- curses front end
def run_curses(ui):
    import curses

    def main(scr):
        curses.curs_set(0); curses.use_default_colors()
        pal = {A_NORM: 0, A_DIM: curses.A_DIM, A_BOLD: curses.A_BOLD, A_REV: curses.A_REVERSE}
        for i, (a, col) in enumerate(((A_RED, curses.COLOR_RED), (A_GRN, curses.COLOR_GREEN), (A_YEL, curses.COLOR_YELLOW), (A_CYN, curses.COLOR_CYAN))):
            curses.init_pair(i + 1, col, -1); pal[a] = curses.color_pair(i + 1) | (curses.A_BOLD if a == A_RED else 0)
        scr.keypad(True)
        try:
            curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION); curses.mouseinterval(250)
        except Exception: pass
        scr.timeout(150)                                  # idle ticks: follow the unit's preset/scene (#1)
        redraw = True
        while True:
            if redraw:
                H, W = scr.getmaxyx()
                scr.erase()
                if H < MIN_H or W < MIN_W:
                    scr.addstr(0, 0, ('terminal too small (%dx%d, need %dx%d)' % (W, H, MIN_W, MIN_H))[:W - 1])
                else:
                    cv = Canvas(H, W); ui.draw(cv)
                    for y, x, s, a in cv.ops:
                        try: scr.addstr(y, x, s, pal[a])
                        except curses.error: pass
                scr.refresh(); redraw = False
            try: k = scr.get_wch()
            except curses.error: k = None                     # 150 ms without a key
            if k is None:
                redraw = any([ui.on_midi(m) for m in (LISTEN.poll() if LISTEN else [])])
                continue
            redraw = True
            if k == curses.KEY_MOUSE:
                try: _, mx, my, _, bs = curses.getmouse()
                except curses.error: continue
                b4 = getattr(curses, 'BUTTON4_PRESSED', 0); b5 = getattr(curses, 'BUTTON5_PRESSED', 0x200000)
                btn = 'up' if bs & b4 else 'down' if bs & b5 else 'double' if bs & curses.BUTTON1_DOUBLE_CLICKED else 'left' if bs & (curses.BUTTON1_CLICKED | curses.BUTTON1_RELEASED | curses.BUTTON1_PRESSED) else None
                if bs & curses.BUTTON1_PRESSED and not bs & (curses.BUTTON1_CLICKED | curses.BUTTON1_DOUBLE_CLICKED): continue   # act on click only
                if btn and not ui.click(my, mx, btn): break
                continue
            if not isinstance(k, str): k = curses.keyname(k).decode()
            if not ui.key(k): break
    os.environ.setdefault('ESCDELAY', '25')
    curses.wrapper(main)


MIN_W, MIN_H = 100, 28
SNAP_KEYS = {'UP': 'KEY_UP', 'DOWN': 'KEY_DOWN', 'LEFT': 'KEY_LEFT', 'RIGHT': 'KEY_RIGHT', 'SPACE': ' ', 'ENTER': '\n',
             'BS': 'KEY_BACKSPACE', 'DEL': 'KEY_DC', 'PGDN': 'KEY_NPAGE', 'PGUP': 'KEY_PPAGE', 'TAB': '\t', 'ESC': '\x1b'}


def main():
    a = sys.argv[1:]
    opt = lambda k, dflt=None: a[a.index(k) + 1] if k in a else dflt
    src = opt('--from') or newest(BK + '*.mg30patch')
    if not src and '--snapshot' not in a:                   # first start: no preset backup yet -> read the presets now
        print('Scissors editor: no preset backup found (%s).' % BK)
        print('Connect the MG-30 by USB (normal mode, switched on) and press Enter to read all presets now (about a minute),')
        try: input('or Ctrl-C to quit. ')
        except (KeyboardInterrupt, EOFError): sys.exit('\nquit')
        import mg30_backup as MB
        src, miss = MB.full_backup(port=opt('--port'))
        print('backup ->', src, '(%d missing parts)' % len(miss))
    tails = opt('--tails', newest(BK + '*.tails.bin'))
    if tails == 'none': tails = None
    ui = UI(Doc(src, tails), opt('--port'))
    if '--snapshot' in a:
        ui.n = int(opt('--preset', ui.n)); ui.s = int(opt('--scene', 1)) - 1
        for k in filter(None, opt('--keys', '').split('~')):         # '~'-separated: names above or literal text (typed char by char)
            if k.startswith('MIDI:'): ui.on_midi(bytes.fromhex(k[5:])); continue   # message from the unit, e.g. MIDI:b05002
            if k.startswith(('CLICK:', 'DCLICK:', 'WHEEL:')):
                cv0 = Canvas(int(opt('--h', MIN_H)), int(opt('--w', MIN_W + 10))); ui.draw(cv0)
                if k.startswith(('CLICK:', 'DCLICK:')): yy, xx = (int(v) for v in k.split(':')[1].split(',')); ui.click(yy, xx, 'double' if k[0] == 'D' else 'left')
                else: ui.click(0, 0, k[6:])
                continue
            for kk in ([SNAP_KEYS[k]] if k in SNAP_KEYS else list(k)): ui.key(kk)
        cv = Canvas(int(opt('--h', MIN_H)), int(opt('--w', MIN_W + 10))); ui.draw(cv); print(cv.text())
        if '--log' in a: print('\n'.join(t for t, _ in ui.log))
        return
    global LISTEN
    LISTEN = Listener(opt('--port'))
    mg30_port.open_port = _shared_open                      # every other port user (sends, backups) pauses the listener
    try: run_curses(ui)
    finally: LISTEN.pause()


if __name__ == '__main__':
    main()
