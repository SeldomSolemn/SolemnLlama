#!/usr/bin/env bash
# Build llama-server (Vulkan) from a patched tree and install it where the launcher expects it.
# -DLLAMA_USE_PREBUILT_UI=OFF: no web-UI download at build time, so the build needs no network.
# Usage: build.sh [source tree, default ~/src/llama-final] [install dir, default ~/.local/opt/qwen-llama]
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${1:-$HOME/src/llama-final}; OUT=${2:-$HOME/.local/opt/qwen-llama}
for p in $(pgrep -x llama-server || true); do
  [ "$(readlink "/proc/$p/exe" 2>/dev/null)" = "$OUT/bin/llama-server" ] && { echo "a llama-server from $OUT is running: stop it first"; exit 1; }
done
cmake -S "$SRC" -B "$SRC/build" -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release \
  -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_USE_PREBUILT_UI=OFF
cmake --build "$SRC/build" -j "$(nproc)" --target llama-server llama-perplexity
mkdir -p "$OUT/bin"
cp -a "$SRC/build/bin/llama-server" "$SRC"/build/bin/*.so* "$OUT/bin/"
cp -a "$HERE/shortlist/ids-general-50k.bin" "$HERE/shortlist/coverage.txt" "$OUT/"
git -C "$SRC" log --oneline -1 > "$OUT/SOURCE.txt"; echo "base $(cat "$HERE/BASE")" >> "$OUT/SOURCE.txt"
echo "installed to $OUT (run with LD_LIBRARY_PATH=$OUT/bin)"
