#!/usr/bin/env bash
# statedbg5.sh <name:ctk:ctv[:idx[:window]]>...   the check behind "a restored slot is not bit-identical on this model":
# statedbg5.py saves the slot (a), decodes one token and saves (l), restores a, decodes the same token and saves (d).
# statecmp.py then lists the cache rows that differ between l and d, e.g. for q4_0 (type 2; cells = n_saved of the save reply):
#   python3 statecmp.py state/s5q4-l.bin state/s5q4-d.bin 6040 2 288 2 288 2 144
# With GGML_VK_DISABLE_FUSION=1 in the environment no row differs. Run under gpu.sh; state/ and logs/ must exist.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
for spec in "$@"; do
  IFS=: read -r name ctk ctv idx win <<< "$spec"
  [ -n "${idx:-}" ] && export LLAMA_IDX_CACHE_TYPE="$idx" || unset LLAMA_IDX_CACHE_TYPE
  export LLAMA_KV_WINDOW=${win:-0}
  if CTK=$ctk CTV=$ctv SPEC="" "$HERE/srv.sh" start "stdbg5-$name" 16384 --slot-save-path "$HERE/state/" > "$HERE/logs/stdbg5-$name.start" 2>&1; then
    python3 "$HERE/statedbg5.py" "s5$name" | cut -c1-200
  else echo "$name: START FAILED"; fi
  "$HERE/srv.sh" stop; sleep 2
done
