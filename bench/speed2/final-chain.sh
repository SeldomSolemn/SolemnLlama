#!/usr/bin/env bash
# final-chain.sh: the closing comparison of the live build (base) and the candidate. Each step takes the GPU lock by itself.
# final = upstream 1e7cca681 + patches 0001-0004 (decode read-ahead); final2 = final + patch 0005 (prompt read-ahead), the build that is recorded.
cd "$(dirname "$0")"; OLD=$HOME/.local/opt/qwen-llama/bin; FIN=$HOME/src/qwen4-builds/final; FIN2=$HOME/src/qwen4-builds/final2; L=./gpu-lock.sh
M=$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf
W=think,chat,code,edit,copy
ppl() { # ppl <label> <bin dir>
  LD_LIBRARY_PATH=$2 $L qwen4-speed-ppl 4 "$2/llama-perplexity" -m "$M" -f ../../gate/ppl.txt -c 4096 -b 512 -ctk q4_0 -ctv q4_0 \
    -dev Vulkan0 -ngl 99 --n-cpu-moe 0 -ot per_layer_token_embd=CPU -fa on > logs/ppl_$1.log 2>&1
  echo "ppl $1: $(grep -a 'Final estimate' logs/ppl_$1.log | tail -1)"
}
case ${1:-all} in
speed) for r in 1 2 3; do
    $L qwen4-speed 6 ./round.sh base_fin_r$r $OLD 73728 $W
    $L qwen4-speed 6 ./round.sh final_r$r $FIN 73728 $W
  done ;;
deep) for r in 1 2; do
    QBENCH_ARGS="--seeds $r" $L qwen4-speed 5 ./round.sh base_deep_r$r $OLD 73728 deep
    QBENCH_ARGS="--seeds $r" $L qwen4-speed 5 ./round.sh final2_deep_r$r $FIN2 73728 deep
  done ;;
gate)
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_base $OLD 73728 none
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_final $FIN2 73728 none
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_base2 $OLD 73728 none
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_final2 $FIN2 73728 none
  python3 qgate.py cmp gate_base gate_final; python3 qgate.py cmp gate_base gate_base2; python3 qgate.py cmp gate_final gate_final2 ;;
ppl) ppl base $OLD; ppl final $FIN2 ;;
ops) LD_LIBRARY_PATH=$FIN2 $L qwen4-speed-test 10 $FIN2/test-backend-ops test -b Vulkan0 > logs/ops_final.log 2>&1; tail -n 4 logs/ops_final.log ;;
speed2) for r in 1 2; do   # the recorded build and the backend-verification variant, interleaved
    $L qwen4-speed 6 ./round.sh final2_r$r $FIN2 73728 $W
    $L qwen4-speed 6 ./round.sh pfbs_r$((r + 2)) $HOME/src/qwen4-builds/pf_bs 73728 $W -bs
    $L qwen4-speed 6 ./round.sh base_fin_r$((r + 3)) $OLD 73728 $W
  done ;;
full)   # the 131,072-token mode. With this desktop's 1,146 MiB in use it does not fit with every expert layer on the card, so one is kept in RAM, as the launcher would
  NCMOE=1 QBENCH_ARGS="--seeds 1" $L qwen4-speed 8 ./round.sh base_full_r1 $OLD 131072 think,code,deep100
  NCMOE=1 QBENCH_ARGS="--seeds 1" $L qwen4-speed 8 ./round.sh final2_full_r1 $FIN2 131072 think,code,deep100 ;;
all) for s in speed gate ppl deep ops; do "$0" $s; done ;;
esac
