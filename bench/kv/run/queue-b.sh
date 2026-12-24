#!/usr/bin/env bash
# queue-b.sh: long context. Prompt and decode speed with a 104k-token prompt at 131,072 context, retrieval tests at
# 32K, 65K, 129K and at the larger contexts that the smaller caches allow. Rows: speed.tsv, needle.tsv, vram.tsv.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; source "$HERE/cfg.sh"; cd "$KVROOT"
echo "== 131,072 context, two expert layers in RAM: 104k-token prompt, then 24 needles in 129,000 tokens"
for cfg in q4 k3v3w k2v3w; do
  NEEDLE="n129-$cfg 129000" R "l131-$cfg-m2" "$cfg" 131072 deep100 2 9
done
echo "== 131,072 context with the expert layers that each cache needs"
R "l131-k3v3w-m1" k3v3w 131072 deep100 1 5
R "l131-k2v3w-m0" k2v3w 131072 deep100 0 5
echo "== needles at 32K and 65K (73,728 context, all experts on the GPU)"
for cfg in q4 k3v3w k2v3w; do
  NEEDLE="n31-$cfg 31000;n64-$cfg 64000" R "n73-$cfg" "$cfg" 73728 none 0 6
done
echo "== the larger contexts at the VRAM of q4_0 at 131,072 (two expert layers in RAM)"
NEEDLE="n161-k3v3w 161000" R "l163-k3v3w-m2" k3v3w 163840 deep150 2 10
NEEDLE="n189-k2v3w 189500" R "l192-k2v3w-m2" k2v3w 192512 deep150 2 10
echo "queue-b done"
