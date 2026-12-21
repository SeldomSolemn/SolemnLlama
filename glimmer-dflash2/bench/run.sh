#!/usr/bin/env bash
# run.sh <label> <ctx> <workloads> <mode> [llama-server flags...]   start a test server, run bench.py, print the drafter's statistics, stop.
# env: BIN (default: the upstream build of this folder), KV, EFFORT as for srv.sh; D = folder of the drafters
set -u
B=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd); label=$1; ctx=$2; wl=$3; mode=$4; shift 4
export BIN=${BIN:-$HOME/.local/opt/glimmer-llama-speed/bin}
idle=$(for i in 1 2 3 4 5 6; do cat ${GLIMMER_DRM:-/sys/class/drm/card1}/device/gpu_busy_percent; sleep 0.3; done | sort -n | sed -n 4p)
echo "== $label  (desktop: GPU busy ${idle}%, VRAM $(( $(cat ${GLIMMER_DRM:-/sys/class/drm/card1}/device/mem_info_vram_used) / 1048576 )) MiB)"
"$B/srv.sh" start "$label" "$ctx" -lv 4 "$@" || { "$B/srv.sh" stop; exit 1; }
python3 -u "$B/bench.py" "$label" "$wl" "$mode" 2>&1 | cut -c1-330
"$B/srv.sh" stop
grep -E "statistics" "$B/logs/$label.log" | tail -1 | sed -E 's/.*statistics +//' | cut -c1-400
