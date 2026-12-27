#!/usr/bin/env python3
"""Read-only: the themed home page state on the unit (hm: magic, hash, name, bpm, scene, preset) + g_prof paint counters,
addresses from the flashed build's ELF. Usage: mg30_hmpeek.py BUILD"""
import sys, os, struct, subprocess
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import mg30_winscan as W, mg30ed as E
B = sys.argv[1]; P = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'work/fw_patched', B, 'blob.elf')
SYM = {l.split()[-1]: int(l.split()[0], 16) for l in subprocess.run(['arm-none-eabi-nm', P], capture_output=True, text=True).stdout.splitlines() if len(l.split()) == 3}
addrs = [SYM['hm'], SYM['g_prof'], 0x20013488 + 11 * 12, SYM['g_feat'] & ~3]
rx = E.replies(E.send(W.peek_msgs(addrs), 'hmpeek', True), 5)
d = [bytes(E.unnib(r[1:])) for r in rx if r[0] == 5]
hm, gp, el, gf = d
magic, h = struct.unpack_from('<II', hm, 0)
print('hm: magic %08x hash %08x name %r bpm %r scene %d preset %d' % (magic, h, hm[8:28].split(b'\0')[0], hm[28:32], hm[32], hm[33]))
print('g_prof words:', ' '.join('%d' % v for v in struct.unpack_from('<8I', gp)))
print('stock elem slot 11: %s -> scene image %d (= scene %d)' % (el[:12].hex(), struct.unpack_from('<H', el, 6)[0], struct.unpack_from('<H', el, 6)[0] - 384))
print('g_feat %#x' % struct.unpack_from('<I', gf, SYM['g_feat'] & 3)[0])
