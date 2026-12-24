#!/usr/bin/env bash
# install-gate.sh <new bin dir> <installed bin dir>
# The checks of update.sh (steps 3 and 4) for a build that is installed by hand: perplexity on gate/ppl.txt with the
# q4_0 cache and with q3_kv, then start / answer / tool call / speed with gate/gate.py on the installed and on the
# new build (the launcher's short-mode flags). Port 8095. Run under gpu.sh. GATE_ONLY=1 skips the perplexity runs.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; LOGS=$HERE/logs; mkdir -p "$LOGS"
NEW=$1; OLD=$2

ppl() {   # <bin dir> <cache type>
  LD_LIBRARY_PATH="$1" "$1/llama-perplexity" -m "$MODEL" -f "$REPO/gate/ppl.txt" -c 4096 -b 512 \
    -dev Vulkan0 -ngl 99 -ot per_layer_token_embd=CPU -fa on -ctk "$2" -ctv "$2" --no-warmup 2>&1 \
    | sed -n 's/.*Final estimate: PPL = \([0-9.]* +\/- [0-9.]*\).*/\1/p' | tail -1
}
gate() {  # <bin dir> <shortlist> <log>
  local pid i json=""
  env LD_LIBRARY_PATH="$1" LLAMA_MTP_SHORTLIST="$2" "$1/llama-server" -m "$MODEL" -dev Vulkan0 \
    -ngl 99 --n-cpu-moe 0 -ot per_layer_token_embd=CPU -fa on -ctk q4_0 -ctv q4_0 -c 32768 -np 1 -b 2048 -ub 512 \
    --spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic --spec-draft-n-ubatch 64 -ctkd q4_0 -ctvd q4_0 \
    --jinja --reasoning-effort xhigh --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 \
    --host 127.0.0.1 --port "$PORT" > "$3" 2>&1 &
  pid=$!
  for i in $(seq 1 150); do
    curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1 && { json=$(python3 -I "$REPO/gate/gate.py" "$PORT" || true); break; }
    kill -0 "$pid" 2>/dev/null || break
    sleep 2
  done
  kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true
  echo "$json"
}

if [ -z "${GATE_ONLY:-}" ]; then
  echo "ppl installed q4_0: $(ppl "$OLD" q4_0)"
  echo "ppl new       q4_0: $(ppl "$NEW" q4_0)"
  echo "ppl new      q3_kv: $(ppl "$NEW" q3_kv)"
fi
echo "gate installed: $(gate "$OLD" "$(dirname "$OLD")/ids-general-50k.bin" "$LOGS/install-gate-old.log")"
echo "gate new:       $(gate "$NEW" "$SHORTLIST" "$LOGS/install-gate-new.log")"
