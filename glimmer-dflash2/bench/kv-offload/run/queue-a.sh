#!/usr/bin/env bash
# queue-a.sh: the first pair, 64k with the drafter and a 57,000-token document: K/V on the card against system memory
cd "$(dirname "$0")"
MODE=off    DRAFT=drafter QUIET=1 ./gpu.sh a 8 ./round.sh A-off-64k-d 65536 57000
MODE=pinned DRAFT=drafter QUIET=1 ./gpu.sh a 8 ./round.sh A-pin-64k-d 65536 57000
./cmpgreedy.py A-off-64k-d A-pin-64k-d
echo QUEUE-A-DONE
