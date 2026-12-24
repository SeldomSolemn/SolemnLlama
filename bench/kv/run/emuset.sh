#!/usr/bin/env bash
# emuset.sh <set> <ctx> <text> <chunks> <reference name> <name:ktype:vtype:window[:idx]>...
# Window emulation runs (LLAMA_KV_EMU): an F16 cache whose cells older than <window> are replaced by what the given
# cache types would hold. The cells of the batch being decoded are always full precision, so the scored half is
# decoded in batches of SBATCH (default 16) tokens. idx = type of the indexer key cache (default: the K type).
# Run under gpu.sh. Skips runs whose output exists.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
set_=$1; ctx=$2; text=$3; chunks=$4; ref=$5; shift 5
export KV_EVAL_SBATCH=${SBATCH:-16}
for spec in "$@"; do
  IFS=: read -r name kt vt win idx <<< "$spec"
  [ -s "$KVROOT/eval/$set_/$name.kve" ] && grep -q 'running ppl' "$KVROOT/eval/$set_/$name.log" 2>/dev/null && { echo "$set_/$name: already there"; continue; }
  r=$ref; [ "$name" = "$ref" ] && r=""
  idx=${idx:-$kt}; [ "$idx" = f16 ] && idx=""
  LLAMA_KV_EMU="$kt,$vt,$win" IDX="$idx" "$HERE/kveval.sh" "$set_" "$name" "$ctx" "$text" "$chunks" f16 f16 $r
done
