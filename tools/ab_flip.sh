#!/bin/bash
# A/B listening flip: send A.syx / B.syx alternately every PERIOD s, N times each, then END.syx.
# Usage: tools/ab_flip.sh A.syx B.syx END.syx LOGPREFIX [N=4] [PERIOD=6]
# Logs every send (mg30_send.py --log) to LOGPREFIX_NN.jsonl. Runs in the foreground; END is always sent.
cd "$(cd "$(dirname "$0")/.." && pwd)"
A=$1; B=$2; END=$3; L=$4; N=${5:-4}; P=${6:-6}
snd() { .venv/bin/python tools/mg30_send.py "$1" --live --log "$2" >/dev/null 2>&1 || echo "SEND FAILED $1"; }
trap 'snd "$END" "${L}_end.jsonl"; echo "restored ($END)"' EXIT
for i in $(seq 1 "$N"); do
  echo "$(date +%T) A"; snd "$A" "$(printf '%s_%02dA.jsonl' "$L" "$i")"; sleep "$P"
  echo "$(date +%T) B"; snd "$B" "$(printf '%s_%02dB.jsonl' "$L" "$i")"; sleep "$P"
done
