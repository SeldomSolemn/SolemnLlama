#!/usr/bin/env bash
# kvset.sh <set> <ctx> <text> <chunks> <reference name> <name:ctk:ctv[:idx]>...
# Runs several kveval.sh configurations of one set in a row (inside one GPU lock hold). Skips runs that already exist.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
set_=$1; ctx=$2; text=$3; chunks=$4; ref=$5; shift 5
for spec in "$@"; do
  IFS=: read -r name ctk ctv idx <<< "$spec"
  [ -s "$KVROOT/eval/$set_/$name.kve" ] && grep -q 'running ppl' "$KVROOT/eval/$set_/$name.log" 2>/dev/null && [ "$(grep -c 'running ppl' "$KVROOT/eval/$set_/$name.log")" -ge "$chunks" ] && { echo "$set_/$name: have it"; continue; }
  r=$ref; [ "$name" = "$ref" ] && r=
  IDX=$idx "$HERE/kveval.sh" "$set_" "$name" "$ctx" "$text" "$chunks" "$ctk" "$ctv" $r
done
