#!/usr/bin/env bash
# queue-c.sh: the rest of the matrix of queue-b.sh, which was stopped after its first round (B-off-256k-d) while
# the machine was in use. K/V on the card against system memory, with the drafter (d) and with n-gram drafting only (n).
cd "$(dirname "$0")"
r() { MODE=$1 DRAFT=$2 QUIET=1 ./gpu.sh c 12 ./round.sh "$3" "$4" "$5"; }
r pinned drafter B-pin-256k-d 262144 245000
r off    drafter B-off-128k-d 131072 120000
r pinned drafter B-pin-128k-d 131072 120000
r off    ngram   B-off-256k-n 262144 245000
r pinned ngram   B-pin-256k-n 262144 245000
r off    ngram   B-off-128k-n 131072 120000
r pinned ngram   B-pin-128k-n 131072 120000
r off    ngram   B-off-64k-n  65536  57000
r pinned ngram   B-pin-64k-n  65536  57000
for p in 256k-d 128k-d 256k-n 128k-n 64k-n; do ./cmpgreedy.py B-off-$p B-pin-$p; done
echo QUEUE-C-DONE
