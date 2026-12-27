#!/usr/bin/env bash
# kveval.sh <set> <ctx> <chunks> <mode>...: one llama-kv-eval run per mode on the document text. Modes: off, pinned,
# pinned<n> (LLAMA_KV_OFFLOAD_LAYERS=n: the first n of the 13 layers in system memory), base (another build, BINX).
# It scores the second half of each <ctx>-token chunk and stores the top-32 log-probabilities of every position in
# ../eval/<set>/<mode>.kve; bench/kv/analysis/kvcmp.py compares the runs. Run under gpu.sh.
#   env: KV (default q3_kv), BINX (another build's bin folder for this run, e.g. the installed 0001-0011 build)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
set_=$1; ctx=$2; chunks=$3; shift 3
out=$OFFROOT/eval/$set_; mkdir -p "$out" "$KVDIR"
for mode in "$@"; do
  bin=$BIN; lay=
  case $mode in
    off)    extra=(); pin= ;;
    pinned) extra=(--kv-offload-dir "$KVDIR"); pin=1 ;;
    pinned[0-9]*) extra=(--kv-offload-dir "$KVDIR"); pin=1; lay=${mode#pinned} ;;   # the first n of the 13 layers only
    base)   extra=(); pin=; bin=${BINX:?BINX: the bin folder of the build without patch 0012} ;;
    *) echo "unknown mode $mode"; exit 2 ;;
  esac
  "$CLEARSH" > /dev/null || { echo "$set_/$mode: the card is not clear, not run"; exit 1; }
  t0=$(date +%s)
  env -u LLAMA_KV_OFFLOAD_PINNED -u LLAMA_KV_OFFLOAD_LAYERS LD_LIBRARY_PATH="$bin" KV_EVAL_OUT="$out/$mode.kve" KV_EVAL_CHUNKS=$chunks KV_EVAL_OFFSET=0 ${pin:+LLAMA_KV_OFFLOAD_PINNED=$pin} ${lay:+LLAMA_KV_OFFLOAD_LAYERS=$lay} \
    "$bin/llama-kv-eval" -m "$MODEL" -dev Vulkan0 -ngl 99 -fa on -ctk "${KV:-q3_kv}" -ctv "${KV:-q3_kv}" -c "$ctx" -b 512 -ub 256 \
    -f "$TEXT" "${extra[@]}" > "$out/$mode.log" 2>&1
  rc=$?
  echo "$set_/$mode exit $rc in $(( $(date +%s) - t0 )) s: $(grep 'running ppl' "$out/$mode.log" | tail -1 | sed 's/.*kv-eval: //' | cut -c1-160) | $(grep -E 'KV buffer size' "$out/$mode.log" | sed -E 's/^[^:]*: *//' | tr -s ' ' | tr '\n' ';' | cut -c1-260)"
done
