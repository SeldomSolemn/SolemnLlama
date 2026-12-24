#!/usr/bin/env bash
# mkdata.sh <llama.cpp source tree>: builds the three test texts in ../data.
#   prose.txt      the rclone manual as Arch Linux installs it (rclone 1.76.1, /usr/share/doc/rclone/MANUAL.txt), 3.1 MB
#   code.txt       eleven llama.cpp source files, each under a header line and followed by an empty line, 2.2 MB.
#                  The sets were measured with the files of BASE + patches 0001-0007 (apply.sh, then stop after 0007).
#   code-gate.txt  gate/ppl.txt of this repository
# The checksums of the texts that were used are in data.sha256; another rclone version or source tree gives other
# texts and slightly different numbers.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
SRC=${1:?usage: mkdata.sh <llama.cpp source tree>}
mkdir -p "$KVROOT/data"; cd "$KVROOT/data"
cp /usr/share/doc/rclone/MANUAL.txt prose.txt
cp "$REPO/gate/ppl.txt" code-gate.txt
: > code.txt
for f in src/llama-context.cpp src/llama-kv-cache.cpp src/llama-model.cpp common/arg.cpp ggml/src/ggml.c common/chat.cpp \
         src/llama-vocab.cpp ggml/src/ggml-cpu/ops.cpp tools/server/server-context.cpp src/llama-grammar.cpp \
         common/json-schema-to-grammar.cpp; do
  printf '// ===== %s =====\n' "$f" >> code.txt; cat "$SRC/$f" >> code.txt; echo >> code.txt
done
sha256sum -c "$HERE/data.sha256" || echo "the texts differ from the ones that were measured"
