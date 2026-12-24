#!/usr/bin/env bash
# launcher-test.sh <label> <mode> [workloads] [needle target tokens]
# Starts the installed launcher (~/.local/bin/qwen-stack) in <mode> on the test port 8095 (QWEN_STACK_PORT, no
# OpenCode, no idle sleep), runs qbench workloads and optionally the needle test against it, records the VRAM and
# stops it again. Run under gpu.sh. QWEN_CPU_LAYERS is passed through. Rows go to logs/launcher-*.tsv.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/logs; mkdir -p "$OUT"
label=$1; mode=$2; work=${3:-}; needle=${4:-}
export QWEN_STACK_PORT=8095 QWEN_STACK_NO_UI=1 QWEN_SLEEP_SECONDS=0
card=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
used() { echo $(( $(cat "$card/mem_info_vram_used") / 1048576 )); }
total=$(( $(cat "$card/mem_info_vram_total") / 1048576 ))
before=$(used)
echo "== $label: qwen-stack --$mode (card $total MiB, $before in use before the start, QWEN_CPU_LAYERS=${QWEN_CPU_LAYERS:-unset})"
~/.local/bin/qwen-stack "--$mode" || { echo "launcher failed"; ~/.local/bin/qwen-stack --stop; exit 1; }
after=$(used)
echo "vram: server adds $(( after - before )) MiB after the start check, $(( total - after )) MiB free"
pid=$(for p in $(pgrep -x llama-server); do [[ "$(tr '\0' ' ' < /proc/$p/cmdline)" =~ "--port 8095 " ]] && echo $p; done | head -1)
tr '\0' ' ' < /proc/$pid/cmdline | sed 's/^/cmdline: /'; echo
# lowest free VRAM while the workloads run
( min=999999; while kill -0 "$pid" 2>/dev/null; do f=$(( total - $(used) )); [ "$f" -lt "$min" ] && { min=$f; echo "$min" > "$OUT/$label.minfree"; }; sleep 0.5; done ) &
if [ -n "$work" ]; then python3 "$HERE/qbench.py" "$label" "$work" --port 8095 --out "$OUT/launcher-speed.tsv" 2>&1 | tail -12; fi
if [ -n "$needle" ]; then python3 "$HERE/needle.py" "$label" "$needle" --port 8095 --out "$OUT/launcher-needle.tsv" 2>&1 | tail -4; fi
echo "vram: lowest free during the run $(cat "$OUT/$label.minfree" 2>/dev/null) MiB, now $(( total - $(used) )) MiB free"
~/.local/bin/qwen-stack --stop
wait
