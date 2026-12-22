#!/usr/bin/env python3
"""Refresh tools/data/ (the read-only data bundled into the packaged `scissors` program): CPU weights (from
fwpatch/gen_tables.py, which reads work/ measurements), model names, block models, default boot logo, release patches
and checksums. Run after a release build; commit tools/data/."""
import sys, os, json, shutil, glob
H = os.path.dirname(os.path.abspath(__file__)); R = os.path.dirname(H); D = os.path.join(H, 'data')
sys.path.insert(0, os.path.join(H, 'fwpatch')); import gen_tables as GT
json.dump({k: getattr(GT, k) for k in ('BUDGET', 'NOTE', 'RESIDENT', 'W', 'W_BYTE', 'W_TYPES', 'XS_OVH', 'LEVEL_DB')},
          open(os.path.join(D, 'weights.json'), 'w'), indent=0)
shutil.copy(os.path.join(R, 'notes', 'model_ids.md'), D)
shutil.copy(os.path.join(R, 'work', 'fw_1.0.5', 'block_models.tsv'), D)
shutil.copy(os.path.join(R, 'assets', 'bootlogo', 'bootlogo-800x480-dark.png'), D)
for rel in glob.glob(os.path.join(R, 'release', '*')):
    dst = os.path.join(D, 'release', os.path.basename(rel)); os.makedirs(dst, exist_ok=True)
    for f in glob.glob(os.path.join(rel, '*.scp')) + glob.glob(os.path.join(rel, 'SHA256SUMS')) + glob.glob(os.path.join(rel, 'CRC.txt')): shutil.copy(f, dst)
print('tools/data:', sorted(os.listdir(D)))
