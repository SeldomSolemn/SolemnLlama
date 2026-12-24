# sourced by the scripts here. KVROOT is the folder above this one: it holds run/ (these scripts and their result
# rows), analysis/, and, not in the repository, data/ (mkdata.sh), eval/, dump/ and logs under run/logs.
KVROOT=${KVROOT:-$(cd "$HERE/.." && pwd)}
REPO=$(cd "$KVROOT/../.." && pwd)
# the binaries of a source tree with patches 0001-0011 (apply.sh), built with the examples and tests on
BIN=${BIN:-$KVROOT/llama/build/bin}
MODEL=${MODEL:-$HOME/llm/qwen4-q8ngram/Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-abliterated-00001-of-00002.gguf}
SHORTLIST=$REPO/shortlist/ids-general-50k.bin
PORT=${PORT:-8095}
vram_used() { local card; card=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2); echo $(( $(cat "$card/mem_info_vram_used") / 1048576 )); }
