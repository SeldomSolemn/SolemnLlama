#!/usr/bin/env bash
# statetest.sh <mode>...: slot save and restore (statetest.py) per mode (off, pinned), with q3_kv, no drafting,
# no F16 window (LLAMA_KV_WINDOW=0), 16K context. Without the window a state file holds all that attention reads,
# so the restored run must give the tokens and log-probabilities of the live one. Run under gpu.sh.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
STATE=${STATE:-$(dirname "$BIN")/state}; mkdir -p "$STATE"   # on a disk: a saved slot is tens of MiB
for mode in "$@"; do
  if MODE=$mode WIN=0 DRAFT=none "$HERE/srv.sh" start "state-$mode" 16384 --slot-save-path "$STATE/" > "$HERE/logs/state-$mode.start" 2>&1; then
    python3 "$HERE/statetest.py" "$mode" --port "$PORT" --text "$TEXT"
  else echo "$mode: START FAILED: $(tail -n 3 "$HERE/logs/state-$mode.start" | tr '\n' ' ' | cut -c1-200)"; fi
  "$HERE/srv.sh" stop; rm -f "$STATE/$mode.bin"; sleep 2
done
