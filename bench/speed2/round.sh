#!/usr/bin/env bash
# round.sh <label> <bin dir> <ctx> <workloads> [extra llama-server flags...]   env: as qsrv.sh, QBENCH_ARGS, GATE, GATE_ARGS; workloads 'none' skips the speed run
# One round: start the test server, run the workloads, stop the server. Run it under gpu-lock.sh.
HERE=$(cd "$(dirname "$0")" && pwd); mkdir -p "$HERE/logs"; label=$1; bin=$2; ctx=$3; wl=$4; shift 4
V=$(ls /sys/class/drm/card[0-9]/device/mem_info_vram_used | head -1); pre=$(( $(cat $V)/1048576 ))
# start cold: drop the n-gram table (the model's second file) from the page cache, as it is for text not produced before. EVICT=0 skips it.
M=${MODEL:-$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf}
[ "${EVICT:-1}" = 1 ] && python3 "$HERE/tools/evict.py" "${M/00001-of-00002/00002-of-00002}"
if "$HERE/qsrv.sh" start "$label" "$bin" "$ctx" "$@" > "$HERE/logs/$label.start" 2>&1; then
  echo "$(printf '%-26s' "$label") loaded: VRAM in use before start $pre MiB, after load $(( $(cat $V)/1048576 )) MiB"
  [ "$wl" = none ] || python3 "$HERE/qbench.py" "$label" "$wl" ${QBENCH_ARGS:-}
  [ -n "${GATE:-}" ] && python3 "$HERE/qgate.py" run "$label" ${GATE_ARGS:-}   # GATE=1 also runs the quality gates (qgate.py)
else echo "$(printf '%-26s' "$label") START FAILED: $(tail -n 3 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-200)"; fi
"$HERE/qsrv.sh" stop; sleep 2
