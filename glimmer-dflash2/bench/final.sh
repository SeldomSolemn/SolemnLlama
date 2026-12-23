#!/usr/bin/env bash
# final.sh <rep> [64|128|all]   the before/after rounds: same prompts, one GPU hold per round, base and new build alternating.
#   before = the base build with the flags the launcher uses now (64k: drafter; 128k: n-gram drafting only)
#   after  = the new build with the drafter in both modes
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
rep=$1; what=${2:-all}; NGRAM="--spec-type ngram-mod"
CHAT='BENCH_SEEDS=1,2 python3 -u bench.py $L chat1,chat2,chat3,chat4 sample 2>&1 | cut -c1-215; pv end'
W64='python3 -u bench.py $L code1,code2,edit1,edit2,deep58 greedy 2>&1 | cut -c1-215; pv end'
W128='python3 -u bench.py $L code1,code2,edit1,edit2,deep110 greedy 2>&1 | cut -c1-215; pv end'
r() { ./gpu.sh 9 ./round.sh "$1" "$2" "$3" "$4" "$5" 2>&1 | grep -v 'ready in' | cut -c1-260; }
b64c() { r F$rep-base-64k-chat 65536 $BASE "$DRAFT" "$CHAT"; };  n64c() { r F$rep-new-64k-chat 65536 $DEV "$DRAFT" "$CHAT"; }
b64w() { r F$rep-base-64k-work 65536 $BASE "$DRAFT" "$W64"; };   n64w() { r F$rep-new-64k-work 65536 $DEV "$DRAFT" "$W64"; }
b128c() { r F$rep-base-128k-chat 131072 $BASE "$NGRAM" "$CHAT"; }; n128c() { r F$rep-new-128k-chat 131072 $DEV "$DRAFT" "$CHAT"; }
b128w() { r F$rep-base-128k-work 131072 $BASE "$NGRAM" "$W128"; }; n128w() { r F$rep-new-128k-work 131072 $DEV "$DRAFT" "$W128"; }
if [ $((rep % 2)) = 1 ]; then o64="b64c n64c b64w n64w"; o128="b128c n128c b128w n128w"; else o64="n64c b64c n64w b64w"; o128="n128c b128c n128w b128w"; fi
[ $what = 64 ] || [ $what = all ] && for f in $o64; do $f; done
[ $what = 128 ] || [ $what = all ] && for f in $o128; do $f; done
