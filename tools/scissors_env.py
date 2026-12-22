"""Where Scissors tools run and where they keep files.
- In the repository (python3 tools/...): everything as before — USER = the repo (backups/presets, work/...).
- Packaged (PyInstaller single file) or outside the repo: USER = ~/Scissors (override with SCISSORS_HOME);
  read-only data (model names, logo, release checksums) comes from the bundled tools/data/."""
import os, sys
FROZEN = bool(getattr(sys, 'frozen', False))
HERE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))     # tools/ or the unpacked bundle
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IN_REPO = not FROZEN and os.path.isfile(os.path.join(REPO, 'tools', 'scissors_env.py')) and os.path.isdir(os.path.join(REPO, 'docs'))
DATA = os.path.join(HERE, 'data')


def _user():
    if os.environ.get('SCISSORS_HOME'): return os.path.abspath(os.path.expanduser(os.environ['SCISSORS_HOME']))
    if IN_REPO: return REPO
    return os.path.join(os.path.expanduser('~'), 'Scissors')


USER = _user()
BACKUPS = os.path.join(USER, 'backups', 'presets')
WORK = os.path.join(USER, 'work')


def data(name):
    """bundled data file; in the repo the source location wins when it exists."""
    src = {'model_ids.md': os.path.join(REPO, 'notes', 'model_ids.md'),
           'bootlogo-800x480-dark.png': os.path.join(REPO, 'assets', 'bootlogo', 'bootlogo-800x480-dark.png')}.get(name)
    if IN_REPO and src and os.path.exists(src): return src
    return os.path.join(DATA, name)


def ensure(*dirs):
    for d in dirs: os.makedirs(d, exist_ok=True)
    return dirs[0] if len(dirs) == 1 else dirs
