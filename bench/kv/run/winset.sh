#!/usr/bin/env bash
# winset.sh <set> <ctx> <text> <chunks> <reference name> <name:ctk:ctv:window[:idx]>...
# kveval.sh runs with the real K/V cache types and the F16 window of the last <window> cells (LLAMA_KV_WINDOW, 0 = none).
# SBATCH (default 16) is the decode batch of the scored half, the same as in the emulation sets, so they share a reference.
# Run under gpu.sh. Skips runs whose output exists.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
set_=$1; ctx=$2; text=$3; chunks=$4; ref=$5; shift 5
export KV_EVAL_SBATCH=${SBATCH:-16}
for spec in "$@"; do
  IFS=: read -r name ctk ctv win idx <<< "$spec"
  [ -s "$KVROOT/eval/$set_/$name.kve" ] && grep -q 'running ppl' "$KVROOT/eval/$set_/$name.log" 2>/dev/null && { echo "$set_/$name: already there"; continue; }
  LLAMA_KV_WINDOW="$win" IDX="$idx" "$HERE/kveval.sh" "$set_" "$name" "$ctx" "$text" "$chunks" "$ctk" "$ctv" "$ref"
done
