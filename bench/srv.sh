#!/usr/bin/env bash
# Test server on port 8091 (never 8081). One at a time.
#   srv.sh start <name> <ctx> <n-cpu-moe> [extra llama-server flags...]     env: LLAMA_BIN, SPEC, NP
#   srv.sh stop
set -u
B=$HOME/llm/bench; PORT=8091
MODEL=$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf
pids() { for p in $(pgrep -x llama-server || true); do [[ "$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)" =~ "--port $PORT " ]] && echo $p; done; return 0; }
case "${1:-}" in
stop)
  ps=$(pids); [ -z "$ps" ] && exit 0; kill $ps 2>/dev/null
  for i in $(seq 1 30); do [ -z "$(pids)" ] && break; sleep 1; done
  [ -n "$(pids)" ] && kill -9 $(pids) 2>/dev/null; exit 0 ;;
start)
  shift; name=$1; ctx=$2; n=$3; shift 3
  [ -n "$(pgrep -x llama-server || true)" ] && { echo "a llama-server is already running; refusing"; exit 1; }
  BIN=${LLAMA_BIN:-llama-server}
  nohup "$BIN" -m "${MODEL_OVERRIDE:-$MODEL}" -dev "${DEV:-Vulkan0}" -ngl "${NGL:-99}" --n-cpu-moe "$n" -ot per_layer_token_embd=CPU \
    -fa on -ctk q4_0 -ctv q4_0 -c "$ctx" -np "${NP:-1}" --spec-type "${SPEC:-draft-mtp}" --jinja --reasoning-effort xhigh \
    --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --host 127.0.0.1 --port $PORT "$@" > "$B/logs/$name.log" 2>&1 &
  pid=$!
  for i in $(seq 1 120); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && { echo "ready ${i}x2s pid $pid"; exit 0; }
    kill -0 $pid 2>/dev/null || { echo "SERVER DIED"; tail -n 15 "$B/logs/$name.log" | cut -c1-220; exit 1; }
    sleep 2
  done; echo TIMEOUT; exit 1 ;;
*) echo "usage: srv.sh start <name> <ctx> <ncmoe> [flags] | stop"; exit 2 ;;
esac
