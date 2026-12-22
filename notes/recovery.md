# Recovery

## Preset backups
- Location: `backups/presets/` (orig/ is read-only). Record sha256 of each export in reference.md.
- 2026-12-13: Gen2 backup done → backups/presets/20261213_gen2_v105_MG30AllPatch.mg30patch (sha256 in reference.md). Restore = QuickTone import of this file.
- Status 2026-12-13: NO backup yet. Unit may be on Gen1 firmware (owner's belief); Gen2 QuickTone
  2.6.7.16 does not talk to Gen1 firmware, so a pre-update backup needs Gen1 QuickTone.
- Gen1 editor: QuickTone **V2.4.12.27** Windows (nuxaudio.com/?p=3427, labelled "Software (V5)"),
  `work/dl_qt_gen1/`, zip sha256 aafe2d97…6d8d. Backup use ONLY, never for analysis. Unit is V4.0.3;
  2.4.12.27 is labelled for V5. If it refuses V4 or asks to update firmware: decline, stop.
  Run: `QT=gen1 tools/wine_setup.sh run`. Export ALL presets → Z:/home/user/mg30/backups/presets/

- Result 2026-12-13 `[HW]`: 2.4.12.27 under Wine (+ tools/mg30_bridge) connects and fully syncs
  (128×0x09, 384×0x0b, 24×0x6c, 3×0x0c), then shows "Please Connect" (red-X USB icon). The exe has
  "USB Connect Error: The current firmware version is not compatible with this QuickTone version"
  → it rejects v4.0.3. No preset files exported.
- **Raw backup exists**: `backups/presets/20261213_fw4.0.3_raw_sync.sysex.log` (read-only), sha256
  0c308d95…1efe. All SysEx of the sync, incl. 384 preset-data replies covering 128 slots. Not
  importable as-is; restore needs the write protocol (later).
- V4-era QuickTone: not found. Wayback has only 2.4.12.27 and 2.5.2.25 on the NUX CDN.

## Official firmware update (unmodified NUX image only)
- Target: Gen2 V1.0.5 (`orig/firmware/...Gen2_V1.0.5_Windows.zip`, updater `NUX Device Updater.exe`).
- Do it on real Windows/macOS or a full VM, NOT under Wine (USB layer too risky for a flash).
- Gen1→Gen2 may erase user presets; back up first.

## DFU mode (source: nux.us MG-30 Gen2 update page, read 2026-12-13)
- Hold **UP + DOWN** footswitches while switching power on; release when the display shows
  "Device Firmware Update". USB-C + power supply connected. `[HYPOTHESIS]` until done on our unit.
- Update takes ~20–25 min. Never unplug USB or power. First boot after it is slow (normal).
- "Upgrading the firmware will reset all user settings." Custom boot image is also erased.
- Afterwards NUX recommends: factory reset + expression pedal recalibration (procedures not given).
- EN firmware only for EN units (ours accepted EN Gen2 assumption: check unit is EN version).
- NUX page offers Gen2 V1.0.2 as of its text; we hold V1.0.5. Direct V4.0.3→Gen2 path not stated.
- Retry after an interrupted update: NOT documented. DFU mode is in a bootloader, so it is probably
  re-enterable `[HYPOTHESIS]`. Fallback: NUX support (contact form, +1 626-357-1275).
- DFU mode verified on our unit `[HW]`: UP+DOWN at power-on → USB 9527:c157 HID "NUX MG-30 DFU".
  VM passthrough lists both IDs (vm/windows-11.conf usb_devices).
- Factory reset button combo: **UP + CTRL at power-on** `[STATIC]` (Gen2 V1.0.5 master firmware string
  "DFU=DOWN+UP+POWERON;\nRESET=UP+CTRL+POWERON;" in the SysEx handler area, see notes/firmware.md).
  Not yet tried on the unit. Also confirms DFU = DOWN+UP at power-on.
- Bootloader (DFU) lives in the first 256 KiB of each flash (0x60000000/0x30000000), NOT written by the
  update file (streams go to +0x40000) `[STATIC]` → a bad app image should still leave DFU usable
  `[HYPOTHESIS]`, the key point for B7.

## P5 test safety (2026-12-13, notes/p5_plan.md)
- CC and op 0x0c tests change the **edit buffer only** `[STATIC]` → revert = PC reload of the preset or power cycle; never SAVE.
- Op 0x0f (CC map) write is **global and persisted** (storage record 0xf) `[STATIC]` → restore with
  `work/p5/kit/t08_ccmap_identity.syx` (identity = factory default; factory reset also restores it, fw `FUN_be38`).
- Linux-native backup before the first test: `tools/mg30_send.py work/p5/kit/t00_dump_all.syx --live --log captures/p5_t00_dump.jsonl`.
- **Never send** SysEx ops 04/76/77/78 W (HW config in flash 0x3f000, bootloader area) nor 70/72 W (factory test, IO trims) — firmware.md "Ops QuickTone never sends".
- Linux-native backup/restore (2026-12-13): `tools/mg30_backup.py` (assemble = byte-identical to QuickTone AllPatch on the a_connect capture, 128/128; ir-requests = identical to QuickTone's 1258 requests; build-restore = QuickTone import messages). Steps: notes/p5_plan.md precondition 2.
- Restore of a no-IR preset: QuickTone sends only the 3 × 0x0b chunks (IR flag 0 → no 09/10/11) `[STATIC]` QuickTone FUN_004beff0/FUN_004bf2e0; mg30_sysex.write_sequence now does the same. Consequence: restoring a no-IR preset over a slot that had a user IR leaves the old IR flag/data in place (same as QuickTone).

## Modified firmware — recovery path (owner decision 2026-12-14)
- Risk accepted by owner: DFU entry with a broken app is untested (`[HYPOTHESIS]`: DFU lives in the bootloader,
  first 256 KiB, never written by updates → independent of the app).
- Before the first patched flash: (1) P5 T00 preset backup; (2) verify recovery from a good state = DFU mode
  (UP+DOWN at power-on) + official V1.0.5 updater in the Win11 VM (hot-add DFU 9527:c157, see next_session.md);
  updater/zip ready in the VM before every patched flash.
- If a patched image misbehaves: power off → UP+DOWN at power-on → flash official V1.0.5 → factory reset
  (UP+CTRL at power-on) → restore presets (tools/mg30_backup.py or QuickTone import).
- If DFU is NOT reachable: stop, no further attempts; NUX support.
- 2026-12-17 owner decision: precondition "official V1.0.5 reflash through DFU verified" = MET by the 12-13 Gen1→Gen2
  update (official V1.0.5 updater, DFU mode, Win11 VM). Before a patched flash, still: fresh backup (mg30_backup / T00),
  then restore presets after any official reflash (it resets user settings).

## 2026-12-20 real recovery `[HW]`
- Patched app hung at the boot logo (after an xslot hang). DFU (UP+DOWN) still worked → bootloader independent of the app `[HW]`.
- Reflashing the same patched build did not help; factory reset (UP+CTRL) did not help (likely handled by the hung app).
- Official V1.0.5 through DFU (VM updater, ISO vm/windows-11/mg30upd.iso, sha f66bf97e…) → boots; presets intact;
  restore user IRs 1A/1B (mg30_backup build-restore … 0,1) → read-back identical to the backup.
