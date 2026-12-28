#!/usr/bin/env bash
# queue-b.sh: sampled chat, for the question whether rejection sampling keeps more drafted tokens than matching.
#   b-smp    greedy drafts checked by matching (as the launcher runs), with the lattices and the sampler's distributions
#   b-prob1  --spec-draft-sampling probabilistic: chain rejection sampling, q = softmax(score / temperature)
#   b-prob2  the same with q = softmax(score / (2 * temperature)) (LLAMA_DFLASH2_QTEMP=2, beta 0.5)
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
SPEC=dflash2 NMAX=5 DUMP=1 SDUMP=1 ./gpu.sh smp 6 ./round.sh b-smp 65536 --gen 500 --only chat
SPEC=dflash2 NMAX=5 SRVFLAGS="--spec-draft-sampling probabilistic" ./gpu.sh prob1 6 ./round.sh b-prob1 65536 --gen 500 --only chat
SPEC=dflash2 NMAX=5 ENVS="LLAMA_DFLASH2_QTEMP=2" SRVFLAGS="--spec-draft-sampling probabilistic" ./gpu.sh prob2 6 ./round.sh b-prob2 65536 --gen 500 --only chat
SPEC=dflash2 NMAX=5 ENVS="LLAMA_DFLASH2_QTEMP=1.5" SRVFLAGS="--spec-draft-sampling probabilistic" ./gpu.sh prob15 6 ./round.sh b-prob15 65536 --gen 500 --only chat
