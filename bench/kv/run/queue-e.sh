#!/usr/bin/env bash
# queue-e.sh: does the window have to grow with the context? Code at 32K, prose at 65K and at 131K with windows of
# 2,048 and 4,096 cells, and a 131,072-token set of code (reference q8_0, q4_0, 3-bit with both windows).
# Outputs: eval/*/.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; cd "$KVROOT"
F() { grep --line-buffered -v -E '^gpu(-lock)?\.sh|^\[gpu-lock\]'; }
echo "== code, 32,768 context, against f16"
SBATCH=64 run/gpu.sh code32 5 run/winset.sh code32k 32768 data/code.txt 2 f16 k3v3w2k:q3_kv:q3_kv:2048 k3v3w4k:q3_kv:q3_kv:4096 2>&1 | F
python3 analysis/kvcmp.py eval/code32k f16
echo "== prose, 65,536 context, against q8_0"
SBATCH=64 run/gpu.sh prose65 3 run/winset.sh prose65k 65536 data/prose.txt 1 q8 k3v3w2k:q3_kv:q3_kv:2048 2>&1 | F
python3 analysis/kvcmp.py eval/prose65k q8
echo "== prose, 131,072 context, against q8_0"
SBATCH=64 NCMOE=4 OFFSET=200000 run/gpu.sh q131c 13 run/winset.sh prose131k 131072 data/prose.txt 1 q8 k3v3w2k:q3_kv:q3_kv:2048 k2v3w4k:q2_kv:q3_kv:4096 2>&1 | F
python3 analysis/kvcmp.py eval/prose131k q8
echo "== code, 131,072 context, against q8_0"
NCMOE=4 OFFSET=100000 run/gpu.sh c131a 13 run/kvset.sh code131k 131072 data/code.txt 1 q8 q8:q8_0:q8_0 q4_0:q4_0:q4_0 2>&1 | F
SBATCH=64 NCMOE=4 OFFSET=100000 run/gpu.sh c131b 13 run/winset.sh code131k 131072 data/code.txt 1 q8 k3v3w:q3_kv:q3_kv:1024 k3v3w4k:q3_kv:q3_kv:4096 2>&1 | F
python3 analysis/kvcmp.py eval/code131k q8
echo "queue-e done"
