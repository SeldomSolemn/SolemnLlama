#!/usr/bin/env bash
# queue-c.sh: 524,288 context in the pinned mode with settings that fit next to a desktop that holds 900 MiB
# (queue-a's round with -ub 256 and every layer on the card ran over the card), then queue-b.
HERE=$(cd "$(dirname "$0")" && pwd)
R() {   # R <label> <mode> <ctx> <prompt tokens | none> <minutes> [VAR=value ...]
  local label=$1 mode=$2 ctx=$3 tok=$4 mins=$5 try rc; shift 5
  for try in 1 2 3; do
    QUIET=1 "$HERE/gpu.sh" "$label" "$mins" env MODE=$mode "$@" "$HERE/round.sh" "$label" "$ctx" "$tok" -lv 4 > "$HERE/logs/$label.out" 2>&1; rc=$?
    grep -E "^$label|NOT CLEAR|gpu-lock|WATCHDOG" "$HERE/logs/$label.out" | cut -c1-700
    [ $rc -ne 77 ] && [ $rc -ne 78 ] && ! grep -q WATCHDOG "$HERE/logs/$label.out" && break
    echo "$label: try $try did not run clean (exit $rc), waiting 60 s"; sleep 60
  done
}
R c512-pinned-ub128 pinned 524288 500000 12 UB=128
R c512-pinned-m1    pinned 524288 500000 12 NCMOE=1
"$HERE/queue-b.sh"
echo "queue-c done $(date '+%F %T')"
