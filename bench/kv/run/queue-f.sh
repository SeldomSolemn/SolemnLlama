#!/usr/bin/env bash
# queue-f.sh: the largest context with every layer on the GPU, one step below the two of queue-d2 that loaded but
# ran past the card's memory on a full prompt (about 200 tok/s). 24 needles in a document that nearly fills it.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; source "$HERE/cfg.sh"; cd "$KVROOT"
NEEDLE="n88-q4 88000"       R "g90-q4-m0"     q4    90112  none 0 5
NEEDLE="n112-k3v3w 112500"  R "g114-k3v3w-m0" k3v3w 114688 none 0 6
echo "queue-f done"
