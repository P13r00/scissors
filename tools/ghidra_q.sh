#!/bin/bash
# Usage: tools/ghidra_q.sh <t3|t4> <Script.java> <outfile> [args...]   (read-only query on MG30fw project)
t=$1; s=$2; shift 2
case $t in t3) p=slave_t3_code.bin;; t4) p=master_t4_code.bin;; esac
cd "$(cd "$(dirname "$0")/.." && pwd)" && ${GHIDRA_HOME:-$HOME/tools/ghidra_12.2_PUBLIC}/support/analyzeHeadless ghidra MG30fw -process $p -noanalysis -readOnly -scriptPath tools/ghidra_scripts -postScript $s "$@" > /tmp/claude-1000/ghq_$t.log 2>&1 || tail -20 /tmp/claude-1000/ghq_$t.log
