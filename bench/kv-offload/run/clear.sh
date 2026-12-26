#!/usr/bin/env bash
# clear.sh: free the card before a test server starts. srv.sh start and gpu.sh run it, and refuse to go on if it fails.
#   1. stops what runs a base or live model: duplex.service and its duplex-voice-model-*.scope units, then every
#      other llama-server process (the qwen-stack and glimmer-stack servers, another session's test server)
#   2. waits until every other llama-server process is gone AND the card as a whole is clear:
#      mem_info_vram_used below CLEAR_VRAM_MAX (1500 MiB) and mem_info_gtt_used below CLEAR_GTT_MAX (1000 MiB)
#   3. exit 1 with the reason if that is not so after CLEAR_WAIT (90 s)
# The card-wide figures decide, not the per-process drm-memory-vram of /proc/<pid>/fdinfo: a sleeping base server
# shows a few MiB there and still wakes up next to the test server.
# A llama-server process is one whose executable is a file named llama-server. A zombie has no executable and a
# test double (a script named llama-server) runs an interpreter, so neither counts and neither is signalled.
# What was stopped is appended to logs/stopped.txt (restore.sh starts the units again).
set -u
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
VRAM_MAX=${CLEAR_VRAM_MAX:-1500}; GTT_MAX=${CLEAR_GTT_MAX:-1000}; WAIT=${CLEAR_WAIT:-90}
mkdir -p "$HERE/logs"; LOG=$HERE/logs/stopped.txt

others() {   # other llama-server processes; $CLEAR_KEEP = pid of this session's test server, if one may stay
  local p
  for p in $(pgrep -x llama-server || true); do
    [ "$p" = "${CLEAR_KEEP:-}" ] && continue
    [ "$(basename "$(readlink "/proc/$p/exe" 2>/dev/null)" 2>/dev/null)" = llama-server ] && echo "$p"
  done
  return 0
}
card_max() { local f m=0 v; for f in /sys/class/drm/card*/device/$1; do v=$(( $(cat "$f" 2>/dev/null || echo 0) / 1048576 )); [ "$v" -gt "$m" ] && m=$v; done; echo $m; }

units=$( { systemctl --user list-units --plain --no-legend --state=active 'duplex.service' 'duplex-voice-model-*.scope' 2>/dev/null || true; } | awk '{print $1}')
for u in $units; do
  echo "clear.sh: stopping $u"; echo "$(date '+%F %T') unit $u" >> "$LOG"
  systemctl --user stop "$u" 2>&1 | head -3
done
for p in $(others); do
  cmd=$(tr '\0' ' ' < "/proc/$p/cmdline" 2>/dev/null | cut -c1-400)
  echo "clear.sh: stopping llama-server $p ($(grep -o -- '--port [0-9]*' <<< "$cmd" | head -1), -c $(grep -o -- ' -c [0-9]*' <<< "$cmd" | head -1 | awk '{print $2}'))"
  echo "$(date '+%F %T') pid $p $cmd" >> "$LOG"
  kill "$p" 2>/dev/null
done

for i in $(seq 1 "$WAIT"); do
  o=$(others | tr '\n' ' '); v=$(card_max mem_info_vram_used); g=$(card_max mem_info_gtt_used)
  if [ -z "$o" ] && [ "$v" -lt "$VRAM_MAX" ] && [ "$g" -lt "$GTT_MAX" ]; then
    echo "clear.sh: clear: no other llama-server, card VRAM $v MiB (< $VRAM_MAX), system memory on the card $g MiB (< $GTT_MAX)"; exit 0
  fi
  sleep 1
done
echo "clear.sh: NOT CLEAR after ${WAIT}s: other llama-server pids [${o}], card VRAM $v MiB (limit $VRAM_MAX), system memory on the card $g MiB (limit $GTT_MAX): not starting"
exit 1
