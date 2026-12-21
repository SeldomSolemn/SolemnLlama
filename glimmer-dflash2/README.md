# Muse Glimmer 1.5: faster writing with a Q3_K_S DFlash2 drafter and n-gram drafting

Speed work on Muse Glimmer 1.5 30B (uncensored, `Q3_K_M`, 12.73 GiB), served by unpatched upstream
[llama.cpp](https://github.com/ggml-org/llama.cpp) b13559 (commit `6a72ead81`) through the Vulkan backend on one
Radeon RX 9070 XT 16 GB. Measured on 2026-12-20, every layer on the GPU, 8-bit KV cache (`-ctk q8_0 -ctv q8_0`).

Two kinds of drafting, which propose several tokens that the main model then checks in one pass:

1. **DFlash2 speculative decoding** (`--spec-type draft-dflash2`) with Meta's DFlash-2 assistant for this model,
   quantized to `Q3_K_S` (1.11 GiB) so that it fits beside the model at 64K context. Used at 64K only.
2. **n-gram drafting** (`--spec-type ngram-mod`), which proposes text the model is repeating from the conversation
   (a file given back with edits, quotes). It costs no VRAM and is used in both modes.

Writing speed in tokens per second. "Before" is the build the launcher ran until then (b13257) with no drafting;
"After" is b13559 with the drafter (5-token drafts) and n-gram drafting. Both were run back to back on the same prompts.

| 64K context | Before | After |
|---|---|---|
| Chat, temperature 1.0 (4 prompts) | 39.7-40.0 | 53.8-81.5 |
| Code, temperature 1.0 (2 prompts) | 40.0-40.2 | 70.4-87.5 |
| A file given back edited, temperature 0 (2 prompts) | 39.7-40.2 | 244.5-258.3 |
| Writing with 57,000 tokens in the context | 38.2 | 62.9 |
| Prompt reading, 6.4K / 57K tokens | 1,087 / 1,002 | 1,022 / 942 |
| Tokens per pass, temperature 1.0 | 1.00 | 2.58 |
| Peak VRAM on the card (wired launcher) | 14,674 MiB (1,630 free) | 16,054 MiB (250 free) |
| Server's own VRAM after load | 13,214 MiB | 14,450 MiB |
| Load time, cold | 29.0 s | 32.9 s |

| 128K context, n-gram drafting only | Before | After |
|---|---|---|
| Chat | 39.9 | 41.1 |
| A file given back edited (2 prompts) | 39.3-39.6 | 137.6-178.7 |
| Prompt reading, 102K tokens | 925 | 929 |

This is one model on one card. Nothing here was tested on other hardware.

## Why

- **Drafting, not kernels.** Each token is one pass over the ~12 GiB of weights on the card, which keeps the card's
  memory close to saturated. The newer upstream build by itself gave +1-3% writing speed and no change in prompt
  reading. Checking several drafted tokens in one pass is what moves the speed.
- **Drafter size.** The published Q4_0 drafter (1,488 MiB) and INT4 drafter (1,755 MiB) do not fit beside the model at
  64K: with the Q4_0 file the server spilled and ran at 16 tok/s (`tmp-fit1` in `bench/results.tsv`). The drafter in use
  was made with `llama-quantize` (`Q3_K_S`) from the BF16 conversion
  (`dflash-Muse-Glimmer-1.5-30B-BF16.gguf` in ggml-org/Muse-Glimmer-1.5-30B-GGUF, the conversion of
  meta-models/Muse-Glimmer-1.5-30B-assistant). It reaches about 96% of the Q4_0 file's tokens per pass.
- **Draft length.** A pass that checks 5 drafted tokens takes 38-40 ms against 25 ms for a plain one, and one that
  checks 15 takes 68 ms, so drafts are kept at 5 tokens (`--spec-draft-n-max 5`). The rows `nmax1` to `nmax7` and
  `c16-*` in the results show the other lengths.
- **Small buffers.** `-b 512 -ub 256 --spec-draft-n-ubatch 32` keep the working buffers about 450 MiB smaller than the
  defaults at the same speed; the drafter's own KV cache is 8-bit like the main model's.

## Acceptance

- Temperature 1.0 (`F-after-s`): the first drafted token is kept 67% of the time, then 40%, 24%, 16% and 11%; 32% of
  all drafted tokens are kept (34% at temperature 0, `F-after`).
- n-gram drafts (`F-after`): 72 of 73 drafts accepted, 81% of their tokens kept.

## Quality

Every token is still the main model's choice: a drafted token is kept only if the main model picks it too. The numbers
it computes differ in the last digits, because several tokens are checked in one pass, so the output is not always
bit-identical at temperature 0:

- The same build without drafting repeats itself exactly (6 of 6 texts).
- With drafting, 3 of 6 texts came out token for token the same; the other 3 parted ways where the top two tokens
  were 1-4% apart.
- On 1,604 shared steps the chosen token's log-probability differed by 0.0014 on average (0.15 at most).
- Perplexity is the same on both builds (2.3064 against 2.3058).

The server still returns the thinking (`to=self`) as `reasoning_content`, apart from the answer, and tool calls parse.

## Contents

| File | What it is |
|---|---|
| `launcher/glimmer-stack` | Starts the server on 127.0.0.1:8081 in `--64k` (default) or `--128k`, and stops it with `--stop`. |
| `bench/results.tsv` | Every result row, dead ends included. |
| `bench/bench.py` | The benchmark: chat, code and edit prompts, and long prompts of about 30K, 58K and 110K tokens. |
| `bench/srv.sh`, `bench/run.sh` | A test server on port 8091, and one run of the benchmark against it. |
| `bench/after.sh` | The checks after the before/after runs: temperature 0 comparison, 128K, perplexity. |
| `bench/lossless.py`, `bench/check.py`, `bench/validate.py` | Temperature 0 comparison, function checks (thinking split, tool call, cache reuse), and validation. |
| `bench/batchcurve.py`, `bench/procvram.sh`, `bench/evict.py` | Pass time by batch size, VRAM and GTT of one process, and dropping files from the page cache for cold loads. |

Columns of `bench/results.tsv`: label, mode (`greedy` = temperature 0, `sample` = temperature 1.0), workload, decode
tok/s, end-to-end tok/s, ms per pass, tokens per pass, drafted tokens, accepted tokens, acceptance, prompt tokens,
prompt tok/s, GPU busy %, CPU %, peak VRAM MiB, VRAM left MiB, tokens written, runs, time.

The rows behind the tables are labelled `F-before` and `F-after` (64K), `H-before-128k` and `H-after-128k`, and `L64`
(the wired launcher).

## Launcher

    GLIMMER_MODEL=/path/to/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf \
    GLIMMER_DRAFTER=/path/to/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf \
    launcher/glimmer-stack --64k

The defaults are `$HOME/models/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf` and
`$HOME/models/glimmer-dflash/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf`. The server binary is expected in
`~/.local/opt/glimmer-llama-speed/bin`.

- **64K:** loads the drafter when 14,700 MiB of VRAM is free, otherwise starts with n-gram drafting only. If the server
  comes up slow with the drafter, it starts again without it.
- **128K:** n-gram drafting only.
- **Switches:** `GLIMMER_DRAFT=ngram` leaves the drafter out, `GLIMMER_DRAFT=0` turns all drafting off, and
  `GLIMMER_BUILD=old` runs the previous build (b13257, `~/.local/opt/glimmer-llama`) with no drafting.
- **Thin margin:** with the drafter only 250-450 MiB of VRAM stay free. In a test where another program asked for
  700 MiB, the server kept its speed and the other program got system memory for the rest.

The launcher listens on loopback only. Put authentication in front of it before reaching it from another machine.

## Reproduce

    git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
    git checkout 6a72ead81
    cmake -S . -B build -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release
    cmake --build build --target llama-server llama-quantize
    ./build/bin/llama-quantize dflash-Muse-Glimmer-1.5-30B-BF16.gguf dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf Q3_K_S

The benchmark reads source files of llama.cpp as prompt text; set `LLAMA_CPP_SRC` to that clone.

## Tried and left out

- The published Q4_0 and INT4 drafter files at 64K (did not fit, see above).
- Smaller drafter quants (`Q3_K_M`, `Q2_K`) and other draft lengths: rows `q-*` and `nmax*`.
- Raising the multi-column matrix-vector limit from 8 to 16: slower (79-85 ms against 68 ms per 16-token pass).
