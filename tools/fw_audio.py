#!/usr/bin/env python3
"""Run real master DSP slot code in Unicorn on test signals and write WAV files. [EMULATED] audio.
Library: AudioEmu(...).block(slotfn, inL, inR) -> (outL, outR) for 8 float samples."""
import sys, os, struct, math, wave
sys.path.insert(0, os.path.dirname(__file__))
from fw_emu import Emu, LIVE

IN_L, IN_R, OUT_L, OUT_R = 0x20067000, 0x20067040, 0x20067080, 0x200670c0
SLOTFN = {'WAH': 0x14ae0, 'CMP': 0x14c94, 'EFX': 0x14ff4, 'MOD': 0x1538c, 'DLY': 0x157e0, 'RVB': 0x15a44}

# slot: (block id, model table, stride, ctl struct)
SLOTS = {'WAH': (0, 0x271e4, 0x3c, 0x20002460), 'CMP': (1, 0x2000094c, 0x6c, 0x200008a4),
         'EFX': (2, 0x200014e0, 0x54, 0x20001394), 'MOD': (6, 0x21dc8, 0x54, 0x200021f8),
         'DLY': (7, 0x26690, 0x3c, 0x20001300), 'RVB': (8, 0x256c8, 0x48, 0x20002314)}

class AudioEmu(Emu):
    def __init__(self, preset_chunk=None):
        super().__init__(); self.load_flash()
        if preset_chunk: self.w8(LIVE, preset_chunk)
        # crossfade table (256 floats, runtime-filled at boot; not found statically): first half = new-path gain rising
        # 0->1, second half = old-path gain falling 1->0. ASSUMPTION: equal-power shape (only affects fades).
        xf = [math.sin(math.pi / 2 * i / 127) for i in range(128)] + [math.cos(math.pi / 2 * i / 127) for i in range(128)]
        self.w8(0x20027534, struct.pack('<256f', *xf))
        # 512-sample fade-in envelope used by the effect modules (OCRAM 0x20200804, runtime-computed, writer not found):
        # index steps 8/block up to 0x1f8 then stays. ASSUMPTION: raised-cosine 0->1, entries >= 504 = 1.0.
        env = [0.5 - 0.5 * math.cos(math.pi * min(i, 504) / 504) for i in range(512)]
        self.w8(0x20200804, struct.pack('<512f', *env))
        self.icount = 0
    def preload(self, slot, model):
        """What the boot/slot loader does for a settled model: apply its {dst,src,len} records (src 0 = zero-fill),
        mark ctl {wanted, loaded, requested} = model, and set the live block byte (on)."""
        blk, tab, stride, ctl = SLOTS[slot]
        e = self.r8(tab + model * stride, stride)
        for k in range(0, stride, 12):
            d, src, n = struct.unpack_from('<III', e, k)
            if not n: continue
            self.w8(d, self.r8(src, n) if src else bytes(n))
        self.w8(ctl, [model, model, model])
        self.w8(LIVE + blk, [model])

    def block(self, fn, l, r):
        self.w8(IN_L, struct.pack('<8f', *l)); self.w8(IN_R, struct.pack('<8f', *r))
        self.call(fn, IN_L, IN_R, OUT_L, OUT_R, limit=2_000_000)
        return struct.unpack('<8f', self.r8(OUT_L, 32)), struct.unpack('<8f', self.r8(OUT_R, 32))

def write_wav(path, L, R, sr=48000):
    w = wave.open(path, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    clip = lambda x: max(-32767, min(32767, int(x * 32767)))
    w.writeframes(b''.join(struct.pack('<hh', clip(a), clip(b)) for a, b in zip(L, R))); w.close()
