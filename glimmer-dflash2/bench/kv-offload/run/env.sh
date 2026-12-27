# sourced by the scripts here. Not in the repository: logs/ and ../eval/.
OFFROOT=${OFFROOT:-$(cd "$HERE/.." && pwd)}
REPO=$(cd "$OFFROOT/../../.." && pwd)
# the binaries of llama.cpp b13559 with glimmer-dflash2/patches 0001-0012, built with the examples and tests on
BIN=${BIN:-$HOME/src/kv-port/glimmer-kvoff/build/bin}
MODEL=${GLIMMER_MODEL:-/mnt/ssd/llm/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf}
DRAFTER=${GLIMMER_DRAFTER:-/mnt/ssd/llm/glimmer-dflash/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf}
# the document: the rclone manual as Arch Linux installs it, the text of bench/kv-offload
TEXT=${TEXT:-/usr/share/doc/rclone/MANUAL.txt}
PORT=${PORT:-8091}
# the folder --kv-offload-dir is given: on a disk, never in /tmp (RAM on this machine). This build writes nothing to it
KVDIR=${KVDIR:-${XDG_CACHE_HOME:-$HOME/.cache}/glimmer-llama-kv-offload}
# frees the card before a start: stops base and live servers and every other llama-server process (bench/kv-offload)
CLEARSH=$REPO/bench/kv-offload/run/clear.sh
card_dir() { for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2; }
vram_used() { echo $(( $(cat "$(card_dir)/mem_info_vram_used") / 1048576 )); }
gtt_used()  { echo $(( $(cat "$(card_dir)/mem_info_gtt_used") / 1048576 )); }
