#!/usr/bin/env bash
# Repack Loyal 6GB from TQ1_0 to TQ2_0. Lossless: both formats store the same ternary codes
# (-1, 0, +1) and one scale per block; TQ2_0 uses 2 bits per weight instead of about 1.69, so the
# file grows from 6.16 GB to 7.30 GB. Every non-ternary tensor keeps its type (types.txt).
#
# usage: repack.sh <llama-quantize> <loyal-6gb.gguf> <loyal-6gb-tq2.gguf>
# Needs about 7.4 GB of free disk space. The input file is not modified.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
QUANTIZE=${1:?usage: repack.sh <llama-quantize> <loyal-6gb.gguf> <out.gguf>}
IN=${2:?input loyal-6gb.gguf}
OUT=${3:?output .gguf}
[ -e "$OUT" ] && { echo "$OUT already exists"; exit 1; }
"$QUANTIZE" --allow-requantize --tensor-type-file "$HERE/types.txt" "$IN" "$OUT" TQ2_0
