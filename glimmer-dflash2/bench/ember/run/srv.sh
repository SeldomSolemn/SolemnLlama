#!/usr/bin/env bash
# Test server on port 8091 with the flags of the glimmer-stack launcher (64K mode, K/V on the card). One at a time.
# start first runs clear.sh of bench/kv-offload: it stops base and live servers (8081 included) and every other
# llama-server process, and the start is refused unless the card is clear afterwards.
#   srv.sh start <name> <ctx> [extra llama-server flags...]
#   srv.sh stop | pid
#   env: SPEC   drafting: launcher (ngram-mod,draft-dflash2, the default) | dflash2 (the drafter alone) | none
#        NMAX   --spec-draft-n-max (5)
#        DUMP=1 LLAMA_DFLASH2_DUMP=logs/<name>.lat: the drafter's lattice of every round
#        SDUMP=1 LLAMA_SAMPLER_DUMP=logs/<name>.smp: the distribution every token was drawn from
#        PERF=1 the Vulkan perf logger, every graph
#        ENVS   more VAR=value pairs for the server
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
  KV=${KV:-q3_kv}; envs=(${ENVS:-})
  [ -n "${DUMP:-}" ] && { rm -f "$HERE/logs/$name.lat"; envs+=(LLAMA_DFLASH2_DUMP="$HERE/logs/$name.lat"); }
  [ -n "${SDUMP:-}" ] && { rm -f "$HERE/logs/$name.smp"; envs+=(LLAMA_SAMPLER_DUMP="$HERE/logs/$name.smp"); }
  [ -n "${PERF:-}" ] && envs+=(GGML_VK_PERF_LOGGER=1 GGML_VK_PERF_LOGGER_FREQUENCY=1)
  dr=(-md "$DRAFTER" -ngld 99 --spec-draft-n-max "${NMAX:-5}" -b 512 -ub 256 --spec-draft-n-ubatch 32 -ctkd "$KV" -ctvd "$KV")
  case "${SPEC:-launcher}" in
    launcher) spec=(--spec-type ngram-mod,draft-dflash2 "${dr[@]}") ;;
    dflash2)  spec=(--spec-type draft-dflash2 "${dr[@]}") ;;
    none)     spec=() ;;
    *) echo "unknown SPEC ${SPEC}"; exit 2 ;;
  esac
  nohup env LD_LIBRARY_PATH="$BIN" "${envs[@]}" "$BIN/llama-server" -m "$MODEL" -dev Vulkan0 -ngl 99 -fa on \
    -ctk "$KV" -ctv "$KV" -c "$ctx" -np 1 --jinja --reasoning-format deepseek --reasoning-effort medium --checkpoint-min-step 4096 \
    --temp 1.0 --top-p 0.95 --top-k 64 "${spec[@]}" --host 127.0.0.1 --port $PORT -lv 4 "$@" > "$HERE/logs/$name.log" 2>&1 &
  pid=$!
  for i in $(seq 1 200); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && { echo "ready ${i}x2s pid $pid vram_used $(vram_used) MiB"; exit 0; }
    kill -0 $pid 2>/dev/null || { echo "SERVER DIED"; tail -n 15 "$HERE/logs/$name.log" | cut -c1-220; exit 1; }
    sleep 2
  done; echo TIMEOUT; exit 1 ;;
*) echo "usage: srv.sh start <name> <ctx> [flags] | stop | pid"; exit 2 ;;
esac
