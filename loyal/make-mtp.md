# Making the MTP draft file from Qwen3.8-27B

Loyal 6GB is built on Qwen3.8-27B. Its GGUF metadata declares one next-token-prediction (MTP) layer
(`qwen35.block_count = 65`, `qwen35.nextn_predict_layers = 1`), but the file has no tensors for it: it stops at
`blk.63`. The MTP block of the base model, `blk.64.*`, can be taken from the base checkpoint and added to Loyal's
file with `graft.py`.

Only the last shard of the base checkpoint is needed. Shard 18 of `Qwen/Qwen3.8-27B` holds `lm_head.weight` and the
15 `mtp.*` tensors, 3.4 GB in all.

    hf download Qwen/Qwen3.8-27B --local-dir qwen38-hf \
      --include "model-00018-of-00018.safetensors" --include "*.json" --include "*.txt" --include "*.jinja"

The converter reads the shard index, which lists all 18 shards, so it would look for the missing ones. Replace the
index with one that lists only the tensors in shard 18:

    cd qwen38-hf
    mv model.safetensors.index.json model.safetensors.index.orig.json
    python3 - <<'PY'
    import json, struct
    with open("model-00018-of-00018.safetensors", "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        names = [k for k in json.loads(f.read(n)) if k != "__metadata__"]
    meta = json.load(open("model.safetensors.index.orig.json")).get("metadata", {})
    json.dump({"metadata": meta, "weight_map": {k: "model-00018-of-00018.safetensors" for k in sorted(names)}},
              open("model.safetensors.index.json", "w"), indent=2)
    print(len(names), "tensors")   # 16
    PY
    cd ..

Then export only the MTP head, in Q8_0, with the converter from the patched llama.cpp tree:

    python3 -m venv venv-convert
    venv-convert/bin/pip install -r llama.cpp/requirements/requirements-convert_hf_to_gguf.txt
    venv-convert/bin/python llama.cpp/convert_hf_to_gguf.py qwen38-hf --mtp --outtype q8_0 \
      --outfile mtp-qwen38-27b-q8_0.gguf

The result is 1.8 GB with 16 tensors: `output.weight` (from `lm_head`) and the 15 `blk.64.*` tensors. `graft.py`
copies only the `blk.64.*` tensors.

The MTP file cannot be used as a separate draft model (`-md`): it has no token embeddings. Grafting it into Loyal's
own file avoids that, and the draft head then shares Loyal's embeddings and output head.

Base model: [Qwen/Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B), Apache-2.0. No weights are in this repo.
