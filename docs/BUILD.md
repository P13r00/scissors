# Build Scissors v0.1.0-beta.1 from the official image

The repository does not contain NUX firmware. Put the official **MG-30_EN_GEN2_V1.0.5.bin** (sha256
f66bf97e02c575d726f08a9b65e02de1266517696cc2d01cb1413e72f4ff9a62) where `tools/fw_build.py` expects it, then:

```
MG30_EXTRA_CFLAGS="-DFEAT_DEFAULT=0x3dbu" python tools/fw_build.py scissors-0.1.0-beta.1 \
    parfree router ext stomp cpum ui edit marker featesc scenecopy exp srmix flashguard
python tools/dev.py regress scissors-0.1.0-beta.1      # emulator regression, must say ALL suites passed
```

Needs the arm-none-eabi toolchain and Python with unicorn/capstone. The result must match `release/scissors-v0.1.0-beta.1/SHA256SUMS` and `CRC.txt`.
Built-in default flags 0x3db = ui, edit, home, theme, stomp2, exp, srmix, move9. Not linked: xslot, spill.
