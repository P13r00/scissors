import sys, json, re, pathlib
V = pathlib.Path(sys.argv[1]); out = pathlib.Path(sys.argv[2])
sys.path.insert(0, str(V/"src/airwindows/common")); sys.path.insert(0, str(V/"build"))
from manifest_params import write_param_header
for d in sorted((V/"src/custom").iterdir()):
    b = d/"build.py"
    if not b.exists(): continue
    m = re.search(r'write_param_header\(manifest,\s*HERE\s*/\s*"([^"]+)",\s*"([^"]+)"\)', b.read_text())
    mf = re.search(r'\(HERE / "(manifest[^"]*\.json)"\)', b.read_text())
    if not m: print(d.name, "no header call"); continue
    man = json.loads((d/(mf.group(1) if mf else "manifest_pedal.json")).read_text())
    write_param_header(man, out/m.group(1), m.group(2))
    print(d.name, m.group(1), man.get("audio_func_name"))
