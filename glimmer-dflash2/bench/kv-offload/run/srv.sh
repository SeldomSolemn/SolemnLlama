#!/usr/bin/env bash
# Test server on port 8091 with the flags of the glimmer-stack launcher. One at a time.
# start first runs clear.sh of bench/kv-offload: it stops base and live servers (8081 included) and every other
# llama-server process, and the start is refused unless the card is clear afterwards.
#   srv.sh start <name> <ctx> [extra llama-server flags...]
#   srv.sh stop | pid
#   env: MODE   off     K/V on the card (no flag)
#               pinned  --kv-offload-dir, LLAMA_KV_OFFLOAD_PINNED=1: the K/V of the 13 whole-context layers in system
#                       memory that the card reads in place (patch 0012)
#               auto    --kv-offload-dir without the variable, as the launcher runs it (system memory when the RAM holds it)
#        DRAFT  drafter (DFlash2 and n-gram drafting, the default) | ngram | none
#        LAYERS (LLAMA_KV_OFFLOAD_LAYERS: the first n of the 13 layers in system memory, default all)
#        KV (q3_kv), WIN (LLAMA_KV_WINDOW)
set -u
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
pids() { for p in $(pgrep -x llama-server || true); do [[ "$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)" =~ "--port $PORT " ]] && echo $p; done; return 0; }
case "${1:-}" in
stop)
  ps=$(pids); [ -z "$ps" ] && exit 0; kill $ps 2>/dev/null
  for i in $(seq 1 30); do [ -z "$(pids)" ] && break; sleep 1; done
  [ -n "$(pids)" ] && kill -9 $(pids) 2>/dev/null; exit 0 ;;
pid) pids ;;
start)
  shift; name=$1; ctx=$2; shift 2
  [ -n "$(pids)" ] && { echo "a test server is already running on $PORT; refusing"; exit 1; }
  "$CLEARSH" || { echo "the card is not clear; refusing to start the test server"; exit 1; }
  KV=${KV:-q3_kv}
  off=(); envs=()
  case "${MODE:-off}" in
    off) ;;
    pinned) mkdir -p "$KVDIR"; off=(--kv-offload-dir "$KVDIR"); envs=(LLAMA_KV_OFFLOAD_PINNED=1) ;;
    auto)   mkdir -p "$KVDIR"; off=(--kv-offload-dir "$KVDIR") ;;
    *) echo "unknown MODE ${MODE}"; exit 2 ;;
  esac
  [ -n "${WIN:-}" ] && envs+=(LLAMA_KV_WINDOW="$WIN")
  [ -n "${LAYERS:-}" ] && envs+=(LLAMA_KV_OFFLOAD_LAYERS="$LAYERS")
  case "${DRAFT:-drafter}" in
    drafter) spec=(--spec-type ngram-mod,draft-dflash2 -md "$DRAFTER" -ngld 99 --spec-draft-n-max 5 -b 512 -ub 256 --spec-draft-n-ubatch 32 -ctkd "$KV" -ctvd "$KV") ;;
    ngram)   spec=(--spec-type ngram-mod) ;;
    none)    spec=() ;;
    *) echo "unknown DRAFT ${DRAFT}"; exit 2 ;;
  esac
  nohup env -u LLAMA_KV_OFFLOAD_PINNED -u LLAMA_KV_OFFLOAD_LAYERS LD_LIBRARY_PATH="$BIN" "${envs[@]}" "$BIN/llama-server" -m "$MODEL" -dev Vulkan0 -ngl 99 -fa on \
    -ctk "$KV" -ctv "$KV" -c "$ctx" -np 1 --jinja --reasoning-format deepseek --reasoning-effort medium --checkpoint-min-step 4096 \
    --temp 1.0 --top-p 0.95 --top-k 64 "${spec[@]}" "${off[@]}" --host 127.0.0.1 --port $PORT -lv 4 "$@" > "$HERE/logs/$name.log" 2>&1 &
  pid=$!
  for i in $(seq 1 200); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && { echo "ready ${i}x2s pid $pid vram_used $(vram_used) MiB"; exit 0; }
    kill -0 $pid 2>/dev/null || { echo "SERVER DIED"; tail -n 15 "$HERE/logs/$name.log" | cut -c1-220; exit 1; }
    sleep 2
  done; echo TIMEOUT; exit 1 ;;
*) echo "usage: srv.sh start <name> <ctx> [flags] | stop | pid"; exit 2 ;;
esac
