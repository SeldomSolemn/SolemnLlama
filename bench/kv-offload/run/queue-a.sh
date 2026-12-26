#!/usr/bin/env bash
# queue-a.sh: the timed rounds of December 26. Per context: K/V on the card (off), the upstream file mode, and the
# system-memory mode (pinned), one after the other, each under the GPU lock with a quiet CPU.
# off at 262,144 keeps the experts of three layers in RAM: with all on the card it would need about 15,800 MiB.
HERE=$(cd "$(dirname "$0")" && pwd)
R() {   # R <label> <mode> <ctx> <prompt tokens> [expert layers in RAM] [minutes]
  local label=$1 mode=$2 ctx=$3 tok=$4 ncmoe=${5:-0} mins=${6:-8} try rc
  for try in 1 2 3; do
    QUIET=1 "$HERE/gpu.sh" "$label" "$mins" env MODE=$mode NCMOE=$ncmoe "$HERE/round.sh" "$label" "$ctx" "$tok" > "$HERE/logs/$label.out" 2>&1; rc=$?
    grep -E "^$label|NOT CLEAR|gpu-lock|WATCHDOG" "$HERE/logs/$label.out" | cut -c1-700
    [ $rc -ne 77 ] && [ $rc -ne 78 ] && ! grep -q WATCHDOG "$HERE/logs/$label.out" && break
    echo "$label: try $try did not run clean (exit $rc), waiting 60 s"; sleep 60
  done
}
R a64-off     off    73728   64000
R a64-file    file   73728   64000
R a64-pinned  pinned 73728   64000
R a128-off    off    131072 125000
R a128-file   file   131072 125000
R a128-pinned pinned 131072 125000
R a256-off-m3 off    262144 250000 3 12
R a256-file   file   262144 250000 0 12
R a256-pinned pinned 262144 250000 0 12
R a512-pinned pinned 524288 500000 0 20
R a512-file   file   524288 500000 0 20
echo "queue-a done $(date '+%F %T')"
