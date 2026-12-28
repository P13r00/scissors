# Known issues

- **CPU limit.** A preset whose chain is already near the CPU limit has no room for more blocks. Adding a block that costs CPU may fail or be refused.
- **EXP pedal with toe switch.** The WAH follows the stock toe-switch behaviour. This is how it was tested.
- **Flashing resets user IRs.** Any flash, including this one, resets user IRs to factory. Back them up first.
- **Unofficial firmware.** NUX support does not cover this firmware. To return to stock, restore the official V1.0.5 firmware (see [INSTALL.md](INSTALL.md)).
- **Not in the release image.** Extra effects (XT1/XT2) are in development builds only (built from source); spillover
  across different models is not included. See [CHANGELOG.md](CHANGELOG.md).
- **Extra effects (development builds).**
  - XT1 runs in WAH's memory: with the `xed` flag on, only the drive and modulation models on its list are accepted.
    An EFX or MOD model off that list is refused.
  - While a stock knob-click menu is open, the chain row is the stock one (no XT icons) until it closes.
  - WAH's own block page stays editable, but it has no effect while XT1 holds WAH's memory.
  - The `xslot` budget estimate in `mg30ed.py` does not know the XT1 rule. An XT1 away from WAH frees WAH's CPU on the
    unit, which the estimate does not count, so the tool can refuse an XT1 that would fit.
  - One-off report: an XT2 on one scene went silent once after it was turned on. It did not happen on a second try and
    has not been reproduced. Report it with the steps if you see it.
  - Block page strip: the XT label shows when the page has room for it; otherwise only the icon shows. The main page and
    the chain-move page label them.
  - The extra's page on the block page is titled with its type (e.g. MOD), not XT1.
- **Boot picture area.** The unit stores the boot picture in a flash area that the official update file also writes
  data into (it is why every firmware update erases the picture). Nothing in the firmware is known to read that data,
  and NUX's own picture upload overwrites it the same way, but this is not proven yet. After uploading a picture,
  play a few presets with different amps and IRs; report anything unusual.
