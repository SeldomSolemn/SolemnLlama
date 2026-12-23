#!/usr/bin/env bash
# Test server on port 8097 with the flags of the qwen-stack launcher. Never touches 8081. One at a time.
#   qsrv.sh start <name> <bin dir> <ctx> [extra llama-server flags...]     env: SPEC, UB, BATCH, NCMOE, SHORTLIST, MODEL
#   qsrv.sh stop
# <bin dir> holds llama-server and its libraries (the installed build: ~/.local/opt/qwen-llama/bin).
set -u
HERE=$(cd "$(dirname "$0")" && pwd); PORT=${QPORT:-8097}; mkdir -p "$HERE/logs"
MODEL=${MODEL:-$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf}
SHORTLIST=${SHORTLIST-$HERE/../../shortlist/ids-general-50k.bin}
pids() { for p in $(pgrep -x llama-server || true); do [[ "$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)" =~ "--port $PORT " ]] && echo $p; done; return 0; }
case "${1:-}" in
stop)
  ps=$(pids); [ -z "$ps" ] && exit 0; kill $ps 2>/dev/null
  for i in $(seq 1 30); do [ -z "$(pids)" ] && break; sleep 1; done
  [ -n "$(pids)" ] && kill -9 $(pids) 2>/dev/null; exit 0 ;;
start)
  shift; name=$1; BIN=$2; ctx=$3; shift 3
  [ -n "$(pids)" ] && { echo "a test server is already running on $PORT; refusing"; exit 1; }
  read -r -a spec <<< "${SPEC---spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic --spec-draft-n-ubatch 64 -ctkd q4_0 -ctvd q4_0}"
  nohup env LD_LIBRARY_PATH="$BIN" ${SHORTLIST:+LLAMA_MTP_SHORTLIST="$SHORTLIST"} "$BIN/llama-server" -m "$MODEL" -dev Vulkan0 -ngl 99 \
    --n-cpu-moe "${NCMOE:-0}" -ot per_layer_token_embd=CPU -fa on -ctk q4_0 -ctv q4_0 -c "$ctx" -np 1 -b "${BATCH:-512}" -ub "${UB:-256}" \
    "${spec[@]}" --jinja --checkpoint-min-step 4096 --reasoning-effort xhigh \
    --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --host 127.0.0.1 --port $PORT "$@" > "$HERE/logs/$name.log" 2>&1 &
  pid=$!
  for i in $(seq 1 150); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && { echo "ready ${i}x2s pid $pid"; exit 0; }
    kill -0 $pid 2>/dev/null || { echo "SERVER DIED"; tail -n 15 "$HERE/logs/$name.log" | cut -c1-220; exit 1; }
    sleep 2
  done; echo TIMEOUT; exit 1 ;;
*) echo "usage: qsrv.sh start <name> <bin dir> <ctx> [flags] | stop"; exit 2 ;;
esac
