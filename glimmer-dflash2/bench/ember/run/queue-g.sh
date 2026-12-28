#!/usr/bin/env bash
# queue-g.sh: the drafter alone, so that every round has 6 rows and the time of a pass compares directly.
#   g-ctx64-*  55,000 tokens in the context, summaries of 600 tokens: does a tree pass cost more at a long context
#   g-long-*   6,000 tokens written in one text: the sliding window and its cache turn over under tree rounds
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
T="--spec-draft-tree 6"; G="--gen 600 --needles 2 --seeds 1,2"
SPEC=dflash2                ./gpu.sh g-ctx64-chain 10 ./ctx.sh ember-g-ctx64-chain 65536 55000 $G
SPEC=dflash2 SRVFLAGS="$T"  ./gpu.sh g-ctx64-tree6 10 ./ctx.sh ember-g-ctx64-tree6 65536 55000 $G
SPEC=dflash2                ./gpu.sh g-long-chain 8 ./longround.sh g-long-chain 65536 6000
SPEC=dflash2 SRVFLAGS="$T"  ./gpu.sh g-long-tree6 8 ./longround.sh g-long-tree6 65536 6000
echo QUEUE-G-DONE
