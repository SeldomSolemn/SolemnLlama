#!/usr/bin/env bash
# Test server for Muse Glimmer on port 8091 (never 8081). One at a time.
# GLIMMER_DRM: the card sysfs dir for the VRAM figure printed here (default /sys/class/drm/card1); bench.py picks the card itself.
#   BIN=<dir with llama-server> srv.sh start <name> <ctx> [extra llama-server flags...]
#   srv.sh stop
# env: BIN (default ~/.local/opt/glimmer-llama/bin), KV ("q8_0 q8_0"), EFFORT (medium), MODEL
set -u
B=$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd); PORT=8091
MODEL=${MODEL:-${GLIMMER_MODEL:-$HOME/models/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf}}
pids() { for p in $(pgrep -x llama-server || true); do [[ "$(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null)" =~ "--port $PORT " ]] && echo $p; done; return 0; }
case "${1:-}" in
stop)
  ps=$(pids); [ -z "$ps" ] && exit 0; kill $ps 2>/dev/null
  for i in $(seq 1 30); do [ -z "$(pids)" ] && break; sleep 1; done
  [ -n "$(pids)" ] && kill -9 $(pids) 2>/dev/null; exit 0 ;;
start)
  shift; name=$1; ctx=$2; shift 2
  [ -n "$(pgrep -x llama-server || true)" ] && { echo "a llama-server is already running; refusing"; exit 1; }
  BIN=${BIN:-$HOME/.local/opt/glimmer-llama/bin}; read -r KK KVV <<< "${KV:-q8_0 q8_0}"
  t0=$(date +%s.%N)
  nohup env LD_LIBRARY_PATH="$BIN" "$BIN/llama-server" -m "$MODEL" -dev Vulkan0 -ngl 99 -fa on -ctk "$KK" -ctv "$KVV" -c "$ctx" -np 1 \
    --jinja --reasoning-format deepseek --reasoning-effort "${EFFORT:-medium}" --checkpoint-min-step 4096 \
    --temp 1.0 --top-p 0.95 --top-k 64 --host 127.0.0.1 --port $PORT "$@" > "$B/logs/$name.log" 2>&1 &
  pid=$!
  for i in $(seq 1 1200); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null 2>&1 && { t1=$(date +%s.%N); echo "ready in $(awk -v a="$t0" -v b="$t1" 'BEGIN{printf "%.1f", b-a}') s pid $pid vram $(( $(cat ${GLIMMER_DRM:-/sys/class/drm/card1}/device/mem_info_vram_used) / 1048576 )) MiB"; exit 0; }
    kill -0 $pid 2>/dev/null || { echo "SERVER DIED"; tail -n 15 "$B/logs/$name.log" | cut -c1-240; exit 1; }
    sleep 0.25
  done; echo TIMEOUT; exit 1 ;;
*) echo "usage: srv.sh start <name> <ctx> [flags] | stop"; exit 2 ;;
esac
