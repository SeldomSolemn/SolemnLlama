#!/bin/bash
# One fit check of a voice setup: a server started the way `qwen-stack --everyday` starts it (context 73,728, the
# launcher's rule for the number of expert layers in RAM and its start check), plus the ear.
#
#   voice_fit.sh NAME EAR_MIB [ear flags...]
#
# EAR_MIB: the VRAM the ear takes in this placement, added to what the launcher asks for everyday
#          (2740 all on the GPU, 1210 with --ear-experts-cpu, 0 with --ear-device none).
# Env: EAR (the ear file), KV (q4_0), SLEEP (300: --sleep-idle-seconds), EFFORT (xhigh: --reasoning-effort), FIT_ARGS (arguments for fit_check.py),
#      NCMOE_MIN (start with at least this many layers in RAM), and those of serve_test.sh. Results go to $OUT.
#      For another mode than everyday: CTX and the launcher's REQ512, REQ256 and ROOM of that mode
#      (short: CTX=32768 REQ512=14642 REQ256=14491 ROOM=150).
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=$1; EAR_MIB=$2; shift 2
EAR=${EAR:-/mnt/ssd/llm/qwen4-ear/qwen4-ear-v2-Q4_K-encQ8.gguf}
OUT=${OUT:-.}; export OUT
CARD=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
free=$(( ($(cat "$CARD/mem_info_vram_total") - $(cat "$CARD/mem_info_vram_used")) / 1048576 ))

# the launcher's figures for everyday (launcher/qwen-stack): free VRAM a healthy start needs, and what N layers in RAM save
REQ512=${REQ512:-15039}; REQ256=${REQ256:-14828}; ROOM=${ROOM:-450}; CTX=${CTX:-73728}
SAVE=(0 199 381 599 807 1020 1235 1450 1665 1880 2095 2310 2525 2740 2955 3170 3385)   # beyond 10: 215 MiB a layer
if [ "$free" -ge $(( REQ512 + ROOM + EAR_MIB )) ]; then
  UB=512; B=2048; req=$(( REQ512 + EAR_MIB )); N=0
else
  UB=256; B=512; req=$(( REQ256 + EAR_MIB )); N=0
  while [ $(( free + SAVE[N] )) -lt "$req" ] && [ "$N" -lt 16 ]; do N=$(( N + 1 )); done
fi
[ "$N" -lt "${NCMOE_MIN:-0}" ] && N=$NCMOE_MIN
echo "[$NAME] $free MiB of VRAM free; context $CTX with this ear asks for $req (-ub $UB) -> $N expert layers in RAM"

while :; do
  CTX=$CTX NCMOE=$N BATCH=$B UBATCH=$UB "$HERE/serve_test.sh" "$NAME" --ear "$EAR" "$@" \
    --reasoning-effort "${EFFORT:-xhigh}" -bs --sleep-idle-seconds "${SLEEP:-300}" -- \
    "$HERE/fit_check.py" --json "$OUT/$NAME.json" ${FIT_ARGS:-}
  rc=$?
  [ "$rc" -ne 3 ] && break
  [ "$N" -ge 16 ] && { echo "[$NAME] does not fit even with 16 expert layers in RAM"; break; }
  N=$(( N + 1 )); echo "[$NAME] start check failed: again with $N expert layers in RAM"; sleep 5
done
echo "[$NAME] expert layers in RAM: $N; exit $rc"
exit $rc
