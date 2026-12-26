#!/usr/bin/env bash
# queue-d.sh: 524,288 context in the pinned mode once more with two expert layers in RAM (with one the card was
# full at the end of the prompt), and the on-card cache without its F16 window, to see whether the missing window
# is all that separates the file mode from it.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
R() {   # R <label> <mode> <ctx> <prompt tokens | none> <minutes> [VAR=value ...]
  local label=$1 mode=$2 ctx=$3 tok=$4 mins=$5 try rc; shift 5
  for try in 1 2 3; do
    QUIET=1 "$HERE/gpu.sh" "$label" "$mins" env MODE=$mode "$@" "$HERE/round.sh" "$label" "$ctx" "$tok" -lv 4 > "$HERE/logs/$label.out" 2>&1; rc=$?
    grep -E "^$label|NOT CLEAR|gpu-lock|WATCHDOG" "$HERE/logs/$label.out" | cut -c1-700
    [ $rc -ne 77 ] && [ $rc -ne 78 ] && ! grep -q WATCHDOG "$HERE/logs/$label.out" && break
    echo "$label: try $try did not run clean (exit $rc), waiting 60 s"; sleep 60
  done
}
R d512-pinned-m2 pinned 524288 500000 12 NCMOE=2
"$HERE/gpu.sh" q32w0 4 env LLAMA_KV_WINDOW=0 "$HERE/kveval.sh" q32w0 32768 2 off 2>&1 | grep -v '^gpu-lock'
cp "$OFFROOT/eval/q32w0/off.kve" "$OFFROOT/eval/q32/off-nowindow.kve"
python3 "$REPO/bench/kv/analysis/kvcmp.py" "$OFFROOT/eval/q32" off | tee "$OFFROOT/results/quality-prose32k.txt"
python3 "$REPO/bench/kv/analysis/kvcmp.py" "$OFFROOT/eval/q32" off-nowindow file | tee -a "$OFFROOT/results/quality-prose32k.txt"
echo "queue-d done $(date '+%F %T')"
