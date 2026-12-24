#!/usr/bin/env bash
# Add the Qwen4 streaming ear to a source tree that ../apply.sh made (upstream at ../BASE plus ../patches).
# Usage: apply.sh <source tree>
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
WT=${1:?usage: apply.sh <source tree made by ../apply.sh>}
for p in "$HERE"/patches/*.patch; do
  git -C "$WT" apply --index "$p" || { echo "FAILED: $(basename "$p") does not apply"; exit 1; }
  echo "applied $(basename "$p")"
done
git -C "$WT" commit -q -m "qwen4-ear: speech for Qwen4-35B-A3B"
echo "the ear is in $WT; build the targets llama-server and llama-ear"
