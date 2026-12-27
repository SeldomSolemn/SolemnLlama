#!/usr/bin/env bash
# gpu.sh <label> <minutes> <command...>: runs a GPU job under the machine's GPU lock, through gpu.sh of
# bench/kv-offload (clear.sh first, then a check of the available RAM). QUIET=1 waits for a quiet CPU.
exec "$(cd "$(dirname "$0")/../../../.." && pwd)/bench/kv-offload/run/gpu.sh" "glimmer-$1" "${@:2}"
