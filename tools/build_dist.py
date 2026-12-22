#!/usr/bin/env python3
"""Build the single-file `scissors` program for the current OS with PyInstaller (used by .github/workflows/release.yml).
Needs: pip install pyinstaller pillow python-rtmidi (+ windows-curses on Windows). Output: dist/scissors-<os>[.exe]"""
import os, sys, subprocess, platform
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H)
osname = {'linux': 'linux', 'darwin': 'macos', 'win32': 'windows'}.get(sys.platform, sys.platform)
name = 'scissors-%s-%s' % (osname, platform.machine().lower().replace('amd64', 'x86_64'))
mods = ['mg30tui', 'mg30ed', 'bootpic', 'mg30_flash', 'scissors_patch', 'mg30_backup', 'mg30_port', 'mg30_send', 'mg30_cpu',
        'mg30_sysex', 'preset', 'scissors_env', 'mg30_nam', 'mg30_ir', 'numpy']
cmd = [sys.executable, '-m', 'PyInstaller', '--onefile', '--clean', '--noconfirm', '--name', name, '--paths', H,
       '--add-data', os.path.join(H, 'data') + os.pathsep + 'data', '--distpath', os.path.join(R, 'dist'),
       '--workpath', os.path.join(R, 'build', 'pyinstaller'), '--specpath', os.path.join(R, 'build')]
for m in mods: cmd += ['--hidden-import', m]
for opt in ('rtmidi', '_curses'):
    try: __import__(opt); cmd += ['--hidden-import', opt]
    except ImportError: pass
cmd.append(os.path.join(H, 'scissors.py'))
print(' '.join(cmd)); subprocess.run(cmd, check=True)
print('built', os.path.join(R, 'dist', name + ('.exe' if osname == 'windows' else '')))
