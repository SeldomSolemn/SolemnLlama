#!/usr/bin/env python3
"""Write the probe of the pause detector as raw float32, for `llama-ear --probe FILE`.

    probe.py OUT.bin [REFERENCE_DIR]

The expected score is in REFERENCE_DIR/summary.json (0.9732319116592407 for the released probe).
"""
import sys
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file

ref = Path(sys.argv[2]) if len(sys.argv) > 2 else Path.home() / "src/qwen4-ear/reference"
load_file(str(ref / "turn_head_probe.safetensors"))["probe_hidden_8192"].astype(np.float32).tofile(sys.argv[1])
