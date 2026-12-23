#!/usr/bin/env bash
# q1.sh: quality checks aimed at the changed kernels (3 to 8 columns). Run it through gpu.sh.
#   1. logits of the same tokens from the base and the new build, for 1 to 8 columns, after 2,048 and after 300 tokens of context
#   2. perplexity of the same text, read 256 (unchanged path), 6, 4 and 8 tokens at a time, both builds
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
TXT=$LLAMA_CPP_SRC/src/llama-context.cpp; NS=1,2,3,4,5,6,7,8; mkdir -p logs/logits
if [ "${1:-all}" = logits ] || [ "${1:-all}" = all ]; then
  for P in 2048 300; do
    for b in base dev; do
      bin=$BASE; [ $b = dev ] && bin=$DEV
      VBENCH_DUMP=logs/logits/$b-P$P $bin/vbench $GLIMMER_MODEL $TXT 65536 $P 1 $NS 512 256 2>/dev/null | grep '^N=' | awk -v b=$b -v p=$P '{printf "%s P=%s N=%s %s ms hash %s\n", b, p, $2, $4, $NF}' > logs/logits/$b-P$P.txt
    done
    echo "## logits, new build against base, $P tokens of context"; python3 logitcmp.py logs/logits/base-P$P logs/logits/dev-P$P 202048 $NS
  done
fi
if [ "${1:-all}" = ppl ] || [ "${1:-all}" = all ]; then
  for nb in ${PPL_B:-256 6 4 8}; do
    for b in base dev; do
      bin=$BASE; [ $b = dev ] && bin=$DEV
      LD_LIBRARY_PATH=$bin $bin/llama-perplexity -m $GLIMMER_MODEL -f gate/ppl.txt -c 256 -b $nb --chunks 64 -dev Vulkan0 -ngl 99 -fa on -ctk q8_0 -ctv q8_0 > logs/ppl-$b-b$nb.txt 2>&1
      echo "perplexity $b  -b $nb: $(grep -E 'Final estimate' logs/ppl-$b-b$nb.txt | tail -1)"
    done
  done
fi
