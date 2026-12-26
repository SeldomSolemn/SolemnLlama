#!/usr/bin/env bash
# gpu.sh <label> <minutes> <command...>
# Runs a GPU job under the machine's GPU lock (bench/speed2/gpu-lock.sh): one model process at a time on this
# machine. With the lock held it runs clear.sh, which stops base and live servers and every other llama-server
# process and waits for a clear card (card-wide VRAM and system-memory figures), and it does not start otherwise.
# GPU_RESIDENT_MAX is raised for gpu-lock.sh's own wait, since clear.sh decides here.
#   QUIET=1   also wait for a quiet CPU (timed runs). Default: do not wait.
#   SHARED=1  take the lock shared: for short correctness runs that are not timed.
set -u
LOCKSH=$(cd "$(dirname "$0")/../../.." && pwd)/bench/speed2/gpu-lock.sh
label=$1; mins=$2; shift 2

check() {
  local avail
  # stop base and live servers and every other llama-server process, then wait for a clear card (clear.sh)
  "$CLEARSH" || return 1
  avail=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  if [ "$avail" -lt "${RAM_FREE_MIN_MIB:-9000}" ]; then echo "gpu.sh: only $avail MiB of RAM are available, not starting"; return 1; fi
  echo "gpu.sh: RAM available $avail MiB"
  return 0
}
export CLEARSH=$(cd "$(dirname "$0")" && pwd)/clear.sh
export -f check
[ -n "${QUIET:-}" ] || export GPU_LOCK_NO_QUIET=1
export GPU_RESIDENT_MAX=${GPU_RESIDENT_MAX:-1000000}
if [ -n "${SHARED:-}" ]; then
  exec flock -s -w "${GPU_LOCK_WAIT:-7200}" "/run/user/$(id -u)/solemnbox-gpu.lock" bash -c 'check || exit 78; exec "$@"' _ "$@"
fi
exec "$LOCKSH" "kvoff-$label" "$mins" bash -c 'check || exit 78; exec "$@"' _ "$@"
