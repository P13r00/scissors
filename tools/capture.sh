#!/usr/bin/env bash
# Usage: tools/capture.sh <label> "<what the human did>"
# usbmon capture of the MG-30 (1fc9:8260), iso audio dropped -> captures/YYYYMMDD_<label>.pcapng,
# one line appended to captures/index.md. Stop with Enter, or (STOPFILE=path) by touching that file.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
label="${1:?label}"; what="${2:-}"; dev=""
for d in /sys/bus/usb/devices/*; do
  [[ -f $d/idVendor && $(cat $d/idVendor) == 1fc9 && $(cat $d/idProduct) == 8260 ]] && dev=$d && break
done
[[ -n "$dev" ]] || { echo "MG-30 not found"; exit 1; }
bus=$(cat "$dev/busnum"); addr=$(cat "$dev/devnum")
[[ -r /dev/usbmon$bus ]] || { echo "No read access to /dev/usbmon$bus (usbmon group? re-login)"; exit 1; }
out="$ROOT/captures/$(date +%Y%m%d)_${label}.pcapng"; raw="$(mktemp --suffix=.pcapng)"
echo "Capturing bus $bus addr $addr -> $out. Do the action, then press Enter."
tshark -q -i "usbmon$bus" -w "$raw" 2>/dev/null & pid=$!
sleep 1
if [[ -n "${STOPFILE:-}" ]]; then rm -f "$STOPFILE"; while [[ ! -e $STOPFILE ]]; do sleep 0.5; done; rm -f "$STOPFILE"; else read -r _; fi
kill -INT $pid; wait $pid 2>/dev/null || true
tshark -r "$raw" -Y "usb.device_address==$addr && usb.transfer_type!=0x00" -w "$out" 2>/dev/null
rm -f "$raw"
n=$(tshark -r "$out" 2>/dev/null | wc -l); sz=$(stat -c %s "$out")
printf -- '- %s | %s | bus %s addr %s | %s pkts, %s B | %s\n' "$(basename "$out")" "$(date -Is)" "$bus" "$addr" "$n" "$sz" "$what" >> "$ROOT/captures/index.md"
echo "Saved: $n packets, $sz bytes"
