#!/bin/bash
# The checks of the low-bit K/V cache (patches 0007-0011 of this repo) on a build that also has the ear:
#   1. test-backend-ops, Vulkan against the CPU, for the operations the K/V cache types use
#   2. the perplexity gate of update.sh (gate/ppl.txt, 4,096 context) with the q4_0 cache and with q3_kv
# Usage: kv_checks.sh [OUT dir, default .]      Env: BUILD (build dir, with test-backend-ops and llama-perplexity), MODEL
# Holds the GPU lock of this machine, and does not load the model while another llama program runs (gpu_free.sh).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-.}; mkdir -p "$OUT"
BUILD=${BUILD:-$HOME/src/llama-qwen4-ear-kv-build}
MODEL=${MODEL:-$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf}
LOCK=/run/user/$(id -u)/solemnbox-gpu.lock
. "$HERE/gpu_free.sh"
export LD_LIBRARY_PATH="$BUILD/bin"

exec 9>"$LOCK"
flock -s -w 600 9 || { echo "the GPU lock is busy"; exit 1; }
"$BUILD/bin/test-backend-ops" -b Vulkan0 -o FLASH_ATTN_EXT,SET_ROWS,CPY,GET_ROWS > "$OUT/test-backend-ops.log" 2>&1
echo "test-backend-ops exit $?: $(grep -o "[0-9]*/[0-9]* tests passed" "$OUT/test-backend-ops.log" | head -1), not supported by Vulkan $(grep -c "not supported" "$OUT/test-backend-ops.log")"
tail -n 3 "$OUT/test-backend-ops.log" | sed 's/\x1b\[[0-9;]*m//g'
flock -u 9

flock -x -w 600 9 || { echo "the GPU lock is busy"; exit 1; }
for kv in q4_0 q3_kv; do
  gpu_free || exit 1
  echo "kv_checks $(date +%T) perplexity $kv" > "${LOCK%.lock}.owner"
  "$BUILD/bin/llama-perplexity" -m "$MODEL" -f "$HERE/../../gate/ppl.txt" -c 4096 -b 512 \
    -dev Vulkan0 -ngl 99 -ot per_layer_token_embd=CPU -fa on -ctk "$kv" -ctv "$kv" --no-warmup > "$OUT/ppl-$kv.log" 2>&1
  echo "perplexity $kv: $(sed -n 's/.*Final estimate: PPL = \([0-9.]* +\/- [0-9.]*\).*/\1/p' "$OUT/ppl-$kv.log" | tail -1)"
  rm -f "${LOCK%.lock}.owner"
  sleep 3
done
