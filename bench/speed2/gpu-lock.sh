#!/usr/bin/env bash
# gpu-lock.sh <label> <expected minutes> <command...>
# Runs a command while holding the machine-wide GPU lock, so that two benchmark sessions never use the one GPU
# at the same time. The lock is an flock on a tmpfs file: the kernel drops it when the holder exits.
#   lock:  /run/user/$UID/solemnbox-gpu.lock      owner note (informational): /run/user/$UID/solemnbox-gpu.owner
# After taking the lock it also waits until no other llama process has a model resident in VRAM
# (drm-memory-vram in /proc/<pid>/fdinfo), because a server that sleeps when idle can wake up outside the lock.
set -u
LOCK=/run/user/$(id -u)/solemnbox-gpu.lock; OWNER=${LOCK%.lock}.owner
label=$1; mins=$2; shift 2
WAIT=${GPU_LOCK_WAIT:-7200}          # seconds to wait for the lock
RESIDENT_MAX=${GPU_RESIDENT_MAX:-400} # MiB another llama process may hold before we count the GPU as taken

others_mib() {   # VRAM held by llama-* processes that are not ours (MiB)
  local p t=0 v
  for p in $(pgrep -f 'llama-(server|bench|cli|perplexity)|test-backend-ops' || true); do
    [ "$p" = "$$" ] && continue
    v=$(cat /proc/$p/fdinfo/* 2>/dev/null | awk '/^drm-client-id/ {id=$2} /^drm-memory-vram/ {m[id]=$2} END {s=0; for (i in m) s+=m[i]; print int(s/1024)}')
    t=$(( t + ${v:-0} ))
  done
  echo $t
}

# builds take the same lock in shared mode (flock -s <lock> cmake --build ...): they may overlap each other, never a benchmark
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "gpu-lock: waiting for the lock (holder: $(cat "$OWNER" 2>/dev/null || echo unknown))" >&2
  flock -w "$WAIT" 9 || { echo "gpu-lock: no lock after ${WAIT}s" >&2; exit 75; }
fi
echo "$label pid $$ since $(date +%H:%M:%S) for about $mins min" > "$OWNER"
trap 'rm -f "$OWNER"' EXIT

for i in $(seq 1 90); do   # up to 15 min for a sleeping server to give its VRAM back
  o=$(others_mib); [ "$o" -le "$RESIDENT_MAX" ] && break
  [ "$i" = 1 ] && echo "gpu-lock: another llama process holds $o MiB of VRAM; waiting for it to unload" >&2
  sleep 10
done
o=$(others_mib)
[ "$o" -gt "$RESIDENT_MAX" ] && { echo "gpu-lock: another llama process still holds $o MiB; not running" >&2; exit 76; }

# the machine must be quiet: a compile running beside a benchmark cut decode speed by more than half (base_every_r1)
busy_cores() {   # CPU in use over 2 s, in cores
  local a b; a=($(head -1 /proc/stat)); sleep 2; b=($(head -1 /proc/stat))
  local ia=$(( a[4] + a[5] )) ib=$(( b[4] + b[5] )) ta=0 tb=0 x
  for x in "${a[@]:1:8}"; do ta=$(( ta + x )); done; for x in "${b[@]:1:8}"; do tb=$(( tb + x )); done
  echo $(( ( (tb - ta) - (ib - ia) ) * $(nproc) * 10 / (tb - ta) ))   # tenths of a core
}
if [ -z "${GPU_LOCK_NO_QUIET:-}" ]; then
  for i in $(seq 1 180); do   # up to ~10 min
    c=$(busy_cores); [ "$c" -le "${CPU_BUSY_MAX:-12}" ] && break
    [ "$i" = 1 ] && echo "gpu-lock: $(( c / 10 )).$(( c % 10 )) cores busy; waiting for the machine to go quiet" >&2
    sleep 1
  done
  [ "$c" -gt "${CPU_BUSY_MAX:-12}" ] && { echo "gpu-lock: the machine is still busy ($(( c / 10 )).$(( c % 10 )) cores); not running" >&2; exit 77; }
fi

"$@" 9>&-
