# Install

Read this whole page before you flash. Flashing takes about 30 minutes. Never unplug the unit or the computer during the update.

## 1. Back up your presets

Do this first. Keep the backup somewhere safe.

- Use the QuickTone export, or
- on Linux, run `tools/dev.py backup NAME`.

Flashing resets user IRs to factory. If you have user IRs you need, save them before you flash.

## 2. Enter DFU mode

1. Power the unit off.
2. Hold **UP + DOWN**.
3. Power the unit on while still holding both. The display shows "Device Firmware Update".

## 3. Flash

### Linux

One-time setup:

- USB access without root: `sudo cp tools/70-mg30.rules /etc/udev/rules.d/ && sudo udevadm control --reload && sudo udevadm trigger`
  (covers normal mode 1fc9:8260 and DFU mode 9527:c157), then re-plug the unit.
- The device tools (`mg30_flash.py`, `mg30ed.py`, `dev.py`) need only Python 3. `bootpic.py` also needs Pillow.
- Building the image needs the arm-none-eabi toolchain and Python with unicorn, capstone and numpy (see [BUILD.md](BUILD.md)).

The repository does not ship the firmware image. Build it from the official NUX file ([BUILD.md](BUILD.md)); the build
must pass its emulator regression, which writes a `REGRESS_OK` stamp. The flasher only accepts an image with a matching
stamp (or the official NUX image).

```
python3 tools/dev.py flash-prep scissors-0.1.0-beta.1 --linux        # checks + dry run, prints the exact command
python3 tools/mg30_flash.py scissors-0.1.0-beta.1 --live --yes        # unit in DFU mode, ~30 min
```

After the flash, power-cycle the unit normally, then:

```
python3 tools/dev.py status          # prints the running firmware CRC -> must match release/scissors-v0.1.0-beta.1/CRC.txt
python3 tools/bootpic.py --live --yes   # puts the Scissors boot logo back (any flash erases it)
```

(`tools/dev.py postflash BUILD` does the CRC check, a full preset backup, a user-IR restore and the logo upload in one go,
but it compares against the development unit's reference backup — use the two commands above on other units.)

To go back to stock: `python3 tools/mg30_flash.py official --live --yes`. It expects the official file at
`work/fw_1.0.5/NUX_MG30_Firmware_EN_Gen2_V1.0.5_Windows/MG-30_EN_GEN2_V1.0.5.bin` and checks its sha256.

### Windows and macOS

Use the official **NUX Device Updater**. Select the `MG-30_EN_GEN2_V1.0.5_scissors-0.1.0-beta.1.bin` file in place of the official file. Follow the same steps as an official update.

## 4. Check the install

1. Power-cycle the unit.
2. Check the firmware CRC. The expected value is in `release/scissors-v0.1.0-beta.1/CRC.txt`.
3. On Linux, `tools/dev.py status` shows the CRC.
4. Check that your presets are still there. Restore them from the backup if needed.

## Recovery

If the unit does not start or the update fails:

1. Enter DFU mode: power off, hold **UP + DOWN**, power on.
2. Run the official **NUX MG-30 EN Gen2 V1.0.5** updater. It restores the stock firmware.

To reset the unit to factory settings, power on while holding **UP + CTRL**.

The bootloader and the hardware configuration block are not changed by this patch.
