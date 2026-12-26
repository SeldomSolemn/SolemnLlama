#!/usr/bin/env bash
# tbo.sh: test-backend-ops, Vulkan against the CPU implementation, on the operations a K/V cache goes through
# (the set of bench/kv). It runs on the card's own memory: a check that patch 0012 left that path as it was.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
"$HERE/gpu.sh" tbo 10 env LD_LIBRARY_PATH="$BIN" "$BIN/test-backend-ops" -b Vulkan0 -o FLASH_ATTN_EXT,LIGHTNING_INDEXER,SET_ROWS,GET_ROWS,CPY > "$HERE/logs/tbo.log" 2>&1
echo "test-backend-ops exit $?: OK $(grep -c 'OK' "$HERE/logs/tbo.log"), FAIL $(grep -c 'FAIL' "$HERE/logs/tbo.log"), not supported $(grep -c 'not supported' "$HERE/logs/tbo.log")"
tail -n 3 "$HERE/logs/tbo.log" | cut -c1-160
