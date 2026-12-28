#!/usr/bin/env bash
# launchertest.sh [launcher]: starts the glimmer-stack launcher (default: the copy in this repository) on a test
# port in each mode with the installed builds, and prints what it chose, the tree flag the server got, what the
# server took and one answer. After launchertest.sh of bench/kv-offload. Run it through gpu.sh. Not timed.
HERE=$(cd "$(dirname "$0")" && pwd); . "$HERE/env.sh"
L=${1:-$HERE/../../../launcher/glimmer-stack}
export GLIMMER_MODEL=$MODEL GLIMMER_DRAFTER=$DRAFTER GLIMMER_STACK_PORT=8093 GLIMMER_SLEEP_SECONDS=0
one() {   # one <label> <mode> [VAR=value ...]
  local label=$1 mode=$2; shift 2
  echo "== $label: $* glimmer-stack $mode ($(( $(cat "$(card_dir)/mem_info_vram_total") / 1048576 - $(vram_used) )) MiB of VRAM free)"
  env "$@" "$L" "$mode" 2>&1 | grep -v "^waiting\|^  pid" | sed 's/^/   /'
  local pid; pid=$(pgrep -f "llama-server.*--port 8093" | head -1)
  if [ -n "$pid" ]; then
    echo "   server: $(readlink -f /proc/$pid/exe | sed "s|$HOME|~|") | $("$HERE/../../procvram.sh" "$pid") | tree flag: $(tr '\0' ' ' < /proc/$pid/cmdline | grep -o -- '--spec-draft-tree [0-9]*' || echo none) | $(tr '\0' ' ' < /proc/$pid/cmdline | grep -o -- '--kv-offload-dir' || echo 'K/V on the card')"
    for q in "What is 17 * 23? Reply with the number only." "Name the three primary colours of light, one per line."; do
      echo "   answer: $(curl -s -m 180 http://127.0.0.1:8093/v1/chat/completions -H 'Content-Type: application/json' \
        -d "{\"messages\":[{\"role\":\"user\",\"content\":\"$q\"}],\"max_tokens\":400,\"temperature\":0,\"reasoning_effort\":\"low\"}" \
        | python3 -c 'import json,sys; r=json.load(sys.stdin); t=r["timings"]; print(repr(r["choices"][0]["message"].get("content")), "|", round(t["predicted_per_second"], 1), "tok/s, drafted", t.get("draft_n", 0), "kept", t.get("draft_n_accepted", 0))' 2>&1)"
    done
  fi
  "$L" --stop 2>&1 | sed 's/^/   /'
  sleep 4
}
one 64k        --64k
one 128k       --128k
one 256k       --256k
one 64k-chain  --64k  GLIMMER_TREE=0
one 64k-tree4  --64k  GLIMMER_TREE=4
one 64k-kvoff  --64k  GLIMMER_BUILD=kvoff
one 64k-ngram  --64k  GLIMMER_DRAFT=ngram
