#!/usr/bin/env bash
# kveval.sh <set> <ctx> <chunks> <mode>...: one llama-kv-eval run per mode (off, file, pinned) on data/prose.txt.
# It scores the second half of each <ctx>-token chunk and stores the top-32 log-probabilities of every position in
# eval/<set>/<mode>.kve; ../../kv/analysis/kvcmp.py compares the runs. Flags as bench/kv/run/kveval.sh. Run under gpu.sh.
#   env: CTK, CTV (default q3_kv), NCMOE (0), UB (256)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
set_=$1; ctx=$2; chunks=$3; shift 3
out=$OFFROOT/eval/$set_; mkdir -p "$out" "$KVDIR"
for mode in "$@"; do
  case $mode in
    off)    extra=(); pin= ;;
    file)   extra=(--kv-offload-dir "$KVDIR"); pin=0 ;;
    pinned) extra=(--kv-offload-dir "$KVDIR"); pin=1 ;;
    *) echo "unknown mode $mode"; exit 2 ;;
  esac
  "$HERE/clear.sh" > /dev/null || { echo "$set_/$mode: the card is not clear, not run"; exit 1; }
  t0=$(date +%s)
  env LD_LIBRARY_PATH="$BIN" KV_EVAL_OUT="$out/$mode.kve" KV_EVAL_CHUNKS=$chunks KV_EVAL_OFFSET=0 ${pin:+LLAMA_KV_OFFLOAD_PINNED=$pin} \
    "$BIN/llama-kv-eval" -m "$MODEL" -dev Vulkan0 -ngl 99 --n-cpu-moe "${NCMOE:-0}" -ot per_layer_token_embd=CPU \
    -fa on -ctk "${CTK:-q3_kv}" -ctv "${CTV:-q3_kv}" -c "$ctx" -b 512 -ub "${UB:-256}" -f "$OFFROOT/data/prose.txt" "${extra[@]}" > "$out/$mode.log" 2>&1
  rc=$?
  echo "$set_/$mode exit $rc in $(( $(date +%s) - t0 )) s: $(grep 'running ppl' "$out/$mode.log" | tail -1 | sed 's/.*kv-eval: //' | cut -c1-160)"
done
