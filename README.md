# qwen-llama-patches

Patches and build recipe for a tuned `llama-server` (Vulkan) that runs a Qwen4-35B-A3B GGUF with its MTP draft
head on one 16 GB AMD card. Everything here applies on top of upstream [llama.cpp](https://github.com/ggml-org/llama.cpp)
at the commit named in `BASE`.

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

This is one model on one card. Nothing here was tested on other hardware.

## Contents

| File | What it is |
|---|---|
| `BASE` | Upstream commit the patches apply to. |
| `patches/0001-pr34202-…` | Upstream PR #34202: the draft context shares the target's compute buffers (less VRAM). |
| `patches/0002-pr34454-…` | Upstream PR #34454: async uploads written directly into host-visible buffers. |
| `patches/0003-pr34421-…` | Upstream PR #34421: Vulkan implementation of the top-k row selection (no CPU fallback, less VRAM at depth). |
| `patches/0004-…`, `0005-…` | Local: the MTP draft head computes logits for a token shortlist only (`LLAMA_MTP_SHORTLIST`). |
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

The three PR patches are squashed copies of other people's open pull requests (authors and head commits are in
each file's header), kept here so the build does not depend on those branches staying as they were. MIT, as llama.cpp.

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

The shortlist only limits what the draft head may propose. The main model verifies every token against its full
vocabulary, so a token missing from the list costs a rejected draft, not a wrong output.

## Updating

`update.sh update` (the launcher's `qwen-stack --update`) does the steps below by itself:

1. fetches upstream and sorts the patches: applies cleanly / already merged upstream (dropped) / no longer applies (stop);
2. builds llama-server in a staging tree beside the source tree;
3. measures perplexity on `gate/ppl.txt` and compares it with the installed build (may be up to 0.005 worse);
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
   has to be refreshed from its PR branch (or, for 0004/0005, rebased by hand).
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

## Tried and left out

- PR #33873 (indexer bypass): the only patch that moved perplexity (1.5589).
- Fused Vulkan kernels for this architecture: ~6% on passes without a draft, nothing with drafting, different numerics.
- PR #34261: no measurable gain.
