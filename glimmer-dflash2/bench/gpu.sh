#!/usr/bin/env bash
# gpu.sh <expected minutes> <command...>   run one GPU job under the lock shared with the other benchmark session.
# Takes an exclusive flock on /run/user/$UID/solemnbox-gpu.lock, waits until no other llama process has a model
# resident in VRAM, runs the command, waits for our own llama processes to be gone, and releases the lock.
# Prints LIVE-WOKE if the live server on port 8081 held VRAM at any point (the round is then to be repeated).
set -u
LOCK=/run/user/$(id -u)/solemnbox-gpu.lock; OWNER=/run/user/$(id -u)/solemnbox-gpu.owner
mins=$1; shift
procvram() { cat /proc/$1/fdinfo/* 2>/dev/null | awk '/^drm-client-id:/ { id = $2; seen = (id in done); done[id] = 1 } /^drm-memory-vram:/ && !seen { v += $2 } END { printf "%d\n", v / 1024 }'; }
others_resident() {   # MiB of VRAM held by llama processes
  local t=0 p; for p in $(pgrep -f 'llama-(server|bench|perplexity|cli|completion)|test-backend-ops|vbench' || true); do t=$(( t + $(procvram $p) )); done; echo $t; }
exec 9>"$LOCK"
flock -w 14400 9 || { echo "gpu.sh: could not get the GPU lock"; exit 1; }
for i in $(seq 1 720); do [ "$(others_resident)" -lt 300 ] && break; sleep 5; done
[ "$(others_resident)" -lt 300 ] || { echo "gpu.sh: another llama process still holds $(others_resident) MiB of VRAM"; exit 1; }
# pre-flight: wait until the rest of the machine uses less than about one core (a compile would skew the timings)
cpu_busy() { read -r _ u n s i w q sq _ < /proc/stat; local a=$((u+n+s+q+sq)) t=$((u+n+s+i+w+q+sq)); sleep 2; read -r _ u n s i w q sq _ < /proc/stat; echo $(( ( (u+n+s+q+sq) - a ) * 100 * $(nproc) / ( (u+n+s+i+w+q+sq) - t ) )); }
for i in $(seq 1 600); do b=$(cpu_busy); [ "$b" -lt 100 ] && break; sleep 3; done
[ "$b" -lt 100 ] || echo "gpu.sh: CPU still busy (${b}% of one core) after waiting; running anyway, mark this round"
echo "glimmer-speed session pid $$ start $(date +%H:%M:%S) expected ${mins} min: $*" | cut -c1-300 > "$OWNER"
live=$(pgrep -f 'llama-server.*--port 8081 ' | head -1)
( while :; do [ -n "$live" ] && [ "$(procvram $live)" -gt 300 ] && { echo woke > /run/user/$(id -u)/glimmer-live-woke.$$; break; }; sleep 2; done ) & watcher=$!
"$@"; rc=$?
kill $watcher 2>/dev/null; wait $watcher 2>/dev/null
[ -f /run/user/$(id -u)/glimmer-live-woke.$$ ] && { echo "LIVE-WOKE: the server on 8081 loaded its model during this round; repeat it"; rm -f /run/user/$(id -u)/glimmer-live-woke.$$; }
for i in $(seq 1 60); do pgrep -f -- '--port 8091 ' >/dev/null || break; sleep 1; done
: > "$OWNER"
exit $rc
