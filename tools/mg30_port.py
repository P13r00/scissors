"""MIDI connection to the MG-30, one interface for all systems.
- Linux: raw ALSA device /dev/snd/midiC*D* (the path used for all [HW] work; no extra packages).
- Windows / macOS (or Linux with SCISSORS_MIDI=rtmidi): python-rtmidi (WinMM / CoreMIDI), port name containing
  'MG-30' / 'MG30' / 'NUX'. SysEx is enabled on input; rtmidi hands over whole messages.
Port.open(hint=None): hint = a /dev/snd path (raw) or part of a port name (rtmidi); None = auto.
read(timeout) returns whatever bytes arrived (feed them to mg30_send.Rx)."""
import os, sys, time, glob, re

NAMES = ('MG-30', 'MG30', 'NUX')


def find_raw():
    if not os.path.exists('/proc/asound/cards'): return None
    for line in open('/proc/asound/cards'):
        m = re.match(r'\s*(\d+) \[.*\]: .*MG-?30', line, re.I)
        if m:
            d = sorted(glob.glob('/dev/snd/midiC%sD*' % m.group(1)))
            if d: return d[0]
    return None


class RawPort:
    def __init__(s, path):
        import select; s._sel = select.select
        s.name = path; s.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    def write(s, m): os.write(s.fd, m)
    def read(s, timeout=0.02):
        r, _, _ = s._sel([s.fd], [], [], timeout)
        if not r: return b''
        try: return os.read(s.fd, 4096)
        except BlockingIOError: return b''
    def close(s): os.close(s.fd)


class RtPort:
    def __init__(s, hint=None):
        try: import rtmidi
        except ImportError: raise SystemExit('python-rtmidi is needed on this system: pip install python-rtmidi')
        s.mi, s.mo = rtmidi.MidiIn(), rtmidi.MidiOut()
        want = [hint] if hint else list(NAMES)
        def pick(dev):
            for i, n in enumerate(dev.get_ports()):
                if any(w.lower() in n.lower() for w in want): return i, n
            return None, None
        ii, ni = pick(s.mi); io_, no = pick(s.mo)
        if ii is None or io_ is None: raise SystemExit('MG-30 not found among MIDI ports: %s' % (s.mo.get_ports() or 'none'))
        s.mi.open_port(ii); s.mo.open_port(io_); s.mi.ignore_types(sysex=False, timing=True, active_sense=True)
        s.name = no
    def write(s, m):
        s.mo.send_message(list(m))
    def read(s, timeout=0.02):
        end = time.time() + timeout; out = bytearray()
        while True:
            msg = s.mi.get_message()
            while msg:
                out += bytes(msg[0]); msg = s.mi.get_message()
            if out or time.time() >= end: return bytes(out)
            time.sleep(0.002)
    def close(s):
        s.mi.close_port(); s.mo.close_port()


def open_port(hint=None):
    if hint and hint.startswith('/dev/'): return RawPort(hint)
    if os.environ.get('SCISSORS_MIDI') != 'rtmidi' and sys.platform.startswith('linux') and not hint:
        p = find_raw()
        if p: return RawPort(p)
    return RtPort(hint)


def describe(hint=None):
    """for status output: which port would be used (None if no unit)."""
    if sys.platform.startswith('linux') and os.environ.get('SCISSORS_MIDI') != 'rtmidi':
        return find_raw()
    try:
        p = RtPort(hint); n = p.name; p.close(); return n
    except SystemExit: return None
