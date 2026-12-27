#!/usr/bin/env bash
# queue-e.sh: past 256k. One round with 524,288 tokens of context and a document of 500,000, K/V in system memory,
# with the drafter; without the drafter if that one runs over the card (the watchdog of round.sh stops it then).
cd "$(dirname "$0")"
MODE=pinned DRAFT=drafter QUIET=1 ./gpu.sh e 12 ./round.sh E-pin-524k-d 524288 500000
if ! grep -q "^E-pin-524k-d	" rounds.tsv; then
  MODE=pinned DRAFT=ngram QUIET=1 ./gpu.sh e 12 ./round.sh E-pin-524k-n 524288 500000
fi
echo QUEUE-E-DONE
