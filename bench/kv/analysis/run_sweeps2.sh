#!/usr/bin/env bash
# The remaining design experiments on five layers (prose 3, 19, 35 and code 11, 27), most needed first.
cd "$(dirname "$0")"
for exp in window kivi lloyd; do
  SWEEP_LAYERS=3,19,35 python3 sweep.py ../dump/prose results-$exp.tsv $exp 64 > logs-$exp-prose.txt 2>&1 || echo "FAILED $exp prose"
  SWEEP_LAYERS=11,27   python3 sweep.py ../dump/code  results-$exp.tsv $exp 64 > logs-$exp-code.txt 2>&1 || echo "FAILED $exp code"
done
echo done
