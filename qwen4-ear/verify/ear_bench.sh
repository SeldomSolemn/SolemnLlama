#!/bin/bash
# VRAM and speed of the ear alone (no Qwen4), for each ear file and placement.
#   ear_bench.sh CLIP.wav FILE.gguf [FILE.gguf ...]
# Env: BUILD (build dir), THREADS (8). Holds the GPU lock of this machine for each run.
set -u
BUILD=${BUILD:-$HOME/src/llama-qwen4-ear-build}; THREADS=${THREADS:-8}
CLIP=$1; shift
LOCK=/run/user/$(id -u)/solemnbox-gpu.lock
CARD=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
. "$(dirname "$0")/gpu_free.sh"
vram() { echo $(( $(cat "$CARD/mem_info_vram_used") / 1048576 )); }
printf "%-28s %-22s %9s %12s %12s %12s %10s\n" file placement "VRAM MiB" "clip ms" "piece mean" "worst piece" "end ms"
for f in "$@"; do
  for mode in "all on the GPU|" "experts in RAM|--ear-experts-cpu" "experts+adapter in RAM|--ear-experts-cpu --ear-adapter-cpu" "all on the CPU|--ear-device none"; do
    name=${mode%%|*}; args=${mode#*|}
    (
      flock -x -w 300 9 || exit 1
      gpu_free || exit 1
      echo "ear_bench $(date +%T)" > "${LOCK%.lock}.owner"
      base=$(vram); tmp=$(mktemp); peakf=$(mktemp)
      ( peak=0; while [ -e "$tmp" ]; do u=$(vram); [ "$u" -gt "$peak" ] && peak=$u; echo "$peak" > "$peakf"; sleep 0.1; done ) &
      out=$(LD_LIBRARY_PATH="$BUILD/bin" "$BUILD/bin/llama-ear" --ear "$f" $args -t "$THREADS" --wav "$CLIP" --repeat 3 --live 320 2>&1)
      rm -f "$tmp"; sleep 0.3
      clip=$(echo "$out" | grep "rows in" | tail -1 | sed -E 's/.* rows in ([0-9.]+) ms.*/\1/')
      live=$(echo "$out" | grep "live in pieces")
      printf "%-28s %-22s %9s %12s %12s %12s %10s\n" "$(basename "$f" .gguf | sed 's/qwen4-ear-v2-//')" "$name" "$(( $(cat "$peakf") - base ))" "$clip" \
        "$(echo "$live" | sed -E 's/.*push mean ([0-9.]+) ms.*/\1/')" "$(echo "$live" | sed -E 's/.*max ([0-9.]+) ms, end.*/\1/')" "$(echo "$live" | sed -E 's/.*end ([0-9.]+) ms.*/\1/')"
      rm -f "$peakf" "${LOCK%.lock}.owner"
    ) 9>"$LOCK"
  done
done
