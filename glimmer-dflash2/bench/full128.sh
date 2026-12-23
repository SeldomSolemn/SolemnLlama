#!/usr/bin/env bash
# full128.sh   128K with the context nearly full (about 125,000 tokens read): VRAM at the peak and writing speed, new build with the drafter, base with n-gram drafting
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
r() { ./gpu.sh 6 ./round.sh "$1" "$2" "$3" "$4" "$5" 2>&1 | grep -v 'ready in' | cut -c1-260; }
C='python3 -u bench.py $L deep125 greedy 2>&1 | cut -c1-215; pv end'
r X1-new-128k-full  131072 $DEV  "$DRAFT" "$C"
r X1-base-128k-full 131072 $BASE "--spec-type ngram-mod" "$C"
