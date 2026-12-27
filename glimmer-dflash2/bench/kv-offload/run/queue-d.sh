#!/usr/bin/env bash
# queue-d.sh: LLAMA_KV_OFFLOAD_LAYERS (the first n of the 13 whole-context layers in system memory, the rest on the
# card): the output with all 13 and with 6 against K/V on the card, one round at 256k with 6 layers, and what a
# server with 524,288 context takes at load.
cd "$(dirname "$0")"
./gpu.sh kve 12 ./kveval.sh prose32k 32768 4 pinned pinned6
for m in pinned pinned6; do cmp ../eval/prose32k/off.kve ../eval/prose32k/$m.kve && echo "$m: the same bytes as K/V on the card"; done
MODE=pinned LAYERS=6 DRAFT=drafter QUIET=1 ./gpu.sh d 12 ./round.sh D-pin6-256k-d 262144 245000
./cmpgreedy.py B-pin-256k-d D-pin6-256k-d
MODE=pinned DRAFT=drafter ./gpu.sh d 3 ./round.sh D-pin-524k-d-load 524288 none
MODE=pinned DRAFT=ngram   ./gpu.sh d 3 ./round.sh D-pin-524k-n-load 524288 none
echo QUEUE-D-DONE
