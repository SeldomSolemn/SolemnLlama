#!/bin/bash
# Run the PyTorch reference harness of the ear (run_reference.py) in FP32 instead of BF16, on the CPU.
# The released harness runs the encoder and the thinker layers in BF16, which is itself only about 0.999 close to FP32;
# a port in FP32/F16 is judged better against this run.
#   reference_fp32.sh [EAR_PROJECT_DIR]     default: ~/src/qwen4-ear, output: EAR_PROJECT_DIR/reference-fp32
set -euo pipefail
DIR=${1:-$HOME/src/qwen4-ear}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
sed -e "s|^OUT_DIR = .*|OUT_DIR = Path(\"$DIR/reference-fp32\")|" -e 's/torch\.bfloat16/torch.float32/g' "$DIR/run_reference.py" > "$TMP/run_reference_fp32.py"
grep -q 'reference-fp32' "$TMP/run_reference_fp32.py" || { echo "run_reference.py has no OUT_DIR line"; exit 1; }
cd "$DIR" && exec "$DIR/.venv/bin/python" "$TMP/run_reference_fp32.py"
