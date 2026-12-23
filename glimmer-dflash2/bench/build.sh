#!/usr/bin/env bash
# build.sh <tree> [targets...]   compile under a SHARED lock, so no benchmark of either session is timed under a compile
t=$(readlink -f "$1"); shift
[ $# -eq 0 ] && set -- llama-server llama-bench llama-perplexity llama-quantize test-backend-ops
exec flock -s -w 14400 /run/user/$(id -u)/solemnbox-gpu.lock nice cmake --build "$t/build" --target "$@"
