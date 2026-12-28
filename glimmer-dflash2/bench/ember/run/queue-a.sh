#!/usr/bin/env bash
# queue-a.sh: the measurements of step 1. Each line is one hold of the GPU lock.
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
./gpu.sh vrows 6 ./vrows.sh a-vrows-2k 65536 2048 1,2,3,4,5,6,7,8,9,10,12,16
SPEC=dflash2 NMAX=5  DUMP=1 ./gpu.sh lat5  8 ./round.sh a-lat5  65536 --gen 500
SPEC=dflash2 NMAX=15 DUMP=1 ./gpu.sh lat15 10 ./round.sh a-lat15 65536 --gen 500
SPEC=dflash2 NMAX=7  DUMP=1 ./gpu.sh lat7  8 ./round.sh a-lat7  65536 --gen 500
SPEC=dflash2 NMAX=5  PERF=1 ./gpu.sh perf5  4 ./round.sh a-perf5  65536 --gen 160 --only code
SPEC=dflash2 NMAX=15 PERF=1 ./gpu.sh perf15 4 ./round.sh a-perf15 65536 --gen 160 --only code
./gpu.sh vrows32k 8 ./vrows.sh a-vrows-32k 65536 32768 1,2,4,6,8,12,16 7
