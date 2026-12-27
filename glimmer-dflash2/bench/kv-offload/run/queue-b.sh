#!/usr/bin/env bash
# queue-b.sh: the matrix. K/V on the card against system memory, with the drafter (d) and with n-gram drafting only (n):
# Stopped by hand after its first round, while the machine was in use: queue-c.sh ran the rest.
# 256k with a 245,000-token document, 128k with 120,000, 64k with 57,000 (the 64k pair with the drafter is queue-a).
cd "$(dirname "$0")"
r() { MODE=$1 DRAFT=$2 QUIET=1 ./gpu.sh b 12 ./round.sh "$3" "$4" "$5"; }
r off    drafter B-off-256k-d 262144 245000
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
echo QUEUE-B-DONE
