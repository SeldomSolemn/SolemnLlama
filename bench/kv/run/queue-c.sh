#!/usr/bin/env bash
# queue-c.sh: the remaining quality runs with the window (code at 32K, more pairs at 131K), the slot save and restore
# test, and the attention tests of the backend. Outputs: eval/*/, logs/.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; cd "$KVROOT"
F() { grep --line-buffered -v -E '^gpu(-lock)?\.sh|^\[gpu-lock\]'; }
echo "== code, 32,768 context, against f16"
SBATCH=64 run/gpu.sh code32 6 run/winset.sh code32k 32768 data/code.txt 2 f16 k3v3w:q3_kv:q3_kv:1024 k2v3w:q2_kv:q3_kv:1024 k4v4w:q4_kv:q4_kv:1024 2>&1 | F
python3 analysis/kvcmp.py eval/code32k f16
echo "== prose, 32,768 context, against f16"
SBATCH=64 run/gpu.sh prose32 5 run/winset.sh prose32k 32768 data/prose.txt 1 f16 k3v3w:q3_kv:q3_kv:1024 k2v3w:q2_kv:q3_kv:1024 k4v4w:q4_kv:q4_kv:1024 2>&1 | F
python3 analysis/kvcmp.py eval/prose32k f16
echo "== prose, 131,072 context, against q8_0"
SBATCH=64 NCMOE=4 OFFSET=200000 run/gpu.sh q131a 13 run/winset.sh prose131k 131072 data/prose.txt 1 q8 k3v4w:q3_kv:q4_kv:1024 k3v3w4k:q3_kv:q3_kv:4096 2>&1 | F
SBATCH=64 NCMOE=4 OFFSET=200000 run/gpu.sh q131b 13 run/winset.sh prose131k 131072 data/prose.txt 1 q8 k4v4w:q4_kv:q4_kv:1024 k4v4:q4_kv:q4_kv:0 2>&1 | F
python3 analysis/kvcmp.py eval/prose131k q8
echo "== slot save and restore"
run/gpu.sh state 6 run/statetest.sh q4:q4_0:q4_0 k3v3:q3_kv:q3_kv k2v3:q2_kv:q3_kv k3v3w:q3_kv:q3_kv::1024 2>&1 | F
echo "== flash attention and cache row tests, Vulkan against CPU"
SHARED=1 run/gpu.sh tbo 10 llama/build/bin/test-backend-ops -b Vulkan0 -o FLASH_ATTN_EXT,LIGHTNING_INDEXER,SET_ROWS,GET_ROWS,CPY > run/logs/tbo-all.log 2>&1
echo "test-backend-ops exit $?: OK $(grep -c 'OK' run/logs/tbo-all.log), FAIL $(grep -c 'FAIL' run/logs/tbo-all.log), not supported $(grep -c 'not supported' run/logs/tbo-all.log)"
echo "queue-c done"
