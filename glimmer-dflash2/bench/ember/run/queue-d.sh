#!/usr/bin/env bash
# queue-d.sh: as queue-c.sh after the tree got a fixed number of sequences (graph reuse), chain rounds before and after
# the tree rounds so that a drift of the desktop's load shows.
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
SPEC=dflash2 NMAX=5                                ./gpu.sh d-chain5a 8 ./both.sh d-chain5a 65536 --gen 500
SPEC=dflash2 NMAX=5 SRVFLAGS="--spec-draft-tree 6" ./gpu.sh d-tree6   8 ./both.sh d-tree6   65536 --gen 500
SPEC=dflash2 NMAX=5 SRVFLAGS="--spec-draft-tree 5" ./gpu.sh d-tree5   8 ./both.sh d-tree5   65536 --gen 500
SPEC=dflash2 NMAX=5                                ./gpu.sh d-chain5b 8 ./both.sh d-chain5b 65536 --gen 500
SPEC=dflash2 NMAX=7 SRVFLAGS="--spec-draft-tree 8" ./gpu.sh d-tree8   8 ./both.sh d-tree8   65536 --gen 500
