# Known issues

- **CPU limit.** A preset whose chain is already near the CPU limit has no room for more blocks. Adding a block that costs CPU may fail or be refused.
- **EXP pedal with toe switch.** The WAH follows the stock toe-switch behaviour. This is how it was tested.
- **Flashing resets user IRs.** Any flash, including this one, resets user IRs to factory. Back them up first.
- **Unofficial firmware.** NUX support does not cover this firmware. To return to stock, restore the official V1.0.5 firmware (see [INSTALL.md](INSTALL.md)).
- **Not in the release image.** Extra effects (XT1/XT2) are in development builds only (built from source); spillover
  across different models is not included. See [CHANGELOG.md](CHANGELOG.md).
- **Extra effects (development builds).**
  - An **EFX** extra after a block other than WAH costs much more CPU than the pedal's budget table assumes. Once it
    froze the pedal at a scene change (fixed by a power cycle). Use MOD, DLY or RVB extras, or EFX in WAH's place,
    until this is fixed.
  - Block page strip: only the first extra in the strip gets the XT label (the page has room for one); a second one
    shows its normal type label there. The main page and the chain-move page label both.
  - The extra's page on the block page is titled with its type (e.g. MOD), not XT1.
- **Boot picture area.** The unit stores the boot picture in a flash area that the official update file also writes
  data into (it is why every firmware update erases the picture). Nothing in the firmware is known to read that data,
  and NUX's own picture upload overwrites it the same way, but this is not proven yet. After uploading a picture,
  play a few presets with different amps and IRs; report anything unusual.
