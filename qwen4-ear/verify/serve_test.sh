#!/bin/bash
# Start a test llama-server on 127.0.0.1 (never the live one), run a command against it, stop it, and report the VRAM.
#
#   serve_test.sh NAME [--ear FILE [--ear-experts-cpu] ...] -- COMMAND [ARGS...]
#
# Everything before "--" goes to llama-server. COMMAND gets the base URL in $EAR_URL.
# Env: BUILD (build dir), MODEL, CTX (16384), NCMOE (0), PORT (8097), SPEC (1: draft-mtp,ngram-mod as the launcher has it),
#      KV (q4_0: the K/V cache type of the model and of the draft head, e.g. q3_kv on a build with patches 0007-0011),
#      BATCH (512), UBATCH (256),
#      SHORTLIST (the MTP shortlist file), OUT (folder for the log, default: the current one)
# The run holds the GPU lock of this machine (flock) for its whole time, and it does not start while another llama
# program runs or the card is in use (gpu_free.sh).
set -u
NAME=$1; shift
SERVER_ARGS=()
while [ $# -gt 0 ] && [ "$1" != "--" ]; do SERVER_ARGS+=("$1"); shift; done
shift || true

BUILD=${BUILD:-$HOME/src/llama-qwen4-ear-build}
MODEL=${MODEL:-$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf}
CTX=${CTX:-16384}; NCMOE=${NCMOE:-0}; PORT=${PORT:-8097}; OUT=${OUT:-.}; KV=${KV:-q4_0}
SHORTLIST=${SHORTLIST:-$HOME/.local/opt/qwen-llama/ids-general-50k.bin}
LOCK=/run/user/$(id -u)/solemnbox-gpu.lock
CARD=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
vram() { echo $(( $(cat "$CARD/mem_info_vram_used") / 1048576 )); }

SPEC_ARGS=()
[ "${SPEC:-1}" = 1 ] && SPEC_ARGS=(--spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic --spec-draft-n-ubatch 64 -ctkd "$KV" -ctvd "$KV")

exec 9>"$LOCK"
flock -x -w 300 9 || { echo "the GPU lock is busy"; exit 1; }
. "$(dirname "$0")/gpu_free.sh"
gpu_free || exit 1
echo "$NAME $(date +%T) qwen4-ear server test" > "${LOCK%.lock}.owner"

if ss -tln 2>/dev/null | grep -q ":$PORT "; then echo "port $PORT is in use"; rm -f "${LOCK%.lock}.owner"; exit 1; fi

base=$(vram)
LOG="$OUT/$NAME.server.log"
LD_LIBRARY_PATH="$BUILD/bin" LLAMA_MTP_SHORTLIST="$SHORTLIST" \
  "$BUILD/bin/llama-server" -m "$MODEL" -dev Vulkan0 -ngl 99 --n-cpu-moe "$NCMOE" -ot per_layer_token_embd=CPU \
  -fa on -ctk "$KV" -ctv "$KV" -c "$CTX" -np 1 -b "${BATCH:-512}" -ub "${UBATCH:-256}" "${SPEC_ARGS[@]}" --jinja \
  --checkpoint-min-step ${CKPT_STEP:-4096} --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 \
  --host 127.0.0.1 --port "$PORT" "${SERVER_ARGS[@]}" > "$LOG" 2>&1 &
pid=$!
trap 'kill $pid 2>/dev/null; wait $pid 2>/dev/null; rm -f "${LOCK%.lock}.owner"' EXIT

peak=$base
( while kill -0 $pid 2>/dev/null; do u=$(vram); echo "$u"; sleep 0.25; done ) > "$OUT/$NAME.vram.txt" &
sampler=$!

t0=$(date +%s)
until curl -s -o /dev/null -m 2 "http://127.0.0.1:$PORT/health" && [ "$(curl -s -m 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/health")" = 200 ]; do
  kill -0 $pid 2>/dev/null || { echo "the server exited, see $LOG"; tail -5 "$LOG"; exit 1; }
  [ $(( $(date +%s) - t0 )) -gt 420 ] && { echo "the server did not become ready"; exit 1; }
  sleep 1
done
ready=$(vram)
echo "[$NAME] ready after $(( $(date +%s) - t0 )) s; VRAM in use: $base MiB before, $ready MiB ready (+$(( ready - base )))"

EAR_URL="http://127.0.0.1:$PORT" "$@"
rc=$?

kill $pid 2>/dev/null; wait $pid 2>/dev/null; kill $sampler 2>/dev/null
peak=$(sort -n "$OUT/$NAME.vram.txt" | tail -1)
echo "[$NAME] VRAM peak $peak MiB (+$(( peak - base )) over the $base MiB in use before); command exit $rc"
exit $rc
