#!/usr/bin/env bash
# dump.sh <out dir> <text> <tokens> [ctx]: write the attention inputs of the first <tokens> tokens of a text
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
out=$1; text=$2; n=$3; ctx=${4:-16384}
mkdir -p "$out"
KV_DUMP_DIR="$out" LD_LIBRARY_PATH="$BIN" "$BIN/llama-kv-dump" -m "$MODEL" -dev Vulkan0 -ngl 99 --n-cpu-moe 0 -ot per_layer_token_embd=CPU \
  -fa on -ctk f16 -ctv f16 -c "$ctx" -b 512 -ub 256 -f "$text" -n "$n" > "$out/run.log" 2>&1
echo "exit $?"; tail -3 "$out/run.log" | cut -c1-200; ls -la "$out" | head -50
