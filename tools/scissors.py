#!/usr/bin/env python3
"""Scissors — tools for the NUX MG-30 Gen2 custom firmware (one program, all systems).

  scissors                      open the Scissors editor (full-screen; same as: scissors tui)
  scissors patch OFFICIAL.bin   make the Scissors firmware from NUX's official update file
  scissors flash FILE.bin       flash a firmware file (Linux; on Windows/macOS use NUX's Device Updater)
  scissors bootpic [PICTURE]    boot picture: Scissors logo or your own picture (add --live --yes to upload; --off = NUX logo)
  scissors nam FILE.nam SLOT    load a NAM A2 capture into USER AMP slot 1-10 (add --live; --name TEXT)
  scissors nam list --live      show what is in the 10 NAM slots
  scissors ir FILE.wav SLOT     load a cab IR (WAV) into COLLECTION slot SLOT (add --live; read back + checked)
  scissors ir select SLOT --live  current preset's CAB uses COLLECTION slot SLOT (SAVE on the pedal to keep)
  scissors backup               read all presets from the MG-30 into a backup file
  scissors restore BACKUP [P]   write presets back from a backup (P = all or e.g. 1A,2B; add --live --yes)
  scissors status               is the MG-30 connected, which Scissors features are on
  scissors ed ...               the command-line editor (all mg30ed commands; see docs/CLI.md)
  scissors version

Files (backups, logs) go to ~/Scissors (set SCISSORS_HOME to change). Nothing is sent to the pedal without --live
(the editor starts in dry-run: press l and type live)."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))   # works through a symlink (~/.local/bin/scissors)
VERSION = '0.2.0-beta.1'


def run(module, argv):
    import importlib
    sys.argv = [module + '.py'] + list(argv)
    m = importlib.import_module(module)
    return m.main(*([argv] if module == 'bootpic' else []))


def main():
    a = sys.argv[1:]
    cmd = a[0] if a and not a[0].startswith('-') else 'tui'
    rest = a[1:] if a and not a[0].startswith('-') else a
    if cmd in ('-h', '--help', 'help') or '--help' in a[:1]: print(__doc__); return
    if cmd == 'version': print('scissors', VERSION); return
    if cmd == 'tui': return run('mg30tui', rest)
    if cmd == 'patch':
        if not rest: sys.exit('usage: scissors patch MG-30_EN_GEN2_V1.0.5.bin   (the official file from NUX)')
        return run('scissors_patch', rest)
    if cmd == 'flash':
        if not sys.platform.startswith('linux'):
            sys.exit('On Windows and macOS flash the Scissors .bin with NUX\'s own Device Updater (it accepts the file like an\n'
                     'official update): put the MG-30 in update mode (hold UP + DOWN while switching on) and select the file.')
        return run('mg30_flash', rest)
    if cmd == 'bootpic': return run('bootpic', rest)
    if cmd == 'ed': return run('mg30ed', rest)
    if cmd == 'backup':
        import mg30_backup as MB
        out, miss = MB.full_backup(rest[0] if rest else None); print('backup ->', out, '| missing parts:', len(miss)); return
    if cmd == 'nam':
        if not rest: sys.exit('usage: scissors nam FILE.nam SLOT [--name TEXT] [--live]  |  scissors nam list --live')
        return run('mg30_nam', (['list'] + rest[1:]) if rest[0] == 'list' else (['load'] + rest))
    if cmd == 'ir':
        if not rest: sys.exit('usage: scissors ir FILE.wav SLOT [--live]  |  scissors ir select SLOT --live  |  scissors ir read SLOT --live')
        return run('mg30_ir', rest if rest[0] in ('select', 'read') else (['load'] + rest))
    if cmd == 'restore':
        if not rest: sys.exit('usage: scissors restore BACKUP.mg30patch [all | 1A,2B,...] [--live --yes]')
        import mg30_backup as MB
        ok = MB.restore(rest[0], next((x for x in rest[1:] if not x.startswith('--')), 'all'), '--live' in rest and '--yes' in rest)
        sys.exit(0 if ok else 1)
    if cmd == 'status':
        import mg30_port, scissors_env as ENV
        p = mg30_port.describe()
        print('MG-30:', 'connected (%s)' % p if p else 'not found (USB cable, switched on, not in update mode?)')
        print('files:', ENV.USER)
        if p: run('mg30ed', ['feat', '--live'])
        return
    sys.exit('unknown command %r\n\n%s' % (cmd, __doc__))


if __name__ == '__main__':
    main()
