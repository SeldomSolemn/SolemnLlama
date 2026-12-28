#!/usr/bin/env bash
# queue-f.sh: the final build (tree rows share the mask pass over the prefix, cleanup of an unaccepted tree).
# The launcher's drafting with and without the tree: greedy streams twice (the second timed), sampled chat, code;
# then the long-context rounds of queue-e again.
HERE=$(cd "$(dirname "$0")" && pwd); cd "$HERE"
T="--spec-draft-tree 6"
SPEC=launcher LLWARM=1                 ./gpu.sh f-L-chain 8 ./both.sh f-L-chain 65536 --gen 500
SPEC=launcher LLWARM=1 SRVFLAGS="$T"   ./gpu.sh f-L-tree6 8 ./both.sh f-L-tree6 65536 --gen 500
SPEC=launcher                 ./gpu.sh f-ctx64-chain 10 ./ctx.sh ember-f-ctx64-chain 65536 55000
SPEC=launcher SRVFLAGS="$T"   ./gpu.sh f-ctx64-tree6 10 ./ctx.sh ember-f-ctx64-tree6 65536 55000
SPEC=launcher OFFLOAD=1               ./gpu.sh f-off-chain 12 ./ctx.sh ember-f-off-chain 131072 100000
SPEC=launcher OFFLOAD=1 SRVFLAGS="$T" ./gpu.sh f-off-tree6 12 ./ctx.sh ember-f-off-tree6 131072 100000
echo QUEUE-F-DONE
