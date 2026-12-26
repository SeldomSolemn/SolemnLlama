#!/usr/bin/env bash
# Test server on port 8099 with the flags of the qwen-stack launcher (-bs included). One at a time.
# start first runs clear.sh: it stops base and live servers (8081 included) and every other llama-server process,
# and the start is refused unless the card is clear afterwards.
#   srv.sh start <name> <ctx> [extra llama-server flags...]
#   srv.sh stop
#   env: MODE   off     K/V on the card (the build without the flag)
#               file    --kv-offload-dir, K/V in the mapped file, rows gathered by the CPU (upstream #34174)
#               pinned  --kv-offload-dir, K/V in system memory that the card reads in place (patch 0012)
#        CTK, CTV, CTKD, CTVD (default q3_kv), UB (256), BATCH (512), NCMOE (0), IDX (LLAMA_IDX_CACHE_TYPE), WIN (LLAMA_KV_WINDOW)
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
  # stop base and live servers and wait for a clear card; no launch otherwise
  "$HERE/clear.sh" || { echo "the card is not clear; refusing to start the test server"; exit 1; }
  CTK=${CTK:-q3_kv}; CTV=${CTV:-q3_kv}
  off=(); envs=()
  case "${MODE:-off}" in
    off) ;;
    file)   mkdir -p "$KVDIR"; off=(--kv-offload-dir "$KVDIR"); envs=(LLAMA_KV_OFFLOAD_PINNED=0) ;;
    pinned) mkdir -p "$KVDIR"; off=(--kv-offload-dir "$KVDIR"); envs=(LLAMA_KV_OFFLOAD_PINNED=1) ;;
    *) echo "unknown MODE ${MODE}"; exit 2 ;;
  esac
  [ -n "${IDX:-}" ] && envs+=(LLAMA_IDX_CACHE_TYPE="$IDX")
  [ -n "${WIN:-}" ] && envs+=(LLAMA_KV_WINDOW="$WIN")
  read -r -a spec <<< "${SPEC---spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic --spec-draft-n-ubatch 64 -ctkd ${CTKD:-q3_kv} -ctvd ${CTVD:-q3_kv}}"
  nohup env LD_LIBRARY_PATH="$BIN" LLAMA_MTP_SHORTLIST="$SHORTLIST" "${envs[@]}" "$BIN/llama-server" -m "$MODEL" -dev Vulkan0 -ngl 99 \
    --n-cpu-moe "${NCMOE:-0}" -ot per_layer_token_embd=CPU -fa on -ctk "$CTK" -ctv "$CTV" -c "$ctx" -np 1 -b "${BATCH:-512}" -ub "${UB:-256}" \
    "${spec[@]}" --jinja --checkpoint-min-step 4096 --reasoning-effort xhigh \
    --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 -bs "${off[@]}" --host 127.0.0.1 --port $PORT "$@" > "$HERE/logs/$name.log" 2>&1 &
  pid=$!
  for i in $(seq 1 200); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && { echo "ready ${i}x2s pid $pid vram_used $(vram_used) MiB"; exit 0; }
    kill -0 $pid 2>/dev/null || { echo "SERVER DIED"; tail -n 15 "$HERE/logs/$name.log" | cut -c1-220; exit 1; }
    sleep 2
  done; echo TIMEOUT; exit 1 ;;
*) echo "usage: srv.sh start <name> <ctx> [flags] | stop | pid"; exit 2 ;;
esac
