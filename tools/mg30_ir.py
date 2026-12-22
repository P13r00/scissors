#!/usr/bin/env python3
"""User IR import for the MG-30 Gen2 (QuickTone's COLLECTION) — WAV -> IR slot, without QuickTone.
Decoded 2026-12-22 [HW captures captures/20261222_ir_import_*.pcapng + QuickTone 2.6.7.16 FUN_004ac350/FUN_004aa290/
FUN_005657a0, notes/firmware.md "IR import"]:
  1. WAV -> 48 kHz mono 24-bit (QuickTone converts with an audio library; here: own resampler for other rates, mean of
     channels, 24-bit rounding)
  2. the FIRST 2048 samples (zero-padded), gain g = 1/sqrt(max|X|*min|X|), X = 16384-point FFT, bins 136..1023
     (398 Hz .. 3 kHz)  [exact on 5 captures]
  3. op 0x6a: float32(g * samples) TIME-REVERSED, 64 x 128 B, address addr7(slot, off, 2)
  4. op 0x6b: 600 x u16 display curve (log 20 Hz..22.05 kHz, peak-hold per column, 60 dB, peak = 305) + 80 zero bytes,
     10 x 128 B, addr7(slot, off, 1)  [display only; approximation of QuickTone's analyser, ~5 % of full scale]
  mg30_ir.py load FILE.wav SLOT [--live]     SLOT = COLLECTION slot 1..N (dry run unless --live); read back + compared
  mg30_ir.py read SLOT --live                reads a slot back (prints its level and peak position)
  mg30_ir.py select SLOT [--live]           current preset's CAB -> COLLECTION slot (MIDI CC 9 = 25, CC 66 = slot-1;
                                             edit buffer: SAVE on the pedal to keep it) [HW 12-22]"""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import mg30_sysex as SX
FS, N_IR, NFFT = 48000, 2048, 16384


def read_wav(path):
    """-> (float64 mono samples, rate). PCM 16/24/32-bit int and 32/64-bit float, any channel count."""
    f = open(path, 'rb').read()
    if f[:4] != b'RIFF' or f[8:12] != b'WAVE': raise SystemExit('%s is not a WAV file' % path)
    o, fmt, data = 12, None, None
    while o + 8 <= len(f):
        cid, sz = f[o:o + 4], struct.unpack_from('<I', f, o + 4)[0]
        if cid == b'fmt ': fmt = struct.unpack_from('<HHIIHH', f, o + 8)
        if cid == b'data': data = f[o + 8:o + 8 + sz]
        o += 8 + sz + (sz & 1)
    if not fmt or data is None: raise SystemExit('%s: no fmt/data chunk' % path)
    tag, ch, rate, _, block, bits = fmt
    if tag == 0xFFFE: tag = 3 if bits in (32, 64) and len(data) % (ch * bits // 8) == 0 and False else (1 if bits in (16, 24) else 3)
    if tag == 3: x = np.frombuffer(data[:len(data) // (bits // 8) * (bits // 8)], '<f4' if bits == 32 else '<f8').astype(np.float64)
    elif bits == 16: x = np.frombuffer(data[:len(data) // 2 * 2], '<i2') / 32768.0
    elif bits == 24:
        b = np.frombuffer(data[:len(data) // 3 * 3], np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | b[:, 1] << 8 | b[:, 2] << 16; v[v >= 1 << 23] -= 1 << 24; x = v / float(1 << 23)
    elif bits == 32: x = np.frombuffer(data[:len(data) // 4 * 4], '<i4') / 2147483648.0
    else: raise SystemExit('%s: unsupported WAV format (tag %d, %d bit)' % (path, tag, bits))
    x = x[:len(x) // ch * ch].reshape(-1, ch).mean(axis=1)
    return x, rate


def resample(x, rate):
    if rate == FS: return x
    n = int(round(len(x) * FS / rate)); X = np.fft.rfft(x); m = n // 2 + 1
    Y = np.zeros(m, complex); k = min(m, len(X)); Y[:k] = X[:k]
    return np.fft.irfft(Y, n) * (n / len(x))


def convert(path):
    """-> (ir float32 reversed [2048], gain, side block 1280 B, info)"""
    x, rate = read_wav(path); x = resample(x, rate)
    x = np.clip(np.round(x * (1 << 23)), -(1 << 23), (1 << 23) - 1) / (1 << 23)        # 24-bit, as QuickTone's converter
    seg = np.zeros(N_IR); seg[:min(N_IR, len(x))] = x[:N_IR]
    m = np.abs(np.fft.fft(seg, NFFT))[136:1024]
    if m.min() <= 0: raise SystemExit('IR has no energy between 400 Hz and 3 kHz — not a cab IR?')
    g = 1.0 / np.sqrt(m.max() * m.min())
    ir = (seg * g).astype(np.float32)[::-1]
    return ir, g, curve(seg) + bytes(80), dict(rate=rate, samples=len(x), ms=1000.0 * len(x) / FS)


def curve(seg):
    db = 20 * np.log10(np.abs(np.fft.rfft(seg, 4096)) + 1e-30); binw = FS / 4096
    ratio = (22050 / 20) ** (1 / 600); col = np.full(600, np.nan); c = 20 / binw; b = int(c)
    for k in range(600):
        c2 = c * ratio; vals = []
        while b < c2 and b < len(db): vals.append(db[b]); b += 1
        if vals: col[k] = max(vals)
        c = c2
    idx = np.arange(600); good = ~np.isnan(col); col = np.interp(idx, idx[good], col[good])
    v = np.clip(np.round((col - (col.max() - 60)) * 305 / 60), 0, 305).astype('<u2')
    return v.tobytes()


def ms_ir(ms):
    return b''.join(SX.unpack(m[12:-1])[:128] for m in ms[:64])


def load_msgs(path, slot):
    ir, g, side, info = convert(path); irb = ir.tobytes()
    ms = [SX.msg(0x6a, 1, SX.addr7(slot, i * 128, 2) + SX.pack(irb[i * 128:(i + 1) * 128])) for i in range(64)]
    ms += [SX.msg(0x6b, 1, SX.addr7(slot, i * 128, 1) + SX.pack(side[i * 128:(i + 1) * 128])) for i in range(10)]
    return ms, g, info


def read_ir(slot, port=None):
    """read a COLLECTION slot back (op 0x6a read, 64 x 128 B) -> float32[2048] as stored (time-reversed)."""
    import json, io, contextlib, mg30_send as MS, scissors_env as ENV, time
    log = os.path.join(ENV.ensure(ENV.WORK), 'ir_read_%d_%s.jsonl' % (slot + 1, time.strftime('%H%M%S')))
    with contextlib.redirect_stdout(io.StringIO()):
        MS.send_messages([SX.msg(0x6a, 0, SX.addr7(slot, i * 128, 2) + b'\0\0') for i in range(64)], True, port, log, label='IR read')
    buf = bytearray(8192); n = 0
    for l in open(log):
        j = json.loads(l); m = bytes.fromhex(j['msg'])
        if j['dir'] == 'in' and m[:6] == b'\xf0\x43\x58\x70\x6a\x02':
            a = m[6:12]; v = 2 * slot
            off = (a[5] << 9 | a[3] << 7 | a[4]) * 2
            if a[0] << 7 | a[1] == v and 0 <= off < 8192: buf[off:off + 128] = SX.unpack(m[12:-1])[:128]; n += 1
    return np.frombuffer(bytes(buf), '<f4'), n


def select_msgs(slot):
    return [bytes([0xb0, 9, 25]), bytes([0xb0, 66, slot])]


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == 'select':
        import mg30_send as MS, scissors_env as ENV, time
        MS.send_messages(select_msgs(int(a[1]) - 1), '--live' in a, None, os.path.join(ENV.ensure(ENV.WORK), 'ir_sel.jsonl'), gap=0.2, label='IR select')
        if '--live' in a: print('CAB -> COLLECTION slot %s (press SAVE on the pedal to keep it in this preset)' % a[1])
        return
    if len(a) >= 2 and a[0] == 'read':
        got, n = read_ir(int(a[1]) - 1); print('slot %s: %d/64 pieces, peak %.4f at reversed index %d' % (a[1], n, np.abs(got).max(), int(np.abs(got).argmax()))); return
    if len(a) < 3 or a[0] != 'load': sys.exit(__doc__)
    path, slot, live = a[1], int(a[2]) - 1, '--live' in a
    if slot < 0: sys.exit('slots start at 1')
    ms, g, info = load_msgs(path, slot)
    print('%s: %d Hz, %d samples (%.0f ms) -> 2048 samples @48 kHz, gain %.4f (%.2f dB) -> COLLECTION slot %d, %d messages'
          % (os.path.basename(path), info['rate'], info['samples'], info['ms'], g, 20 * np.log10(g), slot + 1, len(ms)))
    import mg30_send as MS, scissors_env as ENV, time
    ok = MS.send_messages(ms, live, None, os.path.join(ENV.ensure(ENV.WORK), 'ir_%s.jsonl' % time.strftime('%Y%m%d_%H%M%S')), label='IR load')
    if live and ok:
        got, n = read_ir(slot); want = np.frombuffer(ms_ir(ms), '<f4')
        same = n == 64 and np.array_equal(got, want)
        print('read-back: %s' % ('the pedal holds exactly this IR' if same else 'DIFFERENT (%d/64 pieces read) — load it again' % n))
        print('done — in the CAB block choose COLLECTION, slot %d' % (slot + 1))
        if not same: sys.exit(1)
    elif live: sys.exit('stopped: the unit did not confirm a piece')


if __name__ == '__main__':
    main()
