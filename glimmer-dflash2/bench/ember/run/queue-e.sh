#!/usr/bin/env bash
# queue-e.sh: the tree where the earlier queues did not reach.
#   e-L-*     the launcher's drafting (ngram-mod first, then the drafter): a tree round only when the drafter drafts
#   e-ctx64-* 64K with a document of 55,000 tokens, K/V on the card: the sliding window moves, the cache is full
#   e-off-*   128K with a document of 100,000 tokens, the K/V of the whole-context layers in system memory (patch 0012)
#   e-none-b  plain sampling with the prompt read in the same batches as the drafted runs (same-seed comparison)
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
T="--spec-draft-tree 6"
SPEC=launcher                 ./gpu.sh e-L-chain 8 ./both.sh e-L-chain 65536 --gen 500
SPEC=launcher SRVFLAGS="$T"   ./gpu.sh e-L-tree6 8 ./both.sh e-L-tree6 65536 --gen 500
SPEC=none SRVFLAGS="-b 512 -ub 256" ./gpu.sh e-none-b 8 ./both.sh e-none-b 65536 --gen 500
SPEC=launcher                 ./gpu.sh e-ctx64-chain 10 ./ctx.sh ember-ctx64-chain 65536 55000
SPEC=launcher SRVFLAGS="$T"   ./gpu.sh e-ctx64-tree6 10 ./ctx.sh ember-ctx64-tree6 65536 55000
SPEC=launcher OFFLOAD=1               ./gpu.sh e-off-chain 12 ./ctx.sh ember-off-chain 131072 100000
SPEC=launcher OFFLOAD=1 SRVFLAGS="$T" ./gpu.sh e-off-tree6 12 ./ctx.sh ember-off-tree6 131072 100000
echo QUEUE-E-DONE
