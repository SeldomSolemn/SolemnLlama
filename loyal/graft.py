#!/usr/bin/env python3
"""Add the Qwen3.8-27B MTP block (blk.64.*) to a copy of Loyal 6GB's GGUF.

usage: graft.py LOYAL.gguf MTP.gguf OUT.gguf

LOYAL is Loyal 6GB (TQ1_0 or the TQ2_0 repack). MTP is the file made as in make-mtp.md.
All metadata and tensors of LOYAL are copied unchanged, including the prism.hadamard.* keys;
the blk.64.* tensors of MTP are appended. Needs the gguf package from llama.cpp's gguf-py
(pip install gguf, or PYTHONPATH=<llama.cpp>/gguf-py).
"""
import sys
import gguf

if len(sys.argv) != 4:
    sys.exit(__doc__)
loyal_path, mtp_path, out = sys.argv[1:4]

src = gguf.GGUFReader(loyal_path)
mtp = gguf.GGUFReader(mtp_path)
extra = [t for t in mtp.tensors if t.name.startswith("blk.64.")]
if not extra:
    sys.exit(f"{mtp_path} has no blk.64.* tensors")
if any(t.name.startswith("blk.64.") for t in src.tensors):
    sys.exit(f"{loyal_path} already has blk.64.* tensors")

w = gguf.GGUFWriter(out, arch="qwen35")
for f in src.fields.values():
    if f.name == gguf.Keys.General.ARCHITECTURE or f.name.startswith("GGUF."):
        continue
    vt = f.types[0]
    st = f.types[-1] if vt == gguf.GGUFValueType.ARRAY else None
    w.add_key_value(f.name, f.contents(), vt, sub_type=st)
allt = list(src.tensors) + extra
for t in allt:
    w.add_tensor_info(t.name, t.data.shape, t.data.dtype, t.data.nbytes, t.tensor_type)
w.write_header_to_file()
w.write_kv_data_to_file()
w.write_ti_data_to_file()
for t in allt:
    w.write_tensor_data(t.data, tensor_endianess=src.endianess)
w.close()
print("wrote", out, len(allt), "tensors (+%d MTP)" % len(extra))
