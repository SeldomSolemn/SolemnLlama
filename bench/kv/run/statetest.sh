#!/usr/bin/env bash
# statetest.sh <name:ctk:ctv[:idx[:window]]>...   slot save and restore with each cache type pair (no drafting, 16K context).
# window = LLAMA_KV_WINDOW (default 0: none, the restored run must then equal the live run exactly). Run under gpu.sh.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
for spec in "$@"; do
  IFS=: read -r name ctk ctv idx win <<< "$spec"
  [ -n "${idx:-}" ] && export LLAMA_IDX_CACHE_TYPE="$idx" || unset LLAMA_IDX_CACHE_TYPE
  export LLAMA_KV_WINDOW=${win:-0}; wflag=; [ "${win:-0}" != 0 ] && wflag=--window
  if CTK=$ctk CTV=$ctv SPEC="" "$HERE/srv.sh" start "state-$name" 16384 --slot-save-path "$HERE/state/" > "$HERE/logs/state-$name.start" 2>&1; then
    python3 "$HERE/statetest.py" "$name" $wflag
  else echo "$name: START FAILED: $(tail -n 3 "$HERE/logs/state-$name.start" | tr '\n' ' ' | cut -c1-200)"; fi
  "$HERE/srv.sh" stop; rm -f "$HERE/state/$name.bin"; sleep 2
done
