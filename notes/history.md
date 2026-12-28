# Session history (archived from next_session.md 2026-12-18; newest at the bottom). Read only when you need a detail.

**WRAP-UP 2026-12-17 (no work session):** status + likelihood table → report_draft.md "Status + likelihood estimates". Resume = RESUME HERE (end 2026-12-17) below: owner flashes tboot1.

**M7 LED driver RESOLVED 2026-12-17** (firmware.md "Footswitch / block LED driver"; CTRL LED path `[HW]`). Next: wire stomp_led → FUN_444e hook in tools/fwpatch (offline), then tboot1 flash as planned.

# Next session

**2026-12-14 offline run (plan v2, fw_spec.md "FINAL PLAN v2") — ALL OFFLINE PARTS DONE:** M1-off ✅, M2-off ✅ (router),
M4-off ✅ (extension + op 0x5A + mg30ed), M3-off ✅ (stomp), M6-off ✅ (extra DLY/RVB slots; 2× bug fixed; provisional
weights + budget; op 0x5A XINFO/BUDGET; `mg30ed xslot/xinfo/budget`), M7-off ✅ (notes/ui_map.md; status overlay + chain
editor on ENC3; emulated screenshots work/p9/ui/). Open offline-unsolvable: footswitch LED driver (notes/stuck.md).
All builds in work/fw_patched/ (NOT flashed): `full` = router,ext,stomp,xslot,ui,edit. Regression:
`.venv/bin/python tools/fw_build_tests.py router ext stomp xs full tboot1 tboot2` (all OK 2026-12-14).
Next: device phase (DEV, fw_spec.md): M0 first (P5 tests from T00 + backup, official DFU reflash verified, T-spare,
T-lat), then M1-dev tboot1/tboot2, one feature per flash. Optional offline extras: model names in the editor, MOD/EFX
extra slots (shared-page remap), LED search via the slave (t3).

# Next session: unit tests — notes/p5_plan.md from T00

**2026-12-14 PLAN FINAL:** notes/fw_spec.md "FINAL PLAN" (M0–M8). Offline next: **M1 build chain** (fw_build.py + T-boot1/T-boot2 images). Investigations I1–I9 done (firmware.md "P8-prep").
**2026-12-14 owner decision:** patched firmware allowed (CLAUDE.md hard rule rewritten). Spec: notes/fw_spec.md.
Offline next: fw_spec.md open questions 1–4 (free code space, unused preset bytes, LED/screen code, app self-check),
then F1 build in work/fw_patched/. Before first patched flash: P5 T00 backup + official DFU reflash verified.

**CURRENT (2026-12-14):** all offline work done. With the MG-30 connected: run notes/p5_plan.md from T00
(preconditions + backup first) → [HW] results for P5/P5b/P5c. Pending owner decision: B7 probe (needs hard-rule
exception). Everything below is history (VM + USB capture session, completed).

## History: Windows VM + USB capture (serves P1 presets + P4 transport) — DONE

Goal: export presets with QuickTone in a Windows VM while capturing the USB traffic on the
Linux host. One session, this task only. Do NOT send any preset to the unit in this session.

## Known going in
- MG-30 was not plugged in on 2026-12-13. Its USB VID:PID is still unknown.
- Preset writes go out as MIDI SysEx (`f0 43 58 70 0b 01 ...`, see notes/preset_format.md) `[STATIC]`.
  So the unit should appear as a USB-MIDI device. Confirm with lsusb -v / amidi -l. QuickTone also
  contains hidapi strings, whose use is unknown. Since it's MIDI, you can also capture on the host via ALSA
  (`aseqdump`) in addition to usbmon.
- Host: Fedora, 16 cores, 23 GB RAM.

## Status 2026-12-13
- Step 1 done: VID:PID 1fc9:8260, USB-MIDI only (reference.md "USB identity").
- Route chosen: Wine first (tools/wine_setup.sh), VM fallback. Capture: tools/capture.sh. Backups → backups/presets/.
- BLOCKER: owner believes unit is on Gen1 fw. Check version on unit, back up presets, then official
  Gen2 V1.0.5 update on real Windows/VM (not Wine). See notes/recovery.md.

- Decision (owner): no Gen1 preset files possible (2.4.12.27 rejects v4.0.3); raw sync log is the
  backup (notes/recovery.md). Proceed to Gen2 update in the Win11 VM.
- VM: vm/windows-11.conf (quickget). Microsoft blocked the ISO fetch → owner downloads windows-11.iso
  + virtio-win.iso into vm/windows-11/ by browser. udev rule tools/70-mg30.rules (owner installs).
  quickemu usb_devices=("1fc9:8260" "<DFU id>") — QEMU usb-host re-attaches on re-enumeration.
- Updater (Gen2 1.0.5) = JUCE app using hidapi+libusb (WinUSB); DFU mode likely USB HID `[STATIC]`;
  no hard-coded VID immediate; matches device/firmware itself; failure text says "Try again" `[STATIC]`.

- **RESUME HERE:** owner downloads windows-11.iso + virtio-win.iso into vm/windows-11/ and installs
  tools/70-mg30.rules (both IDs). Then: quickemu --vm vm/windows-11.conf → copy updater folder
  work/fw_1.0.5/NUX_MG30_Firmware_EN_Gen2_V1.0.5_Windows/ into VM → DFU mode → flash (20–25 min, no sleep).
  After: factory reset + exp pedal calibration; then Gen2 QuickTone (Wine + tools/mg30_bridge works
  for MIDI; usbmon group still not applied) → captures a–e.

- 2026-12-13 later: udev rule installed, ISOs in place, VM launched (Win11 unattended install running).
  Gotchas: (1) ~/android-sdk/emulator/qemu-img (v2.12) shadows Fedora's → quickemu misdetects QEMU
  version and adds removed `-no-hpet`. Launch with `PATH=/usr/bin:/bin:$PATH quickemu --vm windows-11.conf`
  (from vm/). (2) quickemu drops usb_devices not present at launch → DFU filter hot-added via monitor:
  `device_add usb-host,bus=hostpass.0,vendorid=0x9527,productid=0xc157,id=mg30dfu`
  (socat - unix-connect:vm/windows-11/windows-11-monitor.socket). Re-add after every VM restart.

- **RESUME HERE (2026-12-13 ~17:15):** Win11 VM installed and running. Official Gen2 V1.0.5 update
  STARTED in the VM (DFU 9527:c157 attached to VM, id mg30dfu). Outcome unknown → ask owner first.
  VM CD drives (QEMU monitor `change`): ide2 = windows-11/mg30upd.iso (updater), ide1 = windows-11/quicktone.iso
  (QuickTone 2.6.7.16 zip, label QUICKTONE). SMB share does NOT work (Win11 blocks guest auth) → use ISOs.
  VM screendump is stale (virtio-vga-gl) → before driving the VM alone, set gl off / non-GL display at next restart.
  usbmon: owner to run `sudo setfacl -m u:piec:r /dev/usbmon*` (until reboot; avoids re-login which kills VM).
  Next, in order: confirm update OK → owner: factory reset (menu, combo unknown) + exp pedal calibration →
  setfacl → install QuickTone in VM → captures a–e with tools/capture.sh (owner clicks, Claude records) →
  exported presets to orig/presets/ + sha256 → recovery.md → tick P1.
  If owner is away / no unit: do P6 firmware triage (B1) instead.

## Steps
1. Ask the human to plug in the MG-30. Run `lsusb`, `lsusb -v -d VID:PID` (interfaces only;
   summarise it, don't paste it) and `amidi -l`. Record VID:PID and the interface classes in
   notes/reference.md.
2. Write `tools/vm_setup.sh` (idempotent):
   - quickemu + quickget (or libvirt/virt-install): Windows 10/11 VM in `vm/`, unattended install.
   - Shared folder: `orig/quicktone/` read-only, plus `orig/presets/` writable for the exports.
   - USB passthrough of the MG-30 by VID:PID.
   - Get the human's OK first for: the Windows ISO download (~5 GB) and any root step.
3. Write `tools/capture.sh <label>`:
   - `modprobe usbmon` (root, once). Find the MG-30's bus/address. Run tshark on usbmonN
     filtered to that device → `captures/YYYYMMDD_<label>.pcapng`. Stop on Enter.
     Append a line to `captures/index.md`: label, time, what the human did.
4. The human, in the VM: install QuickTone, connect, and run one action per capture:
   a. connect/handshake only  b. export ALL presets  c. export one preset
   d. select preset N on the unit  e. change one parameter.
   (Read-only actions only. No writes to the unit yet.)
5. Back up the exported presets: copy to `orig/presets/` and record sha256 in reference.md.
   Start `notes/recovery.md`: backup location, factory-reset procedure (ask the human / manual).
6. Tick P1 "exported presets" in CLAUDE.md. P4 stays open (protocol analysis is the next
   session). Summarise capture sizes and packet counts, but don't decode them in this session.

## Still running from the previous session
- Ghidra project `ghidra/QuickTone` (P3 part 2). Query scripts are in `tools/ghidra_scripts/`
  (QtFuncs, QtXrefs, QtDecomp). See notes/validation.md "Next steps".

- **2026-12-13 (after update):** owner reports Gen2 update done. Host sees 1fc9:8260 "NUX MG-30"
  (normal mode), passed through to the VM (QEMU info usb: Device 3.1 NUX MG-30). usbmon ACL for piec
  is set. Still to confirm: version shown on the unit = 1.0.5, factory reset + exp pedal calibration.
  NEXT: install QuickTone 2.6.7.16 in VM (CD ide1, label QUICKTONE) → captures a–e (tools/capture.sh).

- **2026-12-13 ~22:10 — CAPTURE SESSION DONE.** captures a–e in captures/ (index.md). a_connect (1.26 MB) contains the full
  preset read-out (QuickTone caches; b/c exports = 6 pkts, no device traffic). d = unit 1A→3D (8 pkts). e = 3D AMP gain +1,
  not saved (10 pkts). Exports in backups/presets/ (all + 1A single). File transfer out of the VM: virtual USB stick
  vm/windows-11/xfer.img (MBR+FAT32 @1M, read with `mtools -i xfer.img@@1M`), hot-plugged via monitor
  (drive_add + device_add usb-storage,removable=on). Open: owner confirm factory reset done (y/n).
  **NEXT SESSION: P4 decode** — tshark-extract USB-MIDI → SysEx per capture (tools/usbmidi.py), compare a's preset read-out with
  the 9 902-B records; decode d (preset-change msg), e (param-change msg) and f (3D MOD+DLY post-amp parallel→series, 12 pkts — routing field, goal 2). Then P2 (tools/preset.py).

## Batch capture 20261213_batch_f2-m (preset 3D, one action per step, >=10 s gaps; split by gaps)
Exports (single preset, saved in the VM in C:\mg30_export\) after the step listed:
- 00 export `00_3D_edited` (gain+1, MOD/DLY series)
- f2  post-amp series → parallel; export `01_parallel`
- g   one block off (export `02_blockoff`), then back on
- h   amp model → another (note which); export `03_ampmodel`
- i   move/reorder a block if possible; export `04_order`
- j   change a footswitch/CTRL assignment (note what); export `05_assign`
- k   switch scene in QuickTone, then scene on unit; export `06_scene`
- l   move exp pedal heel→toe; press one stomp footswitch on unit
- m   gain → min (export `07_gainmin`), gain → max (export `08_gainmax`)
Owner notes: details are in the export file names. k done, but no export possible (QuickTone export resets to scene 1 → scene selection not stored in export). l done. Capture: 364 pkts, 18 gap-separated bursts (split in P4).
- Owner: QuickTone forces SAVE before single-preset export → every batch export also WROTE slot 3D (18-pkt bursts at
  export steps ≈ save) `[HW]` owner obs. Slot 3D now = last edited state (not factory). Owner: unit was factory-reset
  before the exports (so backups = factory presets). n_save_unchanged = only the 3D→3C→3D switches (22 pkts), no save.
- Exports copied: backups/presets/20261213_batch/ (9 files + SHA256SUMS, incl. 05_1A_button_2_{dly,amp}). AllPatch on stick = same sha as backup.
  Captures: batch_f2-m (364 pkts, 18 bursts), n (switches only), o_import_1A (364 pkts = full preset write sequence).
  First diffs in notes/preset_format.md. UNIT NOT AVAILABLE ~1 week from 2026-12-13 → offline work only: P4 decode, P2 mapping.
- 2026-12-13: owner did 05_assign on 1A: footswitch 2 DLY → AMP (export pending copy).

- **RESUME HERE (2026-12-13, end):** gain check done: scene gain = scene+32, confirmed `[HW]` (work/presets/09_*; move them
  to backups/ yourself if wanted, that folder is read-only). Scene stride 142 from offset 0 (preset_format.md).
  Owner rule learned: press Save explicitly before every export (1-step edits got lost twice).
  **NEXT SESSION = P4 decode** (offline OK):
  1. tools/usbmidi.py: tshark → USB-MIDI packets → reassembled SysEx per capture; print a SUMMARY only (msg types, lengths, counts).
  2. a_connect: find the dump-request + reply format; compare reply payload with the 9 902-B records (record 0 = 1A).
  3. d (preset change), e (param change: expect block/param index + value; gain = scene+32), batch f2-m split by gaps
     (routing, block off, order, assign), o_import_1A (full write), n/p (footswitch traffic).
  4. Write decoded message formats to notes/preset_format.md; draft sender (dry-run, NO sending).
  Then P2: tools/preset.py (split records, named fields from the offsets above).

- **2026-12-13 (late) P4 decode + P2 DONE (offline).** Results: preset_format.md "P4 transport decoded" + "P2 chunk map".
  Tools: tools/usbmidi.py (pcapng → MIDI/SysEx jsonl), tools/mg30_sysex.py (codec, build-write / build-dump, selftest = capture
  o rebuilt 77/78 identical, pad-only diff), tools/preset.py (summary/show/diff/stats). Decoded jsonl in work/p4/.
  Key facts: record = u32 slot + 3×142 chunk (offset 4!) + IR part; param area 12..88 = count byte + fixed slots per block;
  CC n = chunk byte n minus count bytes (CC 0..76); unit echoes edits as CC + 7e notify.
  Fw op table DONE (firmware.md "SysEx op table"): 0c01 = edit-buffer write, no range checks; 0x58 = indexed IR-library transfer.
  Open offline: meaning of unseen ops (QuickTone xrefs),
  `FUN_d820` callers (which CCs are accepted from host). When unit back: P5 tests via CC 3 / 0c01 / 0b01 (backup first:
  `mg30_sysex.py build-dump` = Linux-native read-all).

- **2026-12-13 (night) offline session: tasks 1–3 DONE.**
  1. CC map `[STATIC]`: global 86-B table, remappable via SysEx op 0x0f (identity default `[HW]` a_connect), raw writes,
     one CC → one target; block-byte CC auto-sets the byte-93 alt flag → MOD-in-EFX etc. = one CC. firmware.md "MIDI CC map".
  2. P5 kit: tools/make_p5_kit.sh → work/p5/kit (31 .syx), tools/mg30_send.py (dry-run default, --live, ack-checked,
     blocks HW-config ops), mg30_sysex.py build-cc/pc/edit/ccmap-*/editread/decode-log. Plan: notes/p5_plan.md.
  3. Unseen ops classified (firmware.md "Ops QuickTone never sends"): 04/76/77/78 = HW config in flash 0x3f000 → NEVER.
  **When the unit is back: follow notes/p5_plan.md from T00.**
- **Same session, continued (all offline, `[STATIC]`):**
  - Routing (goal 2): parallel member #2/#3 takes the input of *whatever block precedes it* → reorder = new parallel
    branches without a patch (DLY ∥ EFX, RVB ∥ AMP). Op 0x0d = raw order + byte 93, no validation. firmware.md
    "Parallel routing, exact rule"; kit T12a–f.
  - Assign bytes: 123/124 = EX.KEYA/B actions, 125/126 = EXP1/EXP2 targets (owner's "FS2" change = EXP2). A5 answered.
  - AMP+IR run together on the slave; IR order is cosmetic. AMP branch latency ≥ 8 samples.
  - B1 checksum: more variants tried, no match → notes/stuck.md (needs steering).
  - Draft P8 report: notes/report_draft.md. Kit = 40 files (tools/make_p5_kit.sh), plan notes/p5_plan.md.
- B1 (owner approved Ghidra on updater): updater does NO integrity check, streams 540-B records as 9×HID reports, no acks
  (firmware.md "B1 — updater side resolved"). Two u32 = bootloader-only question → B7.
- **2026-12-13 (late, owner "do all"):** (1) `tools/fw_emu.py` + `fw_emu_tests.py` (.venv Unicorn): routing DLY∥EFX and
  RVB∥AMP, CC auto alt-flag, CC remap (op 0x0f, persisted), CC 80 scene, op 0x0c (no storage write) → `[EMULATED]`,
  firmware.md "[EMULATED] confirmations". (2) `tools/mg30_backup.py`: Linux backup = 128/128 byte-identical to QuickTone
  AllPatch (rebuilt from a_connect), IR requests identical to QuickTone's, build-restore; p5_plan precondition 2 updated.
  (3) QuickTone UI alt pairs: partial (model_ids.md). (4) 0x3f000 = HW variant config (panel/codec/language), unrelated to B1.
  **Next with unit: notes/p5_plan.md from T00.**
- **2026-12-13 overnight (autonomous):** QuickTone import sends only 3×0b for no-IR presets → write_sequence fixed.
  Emulation E7 (CTRL/EX.KEY actions 0–31: 13 = scene up, 14 = down, no AMP/IR), E8/E10 (**slot loader clamps out-of-range
  models to bypass** — earlier "no range check" note corrected; same model = keep running), E9 (preset change touches no
  DSP state), E11 (whole kit: 0 faults, only t08 persists; control = QuickTone import detected). Report draft refreshed.
  Nothing left offline; next = unit (p5_plan.md T00) or owner decision on the B7 probe.
- **2026-12-14 overnight tasks 1–6 DONE:** (1) real DSP code renders audio: tools/fw_render.py, fw_route_render.py →
  work/p7/audio/*.wav (spillover 14A→14B continuous, 6A→6B DLY cut / RVB continues; routing mixes). Harness: Cortex-M7 +
  Python double-precision VFP (fw_vfpdp.py); two boot tables assumed. (2) CPU: whole chain worst case 48–72 % of budget
  (fw_cpu.py). (3) all QuickTone-used ops classified; op 0x13 = assignments, raw. (4) slave: AMP off = no-op → cab-only
  `[STATIC, strong]`; full slave emulation not attempted. (5) emulator-only patch prototypes P1–P4 work (patch_designs.md).
  (6) Ghidra labels applied (98 + 19). **Next: unit → p5_plan.md T00; owner decision on B7 probe.**

- **2026-12-17 DEVICE SESSION (unit connected, owner can't play → display-only checks; audio `[HW]` pending).**
  T00: Linux backup backups/presets/20261217_linux_backup.mg30patch (128/128, 542+1258 reads). vs AllPatch 12-13: 1A/1B
  replaced by owner on purpose; 3D edited (known); b93 bit2 (0x04) cleared in 3B,19A–D,21C (cause unknown, bit2 undecoded).
  Kit kept (built from OLD 1A CT-RectoBeast): baseline = t06_edit_restore into edit buffer (non-persistent), end = t00_select_1A.
  T00 baseline: display shows CT-RectoBeast `[HW]` (op 0c write+readback works). T01 CC 7 DLY on/off `[HW]` (echo, scene-1 only).
  T02 EFX←0x15: b93 bit4 set by fw, defaults pushed (CC 18–21), display "CE-1" `[HW]` → MOD-in-EFX accepted by unit.
  T03 RVB←0x08: fw set b93 bit6, RVB byte 08, params echoed (CC 62–65) `[HW]`; display shows **HALL** (not DIGI-DLY) —
  open: stale display vs UI name list (HALL = old 1A RVB model 2; 8 mod 6 = 2). Asking owner. Edit buffer still has T03 applied.
  T03 resolved: re-sent 0x09 → MOD-DLY, 0x08 → DIGI-DLY; first HALL = stale screen `[HW]`.
  T04 drive in CMP, T05 T SCREAM in MOD, T06 (0x0c), T07 CC 80 scenes, T08 remap (+power cycle, identity restored+read back),
  T09 CTRL 13/14 scene up/down, EXP1 target 7 = none → all `[HW]` (display). Results in questions.md A4/A6.
  **T12: parallel-bit sanitizer found `[HW]`** (preset_format.md): non-adjacent parallel bits cleared on the live scene;
  pre-amp MOD∥DLY (T12g, work/p5/t12g_moddly_preamp_par.syx) works. Unit restored to the owner's 1A, nothing saved.
  **NEXT:** (1) offline: find the sanitizer in fw (0x0c/0x0d/scene-activate path → who clears b93&3) and check whether
  the M2 router patch (fw_spec.md) must also bypass it — re-run router emulation with that code path. (2) with unit + guitar:
  audio checks T02–T05, T10, T10b, T14, T12g sound; optional T11. (3) M0 rest: official DFU reflash verified, T-spare, T-lat.
- **2026-12-17 (cont.) task 1 DONE:** sanitizer = `FUN_114c` (adjacency rule) `[STATIC]`+`[EMULATED]` = `[HW]`; M2 unaffected;
  new 8-byte patch P-par (work/fw_patched/parfree, tools/fw_parfree_tests.py ALL OK). b93 bit2 = WAH-on mirror (FUN_68fa).
  Task 3 (M0 rest: DFU reflash verified, T-spare, T-lat) in progress.
- **2026-12-17 task 3:** T-spare ✅ `[HW]` (firmware.md I1). T-lat deferred (no interface today). DFU-reflash precondition:
  owner asked "why"; explained; proposal = 12-13 official V1.0.5 DFU update counts → awaiting owner yes/no.
  Unit state: presets = backups/presets/20261217_linux_backup.mg30patch, CC map identity, on 1A. DFU precondition MET (owner 2026-12-17).
  NEXT: first flash candidates tboot1 → parfree (8 B, P-par); with guitar: audio checks; T-lat when an interface is there.
- **2026-12-17 task 4 (M1-dev prep, no guitar):** tboot1 ready to flash. Checks: independent byte diff vs the zip's .bin = 4 B
  (container 0xfe2bcb..ce 00→"MG3X") only; parfree = 8 B (2× nop.w); fw_build_tests tboot1 + fw_parfree_tests ALL OK (re-run).
  Updater has no version/hash check, just product match (header unchanged) and a "Select File..." picker. VM CD:
  vm/windows-11/mg30_tboot1.iso (label MG30TBOOT1, only the tboot1 .bin + SHA256.txt; sha 6f046546… verified inside ISO).
  Fresh backup backups/presets/20261217b_pre_tboot1.mg30patch (sha 7daae3be…) = identical to the 12-17 backup (0 slots changed).
  CRC read over USB instead (see next entry): stock EC776A69 `[HW]`.
  Then: owner flashes tboot1 → expect 98AF3A9D. NEXT after: parfree (expect BABB7EF3), then tboot2.
- **2026-12-17 CRC readout over USB `[HW]`:** the CRC is not in a user menu (drawn on factory-test UI page FUN_23e4e).
  Instead: factory-test table 0x20008aec entry 28 name-ptr = 0x20019044 (CRC hex string, 16 B); op 70 **R** (FUN_9ca2,
  pure read, allowed by mg30_send BLOCK rule since mode 0) returns it raw. Query: `f0 43 58 70 70 00 1c 00 00 00 00 00 00 00 f7`
  = work/p9/m1dev/crc_q.syx → `mg30_send.py work/p9/m1dev/crc_q.syx --live --log X.jsonl`. Reply (stock, 12-17):
  "EC776A69" + "1B8A7A08" → first = crc32(stream_t4[:0x1940000]) ✅ matches [STATIC]; second unknown (not crc of t3/t4
  prefixes; maybe slave) `[HYPOTHESIS]` — expect it unchanged by t4-only patches.
- **RESUME HERE (end 2026-12-17):** owner flashes tboot1 in a new session. Steps: owner starts VM (`cd vm && PATH=/usr/bin:/bin:$PATH
  quickemu --vm windows-11.conf`) → Claude via monitor (vm/windows-11/windows-11-monitor.socket): `change ide2 vm/windows-11/mg30_tboot1.iso`
  (absolute path) + `device_add usb-host,bus=hostpass.0,vendorid=0x9527,productid=0xc157,id=mg30dfu` → owner: DFU (UP+DOWN at power-on),
  NUX Device Updater → Select File (MG30TBOOT1 disc) → flash → unit reboots on Linux → Claude sends crc_q.syx: expect 98AF3A9D (+ 1B8A7A08).
  Backup for this flash: backups/presets/20261217b_pre_tboot1.mg30patch. Then parfree (build iso the same way; expect BABB7EF3), then tboot2.
- **2026-12-18 M1-dev: tboot1 FLASHED by owner ✅ `[HW]`.** Pre-flash CRC EC776A69+1B8A7A08 (log work/p9/m1dev/crc_pre_tboot1_1218.jsonl);
  post-flash 98AF3A9D+1B8A7A08 (crc_post_tboot1_1218.jsonl) = expected → bootloader accepts a modified image (no signature check).
  Backup after flash backups/presets/20261218_post_tboot1.mg30patch: all 128 preset chunks identical to 12-17b, BUT IR part of
  1A/1B (owner's user IRs "OD-R112-V30-DYN-57-P", "Petrucci") reverted to factory "CHPBOGIE212"/"CHPBRIT412" (= 12-13 AllPatch)
  → **a firmware flash resets user IRs in slots 1/2 (and probably the whole IR library) to factory; presets kept** `[HW]`.
  Restore after the last flash of the session: mg30_backup.py build-restore 20261217b_pre_tboot1.mg30patch slots 0,1.
  Next: parfree ISO vm/windows-11/mg30_parfree.iso (sha 1539a096…, 8 B diff vs orig re-checked, expect CRC BABB7EF3).
- **2026-12-18 parfree FLASHED by owner ✅ `[HW]`.** CRC BABB7EF3+1B8A7A08 (crc_post_parfree_1218.jsonl). (Unit dropped off USB after the
  flash until replug.) Function: t12c (DLY∥EFX, b93 1) and t12d (RVB∥AMP, b93 2) written via 0x0c → readback keeps b93 in all
  3 scenes, also after CC 80 scene switch (stock cleared them) → sanitizer bypass `[HW]` (logs work/p9/m1dev/parfree_t12*.jsonl).
  Audio A/B (owner, guitar): RVB∥AMP vs series toggled via op 0x0d every 5 s (MOD/DLY off, RVB CC 62–65 = 100) → audible
  change ✅; one state "very loud" = parallel (clean DI branch + 100 % reverb summed with full amp, no level compensation)
  `[HW]` → M2 router needs branch level/mix. Side obs: EFX byte went 05→45 (off) during the CC setup (cause not checked).
  Edit buffer restored (t06_edit_restore + t00_select_1A). Next: tboot2 (expect C0DE0002/3), then IR restore 1A/1B.
- **2026-12-18 tboot2 FLASHED by owner ✅ `[HW]`: info-page CRC = "C0DE0002"+1B8A7A08** (crc_post_tboot2_1218.jsonl) → the
  bootloader loads the ITCM padding (0x30400 blob) and the hooked call 0xff1c runs patch code → **M1-dev DONE**: code blob in
  padding works as designed, no flash-copy fallback needed. tboot2 image diff re-checked (149 B: veneers 0x2c0–0x32e over
  unused IRQ≥160 vectors, hook 0xff1c, blob 0x30400; all stock-free areas). Unit now runs tboot2 (parfree NOT on it).
  A/B loop note: its last write landed after the restore → re-selected 1A, edit buffer == stored 1A (verified).
- **2026-12-18 AUDIO checks DONE `[HW]`** (unit on tboot2 = stock DSP; base = old 1A via t06_edit_restore; A/B flipper
  scratch script, logs work/p9/audio1218/): T02 CE-1 in EFX ✅, T03 DIGI-DLY in RVB ✅, T04 drive in CMP ✅, T05 T SCREAM
  in MOD ✅, T14 cab-only (AMP off, IR toggles audibly) ✅, T10 14A↔14B tails kept ✅, 6A↔6B reverb kept/delay cut ✅,
  T10b scenes same DLY kept ✅, scene 2 ANALOG → delay cut/reverb kept ✅. Details questions.md A4/A7.
  Testing tip (owner): use automatic on↔off flips every 5–7 s + one yes/no question — open listening didn't work.
- **IRs restored 2026-12-18:** build-restore 12-17b slots 0,1 (156 msgs) → full read-back backups/presets/20261218b_after_ir_restore.mg30patch
  == 20261217b_pre_tboot1 byte-identical ✅. Unit: tboot2 firmware, owner's presets + IRs, on 1A, CC map identity.
- **RESUME HERE (end 2026-12-18):** done in the device phase: M0 (except T-lat), M1-dev, parfree, P5/P5c audio.
  Open: T-lat (needs audio interface) → M2-dev router. Next feature flash candidate: M3 stomp — rebuild from current
  tooling (12-14 build includes ext; LED hook stomp_led→FUN_444e not wired yet), re-verify diff + tests, then flash.
  Unit currently on tboot2 (harmless; parfree can be re-flashed as daily fw: work/fw_patched/parfree, vm/windows-11/mg30_parfree.iso).
  Remember: every flash resets user IRs → restore 1A/1B (build-restore 20261218b_after_ir_restore, slots 0,1) afterwards.
- **2026-12-18 T-lat setup FOUND `[HW]`:** MG-30 = UAC2 audio 4 in/4 out S32 48 k (hw:3,0). Unit menu: USB routing mode
  NORMAL / RE-AMP / DRY OUT (loopback option only in NORMAL). In **RE-AMP**: USB out ch0/1 → DSP chain input, USB in ch0/1 =
  processed output (ch2/3 unused, digital 0). Host gotcha: ALSA card 3 'PCM',0 = 41 (−23 dB) and 'PCM',1 = 44 (−20 dB) by
  default → set both to 64 (0 dB) (changed 2026-12-18; old values 41/44). NORMAL mode: USB playback not heard on the output.
  Tools: tools/tlat_run.py (click every 0.25 s, toggles one CC every 2 s in ONE recording → common ALSA skew cancels) +
  tools/tlat_an.py (per-click xcorr/onset, grouped by state). Jitter 0 samples within a state.
  Run amp01 (old 1A, all other blocks off, AMP JAZZCLN 0x01 on ↔ off 0x41): xcorr lag 0 vs 0, onset 9 vs 7 smp, +10 dB
  with AMP on (clicks really go through the chain). → serial AMP on/off does NOT change latency (AMP-off = no-op in place on
  the slave, the hop stays) → T-lat (AMP lane vs non-AMP lane) needs the parallel case = **parfree flashed**: RVB∥AMP,
  compare dry-lane arrival (AMP level 0) vs AMP-lane arrival. Raw: work/p9/tlat/amp01_*.
- **2026-12-18 owner decision: combined image allowed** (CLAUDE.md rule 4 amended: dormant-by-default patches, enable/test one
  at a time). Built **core = parfree,router,ext,stomp** (work/fw_patched/core, sha 423a97eb…, info CRC expect F9E987B4).
  stomp.c made dormant: hk_fs_ctrl returns the stock result untouched when stomp mode is off and the preset has no stomp
  lists (before: CTRL action moved to release + hold swallowed always); new test in fw_stomp_tests.py (DORMANT) OK.
  Tests on core: fw_build_tests core (router 8, ext 23, stomp 10+1, regression identical) ALL OK; fw_parfree_tests core
  (now takes a build arg) ALL OK. Independent diff: 4203 B = parfree 8 + 6 hook sites 21 + veneer 172 (stock = default
  vectors) + blob 4002 (stock zero); 0 outside plan. LEDs for stomp NOT wired (stomp_led unused). ISO vm/windows-11/mg30_core.iso.
  After flash: CRC check → restore IRs 1A/1B → T-lat via router (op 0x5A AMP-LAT = 0, lane test in RE-AMP mode).
- **2026-12-18 core FLASHED ✅ + T-lat ✅ `[HW]`** (fw_spec.md "2026-12-18 core image flashed + T-lat"): CRC F9E987B4; IRs restored
  (backups/presets/20261218c_post_core.mg30patch == 20261218b); T-lat = 56 smp exactly (= default, nothing to rebuild).
  Host gotcha: ALSA 'PCM' gains reset to −23/−20 dB on every re-enumeration → tlat_run.py now sets them to 0 dB itself.
  Unit: core firmware, owner's presets+IRs, on 1A, amp_lat 56 (RAM; boot default 56 too), USB routing mode → owner sets NORMAL.
- **RESUME HERE (end 2026-12-18):** unit runs **core** (parfree+router+ext+stomp, all dormant). Next device steps, one
  feature enabled at a time, no flash needed: (1) M2-dev router audio with guitar (mg30ed route … → 0x0c edit, then save),
  (2) M3-dev stomp (mg30ed stomp <preset> L=… M=… C=…; hold CTRL 1 s), (3) parfree daily use (QuickTone/0x0d non-adjacent
  parallel). Offline: stomp LEDs (stomp_led → FUN_444e hook), then next combined image (+LEDs, + later M6/M7).
- **2026-12-18 M2-dev router audio DONE `[HW]`** (fw_spec.md "M2-dev router audio with guitar"): clean blend with levels ✅,
  DLY on lane B + lane mute ✅, B at 0 dB == stock sound ✅, BUT routing on↔off **clicks** (stock 0x0c re-send and stock 0x0d
  reorder do not). Unit left on 1A, stock edit buffer restored (nothing saved).
- **RESUME HERE (end 2026-12-18, after M2-dev):** (1) offline: router switch click — emulate on↔off with a continuous
  sine through tools/fw_router_tests.py, find the discontinuity (handover block / FUN_14a56 dry gain / merge buffer), fix,
  add continuity test (max |Δ| across switch ≈ steady-state); goes into the next combined image with stomp LEDs.
  (2) device, no flash: M3-dev stomp (mg30ed stomp …), parfree daily use.
- **2026-12-18 click re-check MEASURED `[HW]`** (tools/click_run.py, RE-AMP sine): router on↔off 11/11 switches 15–27×
  baseline (~1 period dry doubled on enable / missing on disable); unchanged re-send 0/11; stock reorder = level step only.
  Offline fix plan (fw_spec.md "Re-check measured"): reproduce with the same sine-residual metric in fw_router_tests, align
  lane switch with FUN_14a56 dry gain (or 1-block crossfade). Owner: set USB routing mode back to NORMAL.
- **2026-12-18 workflow reset:** next_session.md rewritten as one-page linear queue (old content = this file above);
  tools/dev.py (status/backup/regress/flash-prep/postflash/alsa0db) wraps all non-physical device steps.
- **2026-12-18 router click fixed `[EMULATED]`** → build core2 (fw_spec.md "router click FIXED"). Not flashed.
- **2026-12-18 rules reworked (owner):** CLAUDE.md — chain queue items per session until a physical owner step; unsaved edit-buffer changes may be batched (backup + one-at-a-time only for stored-slot writes); build convention: every feature behind a USB enable flag (qualifies for combined images).
- **2026-12-18 stomp LEDs `[EMULATED]`** → build **core3** (CRC 273F66DC, not flashed); fw_spec.md "stomp LEDs → build core3".
- **2026-12-18 Q1 part 1:** op 60 R = stock bug (unterminated reply) → mg30ed.py dumpram (op 5A peeks); globals snapshot A taken.
- **2026-12-18 Q1 DONE `[HW]`:** USB routing mode = op 14 block byte +0x11 (NORMAL 01 / RE-AMP 12), set live via op 14 W; tools/usb_mode.py + usb_probe.py, `dev.py usbmode`. mg30ed.py dumpram added. Pre-core3 backup taken.
- **2026-12-18 core3 FLASHED ✅** CRC 273F66DC, postflash OK, router click fix `[HW]` (0/11 vs 11/11). fw_spec.md "core3 flashed".
- **2026-12-18 M3-dev stomp `[HW]` ✅** (toggles, no preset change, exit OK, LEDs orange) except DOWN/UP LED swap → fixed in **core4** (CRC 90067C34, not flashed).
- **2026-12-18 M5-off cpum `[EMULATED]`** → build **core5** (core4 + cpum, CRC 687DE39F, regress ALL OK incl. new ext/stomp/cpum
  suites in dev.py regress); host tool mg30_cpu.py / `dev.py cpu`. fw_spec.md "M5-off result". Report draft 2 written.
- **2026-12-18 M7 UI review prep:** build uirev (core5+xslot+ui+edit) ui tests ALL OK on current sources; screens regenerated + tools/fw_ui_shots.py (filled state); review artifact published for the owner.
- **2026-12-18 M7 round 2 `[EMULATED]`:** owner asked for more colour, a button-assign page, lanes on the stock chain screen → ui_gfx.c (tinted fonts), editor pages CHAIN/BUTTONS, chain-row lanes on the play page; ui tests ALL OK (+ lanes on/off pixel test); review artifact v2.
- **2026-12-18 M7 round 3 `[EMULATED]`:** owner: extras must be first-class blocks + EXP on BUTTONS + editing on the stock block page → extras on play row/diagram/grid (stomp toggles them), EXP rows; page 1 mapped statically (no free knob). Review artifact v3.
- **2026-12-18 Themes round 1:** Red Wedge palette → firmware renders (build uirw, -DUI_THEME_RW) + 4 main-page mockups (tools/ui_mock.py); theme artifact. Round-3 UI regression ALL OK.
- **2026-12-18 Themes round 2 `[EMULATED]`:** main page A·Ink in firmware (ui_home.c, uirw), editor RW+coloured blocks, 62 px stock font found (base 63), font gap 708 KB evaluated [STATIC] (fonts ≈ 59 KB). Artifact v2.
- **2026-12-18 Font pack:** owner chose embedding → fw_fontgen.py (marker + fonts packs), fw_build data regions, core5m (core5+marker) built, dev.py datacheck; Bebas on the main page via flash pack [EMULATED] (uirwf).
- **2026-12-18 owner: stock fonts only** → font-pack code + feature removed; marker test kept for XIP code placement.
- **2026-12-18 clean regressions:** uirev (stock fonts) ALL suites passed; **core5m** (CRC BFBE44F9) ALL suites passed → ready to flash (queue item 1).
- **2026-12-18 offline batch (owner "do all") `[EMULATED]`:** USB flags (op 0x5A sub 10, feat.h) for ui/edit/xslot/home/theme;
  UI code into the flash gap (XIP 0x60540000) behind a CRC guard; extras lane-B wet-only (fw_xslot_click.py) + chunked first
  load (was a byte-loop 0x60000 memset in the IRQ); STALE chips; copy paths carry the tail (fw_ext_swap_tests.py); weights
  from measured sweeps (dev.py weights); M8 probe + design; B1 header u32 = image lengths; FUN_14084 = classic-amp dispatch;
  slave IR emulation stuck (stuck.md); report draft 3 → build **core6** CRC 585BB890 (not flashed).
- **2026-12-18 night, merged into core6 (owner "1,2,3,4") `[EMULATED]`:** M8 spillover (FEAT_SPILL, fw_spill_tests.py bit-exact
  tail), extra-slot staging spread (+65k → ~4k instr/block), model names from the firmware lists, persistent flags
  (`dev.py feat … --save`, fw_feat_tests.py) → core6 CRC A4602E17 (not flashed).
- **2026-12-19:** core5m flashed `[HW]` (CRC BFBE44F9, datacheck ALL OK, LEDs OK); CPU measure + full model sweep `[HW]`
  (period 99.6k, resident ~20k cycles, WAH needs the toe switch); weights MEASURED (budget 85 001, median period) →
  core6 rebuilt CRC 29F95A6E, regress ALL OK (tests re-scoped to the measured budget). Details fw_spec.md "M5-dev".
- **2026-12-19:** owner decisions: no core6 flash, one combined core7 = core6 + F1 EXP map (per scene, 3 targets) + F2 momentary/long-press (DOWN/UP) + F3 light spill + F4 CPU warnings + F5 per-scene stomp + F6 EFX/MOD extra types (fw_spec.md "core7 plan").
- 2026-12-19 core7 S1 power-on escape (CTRL held at boot → saved flags skipped) [EMULATED], feature featesc; veneer area 92 B left
- 2026-12-19 core7 S3 scene copy (save dialog FUN_6354) carries the extension [EMULATED]; other copy paths verified full-record
- 2026-12-19 core7 F4 spill warnings, S2 overrun guard, 9-bit flags, F2 momentary/long-press + F5 per-scene lists [EMULATED]
- 2026-12-19 core7 F3 light spillover + spill budget fix, F1 free EXP mapping incl. router targets [EMULATED]
- 2026-12-19 core7 F7 S/R return-mix [EMULATED] (table + record swap, exact dry complement)
- 2026-12-19 core7 F6 static pass (MOD priv range larger; EFX write-watch runaway open); interim build core7pre
- 2026-12-19 core6 [HW]: CRC ok, ui ok, ui+edit ok; xslot with an extra -> USB stopped answering; tests stopped by owner
- 2026-12-19 core7pre full regression ALL OK [EMULATED] (2 old checks updated for intended changes)
- 2026-12-20 core6 xslot hang reproduced [HW] (1A X1 DLY:3@RVB); emulator clean; unit then stuck at boot logo -> DFU reflash core6; 127 saved-flags tail lost
- 2026-12-20 DFU timing measured (erase-bound ~137 ms/4 KB); Linux flasher tools/mg30_flash.py, dry run identical to the updater capture
- 2026-12-20 partial updater tools/mg30_partial.py (dry run; live gated on B7 sequential-vs-index placement)
- 2026-12-20 core6 boot hang after xslot hang; recovered with official V1.0.5 [HW]; presets+IRs identical to the morning backup
- 2026-12-20 core6 boot hang explained [EMULATED]: blob RAM (SDRAM gap) survives reset -> stale g_feat=xslot at boot; fix = ITCM boot token in rt.c (core7wb regress ALL OK)
- 2026-12-20 xslot freeze: unaligned/peripheral/stack ruled out [EMULATED]; leading suspect = first-load overrun (uncached SDRAM, est. 2x period); loader cut to <=89k cycles (core7wb4)
- 2026-12-20 slave IR stage unstuck [EMULATED]: output gate 0x20005c78 opened by the amp main-loop path (FUN_13cc0 @0x13ef0) + crossfade table orientation fixed; tools/fw_slave_trace.py
- 2026-12-20 F6 EFX/MOD extra types [EMULATED]: clones bit-exact (35+35 models), data pack in flash gap -> SDRAM, UI/editor/mg30ed (core7f6b)
- 2026-12-20 core7wb4 (boot token + cycle-bounded loader) full regress ALL OK
- 2026-12-20 core7f6b (all core7 items except editor pages/T1) full regress ALL OK
- 2026-12-20 editor pages STOMP+/EXP + S/R row + F5 scene editing; T1 round trip (mg30ed backup drops STALE); core7 built (CRC A387C3F6)
- 2026-12-20 core7 full regress ALL OK (REGRESS_OK)
- 2026-12-20 core7 flashed with the LINUX flasher (first live use) -> postflash OK CRC A387C3F6 [HW]; winscan: clone windows free [HW]
- 2026-12-20 16:18 unit HUNG after mg30ed xslot 0 0 X1=off COMMIT on core7, flags none (also no stock op 70 reply) -> stopped
- 2026-12-20 hang observation (owner): screen frozen, no audio -> full lock-up
- 2026-12-20 after hang: 1A sector erased (0xFF), not programmed -> lock-up inside stock persist; no saves on core7
- 2026-12-20 hang root cause [STATIC]: hk_enc0 (XIP) called from audio IRQ every block via page-0 encoder ptr; flash erase w/o cpsid -> core7b fix
- 2026-12-20 core7b = core7 + flashguard (xip_gate + flash_busy on af88/afd0/b018); fw_flashguard_tests ALL OK [EMULATED]
- 2026-12-20 core7b full regress ALL OK (REGRESS_OK), CRC A2550414; awaiting owner flash
- 2026-12-20 dev.py: flash-prep --linux (flasher dry run), postflash --restore SLOTS (0x0b chunk writes); core7b dry run OK
- 2026-12-20 mg30ed: read shows each scene's own state; xslot budget counts the stored other slot (--tails, TUI opts out); mg30tui_tests pinned to post_core7 files; mg30ed/T1/TUI tests OK
2026-12-20 evening: core7b flashed + device tests (flashguard OK, S1, stomp2, srmix OK; exp/editor issues; xslot overload lock-up) -> fw_spec.md
2026-12-20 late: core7c offline: knob map + knob-4 click exit, EXP1 always/replaces (raw NOPs 0x117d8/0x117de), mg30ed COMMIT guard [HW], xslot guard cap + load-phase guard + measured-time loader (fw_xslot_loadtime_tests, MMIO cycle model), edprobe diagnostic; Unicorn IT-state bug with hooks found; core7c1 full regress ALL OK
- 2026-12-21: core7c flashed `[HW]` (CRC 040A1E07), postflash OK, tails intact; dev.py CRC zero-pad fix.
- 2026-12-21: core7c test 1: editor flicker persists (edprobe: not page 0); big knob push/tilt mapped [HW]; core7d spec queued.
- 2026-12-21: core7c tests 2 (EXP OK) + 3 (xslot: no freeze, guard sheds X1 on overrun, extra never active) [HW].
- 2026-12-21: flags ui,edit,exp,home,theme saved as default; redraw profile [EMULATED] (fw_draw_prof.py), core7d plan in fw_spec.md.
- 2026-12-27 issue #2 static pass: WAH = overlay slot (flex = xslot clone at entry 0), GATE fixed routine (drop) -> fw_spec.md
- 2026-12-27 issue #2 step 1 (+replace/+toe @WAH) [EMULATED] build xw, fw_xwah_tests ALL OK; step 2 X3 feasibility: EFX/MOD 29/35 fit WAH's 16K OCRAM
- 2026-12-27 issue #2 step 2: X3 (EFX/MOD in WAH's windows) built [EMULATED] (xw; x3full links), fw_xwah_tests 17 ALL OK; mg30ed X3=
- 2026-12-27 X3: param sweep OK (58 models <= 0x3060); xslot regression on xw ALL OK (xslot, click, spill, spill F3, guard, loadtime [offsets updated for NX=3], router, mg30ed)
- 2026-12-27 issue #2 rework (owner): no X3; X1 EFX/MOD @WAH+replace runs in WAH's memory (X1 only); fw_xwah_tests 18 ALL OK; mg30ed X3= removed
- 2026-12-27 extra-cost cause [EMULATED]: clone hot state + blob .bss in uncached SDRAM (~16k of +24k); moved to DTCM (XHOT/XEXTRA, RAM 0x20037000) -> +8.2k ~= weight; Unicorn mem hooks miss VFP loads (fw_xcost.py counts from decode)
- 2026-12-27 full regress x3full (Scissors features + xslot + DTCM state) ALL OK, REGRESS_OK; loadtime heavy/light check now compares blocks to engage
- 2026-12-27 [HW] DTCM gap 0x20030c00-0x2003ffff unchanged over owner use (0/62464 B), noise content -> free; 0x200270c0 gap in use
- 2026-12-27 GitHub #1: editor follows unit scene (CC 80) / preset (PC) [HW: unit sends both on footswitch/preset change]; mg30tui_tests 53 OK; external CTRL switch untested
- 2026-12-27 v0.2.2 released (editor follows unit scene/preset, #1; firmware unchanged); reply posted on #1; first CI run failed: release/scissors-v0.2.2 folder missing -> added, re-tagged
- 2026-12-27 xcost1 FLASHED [HW] CRC 2CFFD19E; postflash: presets identical, only 6B user IR lost (flash reset; owner: IRs don't matter, not restored; in 20261227_pre_xcost1)
- 2026-12-27 [HW] home page shows scene 1 after scene change (Scissors bug: scene read from hidden elem slot 11); fix G18[0x36] -> xcost2
- 2026-12-27 [HW] extra-cost fix confirmed: X1 DLY1@AMP running 51.8k cycles/block (was 92.4k), no shed; xslot off again
- 2026-12-27 [HW] X1 edited on the pedal (EXTRA rows) to a phaser, audible with xslot on; flags saved as default: ui,edit,xslot,home,theme,exp,move9 (backup pre_featsave_164156); owner: big knob on page 9 not working -> move9 was off in the old saved set
- 2026-12-27 page 1 (block page) confirmed [HW] for on-board extra editing; design in fw_spec.md; queue 2e
- 2026-12-27 xcost2 full regress ALL OK, REGRESS_OK (CRC C130B9B9), ready to flash
- 2026-12-27 FEAT_XED: X1 (EFX/MOD @WAH+replace) on the stock block page in WAH's place, build xed1 [EMULATED] ; full regress ALL OK, CRC 1A50B324
- 2026-12-27 [HW] xed1 flashed (1A50B324); X1 MOD @WAH+replace edited on the block page (WAH entry) OK; mg30ed xslot --ram
- 2026-12-27 xed2 [EMULATED]: block-page entries for X1/X2 after their anchor (all types), xed.c -> XIP; page-9 design (XT1/XT2, 7/row, lanes) in fw_spec.md
- 2026-12-27 xed2 full regress ALL OK (background run from the previous session)
- 2026-12-27 xed3 [EMULATED]: page 9 with XT1/XT2 (7/row, tags, move by tilt), replace WAH (knob-2 click), lanes (knob-1 click, knob 1/2 turns split/merge); fw_p9_tests ALL OK; 2-draw invalidation fix
- 2026-12-27 xed3 full regress ALL OK (REGRESS_OK), CRC 34DB5448, ready to flash
- 2026-12-27 [HW] xed3 flashed (34DB5448); X1 EFX:3@AMP RAM + flag xed -> FREEZE + glitchy audio at scene-2 select (before page 9); fw_xcost: EFX extra +20.1k vs weight 14.8k; guard did not shed (unexplained) -> STOPPED
- 2026-12-27 [HW] xed3 video: page 9 + lanes display OK; block page XT1 entry skipped sometimes = key race (IRQ vs main loop) -> xed4 (main-loop key hooks), xed/p9 tests ALL OK
- 2026-12-27 xed5 [EMULATED]: XT1/XT2 labels on page 9 (owner option B), home row, block-page strip (64-slot limit: label for the first extra only); xed/p9/ui tests ALL OK
- 2026-12-27 xed5 full regress ALL OK (REGRESS_OK), CRC 5030B0CF, ready to flash
- 2026-12-27 [HW] xed5 flashed (5030B0CF): owner 'works' (home XT1 icon, block-page strip + tilts, page 9 label + XT moves, lanes); flags +xed,+stomp2 (RAM)
- 2026-12-27 xed5 pushed to GitHub (82680c5) with docs (extras XT1/XT2 everywhere)
- 2026-12-27 xed6 [EMULATED]: F2 mode 2 tap+hold (tap = short list toggle, hold = long list momentary); stomp/mg30ed/ui/tui tests OK
- 2026-12-27 xed6 regress stopped by owner (resume: dev.py regress xed6 first)
- 2026-12-28 [HW] xed5: flags +stomp2,+srmix,+xed SAVED as power-on default (ui,edit,xslot,home,theme,stomp2,exp,srmix,move9,xed; spill off); backup 20261228_pre_featsave2 (sha b17df0fc); 127 sc0 tail VALID; verify after power cycle
- 2026-12-28 xed7 [EMULATED]: XT1 WAH memory any anchor (fw_xpos), stomp lists switch EFX/MOD extras, home knob-click menus (fw_homemenu), XT1/XT2 always in editors + filtered scroll + keep place on block move (xt7.c, fw_xed7_tests); xed/p9 tests adapted; build xed7 CRC 44A6DCE9 (model walk moved out of the audio IRQ)
- 2026-12-28 [HW] xed7 flashed: CRC 44A6DCE9; postflash restored 1A/1B IRs from the stale REF (12-27) -> re-restored from 20261228_pre_xed7 -> presets == pre-flash (sha b17df0fc), tails identical (4 valid), flags ui,edit,xslot,home,theme,stomp2,exp,srmix,move9,xed; dev.py REF -> 20261228_pre_xed7
- 2026-12-28 ZDL port feasibility (zdl_porting/): parked by owner
- 2026-12-28 [HW] 26A scene 1 silent: 58 params = 127 (CC12..75 pattern) since 12-27 16:42..12-28 13:41 (xed5 era); not from our logged tools (no CC sends; 26A RAM writes = tail only); cause unknown [HYPOTHESIS: external MIDI CC sweep from another MIDI app or the VM]. Restored scene-1 params from 20261227_pre_featsave_164156 (owner's later edits kept), tail re-signed (payload unchanged) -> backups 20261228_post_fix26a(.tails.bin); dev.py REF -> post_fix26a
- 2026-12-28 [HW] xed7: owner saw 26A scene 2 go silent when XT2 was turned on (off -> ?); not reproducible on the 2nd try (X2 active, load 80 %, no shed). Open: if it recurs, read xinfo/live state while silent
- 2026-12-28 [HW] xed7 owner checklist (notes/xed7_tests.md) 1-7: all work (home menus, empty XT entries, XT1 drive/mod + XT2 dly/rvb filtered lists, chain-page moves, XT1 phaser after MOD audible, UP-hold momentary MOD+XT1). Open: one-off XT2 silence on 26A sc2
- 2026-12-28 release v0.3.0 = xed7 code + FEAT_DEFAULT 0x7df (extras on by default), CRC 9F9A3FB8, regress ALL OK (fw_ui_tests default-flag mask widened to 14 bits), not flashed separately (owner); LICENSE GPL-3.0-or-later for all versions, old GitHub releases annotated + LICENSE attached
