#!/usr/bin/env bash
# sweep.sh <tag> <N list> [VAR=VAL ...]   one vbench run of the dev build with the given environment; appends to logs/sweep.txt
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
tag=$1; ns=$2; shift 2
env "$@" $DEV/vbench $GLIMMER_MODEL $LLAMA_CPP_SRC/src/llama-context.cpp 65536 2048 7 $ns 512 256 2>logs/sweep-$tag.err | grep '^N=' | awk -v t="$tag" '{printf "%s N=%s %s | ", t, $2, $4} END {print ""}' | tee -a logs/sweep.txt
