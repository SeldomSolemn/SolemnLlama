#!/usr/bin/env bash
# queue-b.sh: after queue-a. A clean 262,144 reference (queue-a's, with three expert layers in RAM, filled the card
# to 16,296 of 16,304 MiB), slot save and restore, and load-only starts of the pinned mode toward the model's
# full context with a smaller -ub and 2-bit indexer keys.
HERE=$(cd "$(dirname "$0")" && pwd)
R() {   # R <label> <mode> <ctx> <prompt tokens | none> <minutes> [VAR=value ...]
  local label=$1 mode=$2 ctx=$3 tok=$4 mins=$5 try rc; shift 5
  for try in 1 2 3; do
    QUIET=1 "$HERE/gpu.sh" "$label" "$mins" env MODE=$mode "$@" "$HERE/round.sh" "$label" "$ctx" "$tok" -lv 4 > "$HERE/logs/$label.out" 2>&1; rc=$?
    grep -E "^$label|NOT CLEAR|gpu-lock|WATCHDOG" "$HERE/logs/$label.out" | cut -c1-700
    [ $rc -ne 77 ] && [ $rc -ne 78 ] && ! grep -q WATCHDOG "$HERE/logs/$label.out" && break
    echo "$label: try $try did not run clean (exit $rc), waiting 60 s"; sleep 60
  done
  grep -E 'Sysmem KV buffer|Vulkan0 compute buffer' "$HERE/logs/$label.log" | sed 's/^[0-9.]* I /    /' | cut -c1-140 | head -3
}
R b256-off-m4 off 262144 250000 12 NCMOE=4
"$HERE/gpu.sh" state 5 "$HERE/statetest.sh" off pinned 2>&1 | grep -v '^gpu-lock'
R l-pin-524288-ub128       pinned 524288  none 2 UB=128
R l-pin-1048576-ub128      pinned 1048576 none 2 UB=128
R l-pin-1048576-ub128-i2   pinned 1048576 none 2 UB=128 IDX=q2_kv
R l-pin-1048576-ub128-i2m1 pinned 1048576 none 2 UB=128 IDX=q2_kv NCMOE=1
R l-pin-1048576-ub64-i2    pinned 1048576 none 2 UB=64 BATCH=256 IDX=q2_kv
echo "queue-b done $(date '+%F %T')"
