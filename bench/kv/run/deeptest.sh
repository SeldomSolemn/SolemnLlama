#!/usr/bin/env bash
# deeptest.sh <label> launcher|q4|q3 [needle target tokens, default 125000]
# How much VRAM a full-mode server (131,072 context, -bs, the launcher's flags) holds from its start to a document
# that nearly fills the context, by its own DRM fdinfo (the desktop's use is not counted), and whether it stays
# healthy (the needle test's first request is the whole document).
#   launcher  start it with the installed qwen-stack --full on the test port 8095 (its own choice of layers)
#   q4        the installed build with q4_0 and the number of layers the launcher's figure for q4_0 (15345) gives
#   q3        the installed build with q3_kv and NCMOE from the environment
# Run under gpu.sh. Writes logs/<label>.trace (seconds, server MiB, card used MiB) and prints the peak.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$HERE/logs; mkdir -p "$OUT"
label=$1; how=$2; target=${3:-125000}
card=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
used() { echo $(( $(cat "$card/mem_info_vram_used") / 1048576 )); }
total=$(( $(cat "$card/mem_info_vram_total") / 1048576 ))
srv_mib() { cat /proc/$1/fdinfo/* 2>/dev/null | awk '/^drm-client-id/ {id=$2} /^drm-memory-vram/ {m[id]=$2} END {s=0; for (i in m) s+=m[i]; print int(s/1024)}'; }
before=$(used); free=$(( total - before ))
echo "== $label ($how): card $total MiB, $before in use, $free free before the start"
case "$how" in
launcher)
  QWEN_STACK_PORT=8095 QWEN_STACK_NO_UI=1 QWEN_SLEEP_SECONDS=0 ~/.local/bin/qwen-stack --full | grep -v 'tuned build: upstream' || true
  stop() { QWEN_STACK_PORT=8095 ~/.local/bin/qwen-stack --stop; } ;;
q4|q3)
  if [ "$how" = q4 ]; then
    SAVE=(0 199 381 599 807 1020 1235 1450 1665 1880 2095); n=0
    while [ $(( free + SAVE[n] )) -lt 15345 ] && [ "$n" -lt 10 ]; do n=$(( n + 1 )); done
    kv=q4_0
  else n=${NCMOE:?}; kv=q3_kv; fi
  echo "$kv, $n expert layers in RAM"
  BIN=$HOME/.local/opt/qwen-llama/bin CTK=$kv CTV=$kv CTKD=$kv CTVD=$kv NCMOE=$n "$HERE/srv.sh" start "$label" 131072 -bs || exit 1
  stop() { "$HERE/srv.sh" stop; } ;;
*) echo "launcher, q4 or q3"; exit 2 ;;
esac
pid=$(for p in $(pgrep -x llama-server); do [[ "$(tr '\0' ' ' < /proc/$p/cmdline)" =~ "--port 8095 " ]] && echo $p; done | head -1)
[ -n "$pid" ] || { echo "no server on 8095"; exit 1; }
echo "flags: $(tr '\0' ' ' < /proc/$pid/cmdline | grep -o -- '--n-cpu-moe [0-9]*\|-ctk [a-z0-9_]*\|-ctkd [a-z0-9_]*\| -bs' | tr '\n' ' ')"
s0=$(srv_mib $pid); echo "server holds $s0 MiB at the start, card free $(( total - $(used) ))"
( while kill -0 "$pid" 2>/dev/null; do echo "$SECONDS $(srv_mib $pid) $(used)"; sleep 0.5; done ) > "$OUT/$label.trace" &
python3 "$HERE/needle.py" "$label" "$target" --port 8095 --out "$OUT/launcher-needle.tsv" 2>&1 | tail -2
stop; wait
awk -v t="$total" -v s0="$s0" 'NF == 3 && $2 > 0 { if ($2 > pk) pk = $2; if (mn == "" || t - $3 < mn) mn = t - $3 }
  END { printf "server peak %d MiB (+%d over the start), lowest card free %d MiB\n", pk, pk - s0, mn }' "$OUT/$label.trace"
