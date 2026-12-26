# sourced by the scripts here. OFFROOT is the folder above this one: it holds run/ (these scripts and their result
# rows) and, not in the repository, data/ (prose.txt, see README.md) and run/logs.
OFFROOT=${OFFROOT:-$(cd "$HERE/.." && pwd)}
REPO=$(cd "$OFFROOT/../.." && pwd)
# the binaries of a source tree with patches 0001-0012 (apply.sh), built with the examples and tests on
BIN=${BIN:-$REPO/build/llama/build/bin}
MODEL=${MODEL:-$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf}
SHORTLIST=$REPO/shortlist/ids-general-50k.bin
PORT=${PORT:-8099}
# the folder of the K/V file in file mode: on a disk, never in /tmp (RAM on this machine)
KVDIR=${KVDIR:-$REPO/build/kvfile}
card_dir() { for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2; }
vram_used() { echo $(( $(cat "$(card_dir)/mem_info_vram_used") / 1048576 )); }
gtt_used()  { echo $(( $(cat "$(card_dir)/mem_info_gtt_used") / 1048576 )); }
