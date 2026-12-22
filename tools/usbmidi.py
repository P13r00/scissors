#!/usr/bin/env python3
"""usbmon pcapng -> USB-MIDI events -> MIDI messages (SysEx reassembled).

Usage:
  usbmidi.py CAPTURE.pcapng [--dev N] [--out FILE.jsonl] [--summary] [--list [N]] [--gap SEC]
Default: --summary.  --out writes one JSON object per message:
  {"t": rel_time, "dir": "out"|"in", "msg": "hex"}
  out = host->MG-30 (EP 0x02), in = MG-30->host (EP 0x82).
No dependencies (own pcapng reader, Linux usbmon 64-byte header).
"""
import struct, sys, json, argparse, collections

# USB-MIDI CIN -> number of valid MIDI bytes
CIN_LEN = {0x2: 2, 0x3: 3, 0x4: 3, 0x5: 1, 0x6: 2, 0x7: 3, 0x8: 3, 0x9: 3, 0xA: 3,
           0xB: 3, 0xC: 2, 0xD: 2, 0xE: 3, 0xF: 1}


def read_pcapng(path):
    """Yield (ts_float, packet_bytes) for every EPB/SPB. Assumes usec resolution unless if_tsresol says otherwise."""
    data = open(path, 'rb').read()
    off, endian, tsres = 0, '<', [1e-6]
    while off + 12 <= len(data):
        btype, blen = struct.unpack_from(endian + 'II', data, off)
        if btype == 0x0A0D0D0A:  # SHB: detect endianness
            bom = data[off + 8:off + 12]
            endian = '<' if bom == b'\x4d\x3c\x2b\x1a' else '>'
            btype, blen = struct.unpack_from(endian + 'II', data, off)
            tsres = []
        elif btype == 1:  # IDB
            res = 1e-6
            o = off + 16
            while o + 4 <= off + blen - 4:
                code, ln = struct.unpack_from(endian + 'HH', data, o)
                if code == 0:
                    break
                if code == 9:
                    v = data[o + 4]
                    res = 2.0 ** -(v & 0x7f) if v & 0x80 else 10.0 ** -v
                o += 4 + ((ln + 3) & ~3)
            tsres.append(res)
        elif btype == 6:  # EPB
            ifid, th, tl, caplen, _ = struct.unpack_from(endian + 'IIIII', data, off + 8)
            ts = ((th << 32) | tl) * (tsres[ifid] if ifid < len(tsres) else 1e-6)
            yield ts, data[off + 28:off + 28 + caplen]
        if blen < 12:
            break
        off += blen


def usb_payloads(path, dev=None):
    """Yield (ts, dir, epnum, bytes) for bulk/interrupt MIDI payloads."""
    for ts, pkt in read_pcapng(path):
        if len(pkt) < 64:
            continue
        typ = chr(pkt[8]); xfer = pkt[9]; ep = pkt[10]; devnum = pkt[11]
        if dev is not None and devnum != dev:
            continue
        if xfer not in (1, 3):  # 0=iso? usbmon: 0 iso,1 intr,2 ctrl,3 bulk
            continue
        payload = pkt[64:]
        if not payload:
            continue
        if ep & 0x80 and typ == 'C':
            yield ts, 'in', ep, payload
        elif not ep & 0x80 and typ == 'S':
            yield ts, 'out', ep, payload


def midi_messages(path, dev=None):
    """Yield dicts {t, dir, msg(bytes)} with SysEx reassembled per direction."""
    t0 = None
    sx = {'in': None, 'out': None}
    for ts, d, ep, pl in usb_payloads(path, dev):
        if t0 is None:
            t0 = ts
        for i in range(0, len(pl) - 3, 4):
            cin = pl[i] & 0x0F
            if pl[i:i + 4] == b'\0\0\0\0':
                continue
            n = CIN_LEN.get(cin, 0)
            b = pl[i + 1:i + 1 + n]
            if cin in (0x4, 0x5, 0x6, 0x7) or (sx[d] is not None and cin == 0xF):
                if sx[d] is None:
                    sx[d] = bytearray()
                sx[d] += b
                if cin != 0x4 or (b and b[-1] == 0xF7):
                    yield {'t': ts - t0, 'dir': d, 'msg': bytes(sx[d])}
                    sx[d] = None
            elif n:
                yield {'t': ts - t0, 'dir': d, 'msg': bytes(b)}


def kind(m):
    if m[0] == 0xF0:
        return 'sysex ' + m[1:min(len(m), 7)].hex(' ')
    return {0x80: 'noteoff', 0x90: 'noteon', 0xB0: 'cc', 0xC0: 'pc', 0xE0: 'bend'}.get(m[0] & 0xF0, 'other %02x' % m[0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('pcap')
    ap.add_argument('--dev', type=int)
    ap.add_argument('--out')
    ap.add_argument('--list', nargs='?', const=40, type=int, help='list first N messages (sysex truncated)')
    ap.add_argument('--gap', type=float, default=5.0, help='burst split gap in s for summary')
    ap.add_argument('--width', type=int, default=24, help='bytes shown per message in --list')
    a = ap.parse_args()
    msgs = list(midi_messages(a.pcap, a.dev))
    if a.out:
        with open(a.out, 'w') as f:
            for m in msgs:
                f.write(json.dumps({'t': round(m['t'], 6), 'dir': m['dir'], 'msg': m['msg'].hex()}) + '\n')
    if a.list:
        for m in msgs[:a.list]:
            h = m['msg'][:a.width].hex(' ')
            print('%9.3f %-3s len=%-4d %s%s' % (m['t'], m['dir'], len(m['msg']), h, ' …' if len(m['msg']) > a.width else ''))
        return
    # summary
    print('messages:', len(msgs))
    c = collections.Counter((m['dir'], kind(m['msg']), len(m['msg'])) for m in msgs)
    for (d, k, ln), n in sorted(c.items()):
        print('  %-3s %-34s len=%-4d x%d' % (d, k, ln, n))
    bursts, last = [], None
    for m in msgs:
        if last is None or m['t'] - last > a.gap:
            bursts.append([m['t'], 0])
        bursts[-1][1] += 1
        last = m['t']
    print('bursts (gap>%.1fs):' % a.gap, ' '.join('%.1fs:%d' % (t, n) for t, n in bursts))


if __name__ == '__main__':
    main()
