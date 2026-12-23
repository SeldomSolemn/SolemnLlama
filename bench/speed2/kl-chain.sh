#!/usr/bin/env bash
# kl-chain.sh <step>: paired per-token comparison of the installed build (base) and the candidate with llama-perplexity's
# KL mode, plus the rounds that test backend sampling (-bs). Each step takes the GPU lock by itself.
#   kl4k    gate/ppl.txt at -c 4096: base saves its logits, the candidate is compared with them
#   kl8k    the same at -c 8192 on 4 chunks of llama.cpp source (llama-context.cpp + llama-graph.cpp of the installed tree).
#           At -c 32768 llama-perplexity ran out of memory on this 24 GB machine (logs/kl32k_base.log).
# env: CAND=<bin dir of the candidate, default the final2 snapshot>, TAG=<name of the candidate in the log names, default final>
#   nopf    the quality gates on the candidate with the read-ahead off (LLAMA_PREFETCH_TOKENS=0), compared with it on
#   bs      two more speed rounds of the candidate with and without -bs, then the quality gates with -bs
# The logits files are 5-10 GB each and are deleted after use (KLDIR, default ~/src/qwen4-builds/kl).
cd "$(dirname "$0")"; OLD=$HOME/.local/opt/qwen-llama/bin; FIN2=${CAND:-$HOME/src/qwen4-builds/final2}; T=${TAG:-final}; L=./gpu-lock.sh
M=$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf
K=${KLDIR:-$HOME/src/qwen4-builds/kl}; mkdir -p "$K"; W=think,chat,code,edit,copy
pp() { # pp <log name> <bin dir> <ctx> <args...>
  local name=$1 bin=$2 ctx=$3; shift 3
  LD_LIBRARY_PATH=$bin $L qwen4-speed-kl 6 "$bin/llama-perplexity" -m "$M" -c "$ctx" -b 512 -ctk q4_0 -ctv q4_0 \
    -dev Vulkan0 -ngl 99 --n-cpu-moe 0 -ot per_layer_token_embd=CPU -fa on "$@" > logs/$name.log 2>&1
  echo "== $name"; grep -aE 'Final estimate|Mean PPL|Mean ln\(PPL|Mean KLD|Maximum KLD|99\.9%|Median  *KLD|RMS|Same top p|Mean Δp' logs/$name.log | tail -n 14
}
case ${1:?step} in
kl4k)
  pp kl4k_base  $OLD  4096 -f ../../gate/ppl.txt --kl-divergence-base "$K/ppl4k.logits"
  pp kl4k_$T $FIN2 4096 --kl-divergence --kl-divergence-base "$K/ppl4k.logits"
  rm -f "$K/ppl4k.logits" ;;
kl8k)
  cat $HOME/src/llama-final/src/llama-context.cpp $HOME/src/llama-final/src/llama-graph.cpp > "$K/code.txt"
  pp kl8k_base  $OLD  8192 -f "$K/code.txt" --chunks 4 --kl-divergence-base "$K/code8k.logits"
  pp kl8k_$T $FIN2 8192 --kl-divergence --kl-divergence-base "$K/code8k.logits"
  rm -f "$K/code8k.logits" ;;
nopf)
  LLAMA_PREFETCH_TOKENS=0 GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_final_nopf $FIN2 73728 none
  python3 qgate.py cmp gate_final gate_final_nopf ;;
bs)
  for r in 2 3; do
    $L qwen4-speed 6 ./round.sh final2_r$((r + 1)) $FIN2 73728 $W
    $L qwen4-speed 6 ./round.sh bsup_r$r $FIN2 73728 $W -bs
  done
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_bs $FIN2 73728 none -bs
  python3 qgate.py cmp gate_final gate_bs ;;
esac
