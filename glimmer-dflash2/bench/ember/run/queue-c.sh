#!/usr/bin/env bash
# queue-c.sh: the speculative tree (--spec-draft-tree) against the chain and against no drafting, 64K, K/V on the card.
# Each round: greedy streams for the exactness check (lossless.py), then the timed chat and code requests (collect.py).
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
SPEC=none                                         ./gpu.sh c-none   8 ./both.sh c-none   65536 --gen 300
SPEC=dflash2 NMAX=5                               ./gpu.sh c-chain5 8 ./both.sh c-chain5 65536 --gen 500
SPEC=dflash2 NMAX=5 SRVFLAGS="--spec-draft-tree 6" ./gpu.sh c-tree6  8 ./both.sh c-tree6  65536 --gen 500
SPEC=dflash2 NMAX=5 SRVFLAGS="--spec-draft-tree 5" ./gpu.sh c-tree5  8 ./both.sh c-tree5  65536 --gen 500
SPEC=dflash2 NMAX=5 SRVFLAGS="--spec-draft-tree 4" ./gpu.sh c-tree4  8 ./both.sh c-tree4  65536 --gen 500
