#!/usr/bin/env python3
"""Send a .syx/.mid-bytes file to the MG-30, one message at a time, and log everything the unit sends back.
DRY-RUN unless --live is given (then it really writes to the unit: follow notes/p5_plan.md, backup first).

Usage:
  mg30_send.py FILE [FILE...] [--live] [--port /dev/snd/midiCxDy] [--log OUT.jsonl] [--gap MS] [--timeout MS]

- Messages are split from the file: SysEx f0..f7, CC (Bn cc vv), PC (Cn pp).
- After each SysEx write (mode 01) it waits for the reply of the same op (mode 03 ack / 02 data) or the
  'unsupported' reply (op 7f / 7f 02) up to --timeout; a missing ack or unsupported reply STOPS the run.
- After CC/PC it collects incoming bytes for --gap ms (unit echoes CC + 7e notify).
- Raw ALSA rawmidi device, no deps. Port auto-detected from /proc/asound/cards ("MG-30"/"MG30").
"""
import sys, os, time, json, select, glob, re

def split_msgs(b):
    out, i = [], 0
    while i < len(b):
        x = b[i]
        if x == 0xF0:
            j = b.index(0xF7, i); out.append(b[i:j + 1]); i = j + 1
        elif x & 0xF0 in (0xB0, 0x80, 0x90, 0xE0):
            out.append(b[i:i + 3]); i += 3
        elif x & 0xF0 in (0xC0, 0xD0):
            out.append(b[i:i + 2]); i += 2
        else:
            raise ValueError(f'bad status byte {x:#x} at {i}')
    return out

def find_port():
    for line in open('/proc/asound/cards'):
        m = re.match(r'\s*(\d+) \[.*\]: .*MG-?30', line, re.I)
        if m:
            d = sorted(glob.glob(f'/dev/snd/midiC{m.group(1)}D*'))
            if d: return d[0]
    return None

class Rx:
    """Incoming byte parser -> complete messages (SysEx + short)."""
    def __init__(s): s.buf = bytearray(); s.msgs = []
    def feed(s, data):
        for x in data:
            if x >= 0xF8: continue                      # realtime
            if x & 0x80 and x != 0xF7 and s.buf and s.buf[0] == 0xF0:
                s.buf = bytearray()                     # aborted SysEx
            s.buf.append(x)
            b = s.buf
            if b[0] == 0xF0:
                if x == 0xF7: s.msgs.append(bytes(b)); s.buf = bytearray()
            elif b[0] & 0xF0 in (0xC0, 0xD0) and len(b) == 2 or len(b) == 3:
                s.msgs.append(bytes(b)); s.buf = bytearray()
            elif not b[0] & 0x80:
                s.buf = bytearray()                     # stray data byte

def main():
    a = sys.argv[1:]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    live = '--live' in a
    files = [x for i, x in enumerate(a) if not x.startswith('--') and (i == 0 or a[i - 1] not in ('--port', '--log', '--gap', '--timeout'))]
    gap, tmo = int(opt('--gap', 400)) / 1000, int(opt('--timeout', 2000)) / 1000
    msgs = [m for f in files for m in split_msgs(open(f, 'rb').read())]
    # Hard block: HW-config / factory-test writes (flash 0x3f000 = bootloader area). notes/firmware.md.
    BLOCK = {0x04, 0x76, 0x77, 0x78, 0x70, 0x72}
    bad = [m for m in msgs if m[:4] == b'\xf0\x43\x58\x70' and m[4] in BLOCK and m[5] != 0]
    if bad: sys.exit(f'REFUSED: blocked write op(s) {sorted({m[4] for m in bad})} (HW config / factory test)')
    port = opt('--port') or find_port()
    print(f'{len(msgs)} messages from {files}; port {port}; {"LIVE" if live else "DRY-RUN (add --live to send)"}')
    if not live:
        for m in msgs[:20]: print('  would send', m[:12].hex(' '), '...' if len(m) > 12 else '', f'({len(m)} B)')
        if len(msgs) > 20: print(f'  ... {len(msgs) - 20} more')
        return
    if not port: sys.exit('no MG-30 rawmidi port found (amidi -l), pass --port')
    log = open(opt('--log', f'captures/send_{time.strftime("%Y%m%d_%H%M%S")}.jsonl'), 'a')
    fd = os.open(port, os.O_RDWR | os.O_NONBLOCK); rx = Rx(); t0 = time.time()
    def pump(until, want=None):
        while time.time() < until:
            r, _, _ = select.select([fd], [], [], 0.02)
            if r:
                try: rx.feed(os.read(fd, 4096))
                except BlockingIOError: pass
            while rx.msgs:
                m = rx.msgs.pop(0)
                log.write(json.dumps({'t': round(time.time() - t0, 4), 'dir': 'in', 'msg': m.hex()}) + '\n')
                if want and want(m): return m
        return None
    ok = True
    for n, m in enumerate(msgs):
        os.write(fd, m)
        log.write(json.dumps({'t': round(time.time() - t0, 4), 'dir': 'out', 'msg': m.hex()}) + '\n')
        if m[0] == 0xF0 and m[1:4] == b'\x43\x58\x70':
            op, mode = m[4], m[5]
            want = lambda r: r[:4] == b'\xf0\x43\x58\x70' and (r[4] == op or r[4] == 0x7F)
            r = pump(time.time() + tmo, want)
            if r is None or r[4] == 0x7F or (mode == 1 and r[5] not in (2, 3)):  # 0d acks with 02 [HW batch capture]
                print(f'STOP at msg {n} op {op:02x}: reply {r.hex(" ") if r else "none"}'); ok = False; break
            print(f'  {n:3} op {op:02x} mode {mode} -> reply {r[4]:02x} {r[5]:02x} ({len(r)} B)')
        else:
            pump(time.time() + gap); print(f'  {n:3} sent {m.hex(" ")}')
    pump(time.time() + gap)
    os.close(fd); log.close()
    print('done' if ok else 'stopped', '- log', log.name)

if __name__ == '__main__':
    main()
