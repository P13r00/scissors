# Known issues

- **CPU limit.** A preset whose chain is already near the CPU limit has no room for more blocks. Adding a block that costs CPU may fail or be refused.
- **EXP pedal with toe switch.** The WAH follows the stock toe-switch behaviour. This is how it was tested.
- **Flashing resets user IRs.** Any flash, including this one, resets user IRs to factory. Back them up first.
- **Unofficial firmware.** NUX support does not cover this firmware. To return to stock, restore the official V1.0.5 firmware (see [INSTALL.md](INSTALL.md)).
- **Not included.** Extra DLY/RVB slots and spillover across different models are not in beta 1. See [CHANGELOG.md](CHANGELOG.md).
- **Boot picture area.** The unit stores the boot picture in a flash area that the official update file also writes
  data into (it is why every firmware update erases the picture). Nothing in the firmware is known to read that data,
  and NUX's own picture upload overwrites it the same way, but this is not proven yet. After uploading a picture,
  play a few presets with different amps and IRs; report anything unusual.
