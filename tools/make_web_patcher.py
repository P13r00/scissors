#!/usr/bin/env python3
"""Generate the self-contained web patcher (one HTML file, patch embedded as base64, works offline from file://):
the user drops the official NUX file in, the page checks sha256, applies the patch, checks the result and downloads
the Scissors image. Nothing leaves the browser.  Usage: make_web_patcher.py PATCH.scp [OUT.html]"""
import sys, os, base64, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scissors_patch as SP
p = sys.argv[1]; out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(p)), 'scissors-patcher.html')
name, base, res, blen, rlen, rs = SP.load(p)
b64 = base64.b64encode(open(p, 'rb').read()).decode()
html = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scissors patcher</title>
<style>
:root { --paper:#F4F1E1; --ink:#0E0F0D; --red:#D22A1E; --grey:#939187; --n2:#242521; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { --paper:#0E0F0D; --ink:#E1DFD0; --n2:#242521; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--paper); color:var(--ink); font:16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width:680px; margin:0 auto; padding:40px 16px 64px; }
h1 { font:700 44px/1 "Bebas Neue", Impact, "Arial Narrow", sans-serif; letter-spacing:.5px; margin:0 0 4px; }
h1 span { color:var(--red); }
.sub { color:var(--grey); margin:0 0 28px; }
ol { padding-left:22px; } li { margin:6px 0; }
#drop { margin:24px 0; border:3px dashed var(--grey); padding:36px 16px; text-align:center; cursor:pointer; }
#drop.over { border-color:var(--red); }
#drop strong { display:block; font-size:18px; }
#status { min-height:3em; white-space:pre-wrap; }
.ok { color:#3a8a2a; } .bad { color:var(--red); font-weight:600; }
a.btn { display:inline-block; background:var(--red); color:#F4F1E1; padding:10px 18px; text-decoration:none; font-weight:600; margin-top:8px; }
code { background:var(--n2); color:#E1DFD0; padding:1px 5px; }
small { color:var(--grey); }
</style></head><body><main>
<h1>SCISSORS <span>patcher</span></h1>
<p class="sub">Makes the Scissors __NAME__ firmware for the NUX MG-30 Gen2 from NUX's own update file. Runs entirely in this page — nothing is uploaded.</p>
<ol>
<li>Download the official <b>MG-30 EN Gen2 V1.0.5</b> firmware from NUX and unzip it.</li>
<li>Drop <code>MG-30_EN_GEN2_V1.0.5.bin</code> on the box below (or click it to choose the file).</li>
<li>Save the Scissors file it gives you and flash it like a normal update: NUX Device Updater (Windows/macOS) or <code>tools/mg30_flash.py</code> (Linux). Back up your presets first.</li>
</ol>
<div id="drop" tabindex="0"><strong>Drop the official .bin here</strong><small>or click to choose it</small></div>
<input id="file" type="file" accept=".bin" hidden>
<div id="status"></div>
<p><small>Checks: the input must be the unmodified official file (sha256 __BASE__…) and the result must match the tested Scissors image (sha256 __RES__…). Scissors is an independent project, not affiliated with NUX.</small></p>
</main>
<script>
const PATCH_B64 = "__B64__";
const MAGIC = "SCISSORS-PATCH\u0000\u0001";
const st = document.getElementById('status'), drop = document.getElementById('drop'), inp = document.getElementById('file');
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
function say(t, cls) { st.className = cls || ''; st.textContent = t; }
function parse() {
  const p = Uint8Array.from(atob(PATCH_B64), c => c.charCodeAt(0)), dv = new DataView(p.buffer);
  for (let i = 0; i < MAGIC.length; i++) if (p[i] !== MAGIC.charCodeAt(i)) throw 'embedded patch is damaged';
  let o = MAGIC.length; const name = new TextDecoder().decode(p.slice(o, o + 32)).replace(/\0+$/, ''); o += 32;
  const base = hex(p.slice(o, o + 32)), res = hex(p.slice(o + 32, o + 64)); o += 64;
  const blen = dv.getUint32(o, true), rlen = dv.getUint32(o + 4, true), n = dv.getUint32(o + 8, true); o += 12;
  const rs = [];
  for (let i = 0; i < n; i++) { const off = dv.getUint32(o, true), ln = dv.getUint32(o + 4, true); o += 8; rs.push([off, p.subarray(o, o + ln)]); o += ln; }
  return { name, base, res, blen, rlen, rs };
}
async function run(f) {
  try {
    say('Reading ' + f.name + ' …');
    const P = parse(), a = new Uint8Array(await f.arrayBuffer());
    if (a.length !== P.blen || hex(await crypto.subtle.digest('SHA-256', a)) !== P.base)
      return say('This is not the official NUX MG-30 EN Gen2 V1.0.5 file.\nDownload it again from NUX (unmodified, English version) and drop the .bin from the zip.', 'bad');
    const b = new Uint8Array(P.rlen); b.set(a.subarray(0, Math.min(a.length, P.rlen)));
    for (const [off, d] of P.rs) b.set(d, off);
    if (hex(await crypto.subtle.digest('SHA-256', b)) !== P.res) return say('The result does not match the tested Scissors image. Do not flash it.', 'bad');
    const url = URL.createObjectURL(new Blob([b], { type: 'application/octet-stream' })), fn = 'MG-30_EN_GEN2_V1.0.5_' + P.name + '.bin';
    st.className = 'ok'; st.innerHTML = '';
    st.append('Done — checked against the tested Scissors image.\n');
    const l = document.createElement('a'); l.href = url; l.download = fn; l.className = 'btn'; l.textContent = 'Save ' + fn; st.append(l);
  } catch (e) { say('Error: ' + e, 'bad'); }
}
drop.onclick = () => inp.click(); drop.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') inp.click(); };
inp.onchange = () => inp.files[0] && run(inp.files[0]);
drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
drop.ondragleave = () => drop.classList.remove('over');
drop.ondrop = e => { e.preventDefault(); drop.classList.remove('over'); e.dataTransfer.files[0] && run(e.dataTransfer.files[0]); };
if (!window.crypto || !crypto.subtle) say('This browser cannot compute checksums here. Use a current Chrome, Edge, Firefox or Safari.', 'bad');
</script></body></html>
'''
html = html.replace('__B64__', b64).replace('__NAME__', 'v' + name.split('scissors-')[-1]).replace('__BASE__', base.hex()[:12]).replace('__RES__', res.hex()[:12])
open(out, 'w').write(html); print(out, len(html), 'bytes')
