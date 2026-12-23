#!/usr/bin/env bash
# close3.sh <step>: the closing comparison for the recorded build (final3 = upstream 1e7cca681 + patches 0001-0006) against the
# installed build (base). Each step takes the GPU lock by itself. Steps: gate kl speed deep full ops
cd "$(dirname "$0")"; OLD=$HOME/.local/opt/qwen-llama/bin; F3=$HOME/src/qwen4-builds/final3; L=./gpu-lock.sh
W=think,chat,code,edit,copy
case ${1:?step} in
gate)
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_final3 $F3 73728 none
  GATE=1 $L qwen4-speed-gate 6 ./round.sh gate_final3bs $F3 73728 none -bs
  python3 qgate.py cmp gate_base gate_final3; python3 qgate.py cmp gate_final gate_final3; python3 qgate.py cmp gate_final3 gate_final3bs ;;
kl) CAND=$F3 TAG=final3 ./kl-chain.sh kl4k; CAND=$F3 TAG=final3 ./kl-chain.sh kl8k ;;
speed) for r in 1 2 3; do
    $L qwen4-speed 6 ./round.sh final3_r$r $F3 73728 $W
    $L qwen4-speed 6 ./round.sh final3bs_r$r $F3 73728 $W -bs
    [ $r = 3 ] || $L qwen4-speed 6 ./round.sh base_fin_r$((r + 5)) $OLD 73728 $W
  done ;;
deep) for s in 1 2; do QBENCH_ARGS="--seeds $s" $L qwen4-speed 5 ./round.sh final3_deep_r$s $F3 73728 deep; done ;;
full) for r in 1 2; do NCMOE=1 QBENCH_ARGS="--seeds 1" $L qwen4-speed 8 ./round.sh final3_full_r$r $F3 131072 think,code,deep100; done ;;
ops) LD_LIBRARY_PATH=$F3 $L qwen4-speed-test 10 $F3/test-backend-ops test -b Vulkan0 > logs/ops_final3.log 2>&1; tail -n 4 logs/ops_final3.log ;;
esac
