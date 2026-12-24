#!/usr/bin/env bash
# kveval.sh <set> <name> <ctx> <text> <chunks> <ctk> <ctv> [reference name]
# One llama-kv-eval run: scores the second half of each <ctx>-token chunk of a text with the given K/V cache types.
# Output: eval/<set>/<name>.kve and .log. With a reference name the scored token ids come from that run of the same set.
#   env: NCMOE (expert layers kept in RAM, default 0), IDX (LLAMA_IDX_CACHE_TYPE), OFFSET (first token), EXTRA (more flags)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
set_=$1; name=$2; ctx=$3; text=$4; chunks=$5; ctk=$6; ctv=$7; ref=${8:-}
out=$KVROOT/eval/$set_; mkdir -p "$out"
[ -n "$ref" ] && export KV_EVAL_REF="$out/$ref.kve"
[ -n "${IDX:-}" ] && export LLAMA_IDX_CACHE_TYPE="$IDX"
export KV_EVAL_OUT="$out/$name.kve" KV_EVAL_CHUNKS=$chunks KV_EVAL_OFFSET=${OFFSET:-0}
t0=$(date +%s)
LD_LIBRARY_PATH="$BIN" "$BIN/llama-kv-eval" -m "$MODEL" -dev Vulkan0 -ngl 99 --n-cpu-moe "${NCMOE:-0}" -ot per_layer_token_embd=CPU \
  -fa on -ctk "$ctk" -ctv "$ctv" -c "$ctx" -b 512 -ub 256 -f "$text" ${EXTRA:-} > "$out/$name.log" 2>&1
rc=$?
echo "$set_/$name exit $rc in $(( $(date +%s) - t0 )) s: $(grep 'running ppl' "$out/$name.log" | tail -1 | sed 's/.*kv-eval: //')"
exit $rc
