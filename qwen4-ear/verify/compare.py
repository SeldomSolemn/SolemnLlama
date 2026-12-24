#!/usr/bin/env python3
"""Compare `llama-ear --dump DIR` output with the PyTorch reference tensors of the ear.

    compare.py DUMP_DIR [DUMP_DIR ...] [--ref DIR] [--ref32 DIR]

--ref    the BF16 reference (default: ~/src/qwen4-ear/reference), as run_reference.py writes it
--ref32  the same harness run in FP32 (see reference_fp32.sh); used as the ground truth when it is there, because the
         BF16 run itself is only about 0.999 close to it

Needs numpy and safetensors (the venv of the reference harness has both).
"""
import argparse
import json
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file

STAGES = (("mel", None), ("encoder_rows", 2048), ("ear_states", 2048), ("adapter_rows", 8192))


def cos(a, b):
    a = a.astype(np.float64).ravel()
    b = b.astype(np.float64).ravel()
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-30))


def row_cos_min(a, b):
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    return float(((a * b).sum(1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1) + 1e-30)).min())


def line(a, b):
    d = np.abs(a.astype(np.float64) - b.astype(np.float64))
    out = f"cos {cos(a, b):.6f}"
    if a.ndim == 2 and a.shape[1] > 256:
        out += f"  worst row {row_cos_min(a, b):.6f}"
    return out + f"  max|d| {d.max():.5f}  mean|d| {d.mean():.6f}  ({100 * d.mean() / (np.abs(b).mean() + 1e-30):.2f}% of mean|ref|)"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dumps", nargs="+", type=Path)
    ap.add_argument("--ref", type=Path, default=Path.home() / "src/qwen4-ear/reference")
    ap.add_argument("--ref32", type=Path, default=Path.home() / "src/qwen4-ear/reference-fp32")
    args = ap.parse_args()

    for ref_path in sorted(args.ref.glob("clip*_ref.safetensors")):
        name = ref_path.name.replace("_ref.safetensors", "")
        ref = load_file(str(ref_path))
        ref32 = load_file(str(args.ref32 / ref_path.name)) if (args.ref32 / ref_path.name).exists() else None
        print(f"== {name}")
        for key, width in STAGES:
            print(f"  {key}")
            if ref32 is not None:
                print(f"    {'BF16 reference':24s} vs FP32  {line(ref[key], ref32[key])}")
            for d in args.dumps:
                if not (d / f"{name}.json").exists():
                    continue
                meta = json.loads((d / f"{name}.json").read_text())
                ours = np.fromfile(d / f"{name}.{key}.bin", np.float32)
                ours = ours.reshape(128, meta["n_frames"]) if width is None else ours.reshape(-1, width)
                if ours.shape != ref[key].shape:
                    print(f"    {d.name:24s} SHAPE {ours.shape}, reference {ref[key].shape}")
                    continue
                if ref32 is not None:
                    print(f"    {d.name:24s} vs FP32  {line(ours, ref32[key])}")
                print(f"    {d.name:24s} vs BF16  {line(ours, ref[key])}")


if __name__ == "__main__":
    main()
