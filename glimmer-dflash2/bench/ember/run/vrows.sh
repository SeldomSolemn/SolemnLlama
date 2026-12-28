#!/usr/bin/env bash
# vrows.sh <label> <ctx> <prefix tokens> <rows,rows,...> [reps]: time of one pass of the main model over N new
# tokens with logits for each (what checking N - 1 drafted nodes costs), with the q3_kv cache, by ../../vbench.cpp.
# Run it under gpu.sh. The lines go to logs/<label>.vrows.txt.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
label=$1; ctx=$2; P=$3; rows=$4; reps=${5:-9}
VBENCH_KV=145 LD_LIBRARY_PATH="$BIN" "$BIN/vbench" "$MODEL" /usr/share/doc/rclone/MANUAL.txt "$ctx" "$P" "$reps" "$rows" 2048 512 2> "$HERE/logs/$label.vrows.err" | tee "$HERE/logs/$label.vrows.txt"
