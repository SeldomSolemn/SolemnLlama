# sourced by the scripts here. Not in the repository: logs/ (server logs, lattice dumps, request rows).
EMROOT=${EMROOT:-$(cd "$HERE/.." && pwd)}
REPO=$(cd "$EMROOT/../../.." && pwd)
# llama.cpp b13559 with glimmer-dflash2/patches 0001-0012 and the work of this folder (branch glimmer-ember)
BIN=${BIN:-$HOME/src/kv-port/glimmer-ember/build/bin}
MODEL=${GLIMMER_MODEL:-/mnt/ssd/llm/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf}
DRAFTER=${GLIMMER_DRAFTER:-/mnt/ssd/llm/glimmer-dflash/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf}
PORT=${PORT:-8091}
# frees the card before a start: stops base and live servers and every other llama-server process (bench/kv-offload)
CLEARSH=$REPO/bench/kv-offload/run/clear.sh
GPUSH=$REPO/bench/kv-offload/run/gpu.sh
card_dir() { for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2; }
vram_used() { echo $(( $(cat "$(card_dir)/mem_info_vram_used") / 1048576 )); }
