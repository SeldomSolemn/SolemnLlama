#!/usr/bin/env bash
# gpu.sh <label> <minutes> <command...>: runs a GPU job under the machine's GPU lock, through gpu.sh of
# bench/kv-offload (clear.sh first: it stops base and live servers, then a check of the available RAM).
exec "$(cd "$(dirname "$0")/../../../.." && pwd)/bench/kv-offload/run/gpu.sh" "glimmer-ember-$1" "${@:2}"
