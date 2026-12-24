#!/usr/bin/env bash
# gpu.sh <label> <minutes> <command...>
# Runs a GPU job under the machine's GPU lock (bench/speed2/gpu-lock.sh of the patches repository), after checking
# that no other model process is loaded: one model process at a time on this machine.
#   QUIET=1   also wait for a quiet CPU (timed runs). Default: do not wait.
#   SHARED=1  take the lock shared: for short correctness runs that are not timed.
set -u
LOCKSH=$(cd "$(dirname "$0")/../../.." && pwd)/bench/speed2/gpu-lock.sh
label=$1; mins=$2; shift 2

check() {
  local others card used avail
  # by program name, not by command line: a wrapper shell that carries the command in its arguments is not a model program
  others=$(ps -eo pid=,comm=,args= | awk '$2 ~ /^(llama-|test-backend-op|whisper)/' || true)
  if [ -n "$others" ]; then echo "gpu.sh: another model program is running, not starting:"; echo "$others" | cut -c1-200; return 1; fi
  card=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
  used=$(( $(cat "$card/mem_info_vram_used") / 1048576 ))
  if [ "$used" -gt "${GPU_FREE_MAX_MIB:-3000}" ]; then echo "gpu.sh: the card has $used MiB in use, not starting"; return 1; fi
  avail=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  if [ "$avail" -lt "${RAM_FREE_MIN_MIB:-9000}" ]; then echo "gpu.sh: only $avail MiB of RAM are available, not starting"; return 1; fi
  echo "gpu.sh: card $used MiB in use before the start, RAM available $avail MiB"
  return 0
}
export -f check
[ -n "${QUIET:-}" ] || export GPU_LOCK_NO_QUIET=1
# SHARED=1: a short correctness run that is not timed. It takes the lock shared, so it never overlaps a timed run
# of another session, and it may overlap builds.
if [ -n "${SHARED:-}" ]; then
  exec flock -s -w "${GPU_LOCK_WAIT:-7200}" "/run/user/$(id -u)/solemnbox-gpu.lock" bash -c 'check || exit 78; exec "$@"' _ "$@"
fi
exec "$LOCKSH" "kv-$label" "$mins" bash -c 'check || exit 78; exec "$@"' _ "$@"
