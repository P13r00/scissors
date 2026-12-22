# Known issues

- **CPU limit.** A preset whose chain is already near the CPU limit has no room for more blocks. Adding a block that costs CPU may fail or be refused.
- **EXP pedal with toe switch.** The WAH follows the stock toe-switch behaviour. This is how it was tested.
- **Flashing resets user IRs.** Any flash, including this one, resets user IRs to factory. Back them up first.
- **Unofficial firmware.** NUX support does not cover this firmware. To return to stock, restore the official V1.0.5 firmware (see [INSTALL.md](INSTALL.md)).
- **Not included.** Extra DLY/RVB slots and spillover across different models are not in beta 1. See [CHANGELOG.md](CHANGELOG.md).
