# Loyal 6GB: faster decode on one RX 9070 XT

Speed work on [Loyal 6GB](https://huggingface.co/LoyalAI/loyal-6gb), a 27B ternary model built on Qwen3.8-27B, served
by llama.cpp's Vulkan backend on one Radeon RX 9070 XT 16 GB. Three changes, all measured on 2026-12-16:

1. **Lossless TQ1_0 to TQ2_0 repack** of the weights.
2. **An integer-dot matrix-vector kernel for TQ2_0** in the Vulkan backend (`patches/`).
3. **The MTP prediction head of the base model, grafted back in**, for speculative decoding.

Decode speed on app-shaped requests at temperature 1.0 (chat / coding, tok/s):

| Setup | Chat | Coding |
|---|---:|---:|
| Start: TQ1_0 file, LoyalAI's build | about 39 | about 39 |
| TQ2_0 repack, old kernel | 55.1 | 58.5 |
| New kernel, no drafting | 58.6 | 58.5 |
| New kernel, grafted MTP head, 2 draft tokens | 76.1 | 86.9 |
| Same, live check after switching over | 78.4 | 97.3 |
| Same, temperature 0.6 | 80.7 | 98.4 |
| Speed build: patches 0003-0006, 65k shortlist, probabilistic drafts (in use) | 82.5 | 87.2 |

Every row and the setups that were tried and dropped are in `bench/results.md`.

## Speed build (patches 0003-0006)

Four more patches on top of 0001 and 0002, measured on 2026-12-16. Together with the 65k shortlist they make
decode about 6.7% faster:

- `0003`: fuses the sign multiply into the Hadamard transform (one dispatch instead of three).
- `0004`: adds single-batch, 2-column and output-head matrix-vector cases to the `test-backend-ops` perf tests.
- `0005`: the MTP draft head computes logits for a token shortlist only (`LLAMA_MTP_SHORTLIST`), as patches
  0004/0005 of the Qwen4 build do. The main model still verifies every token against its full vocabulary.
- `0006`: grows the Vulkan submissions of a graph instead of stopping after three doublings, and skips an extra
  submission for graphs below 300 nodes.

The shortlist is [`../shortlist/ids-general-65k.bin`](../shortlist/ids-general-65k.bin): 64,901 sorted int32 token
ids, `ids-32k.bin` plus every ASCII token with an id below 60,000. The launcher also turns on probabilistic draft
sampling (`--spec-draft-sampling probabilistic`), which measured about 6% faster than greedy drafts on this model.

Measured against the previous build (patches 0001 and 0002, full draft head, same flags otherwise): 10 prompts
(6 chat, 2 coding, 2 edit) x 2 seeds x 320 tokens, temperature 1.0, 131,072 context, 20 paired requests.

| Build | Chat | Coding | Edit | All |
|---|---:|---:|---:|---:|
| Previous: patches 0001-0002, full draft head | 77.5 | 79.9 | 88.2 | 79.9 |
| Speed build: patches 0001-0006, 65k shortlist | 82.5 | 87.2 | 92.6 | 85.2 |

Paired over the 20 requests: +6.7% (+/- 2.1%, 95%), faster in 19 of 20 (chat +6.5%, coding +9.2%, edit +4.9%).
At temperature 0 the warm-up output was identical to the previous build, and in a separate greedy run all 12
outputs were identical. Perplexity was unchanged (6.9569). The draft acceptance was about the same (0.542 before,
0.540 after).

This is one model on one card. Nothing here was tested on other hardware.

## Why

- **Repack.** TQ1_0 and TQ2_0 both store ternary weights (-1, 0, +1) with one scale per block, so repacking changes
  no weight. TQ2_0 uses 2 bits per weight instead of about 1.69, and the file grows from 6.16 GB to 7.30 GB, but the
  Vulkan TQ2_0 kernels are faster: decode went from about 38 to about 55 tok/s on the same build.
- **Kernel.** Without this patch, Vulkan computes TQ2_0 matrix-vector products with a float kernel that dequantizes
  the weights. The patch adds TQ2_0 to the integer-dot path (MMVQ) that other quantized types already use: the
  activations are quantized to q8_1 and the products are integer dot products. Time for one pass fell from 26.8 to
  20.1 ms for 1 token, 66.7 to 32.7 ms for 4 tokens and 107.9 to 44.3 ms for 8 tokens. The multi-token passes matter
  for speculative decoding, which checks several tokens at once.
- **MTP head.** Loyal's GGUF declares an MTP layer but ships without its tensors. The MTP block of the base
  Qwen3.8-27B is small (15 tensors, Q8_0) and can draft for Loyal. As a separate draft file it failed to start,
  because that file has no token embeddings; grafted into Loyal's own file it works, and it is lossless: at
  temperature 0 the output with drafting matched the output without it on all three test prompts.

## Contents

| File | What it is |
|---|---|
| `patches/0001-vulkan-tq2-0-integer-dot-mmvq.patch` | The kernel: three edits in the Vulkan backend. |
| `patches/0002-vulkan-tq2-0-dedicated-matvec-kernel.patch` | A dedicated TQ2_0 mat-vec shader on top of 0001: each weight byte read once; 3-token verify step 28.6 -> 24.2 ms. |
| `patches/0003-vulkan-hadamard-sign-fusion.patch` | Speed build: fuses the sign multiply into the Hadamard transform. |
| `patches/0004-tests-matvec-perf-cases.patch` | Speed build: more matrix-vector perf cases in `test-backend-ops`. |
| `patches/0005-qwen35-mtp-shortlist-head.patch` | Speed build: the MTP draft head scores a token shortlist only (`LLAMA_MTP_SHORTLIST`). |
| `patches/0006-vulkan-grow-graph-submissions.patch` | Speed build: larger Vulkan submissions per graph. |
| `../shortlist/ids-general-65k.bin` | The 65k shortlist the speed build's draft head proposes from. |
| `repack.sh`, `types.txt` | The TQ1_0 to TQ2_0 repack and the per-tensor type list it uses. |
| `make-mtp.md` | How the MTP block is exported from shard 18 of the base Qwen3.8-27B. |
| `graft.py` | Adds the MTP block to a copy of Loyal's GGUF. |
| `launcher/loyal-stack` | Starts the server with the grafted file and MTP drafting, on 127.0.0.1. |
| `bench/results.md`, `bench/kernel-steps.csv` | All measured rows, and the kernel timings. |
| `bench/appbench.py` | The app-shaped benchmark. |

## Reproduce

Base: upstream [llama.cpp](https://github.com/ggml-org/llama.cpp) at `1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c`, plus
LoyalAI's patch `runtime/llama-cpp-explicit-post.patch` from the
[LoyalAI/loyal-6gb](https://huggingface.co/LoyalAI/loyal-6gb) model repository (sha256
`ca5c760cb0879a83279f9d0675892b1b8b9e0f7b62a736bb960a87f8784c39b6`). That patch is not copied here; get it from there.
The kernel patches apply on top of both, and the speed build adds patches 0003-0006 on top of those.

    git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
    git checkout 1f1e6cb26a478c772d8d1c1d456f62ecd1a3be6c
    git apply /path/to/loyal-6gb/runtime/llama-cpp-explicit-post.patch
    git apply /path/to/SolemnLlama/loyal/patches/0001-vulkan-tq2-0-integer-dot-mmvq.patch
    git apply /path/to/SolemnLlama/loyal/patches/0002-vulkan-tq2-0-dedicated-matvec-kernel.patch
    git apply /path/to/SolemnLlama/loyal/patches/0003-vulkan-hadamard-sign-fusion.patch
    git apply /path/to/SolemnLlama/loyal/patches/0004-tests-matvec-perf-cases.patch
    git apply /path/to/SolemnLlama/loyal/patches/0005-qwen35-mtp-shortlist-head.patch
    git apply /path/to/SolemnLlama/loyal/patches/0006-vulkan-grow-graph-submissions.patch
    cmake -B build -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release -DLLAMA_USE_PREBUILT_UI=OFF
    cmake --build build -j "$(nproc)" --target llama-server llama-bench llama-quantize llama-perplexity test-backend-ops

Model: download `loyal-6gb.gguf` from LoyalAI/loyal-6gb (Apache-2.0).

    ../loyal/repack.sh build/bin/llama-quantize loyal-6gb/loyal-6gb.gguf loyal-6gb-tq2.gguf

Then make the MTP file as described in `make-mtp.md` and graft it:

    PYTHONPATH=gguf-py python3 ../loyal/graft.py loyal-6gb-tq2.gguf mtp-qwen38-27b-q8_0.gguf loyal-6gb-tq2-mtpgraft.gguf

The grafted file is 7.76 GB: 851 tensors from Loyal plus 15 MTP tensors.

Run it:

    LOYAL_BIN=$PWD/build/bin LOYAL_MODEL=$PWD/loyal-6gb-tq2-mtpgraft.gguf ../loyal/launcher/loyal-stack

Or directly:

    LLAMA_MTP_SHORTLIST=/path/to/SolemnLlama/shortlist/ids-general-65k.bin \
    ./build/bin/llama-server -m loyal-6gb-tq2-mtpgraft.gguf -dev Vulkan0 -ngl 99 -fa on -ctk q8_0 -ctv q8_0 \
      -c 131072 -np 1 --jinja --reasoning-format deepseek --checkpoint-min-step 4096 \
      --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 --presence-penalty 1.5 \
      --spec-type draft-mtp --spec-draft-n-max 2 --spec-draft-sampling probabilistic \
      --host 127.0.0.1 --port 8081

The server listens on 127.0.0.1 only and has no API key. Do not put it on a network as it is.

Quality checks:

    ./build/bin/test-backend-ops test -o MUL_MAT -b Vulkan0
    ./build/bin/llama-perplexity -m loyal-6gb-tq2.gguf -f ppl.txt -dev Vulkan0 -ngl 99 -fa on

## Caveats

- The kernel quantizes activations to q8_1, so results are not bit-identical to the old kernel. Perplexity was
  6.8790 with the new kernel and 6.8789 with the old one. At temperature 0, one of three test prompts gave identical
  output; on the other two the outputs split after about 300 characters.
- The grafted MTP head costs about 0.45 GB more VRAM than the TQ2_0 file alone. At 131,072 context the live setup uses
  about 12.6 GB for the model and context, about 14.3 GB of the 16 GB card with the desktop.
- Draft acceptance depends on the text and the sampling temperature. Coding accepts more drafts than chat. Lowering
  the temperature to 0.6 raised acceptance from about 0.52 to 0.61.
- Raw decode without drafting is limited by memory bandwidth, about 88 tok/s for this file on this card. Going well
  past that needs several accepted draft tokens per step.
- The DFlash2 draft model was close on coding (about 92-101 tok/s) but left only about 300 MB of VRAM free, so the
  grafted MTP head was chosen.
- A small separate draft model (Qwen3.5-0.8B) was slow here, about 17-22 tok/s, because of overhead in llama.cpp's
  draft-simple path on this hybrid model. n-gram drafting proposes almost nothing on chat.

## Undo

Each step is a separate file, so going back means pointing the server at the earlier one:

- Without MTP drafting: drop `--spec-type draft-mtp --spec-draft-n-max 2` and use `loyal-6gb-tq2.gguf`.
- Without the kernel: build without `0001-vulkan-tq2-0-integer-dot-mmvq.patch`. The TQ2_0 file still works.
- Without the speed build: build only 0001 and 0002 and unset `LLAMA_MTP_SHORTLIST`; the draft head then scores the
  full vocabulary. The previous build is kept in `~/.local/opt/loyal-llama-mmvq2/bin`.
- Back to the original: the TQ1_0 `loyal-6gb.gguf` with LoyalAI's build (upstream plus their patch only).

## In the stack

The chat gateway behind [Disconnect](https://github.com/SeldomSolemn/disconnect) can now switch between this Loyal
setup and the Qwen4-35B-A3B setup in the rest of this repository. Only one model is loaded at a time; a switch
restarts the server on the same local port, which takes about 30-60 seconds.

## Licence

The kernel patch, `graft.py`, the scripts and the notes here are MIT, as llama.cpp (see `../LICENSE`). Loyal 6GB and
Qwen3.8-27B are Apache-2.0. No model weights are in this repository.
