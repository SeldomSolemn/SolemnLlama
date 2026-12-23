#!/usr/bin/env bash
# round.sh <label> <ctx> <bin> "<server flags>" "<commands run while the server is up>"
# One test-server round: start, run the commands (label and procvram available as $L and pv), stop. Run it through gpu.sh.
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
export L=$1; ctx=$2; export BIN=$3; flags=$4; cmds=$5
idle=$(for i in 1 2 3 4 5 6; do cat $GLIMMER_DRM/device/gpu_busy_percent; sleep 0.3; done | sort -n | sed -n 4p)
echo "== $L  (before: GPU busy ${idle}%, VRAM in use $(( $(cat $GLIMMER_DRM/device/mem_info_vram_used) / 1048576 )) MiB)"
./srv.sh start "$L" "$ctx" -lv 4 $flags || { ./srv.sh stop; exit 1; }
pv() { echo "  [$1] $(./procvram.sh $(pgrep -f -- '--port 8091 ' | head -1))  card $(( $(cat $GLIMMER_DRM/device/mem_info_vram_used) / 1048576 )) MiB"; }
export -f pv 2>/dev/null
pv load
eval "$cmds"
./srv.sh stop
grep -E "statistics" "logs/$L.log" | tail -2 | sed -E 's/.*statistics +//' | cut -c1-330
