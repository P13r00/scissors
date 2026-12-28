#!/usr/bin/env python3
"""dev.py — one entry point for the device workflow. Chains the existing tools so the owner only does the physical steps.

  dev.py status                 unit on USB? firmware CRC -> which build (matched against work/fw_patched/*/DIFF.txt)
  dev.py backup NAME            full preset+IR backup -> backups/presets/<YYYYMMDD>_NAME.mg30patch (3 phases, auto)
  dev.py regress BUILD          all emulator test suites for a build (must be ALL OK before flash-prep)
  dev.py flash-prep BUILD       regress + DIFF check + ISO in vm/windows-11/ + attach ISO + DFU filter to the running VM
  dev.py flash-prep BUILD --linux   regress + DIFF check + Linux flasher dry run (tools/mg30_flash.py); prints the owner's command
                                -> prints the ONLY manual steps left (DFU power-on, click Update in the VM)
  (Linux alternative to the VM: tools/mg30_flash.py BUILD  -> dry run + the one --live command for the owner)
  dev.py postflash BUILD        wait for unit -> CRC == expected -> restore user IRs 1A/1B -> read-back == reference backup
  dev.py postflash BUILD --restore 0[,n..]   also rewrite those preset slots' 3 scene chunks from the reference (op 0x0b,
                                stock persist; IR untouched) before the read-back -- e.g. a slot blanked by a hung save
  dev.py alsa0db                MG-30 host PCM gains to 0 dB (reset on every re-enumeration)
  dev.py cpu measure|sweep [S]  M5 CPU cycles per block (firmware with 'cpum'); sweep = every model via the unsaved edit
                                buffer, restored + preset reselected at the end (tools/mg30_cpu.py, results work/m5/)
  dev.py feat [ui,edit,xslot,home,theme,spill,stomp2,exp,srmix,move9,xed|none|all] [--save]  USB enable flags (RAM); --save = backup, then store as the
                                power-on default (preset 127 scene 0 extension tail; QuickTone overwrite of 127 = all off)
  dev.py weights                M6 weight table from the newest work/m5/sweep_*.json (gen_tables.py; falls back to the
                                provisional emulated table) + synthetic-sweep self-test; then rebuild the image
  dev.py datacheck              flash-gap data pack present + intact? (header CRC, marker test blocks; op 0x5A PEEK, read-only)
  dev.py edprobe [SECONDS]       editor open on the unit: samples ed.ndraw/nrender (own draws / render calls), the stock render
                                counter 0x2001478c, buffer 0x20014a1c, page byte and filled element slots -> which source repaints
  dev.py xtrace                 core7d: xslot first-load trace (per phase: blocks, executor max/mean, over threshold, load work; shed)
  dev.py uiprof                 core7d: UI paint cycles (home / editor, last + max, tiles) -> is the redraw fast enough on HW
  dev.py usbmode [normal|reamp] USB routing mode over op 0x14 (no menu), then audio probe confirms (RE-AMP ~-13 dB, NORMAL silent)

Reference backup for IR restore / compare: REF below (owner presets + IRs as of 2026-12-18).
Never sends HW-config ops (mg30_send.py blocks them). Never flashes.
"""
import sys, os, json, struct, subprocess, time, glob, datetime, re, hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = os.path.join(ROOT, 'tools')
PY = os.path.join(ROOT, '.venv/bin/python')
BK = os.path.join(ROOT, 'backups/presets')
REF = os.path.join(BK, '20261228_post_fix26a.mg30patch')   # 12-28: after the 26A scene-1 param restore (owner edits + IRs + flag save)
VM = os.path.join(ROOT, 'vm/windows-11')
MON = os.path.join(VM, 'windows-11-monitor.socket')
SCR = os.path.join(ROOT, 'work/dev')
CRC_Q = bytes.fromhex('f043587070001c00000000000000f7')   # op 70 R entry 28 (info-page CRC string), read-only
STOCK_CRC = 'EC776A69'
os.makedirs(SCR, exist_ok=True)


def run(*a, check=True, **k):
    print('  $', ' '.join(str(x) for x in a))
    r = subprocess.run([str(x) for x in a], cwd=ROOT, **k)
    if check and r.returncode: sys.exit('FAILED (%d): %s' % (r.returncode, ' '.join(map(str, a))))
    return r


def port():
    for l in open('/proc/asound/cards'):
        m = re.match(r'\s*(\d+) \[', l)
        if m and ('MG-30' in l or 'MG30' in l): return int(m.group(1))
    return None


def wait_unit(timeout=300):
    t0 = time.time()
    while port() is None:
        if time.time() - t0 > timeout: sys.exit('unit not on USB after %d s' % timeout)
        time.sleep(2)
    time.sleep(3)   # let the unit finish booting


def send(syx, log):
    run(PY, os.path.join(T, 'mg30_send.py'), syx, '--live', '--log', log)


def crc():
    q = os.path.join(SCR, 'crc_q.syx'); open(q, 'wb').write(CRC_Q)
    log = os.path.join(SCR, 'crc_%s.jsonl' % stamp()); send(q, log)
    for l in open(log):
        j = json.loads(l)
        if j['dir'] == 'in' and j['msg'].startswith('f043587070021c'):
            s = bytes.fromhex(j['msg'][16:-2]).decode('ascii', 'replace')[:8].upper()
            return re.sub(r'[^0-9A-F]', '', s).zfill(8)   # unit prints the CRC without leading zeros (040A1E07 -> "40A1E07")
    sys.exit('no CRC reply')


def expected(build):
    d = open(os.path.join(ROOT, 'work/fw_patched', build, 'DIFF.txt')).read()
    return re.search(r'-> new ([0-9a-f]{8})', d).group(1).upper()


def builds_by_crc():
    m = {STOCK_CRC: 'stock V1.0.5'}
    for d in glob.glob(os.path.join(ROOT, 'work/fw_patched/*/DIFF.txt')):
        try: m[expected(d.split('/')[-2])] = d.split('/')[-2]
        except Exception: pass
    m['C0DE0002'] = 'tboot2'
    return m


def stamp(): return datetime.datetime.now().strftime('%Y%m%d_%H%M%S')


def backup(name):
    d = os.path.join(SCR, 'bk_' + stamp()); os.makedirs(d)
    d1, d2, l1, l2 = (os.path.join(d, x) for x in ('D1.syx', 'D2.syx', 'L1.jsonl', 'L2.jsonl'))
    run(PY, os.path.join(T, 'mg30_sysex.py'), 'build-dump', d1); send(d1, l1)
    run(PY, os.path.join(T, 'mg30_backup.py'), 'ir-requests', l1, d2); send(d2, l2)
    out = os.path.join(BK, datetime.date.today().strftime('%Y%m%d') + '_' + name + '.mg30patch')
    if os.path.exists(out): sys.exit('exists: ' + out)
    run(PY, os.path.join(T, 'mg30_backup.py'), 'assemble', out, l1, l2)
    print('backup ->', out, 'sha256', hashlib.sha256(open(out, 'rb').read()).hexdigest()[:16])
    return out


def regress(build):
    run(PY, os.path.join(T, 'fw_build_tests.py'), build)
    feats = open(os.path.join(ROOT, 'work/fw_patched', build, 'DIFF.txt')).readline()
    if 'parfree' in feats: run(PY, os.path.join(T, 'fw_parfree_tests.py'), build)
    if 'router' in feats:
        for t in ('fw_router_tests.py', 'fw_router_click.py', 'fw_router_click_models.py'): run(PY, os.path.join(T, t), build)
    if 'ext' in feats: run(PY, os.path.join(T, 'fw_ext_tests.py'), build); run(PY, os.path.join(T, 'fw_ext_swap_tests.py'), build)
    if 'stomp' in feats: run(PY, os.path.join(T, 'fw_stomp_tests.py'), build)
    if 'xslot' in feats:
        run(PY, os.path.join(T, 'fw_xslot_tests.py'), build); run(PY, os.path.join(T, 'fw_xwah_tests.py'), build); run(PY, os.path.join(T, 'fw_xslot_click.py'), build); run(PY, os.path.join(T, 'fw_spill_tests.py'), build)
    if 'ui' in feats or 'edit' in feats: run(PY, os.path.join(T, 'fw_ui_tests.py'), build); run(PY, os.path.join(T, 'fw_feat_tests.py'), build)
    if 'ui' in feats: run(PY, os.path.join(T, 'fw_homescene_tests.py'), build)
    if 'ui' in feats: run(PY, os.path.join(T, 'fw_homemenu_tests.py'), build)   # 12-28 xed7: stock knob-click menus over home   # 12-27: home page follows the scene (G18[0x36])
    if 'cpum' in feats: run(PY, os.path.join(T, 'fw_cpum_tests.py'), build)
    if 'ext' in feats and 'itcm_boot' in open(os.path.join(ROOT, 'work/fw_patched', build, 'blob.map')).read():
        run(PY, os.path.join(T, 'fw_warmboot_tests.py'), build, 'fixed')   # blob RAM re-zeroed every boot
    if 'scenecopy' in feats: run(PY, os.path.join(T, 'fw_scenecopy_tests.py'), build)
    if 'xslot' in feats and 'xslot_spill_warn' in open(os.path.join(ROOT, 'work/fw_patched', build, 'blob.map')).read():
        run(PY, os.path.join(T, 'fw_guard_tests.py'), build); run(PY, os.path.join(T, 'fw_spill_f3_tests.py'), build)
    if 'xslot' in feats and 'ld_stall' in open(os.path.join(ROOT, 'work/fw_patched', build, 'blob.map')).read():
        run(PY, os.path.join(T, 'fw_xslot_loadtime_tests.py'), build); run(PY, os.path.join(T, 'fw_edit_frames.py'), build, '8')   # core7c
    if 'exp' in feats.split('=')[-1].split(','): run(PY, os.path.join(T, 'fw_exp_tests.py'), build)
    if 'srmix' in feats: run(PY, os.path.join(T, 'fw_srmix_tests.py'), build)
    if all(f in feats for f in ('stomp', 'exp', 'srmix', 'xslot')): run(PY, os.path.join(T, 'fw_mg30ed_tests.py'), build)   # editor encodings via the SysEx hook
    if all(f in feats for f in ('stomp', 'exp', 'srmix', 'xslot')): run(PY, os.path.join(T, 'fw_t1_tests.py'), build)        # T1 backup -> restore round trip
    if 'xslot' in feats: run(PY, os.path.join(T, 'fw_weights_tests.py'))
    if 'flashguard' in feats: run(PY, os.path.join(T, 'fw_flashguard_tests.py'), build)
    run(PY, os.path.join(T, 'fw_bootpic_tests.py'), build)                                   # stock startup-picture upload path
    syms = subprocess.run(['arm-none-eabi-nm', os.path.join(ROOT, 'work/fw_patched', build, 'blob.elf')], capture_output=True, text=True).stdout
    if 'g_paint' in syms: run(PY, os.path.join(T, 'fw_draw_tests.py'), build, 'core7d0')   # core7d: dirty tiles == core7c pixels
    if 'hk_encx' in syms: run(PY, os.path.join(T, 'fw_move9_tests.py'), build)
    if 'xed_enc' in syms: run(PY, os.path.join(T, 'fw_xed_tests.py'), build)        # 12-27 FEAT_XED: X1 on the block page
    if 'xp9_draw' in syms: run(PY, os.path.join(T, 'fw_p9_tests.py'), build)        # 12-27 page 9: extras XT1/XT2 + lanes
    if 'xed_enc' in syms and 'xslot' in feats: run(PY, os.path.join(T, 'fw_xpos_tests.py'), build)   # 12-28 xed7: XT1 WAH memory at any anchor
    if 'xt_step' in syms: run(PY, os.path.join(T, 'fw_xed7_tests.py'), build)   # 12-28 xed7: XT entries always present, filtered model list
    if 'g_paint' in syms: run(PY, os.path.join(T, 'mg30ed_guard_tests.py'))   # 12-20 lock-up: no XIP fetch from IRQ paths / during flash writes
    print('regress %s: ALL suites passed' % build)
    binf = glob.glob(os.path.join(ROOT, 'work/fw_patched', build, 'MG-30_EN_GEN2_V1.0.5_*.bin'))[0]   # stamp: flash-prep may skip a re-run for this exact image
    open(os.path.join(ROOT, 'work/fw_patched', build, 'REGRESS_OK'), 'w').write(hashlib.sha256(open(binf, 'rb').read()).hexdigest() + '\n')


def monitor(cmd):
    """send one HMP command over the monitor socket, return its output (ANSI/echo stripped)"""
    import socket
    s = socket.socket(socket.AF_UNIX); s.connect(MON); s.settimeout(1.0); out = b''
    def rd():
        b = b''
        try:
            while True: b += s.recv(65536)
        except OSError: return b
    time.sleep(0.3); rd(); s.sendall((cmd + '\n').encode()); time.sleep(1.0); out = rd(); s.close()
    txt = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', out.decode(errors='replace'))
    txt = '\n'.join(l for l in txt.splitlines()[1:] if not l.startswith('(qemu)'))
    print('  vm>', cmd, '|', txt.strip().splitlines()[-1:] if txt.strip() else '')
    return txt


def vm_cd_ok(iso):
    return any('ide2-cd0' in l and iso in l for l in monitor('info block').splitlines())


def regress_ok(build):
    """True if REGRESS_OK holds the sha256 of the current image (written by a passing regress)."""
    bd = os.path.join(ROOT, 'work/fw_patched', build); f = os.path.join(bd, 'REGRESS_OK')
    binf = glob.glob(os.path.join(bd, 'MG-30_EN_GEN2_V1.0.5_*.bin'))[0]
    return os.path.exists(f) and open(f).read().strip() == hashlib.sha256(open(binf, 'rb').read()).hexdigest()


def flash_prep(build, linux=False):
    if regress_ok(build): print('regress: already passed for this exact image (REGRESS_OK sha256 match) -> skipped')
    else: regress(build)
    bd = os.path.join(ROOT, 'work/fw_patched', build)
    diff = open(os.path.join(bd, 'DIFF.txt')).read()
    assert 'all inside type-4 record data' in diff, 'DIFF.txt: container diff not confined'
    binf = glob.glob(os.path.join(bd, 'MG-30_EN_GEN2_V1.0.5_*.bin'))[0]
    if linux:                                      # 2026-12-20: Linux flasher path (no ISO, no VM; unit must stay on the host)
        run(PY, os.path.join(T, 'mg30_flash.py'), build)
        print('expect CRC', expected(build))
        print('\nOWNER, manual steps (only these):\n  1. power off MG-30, hold UP+DOWN, power on (DFU); VM off or not holding the unit\n'
              '  2. ! %s %s %s --live --yes   (~30 min, do not unplug)\n'
              '  3. power-cycle the unit normally, then tell Claude (postflash %s)' % (PY, os.path.join(T, 'mg30_flash.py'), build, build))
        return
    sha = hashlib.sha256(open(binf, 'rb').read()).hexdigest()
    iso = os.path.join(VM, 'mg30_%s.iso' % build); st = os.path.join(SCR, 'iso_' + build); os.makedirs(st, exist_ok=True)
    for f in glob.glob(st + '/*'): os.remove(f)
    os.link(binf, os.path.join(st, os.path.basename(binf)))
    open(os.path.join(st, 'SHA256.txt'), 'w').write('%s  %s\n' % (sha, os.path.basename(binf)))
    run('genisoimage', '-quiet', '-J', '-r', '-V', ('MG30' + build.upper())[:16], '-o', iso, st)
    print('ISO', iso, 'sha256(bin)', sha[:16], 'expect CRC', expected(build))
    if os.path.exists(MON):
        for _ in range(10):
            monitor('change ide2-cd0 ' + iso)
            if vm_cd_ok(iso): print('VM CD drive: %s inserted (verified)' % os.path.basename(iso)); break
            time.sleep(5)
        else: sys.exit('VM CD drive: ISO NOT inserted - VM still booting? re-run flash-prep')
        monitor('device_add usb-host,bus=spicepass.0,vendorid=0x9527,productid=0xc157,id=mg30dfu')
    else:
        print('VM not running. Start it: cd vm && PATH=/usr/bin:/bin:$PATH quickemu --vm windows-11.conf ; then re-run flash-prep')
    print('\nOWNER, manual steps (only these):\n  1. power off MG-30, hold UP+DOWN, power on (DFU)\n'
          '  2. in the VM: run the updater from the CD drive, pick %s, Update; wait until done (~20 min)\n'
          '  3. power-cycle the unit normally, then run: tools/dev.py postflash %s' % (os.path.basename(binf), build))


def postflash(build, restore=()):
    wait_unit()
    c, e = crc(), expected(build)
    print('CRC', c, 'expected', e); assert c == e, 'CRC MISMATCH — stop, see notes/recovery.md'
    irsyx = syx = os.path.join(SCR, 'ir_restore.syx')
    run(PY, os.path.join(T, 'mg30_backup.py'), 'build-restore', REF, syx, '0,1'); send(syx, os.path.join(SCR, 'ir_restore_%s.jsonl' % stamp()))
    time.sleep(5)                                  # 2026-12-19: unit busy right after the IR upload -> dump stalled
    if restore:                                    # 2026-12-20: slots blanked by the core7 COMMIT lock-up -> 3 chunk writes each
        sys.path.insert(0, T); import mg30_sysex as SX, preset as PR
        recs = {struct.unpack_from('<I', r, 0)[0]: r for r in PR.records(open(REF, 'rb').read())}
        for n in restore:
            syx = os.path.join(SCR, 'restore_%d.syx' % n); r = recs[n]
            open(syx, 'wb').write(b''.join(SX.msg(0x0B, 1, bytes([n, ch]) + SX.pack(r[4 + ch * PR.CHUNK:4 + (ch + 1) * PR.CHUNK])) for ch in range(3)))
            print('restore preset', PR.slotname(n), 'from', os.path.basename(REF)); send(syx, os.path.join(SCR, 'restore_%d_%s.jsonl' % (n, stamp())))
            time.sleep(3)
    out = backup('post_' + build)
    same = open(out, 'rb').read() == open(REF, 'rb').read()
    if not same:                                   # 2026-12-19: IR 1B upload cut short once -> resend + read again
        print('read-back differs: resending the IR restore once')
        send(irsyx, os.path.join(SCR, 'ir_restore_%s.jsonl' % stamp())); time.sleep(5); os.remove(out)
        out = backup('post_' + build); same = open(out, 'rb').read() == open(REF, 'rb').read()
    print('read-back == reference:', same)
    if not same: sys.exit('read-back differs from %s — investigate before using the unit' % REF)
    print('postflash %s OK' % build)
    if '--no-logo' not in sys.argv:                 # a flash erases the startup picture: put the Scissors logo back (persists)
        print('boot picture: uploading the Scissors logo (6000 messages, a few minutes; the unit shows a progress page)')
        run('python3', os.path.join(T, 'bootpic.py'), '--live', '--yes')          # system python3: Pillow


def datacheck():
    import struct, zlib
    sys.path.insert(0, T); import mg30_cpu as C
    u = C.Unit(); base = 0x60510000
    rd = lambda a, n: b''.join(u.peek(a + i, min(64, n - i)) for i in range(0, n, 64))
    h = rd(base, 32)
    if h[:8] != b'MG3XDATA': print('no data pack at %#x (first bytes %s)' % (base, h[:8].hex())); return False
    ver, ln, crc, nf, kind, _ = struct.unpack_from('<6I', h, 8)
    body = rd(base + 32, ln - 32); ok = zlib.crc32(body) == crc
    print('pack kind %d, %d B, crc %08x %s' % (kind, ln, crc, 'OK' if ok else 'MISMATCH'))
    if kind == 1:
        for i in range(0, len(body), 8):
            off, bc = struct.unpack_from('<II', body, i); blk = rd(0x60040000 + off, 4096)
            good = zlib.crc32(blk) == bc; ok &= good
            print('  test block stream %#x: %s' % (off, 'OK' if good else 'MISMATCH'))
    print('datacheck:', 'ALL OK' if ok else 'FAILED'); return ok


def edprobe(secs=3.0):
    """core7c (b): who repaints while the editor is open? read-only PEEKs (op 0x5A sub 5)."""
    sys.path.insert(0, T); import mg30_cpu as C
    x = crc(); build = builds_by_crc().get(x); u = C.Unit()
    if not build or build.startswith('stock'): sys.exit('firmware %s: not a patched build' % x)
    nm = subprocess.run(['arm-none-eabi-nm', '-S', os.path.join(ROOT, 'work/fw_patched', build, 'blob.elf')], capture_output=True, text=True).stdout
    S = {l.split()[3]: (int(l.split()[0], 16), int(l.split()[1], 16)) for l in nm.splitlines() if len(l.split()) == 4}
    ed, sz = S['ed']
    if sz <= 16: sys.exit('%s has no draw counters (core7c+ only)' % build)
    rd = lambda a: struct.unpack('<I', u.peek(a, 4))[0]
    def snap():
        e = u.peek(ed, 24); el = b''.join(u.peek(0x20013488 + i, 64) for i in range(0, 0x600, 64))
        return dict(open=e[8], page=e[12], ndraw=struct.unpack_from('<I', e, 16)[0], nrender=struct.unpack_from('<I', e, 20)[0],
                    stock=rd(0x2001478c), buf=rd(0x20014a1c), uipage=u.peek(0x20003680, 1)[0],
                    elems=sum(1 for k in range(128) if struct.unpack_from('<H', el, 12 * k)[0] != 0xffff))
    a0 = snap(); t0 = time.time(); time.sleep(secs); a1 = snap(); dt = time.time() - t0
    print('build %s  before %s' % (build, a0)); print('            after  %s' % a1)
    if not a1['open']: print('editor NOT open -> open it (knob 4 turn) and re-run'); return
    f = lambda k: (a1[k] - a0[k]) & 0xffffffff
    print('per second: editor render calls %.1f, editor draws %.1f, stock renderer draws %.1f, buffer flips seen %s' %
          (f('nrender') / dt, f('ndraw') / dt, f('stock') / dt, a0['buf'] != a1['buf']))
    if f('ndraw') > 1: print('-> the EDITOR redraws itself (hash changes): look at hash_state inputs')
    elif f('stock') > 0: print('-> the STOCK renderer draws (element list refilled / copies invalidated)')
    elif f('nrender') == 0: print('-> page-0 draw not running (another page / popup draws)')
    else: print('-> neither redraws via page 0: direct framebuffer writer elsewhere (popup / other task)')


def _unit_syms():
    sys.path.insert(0, T); import mg30_cpu as C
    x = crc(); build = builds_by_crc().get(x)
    if not build or build.startswith('stock'): sys.exit('firmware %s: not a patched build' % x)
    nm = subprocess.run(['arm-none-eabi-nm', '-S', os.path.join(ROOT, 'work/fw_patched', build, 'blob.elf')], capture_output=True, text=True).stdout
    return build, C.Unit(), {l.split()[3]: (int(l.split()[0], 16), int(l.split()[1], 16)) for l in nm.splitlines() if len(l.split()) == 4}


def xtrace():
    """core7d: xslot first-load trace (struct xl, read-only PEEKs)."""
    build, u, S = _unit_syms()
    if 'xl' not in S: sys.exit('%s has no xslot trace (core7d+ only)' % build)
    sys.path.insert(0, T); import xtrace as XL
    a = S['xl'][0]; b = b''.join(u.peek(a + i, min(64, XL.SIZE - i)) for i in range(0, XL.SIZE, 64))
    print('build %s' % build); print(XL.describe(XL.parse(b)))


def uiprof():
    """core7d: UI paint cycles (g_prof: DWT cycles of record + clipped draw, last/max per home/editor)."""
    build, u, S = _unit_syms()
    if 'g_prof' not in S: sys.exit('%s has no UI profile (core7d+ only)' % build)
    v = struct.unpack('<10I', u.peek(S['g_prof'][0], 40))
    if v[0] != 0x50524f46: print('build %s: no UI paint yet since boot' % build); return
    for i, n in enumerate(('home', 'editor')):
        print('%-6s paints %6d  last %8d cycles (%.2f ms @600 MHz)  max %8d (%.2f ms)  tiles last %d' %
              (n, v[5 + i], v[1 + i], v[1 + i] / 6e5, v[3 + i], v[3 + i] / 6e5, v[7 + i]))
    print('forced flips', v[9])


def homedbg(secs=5.0):
    """12-22: home repaint diagnostics (hdbg in ui_home.c, ui_dbg_f/ch in ui.c), two samples secs apart."""
    build, u, S = _unit_syms()
    if 'hdbg' not in S: sys.exit('%s has no home diagnostics (core7e+)' % build)
    def snap():
        v = struct.unpack('<8I2H8I', u.peek(S['hdbg'][0], 64) + u.peek(S['hdbg'][0] + 64, 4)); f = struct.unpack('<I', u.peek(S['ui_dbg_f'][0], 4))[0]
        c = struct.unpack('<I', u.peek(S['ui_dbg_ch'][0], 4))[0]; return v, f, c
    (a, fa, ca), t0 = snap(), time.time(); time.sleep(secs); (b, fb, cb), dt = snap(), time.time() - t0
    d = lambda i: b[i] - a[i]
    print('build %s over %.1f s: home calls %d, paints %d, slot-16 mismatches %d, hash changes %d | ui flag resets %d, chain-row invalidations %d'
          % (build, dt, d(1), d(4), d(2), d(3), fb - fa, cb - ca))
    print('  last mismatch: field %d copy %d list %d; per field %s | last hash change %08x (was %08x)' % (b[7], b[8], b[9], [b[12 + i] - a[12 + i] for i in range(6)], b[10], b[11]))


def main():
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    c = a[0]
    if c == 'status':
        p = port(); print('unit on USB:', p is not None, '(card %s)' % p)
        if p is not None: x = crc(); print('firmware CRC', x, '->', builds_by_crc().get(x, 'UNKNOWN build'))
    elif c == 'backup': backup(a[1])
    elif c == 'regress': regress(a[1])
    elif c == 'flash-prep': flash_prep(a[1], '--linux' in a)
    elif c == 'postflash': postflash(a[1], [int(x) for x in a[a.index('--restore') + 1].split(',')] if '--restore' in a else ())
    elif c == 'datacheck': datacheck() or sys.exit(1)
    elif c == 'xtrace': xtrace()
    elif c == 'uiprof': uiprof()
    elif c == 'homedbg': homedbg(float(a[1]) if len(a) > 1 else 5.0)
    elif c == 'feat':
        if '--save' in a: backup('pre_featsave_' + time.strftime('%H%M%S'))                # stored-slot write (preset 127 tail): backup first
        run(PY, os.path.join(T, 'mg30ed.py'), 'feat', *[x for x in a[1:] if x != '--save'][:1], '--live', *(['--save'] if '--save' in a else []))
    elif c == 'weights':
        run(PY, os.path.join(T, 'fw_weights_tests.py'))
        run(PY, os.path.join(T, 'fwpatch/gen_tables.py'))
    elif c == 'cpu': run(PY, os.path.join(T, 'mg30_cpu.py'), *a[1:])
    elif c == 'alsa0db':
        for ctl in ('PCM,0', 'PCM,1'): run('amixer', '-q', '-c', port(), 'sset', ctl, '64')
    elif c == 'edprobe': edprobe(float(a[1]) if len(a) > 1 else 3.0)
    elif c == 'usbmode':
        run(PY, os.path.join(T, 'usb_mode.py'), *a[1:2])
        if a[1:2]:
            for ctl in ('PCM,0', 'PCM,1'): run('amixer', '-q', '-c', port(), 'sset', ctl, '64')
            r = subprocess.run([PY, os.path.join(T, 'usb_probe.py')], capture_output=True, text=True).stdout.strip()
            lv = float(r.split('=')[1]); ok = lv > -40 if a[1] == 'reamp' else lv < -80
            print('probe', r, 'OK' if ok else 'MISMATCH'); ok or sys.exit(1)
    else: sys.exit(__doc__)


if __name__ == '__main__':
    main()
