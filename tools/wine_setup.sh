#!/usr/bin/env bash
# Idempotent: Wine prefix for QuickTone in work/wine.
# Usage: [QT=gen1] tools/wine_setup.sh        -> create prefix, copy QuickTone.exe in (once)
#        [QT=gen1] tools/wine_setup.sh run    -> launch QuickTone
# QT=gen2 (default): 2.6.7.16, prefix work/wine.  QT=gen1: 2.4.12.27 (backup only), prefix work/wine_gen1.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export WINEDEBUG=-all   # QuickTone is PE32; wow64 Wine runs it in a 64-bit prefix
if [[ "${QT:-gen2}" == gen1 ]]; then
  export WINEPREFIX="$ROOT/work/wine_gen1"; ZIP="$ROOT/work/dl_qt_gen1/NUX_QuickTone_V2.4.12.27_Windows.zip"
else
  export WINEPREFIX="$ROOT/work/wine"; ZIP="$ROOT/orig/quicktone/NUX_QuickTone_V2.6.7.16_Windows.zip"
fi
APP="$WINEPREFIX/drive_c/QuickTone"
command -v wine >/dev/null || { echo "wine missing: sudo dnf install wine"; exit 1; }
[[ -d "$WINEPREFIX" ]] || wineboot -i
[[ -f "$APP/QuickTone.exe" ]] || { mkdir -p "$APP"; unzip -q -o "$ZIP" QuickTone.exe -d "$APP"; }
if [[ "${1:-}" == run ]]; then cd "$APP" && exec wine QuickTone.exe; fi
echo "Ready. Run: tools/wine_setup.sh run   | Export presets to Z:$ROOT/backups/presets"
