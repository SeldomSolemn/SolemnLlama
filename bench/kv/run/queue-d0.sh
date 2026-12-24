#!/usr/bin/env bash
# queue-d0.sh: quick look at the build with the one-compare window check: the same quality run, then one round each
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; source "$HERE/cfg.sh"; cd "$KVROOT"
F() { grep --line-buffered -v -E '^gpu(-lock)?\.sh|^\[gpu-lock\]'; }
SBATCH=64 run/gpu.sh prose32 3 run/winset.sh prose32k 32768 data/prose.txt 1 f16 k3v3wb:q3_kv:q3_kv:1024 2>&1 | F
python3 analysis/kvcmp.py eval/prose32k k3v3w k3v3wb
R "s32c-k3v3w-1" k3v3w 32768 think,code,copy 0 5
R "s32c-q4-1" q4 32768 think,code,copy 0 5
