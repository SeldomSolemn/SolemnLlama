#!/usr/bin/env bash
cd "$(dirname "$0")"
for exp in grid rot kivi lloyd cmul window; do
  for d in prose code; do
    python3 sweep.py ../dump/$d results-$exp.tsv $exp 64 > logs-$exp-$d.txt 2>&1 || echo "FAILED $exp $d"
  done
done
echo done
