#!/usr/bin/env bash
# Create a source tree for the tuned build: upstream llama.cpp at the commit in BASE, plus patches/ in order.
# Usage: apply.sh <path to a llama.cpp clone> [new worktree dir, default ~/src/llama-final]
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
CLONE=${1:?usage: apply.sh <llama.cpp clone> [worktree dir]}
WT=${2:-$HOME/src/llama-final}
BASE=$(cat "$HERE/BASE")
[ -e "$WT" ] && { echo "$WT already exists: remove it (git worktree remove) or name another directory"; exit 1; }
git -C "$CLONE" cat-file -e "$BASE^{commit}" 2>/dev/null || git -C "$CLONE" fetch origin
git -C "$CLONE" worktree add --detach "$WT" "$BASE"
for p in "$HERE"/patches/*.patch; do
  git -C "$WT" apply --index "$p" || { echo "FAILED: $(basename "$p") does not apply on $BASE"; exit 1; }
  echo "applied $(basename "$p")"
done
git -C "$WT" commit -q -m "tuned build: $(git -C "$WT" rev-parse --short "$BASE") + qwen-llama-patches"
echo "source tree ready in $WT; build it with: $HERE/build.sh $WT"
