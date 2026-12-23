#!/usr/bin/env bash
# q2.sh: temperature 0 comparison (lossless.py) and the function checks (check.py: thinking split, tool calls, cache reuse),
# on the base and the new build, with and without drafting. One GPU hold per server.
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
r() { ./gpu.sh 5 ./round.sh "$1" "$2" "$3" "$4" "$5" 2>&1 | grep -v 'ready in' | cut -c1-300; }
r Q-new-draft    65536  $DEV  "$DRAFT" 'python3 -u lossless.py run new-draft 500; python3 -u check.py'
r Q-new-nodraft  65536  $DEV  ""       'python3 -u lossless.py run new-nodraft 500'
r Q-base-draft   65536  $BASE "$DRAFT" 'python3 -u lossless.py run base-draft 500; python3 -u check.py'
r Q-base-nodraft 65536  $BASE ""       'python3 -u lossless.py run base-nodraft 500'
r Q-new-128k     131072 $DEV  "$DRAFT" 'python3 -u check.py'
for p in "base-nodraft new-nodraft" "new-nodraft new-draft" "base-nodraft base-draft" "base-draft new-draft"; do echo "### cmp $p"; python3 lossless.py cmp $p; done
