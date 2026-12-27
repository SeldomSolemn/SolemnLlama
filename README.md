# SolemnLlama

Patches and build recipe for a tuned `llama-server` (Vulkan) that runs a Qwen4-35B-A3B GGUF with its MTP draft
head on one 16 GB AMD card. Everything here applies on top of upstream [llama.cpp](https://github.com/ggml-org/llama.cpp)
at the commit named in `BASE`.

## Quickstart

Needs git, CMake, Ninja, a C++ compiler and the Vulkan headers and loader. The patches apply to upstream llama.cpp at the commit in `BASE`.

    git clone https://github.com/SeldomSolemn/SolemnLlama
    cd SolemnLlama
    git clone https://github.com/ggml-org/llama.cpp ~/src/llama.cpp
    ./apply.sh ~/src/llama.cpp ~/src/llama-final
    ./build.sh ~/src/llama-final

`apply.sh` makes a patched worktree in `~/src/llama-final`. `build.sh` configures with `-DGGML_VULKAN=ON`, builds `llama-server` and `llama-perplexity`, and installs them with the shortlist to `~/.local/opt/qwen-llama`. It stops if a `llama-server` from that directory is running.

Run it with the `q3_kv` cache:

    LD_LIBRARY_PATH=~/.local/opt/qwen-llama/bin LLAMA_MTP_SHORTLIST=~/.local/opt/qwen-llama/ids-general-50k.bin \
    ~/.local/opt/qwen-llama/bin/llama-server -m <model.gguf> -dev Vulkan0 -ngl 99 --n-cpu-moe 0 \
      -ot per_layer_token_embd=CPU -fa on --cache-type-k q3_kv --cache-type-v q3_kv -c <ctx> -np 1 -b 512 -ub 256 \
      --spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic \
      --spec-draft-n-ubatch 64 -ctkd q4_0 -ctvd q4_0 --jinja

`q3_kv` needs patches 0007-0011, which `apply.sh` applies. The launcher `qwen-stack` (`launcher/`) starts the same server with the settings of each mode.

## Mission

Open, accessible, privacy-focused AI for everyone, on AMD hardware people can afford. See
[ROADMAP.md](ROADMAP.md) for the mission, the accessibility ladder, what works today, and what is
planned, including issues [#2](https://github.com/SeldomSolemn/SolemnLlama/issues/2), [#3](https://github.com/SeldomSolemn/SolemnLlama/issues/3) and [#4](https://github.com/SeldomSolemn/SolemnLlama/issues/4).

## What it does

Measured on a Ryzen 7 5800X with one Radeon RX 9070 XT 16 GB (Mesa RADV), decode speed in tokens per second,
three seeds, idle desktop. "Before" is the stock llama.cpp package with 0 / 4 / 7 expert layers kept in system RAM.

| Mode | Context | Before: think / code / edit | After: think / code / edit |
|---|---|---|---|
| short | 32,768 | 138 / 145 / 219 | 155 / 176 / 299 |
| everyday | 73,728 | 79 / 87 / 128 | 158 / 176 / 271 |
| full | 131,072 | 71 / 74 / 108 | 160 / 175 / 274 |

Perplexity on a fixed text is 1.5533 before and 1.5523 after (each ±0.0146). The rows are in `bench/results.tsv`;
how to read them, and what else was measured, is in `bench/README.md` and `docs/notes.md`.

### Second round, December 22

Against the build of the table above (the "After" column), same settings, 73,728 context, tokens per second pooled
over seven rounds of the old build and three of the new one:

| Workload | Old build | New build | New build with `-bs` |
|---|---|---|---|
| think | 121.7 | 166.7 | 171.5 |
| chat (with tools) | 110.8 | 152.3 | 150.2 |
| code | 150.8 | 177.8 | 184.6 |
| edit | 275.7 | 298.9 | 353.9 |
| the same edit with thinking off | 280.6 | 293.3 | 354.8 |

At 131,072 context with one expert layer in RAM: think 96.9 to 112.8, code 115.0 to 124.3, a 103,803-token prompt
954 to 1,167 tok/s. Perplexity 1.5523 old, 1.5542 new (each ±0.0146); token by token on the same text the log
perplexity ratio is 0.0015 ± 0.0012. What changed: a newer upstream (Vulkan command-buffer replay among it), the
read-ahead of the n-gram table, and a limit on a flash-attention scratch buffer. The method, the quality gates, the
dead ends and what was not tested are in [`bench/speed2/RESULTS.md`](bench/speed2/RESULTS.md).

### K/V cache below 4 bits, December 24

Patches `0007`-`0011` add three cache types for `-ctk` and `-ctv` (`q2_kv`, `q3_kv`, `q4_kv`: 2.25, 3.25 and 4.25
bits per value) and an F16 window of the most recent tokens beside them. Nothing changes until the types are chosen.
The launcher's `full` mode (131,072 context) runs `q3_kv` since December 24; the other modes run `q4_0`. Measured
with the desktop holding 1.3 GiB of the card:

| | `q4_0` | `q3_kv` | `q2_kv` keys, `q3_kv` values |
|---|---|---|---|
| Bytes per context token | 7,776 | 5,616 | 4,592 |
| Log-perplexity against `q4_0` at 131,072 context (prose) | | +0.0005 ± 0.0009 | +0.0045 ± 0.0010 |
| 131,072 context: expert layers kept in RAM | 2 | 1 | 0 |
| A 103,803-token prompt there | 866 tok/s | 1,274 tok/s | 1,835 tok/s |
| Largest context with every layer on the GPU | 90,112 | 114,688 | 131,072 |
| Largest context with two expert layers in RAM | 131,072 | 163,840 | 192,512 |

The measurements, the retrieval tests and what was not tested are in [`bench/kv/RESULTS.md`](bench/kv/RESULTS.md),
the format and the experiments behind it in [`bench/kv/DESIGN.md`](bench/kv/DESIGN.md).

### K/V cache in system memory, December 26

Patch `0012` gives `--kv-offload-dir` a second place for the K/V of the sparse attention layers: system memory that
the card reads in place, so the `q3_kv` kernels and the F16 window work as they do on the card. Upstream's flag
alone keeps the K/V in a mapped file and gathers rows on the CPU. With `q3_kv`, the desktop holding 0.7 to 0.9 GiB
of the card:

| | K/V on the card | file (upstream) | system memory |
|---|---|---|---|
| VRAM per 1,000 context tokens | 5.9 MiB | 1.9 MiB | 1.9 MiB |
| 131,072 context, a 124,754-token prompt | 1,697 tok/s | 812 tok/s | 1,676 tok/s |
| One pass of the model while decoding there | 26.73 ms | 36.57 ms | 26.11 ms |
| 262,144 context: expert layers kept in RAM | 4 | 0 | 0 |
| A 249,837-token prompt there | 676 tok/s | 528 tok/s | 1,516 tok/s |
| Log-perplexity against K/V on the card (32,768 context) | | +0.0030 ± 0.0012 | 0, token for token |

524,288 context ran with one expert layer in RAM (a 499,667-token prompt at 829 tok/s, eight of eight facts
found). The K/V takes 4,576 bytes of RAM per context token instead, outside the server's resident memory. The
launcher does not use the flag. Everything measured, and what was not, is in
[`bench/kv-offload/RESULTS.md`](bench/kv-offload/RESULTS.md).

This is one model on one card. Nothing here was tested on other hardware.

## Contents

| File | What it is |
|---|---|
| `BASE` | Upstream commit the patches apply to. |
| `patches/0001-pr34454-…` | Upstream PR #34454: async uploads written directly into host-visible buffers. |
| `patches/0002-…`, `0003-…` | Local: the MTP draft head computes logits for a token shortlist only (`LLAMA_MTP_SHORTLIST`). |
| `patches/0004-…`, `0005-…` | Local: the rows of the n-gram table that the next tokens need are read in the background, ahead of the pass that uses them (`LLAMA_PREFETCH_TOKENS=0` switches it off). |
| `patches/0006-…` | Local: flash attention no longer dequantizes the K/V cache into a scratch buffer that grows with the context depth (`GGML_VK_FA_SCRATCH_MAX_MIB`, 0 in this build). It cost about 208 MiB of VRAM after a 59,000-token prompt and bought no speed on this card. |
| `patches/0007-…`, `0008-…` | Local: the K/V cache types `q2_kv`, `q3_kv` and `q4_kv` (CPU and Vulkan), and `LLAMA_IDX_CACHE_TYPE` for the type of the indexer keys (default: the type of `-ctk`). |
| `patches/0009-…`, `0010-…` | Local: measuring tools for a K/V cache. `llama-kv-dump` and `llama-kv-eval` (built with the examples, which `build.sh` leaves off), and `LLAMA_KV_EMU`, which emulates a cache type with a full-precision window. |
| `patches/0011-…` | Local: with one of the new types, the most recent cells are also kept as F16 and attention reads them from there (`LLAMA_KV_WINDOW=<cells>`, default 1/32 of the context between 1,024 and 4,096, 0 = off). |
| `patches/0012-…` | Local: with `--kv-offload-dir` (upstream #34174, part of `BASE`) the K/V of the sparse attention layers goes to system memory that the card reads in place when the RAM can hold it, and to upstream's mapped file otherwise (`LLAMA_KV_OFFLOAD_PINNED=0` keeps the file, `=1` skips the RAM check). Nothing changes without the flag, and the launcher does not pass it. |
| `shortlist/ids-general-50k.bin` | The shortlist: 50,497 sorted int32 token ids. `coverage.txt` says how it was made and what it covers. `ids-16k.bin`, `ids-32k.bin` and `ids-64k.bin` are earlier lists that miss many everyday English words. |
| `shortlist/ids-general-65k.bin` | The shortlist for Loyal's speed build: 64,901 sorted int32 token ids (`ids-32k.bin` plus every ASCII token with an id below 60,000). |
| `update.sh` | Moves the build to the newest upstream: `check`, `update`, `rollback`, `install-timer` (see Updating). |
| `gate/` | The checks `update.sh` runs: a fixed text for perplexity and `gate.py` (start, answer, tool call, speed). |
| `systemd/` | User timer that runs `update.sh check` weekly. |
| `launcher/` | `qwen-stack`: starts the server in one of four modes, picking its settings from the free VRAM. |
| `bench/` | The benchmark scripts and every result row, dead ends included. |
| `docs/notes.md` | What was measured: the VRAM cliff, the quality checks, known limits. |
| `apply.sh` | Makes a source tree: `BASE` + the patches, as a git worktree of an existing llama.cpp clone. |
| `build.sh` | Builds `llama-server` and `llama-perplexity` and installs to `~/.local/opt/qwen-llama`. |

The PR patch is a squashed copy of another person's open pull request (author and head commit are in the file's
header), kept here so the build does not depend on that branch staying as it was. PRs #34202 and #34421 were patches
here until they merged upstream. MIT, as llama.cpp.

## Loyal 6GB

[`loyal/`](loyal/README.md) has the speed work on Loyal 6GB, a 27B ternary model, on the same card: a lossless
TQ1_0 to TQ2_0 repack, an integer-dot Vulkan matrix-vector kernel for TQ2_0, and the base model's MTP head grafted
back in for speculative decoding. Decode on app-shaped requests went from about 39 tok/s to about 76-78 tok/s on
chat and 87-97 tok/s on coding. A later speed build (`loyal/patches/0003`-`0006`: Hadamard sign fusion, a draft-head
token shortlist and larger Vulkan submissions, with a 65k shortlist) is about 6.7% faster again: 82.5 tok/s on chat
and 87.2 tok/s on coding.

## Muse Glimmer 1.5

[`glimmer-dflash2/`](glimmer-dflash2/README.md) has the speed work on Muse Glimmer 1.5 30B (`Q3_K_M`) on the same card:
speculative decoding with the model's DFlash2 assistant, quantized to `Q3_K_S` so that it fits beside the model at 64K
context, plus n-gram drafting. At 64K, writing went from about 40 tok/s to 54-82 tok/s on chat and 70-88 tok/s on
coding, and to 245-258 tok/s when a file is given back with edits.
On December 25, the `q3_kv` cache patches (`0005`-`0011`) were ported to `glimmer-dflash2/` and a 256K mode was added
to `glimmer-stack` (128K loaded at 14,280 MiB; 256K loaded at 14,683 MiB, 14,958 MiB at 193K read; perplexity 2.2578
vs 2.2515 on `q8_0`).
On December 27, patch `0012` (`--kv-offload-dir`) was ported too: the `q3_kv` K/V of the 13 layers that attend to
the whole context can live in system memory that the card reads in place. That takes 170 MiB (64K), 339 MiB (128K)
and 675 MiB (256K) off the card with the same output bit for bit; 256K with the drafter loads at 14,008 MiB instead
of 14,683. Unlike Qwen4, these layers read their whole K/V every pass, so writing with a long context is slower from
system memory (243,690 tokens in the context, with the drafter: 60 → 88 ms a pass). `glimmer-stack` therefore
moves only as many of the 13 layers as the card is short of VRAM for, decided at each start. Results:
[`glimmer-dflash2/bench/kv-offload/RESULTS.md`](glimmer-dflash2/bench/kv-offload/RESULTS.md).

## Streaming Speech Ear (`qwen4-ear`)

[`qwen4-ear/`](qwen4-ear/README.md) adds the Streaming Ear ("Hears" v2) to the tuned `llama-server` build so
Qwen4-35B-A3B hears English speech directly on Vulkan without a separate speech-to-text step. It applies on top of
`patches/0001`-`0011`, running `--ear` and `-ctk q3_kv` together on one 16 GB RX 9070 XT.

## Build

    git clone https://github.com/ggml-org/llama.cpp ~/src/llama.cpp     # once
    ./apply.sh ~/src/llama.cpp ~/src/llama-final
    ./build.sh ~/src/llama-final

## Run

    LD_LIBRARY_PATH=~/.local/opt/qwen-llama/bin LLAMA_MTP_SHORTLIST=~/.local/opt/qwen-llama/ids-general-50k.bin \
    ~/.local/opt/qwen-llama/bin/llama-server -m <model.gguf> -dev Vulkan0 -ngl 99 --n-cpu-moe 0 \
      -ot per_layer_token_embd=CPU -fa on -ctk q4_0 -ctv q4_0 -c <ctx> -np 1 -b 512 -ub 256 \
      --spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic \
      --spec-draft-n-ubatch 64 -ctkd q4_0 -ctvd q4_0 --jinja

Adding `-bs` (backend sampling) gave the same output for the same seeds and was 18-21% faster on long copied text
and 3-4% on thinking and code, for 51 MiB more VRAM (`bench/speed2/RESULTS.md`). The launcher passes it, and its
VRAM figures are 60 MiB higher for it.

The shortlist only limits what the draft head may propose. The main model verifies every token against its full
vocabulary, so a token missing from the list costs a rejected draft, not a wrong output.

## Updating

`update.sh update` (the launcher's `qwen-stack --update`) does the steps below by itself:

1. fetches upstream and sorts the patches: applies cleanly / already merged upstream (dropped) / no longer applies (stop);
2. builds llama-server in a staging tree beside the source tree;
3. measures perplexity on `gate/ppl.txt` and compares it with the installed build (may be up to 0.005 worse), then
   once more on the new build with the `q3_kv` cache of the `full` mode (may be up to 0.005 above its own `q4_0`);
4. starts the installed and the new build in turn on port 8091 and runs `gate/gate.py` on both: a simple answer,
   a tool call, and decode speed on three fixed prompts (the new build must reach 0.90 of the installed one);
5. installs only if everything passed, keeps the previous build in `~/.local/opt/qwen-llama.prev`
   (`update.sh rollback`), records the new `BASE` here and pushes.

It needs the GPU with no llama-server running, and about 14.8 GB of free VRAM. Nothing is changed when a step fails.
`update.sh check` only fetches and writes `~/.local/state/qwen-stack/update-status`; `update.sh notice` prints
that as one line for the launcher. Both say how many of the new commits touch code this build runs (the ggml
core, the CPU and Vulkan backends, the llama library with this model's files, `common/`, the server sources);
other backends, other models, tests, CI, docs and the web UI are not counted. The PR patches stay pinned to the copies here: a pull request that changed
upstream is not picked up automatically.

## Moving to a newer upstream by hand

1. For each PR patch, check whether the pull request has merged. If it has, delete the patch.
2. Put the new upstream commit in `BASE` and run `apply.sh` into a fresh directory. A patch that no longer applies
   has to be refreshed from its PR branch (or, for the local patches 0002-0006, rebased by hand).
3. Build, then gate the result before using it:
   - quality: `llama-perplexity -c 4096 -b 512 -ctk q4_0 -ctv q4_0` on a fixed text, compared with an unpatched
     build. The first build measured 1.5523 against 1.5533 unpatched (each ±0.0146). The stronger test is the
     paired per-token comparison on the same text (first build: mean KL 0.0076, same top token 98.6%,
     log perplexity ratio -0.0003 ± 0.0028). Comparing generated text does not work for this model: two
     correct builds diverge within 69-420 characters, as does drafting on against off in one build.
   - speed: decode tok/s on a thinking, a code and an edit prompt, three seeds each.
   - fit: VRAM used after load and at the context limit, at each context size in use. A server that starts
     with too little free VRAM runs at about a third of its speed from the first request (prompt processing
     ~200 tok/s); the free VRAM needed after load was 80-96 MiB at 73.7k context and 121-125 MiB at 114k.

## Known limits

- The shortlist covers English and code. For text mostly outside it, drafting is slower than no
  drafting (measured with `ids-32k.bin`: Chinese ~40%, Russian ~30%).
- The shared shortlist logits buffer is only safe with one slot (`-np 1`).
- With a `q2_kv`, `q3_kv` or `q4_kv` cache, a slot restored from a file reads its most recent tokens at the cache's
  precision until the F16 window has filled again. These types were only run with one slot.
- `--kv-offload-dir` was run with one slot, one sequence and `-ngl 99` only. The system-memory mode needs the RAM
  for the K/V (4,576 bytes per context token with `q3_kv`) and is not in the launcher.

## Tried and left out

- PR #33873 (indexer bypass): the only patch that moved perplexity (1.5589).
- Fused Vulkan kernels for this architecture: ~6% on passes without a draft, nothing with drafting, different numerics.
- PR #34261: no measurable gain.
- PR #34121 (IQ matrix-vector kernels): no gain. PR #33586 (draft verification on the GPU): slower than plain `-bs`.
- Holding the amdgpu `peak` power state, `RADV_PERFTEST=cswave32`, draft lengths 4 and 5: slower or no gain.
  Rows and reasons for these are in `bench/speed2/RESULTS.md`.
