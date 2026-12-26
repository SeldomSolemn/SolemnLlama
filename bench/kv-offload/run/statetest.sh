#!/usr/bin/env bash
# statetest.sh <mode>...: slot save and restore (statetest.py, a copy of bench/kv/run/statetest.py) per mode, with
# q3_kv, no drafting, no F16 window (LLAMA_KV_WINDOW=0), 16K context. Without the window a state file holds all
# that attention reads, so the restored run may differ from the live one only by the rounding of the rebuilt indexer
# keys (see statetest.py), in every mode alike. Run under gpu.sh.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
mkdir -p "$REPO/build/state"
for mode in "$@"; do
  if MODE=$mode WIN=0 SPEC="" "$HERE/srv.sh" start "state-$mode" 16384 --slot-save-path "$REPO/build/state/" > "$HERE/logs/state-$mode.start" 2>&1; then
    python3 "$HERE/statetest.py" "$mode" --port "$PORT"
  else echo "$mode: START FAILED: $(tail -n 3 "$HERE/logs/state-$mode.start" | tr '\n' ' ' | cut -c1-200)"; fi
  "$HERE/srv.sh" stop; rm -f "$REPO/build/state/$mode.bin"; sleep 2
done
