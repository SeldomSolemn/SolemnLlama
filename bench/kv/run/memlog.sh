#!/usr/bin/env bash
# memlog.sh <name> <ctx> [flags]: start the server with verbose logging, print the memory lines, stop it.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
name=$1; ctx=$2; shift 2
before=$(vram_used)
"$HERE/srv.sh" start "$name" "$ctx" -lv 4 "$@" || exit 1
after=$(vram_used)
echo "vram: before $before MiB, after load $after MiB, server adds $(( after - before )) MiB"
"$HERE/srv.sh" stop
grep -E 'ggml_vulkan: [0-9]|llama_kv_cache|memory_hybrid|rotation|n_rot|recurrent|sched_reserve|buffer size|compute buffer|memory_breakdown|creating|init:.*size|context:' "$HERE/logs/$name.log" | cut -c1-240
