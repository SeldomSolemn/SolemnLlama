#!/usr/bin/env bash
# launchertest.sh [launcher]: starts the glimmer-stack launcher (default: the copy in this repository) on a test
# port in each mode, with the installed build, and prints what it chose, what the server took and one answer.
# Run it through gpu.sh, which clears the card first. Not timed.
. "$(dirname "$0")/env.sh"
L=${1:-$(dirname "$0")/../../../launcher/glimmer-stack}
export GLIMMER_MODEL=$MODEL GLIMMER_DRAFTER=$DRAFTER GLIMMER_STACK_PORT=8093 GLIMMER_SLEEP_SECONDS=0
card=/sys/class/drm/card1/device
one() {   # one <label> <mode> [VAR=value ...]
  local label=$1 mode=$2; shift 2
  echo "== $label: $* glimmer-stack $mode ($(( ($(cat $card/mem_info_vram_total) - $(cat $card/mem_info_vram_used)) / 1048576 )) MiB of VRAM free)"
  env "$@" "$L" "$mode" 2>&1 | grep -v "^waiting\|^  pid" | sed 's/^/   /'
  local pid; pid=$(pgrep -f "llama-server.*--port 8093" | head -1)
  if [ -n "$pid" ]; then
    echo "   server: $("$(dirname "$0")/../../procvram.sh" "$pid") | $(tr '\0' '\n' < /proc/$pid/environ | grep LLAMA_KV_OFFLOAD || echo 'no LLAMA_KV_OFFLOAD_* set') | $(tr '\0' ' ' < /proc/$pid/cmdline | grep -o -- '--kv-offload-dir [^ ]*' || echo 'no --kv-offload-dir')"
    echo "   answer: $(curl -s -m 120 http://127.0.0.1:8093/v1/chat/completions -H 'Content-Type: application/json' \
      -d '{"messages":[{"role":"user","content":"What is 17 * 23? Reply with the number only."}],"max_tokens":400,"temperature":0,"reasoning_effort":"low"}' \
      | python3 -c 'import json,sys; r=json.load(sys.stdin); print(repr(r["choices"][0]["message"].get("content")), "|", r["timings"]["predicted_per_second"], "tok/s")' 2>&1)"
  fi
  "$L" --stop 2>&1 | sed 's/^/   /'
  sleep 4
}
one 256k-auto --256k
one 128k-auto --128k
one 64k-auto  --64k
one 64k-all   --64k  GLIMMER_KVOFF=1
one 256k-card --256k GLIMMER_KVOFF=0
