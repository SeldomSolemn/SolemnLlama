#!/usr/bin/env bash
# queue-d.sh: the final build (window bounds, window size from the context). Rows: speed.tsv (labels with a b),
# needle.tsv, vram.tsv, eval/prose32k.
#  1. the same quality run as k3v3w on the new build (the bounds must not change a result)
#  2. 32,768 context, all experts on the GPU, two rounds per cache
#  3. 131,072 context as each cache runs it: 104k-token prompt, three seeds on the cached prompt
#  4. the largest context with every layer on the GPU: 24 needles in a document that nearly fills it
#  5. 163,840 and 192,512 context: the small caches with two expert layers in RAM, q4_0 with the four and five it needs
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; source "$HERE/cfg.sh"; cd "$KVROOT"
F() { grep --line-buffered -v -E '^gpu(-lock)?\.sh|^\[gpu-lock\]'; }
echo "== 1. prose, 32,768 context: k3v3w again on this build"
SBATCH=64 run/gpu.sh prose32 3 run/winset.sh prose32k 32768 data/prose.txt 1 f16 k3v3wb:q3_kv:q3_kv:1024 2>&1 | F
python3 analysis/kvcmp.py eval/prose32k k3v3w k3v3wb
echo "== 2. 32,768 context, all experts on the GPU"
for i in 1 2; do for cfg in q4 k3v3w k2v3w; do R "s32b-$cfg-$i" "$cfg" 32768 think,code,copy 0 5; done; done
echo "== 3. 131,072 context: 104k-token prompt, three seeds"
export QBENCH_ARGS="--deep-seeds 3"
R "l131b-q4-m2"    q4    131072 deep100 2 7
R "l131b-k3v3w-m2" k3v3w 131072 deep100 2 7
R "l131b-k3v3w-m1" k3v3w 131072 deep100 1 7
NEEDLE="n129b-k2v3w-m0 129000" R "l131b-k2v3w-m0" k2v3w 131072 deep100 0 8
unset QBENCH_ARGS
echo "== 4. the largest context with every layer on the GPU"
NEEDLE="n96-q4 96500"      R "g98-q4-m0"     q4    98304  none 0 6
NEEDLE="n121-k3v3w 121000" R "g122-k3v3w-m0" k3v3w 122880 none 0 6
echo "== 5. 163,840 and 192,512 context"
NEEDLE="n161b-k3v3w 161000" R "l163b-k3v3w-m2" k3v3w 163840 deep150 2 10
NEEDLE="n161-q4 161000"     R "l163-q4-m4"     q4    163840 none    4 12
NEEDLE="n189b-k2v3w 189500" R "l192b-k2v3w-m2" k2v3w 192512 deep150 2 11
NEEDLE="n189-q4 189500"     R "l192-q4-m5"     q4    192512 none    5 14
echo "queue-d done"
