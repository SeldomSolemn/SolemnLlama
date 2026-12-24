#!/usr/bin/env bash
# gateppl.sh <bin dir>...: the repository's perplexity gate (update.sh run_ppl: gate/ppl.txt, 4,096 context, q4_0 cache)
# with each build, to check that q4_0 is untouched by the K/V patches. Run under gpu.sh.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
for bin in "$@"; do
  out=$(LD_LIBRARY_PATH="$bin" "$bin/llama-perplexity" -m "$MODEL" -f "$KVROOT/data/code-gate.txt" -c 4096 -b 512 \
    -dev Vulkan0 -ngl 99 -ot per_layer_token_embd=CPU -fa on -ctk q4_0 -ctv q4_0 --no-warmup 2>&1 | grep -E 'Final estimate|^\[1\]' | tail -2 | tr '\n' ' ')
  echo "$bin: $out" | cut -c1-600
done
