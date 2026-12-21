# Roadmap

This file sets out what SolemnLlama is for, what works today, and what is planned. Anything listed
under "Planned" does not exist in this repository yet. Results are published with the scripts and
raw rows that produced them, so every number here can be reproduced.

## Mission

Every person has a right to knowledge. Today's most capable AI is built on what humanity has written
and shared, then closed behind a company login. Those companies see what people ask and use that
context to decide what people can access, which makes a few firms the arbiters of knowledge.

SolemnLlama's goal is open, accessible, privacy-focused AI for everyone, especially disadvantaged
and vulnerable people. It is the engine side of that goal: making capable open models run fast on
the AMD hardware people can afford, locally and with zero telemetry. Together with
[Disconnect](https://github.com/SeldomSolemn/disconnect), the chat app for phones and terminals, the
end goal is a one-click setup on hardware people already own.

## The accessibility ladder

| Tier | Hardware | Status |
|---|---|---|
| 1. Phone | Popular Android phones, models running on the phone itself | Planned, tracked in [Disconnect](https://github.com/SeldomSolemn/disconnect/blob/main/ROADMAP.md) |
| 2. Budget GPU | Low-cost AMD cards, such as 16 GB cards | Planned: not yet tested on any budget card |
| 3. Mid-range GPU | Radeon RX 9070 XT 16 GB (RDNA4), an affordable mid-range card | Works today, measured on one card |

Every tier follows the same rules: all local, all private, zero telemetry.

## The AMD gap

Most public speed work and benchmarks for local models target NVIDIA cards first, and AMD consumer
cards get far less attention even though they often give more memory per dollar. SolemnLlama works
to close that gap: bring local-LLM speed techniques to AMD consumer GPUs, get them working and
tuned on RDNA4 through llama.cpp's Vulkan backend, and send what helps everyone upstream to
llama.cpp. Vulkan runs on nearly every AMD card, including cards without official ROCm support.

Some of the techniques on this roadmap already exist in some form for other AMD hardware or other
backends. The gap this project addresses is RDNA4: getting them working, tuned, and measured on
RDNA4, and upstreamed. Each item below names the work it builds on.

## Works today

All results below were measured on one machine: Ryzen 7 5800X, one Radeon RX 9070 XT 16 GB (an
affordable mid-range card), Mesa
RADV, llama.cpp Vulkan backend. Nothing here has been tested on other hardware yet.

- **Qwen4-35B-A3B on one 16 GB card** (patches `0001`-`0005`). Upstream pull requests by other
  contributors (#34202, #34454, #34421) plus local patches that make the MTP draft head score a
  token shortlist, with settings that keep every expert layer in VRAM. Decode speed in the
  long-context modes went from about 71-128 to about 158-274 tokens per second against the stock
  llama.cpp package with the earlier settings, with no measurable quality change (perplexity 1.5533
  before, 1.5523 after, each ±0.0146). Rows are in `bench/results.tsv`.
- **Loyal 6GB speed work** (`loyal/`): a lossless TQ1_0 to TQ2_0 repack, an integer-dot Vulkan
  matrix-vector kernel for TQ2_0, and the base model's MTP head grafted back in. Decode on
  app-shaped requests went from about 39 to about 76-78 tokens per second on chat and 87-97 on
  coding. A later speed build (Hadamard sign fusion, a draft-head token shortlist with a 65k list,
  and larger Vulkan submissions) is about 6.7% faster again.
- **Launcher** that starts the server in one of four modes, picking settings from free VRAM.
- **Gated updates** (`update.sh`): moves to newer upstream only if perplexity and a functional and
  speed check pass, with rollback.
- **Published benchmarks**, dead ends included (`bench/`, `loyal/bench/`, `docs/notes.md`).

## Planned

Nothing in this section is finished, and none of it is claimed as working on RDNA4 yet.

### Vulkan command-buffer replay on RDNA4 ([#2](https://github.com/SeldomSolemn/SolemnLlama/issues/2))

Record a decode or verify graph's Vulkan command buffers once per graph shape and draft width, then
resubmit them on later tokens, cutting the CPU cost of re-recording thousands of dispatches per
token. Builds on upstream Vulkan PRs [#24720](https://github.com/ggml-org/llama.cpp/pull/24720) and
[#34011](https://github.com/ggml-org/llama.cpp/pull/34011); the ROCm/HIP backend already has HIP
graphs ([#22254](https://github.com/ggml-org/llama.cpp/pull/22254)). Neither Vulkan PR is merged, and
there are no published RDNA4 numbers. Status: planned.

### DMTP drafter on RDNA4 ([#3](https://github.com/SeldomSolemn/SolemnLlama/issues/3))

`--spec-type draft-dmtp`: the target's MTP head proposes the first token and a DMTP block drafter
proposes the rest of the block in one pass, for Qwen4-35B-A3B and Loyal. DMTP already runs on AMD
through Vulkan in third-party llama.cpp forks, benchmarked on RDNA3 cards and a Radeon 890M. It is
not in upstream llama.cpp, and there are no published RDNA4 results. Status: planned.

### Adaptive draft-length controller ([#4](https://github.com/SeldomSolemn/SolemnLlama/issues/4))

Choose how many draft tokens to verify each round from recent acceptance and the measured cost of
each verify width, without changing the output. Adaptive draft length already exists in llama.cpp
PRs [#25726](https://github.com/ggml-org/llama.cpp/pull/25726),
[#27210](https://github.com/ggml-org/llama.cpp/pull/27210) and
[#33429](https://github.com/ggml-org/llama.cpp/pull/33429). An experimental controller (patch
`0006`, `--spec-adaptive`) is related to #33429 and differs in staying exact with sampled drafts,
covering ngram-mod drafting, and capping the draft before drafting. `0006` and #33429 change the same
code, so they are alternatives. Status: experimental, tested on CPU only, not yet published in this
repository, and not yet benchmarked on the RX 9070 XT. The first 9070 XT measurement is the cost of
rebuilding Vulkan graphs when the draft width changes.

### Budget cards, more hardware, and easier setup

- **Hardware matrix.** Run the same benchmark and quality checks on budget 16 GB AMD cards (tier 2),
  24-32 GB cards, a Strix Halo shared-memory system, and an AMD laptop, and publish every result,
  including failures.
- **Multilingual shortlist.** Extend the draft shortlist beyond English and code, where drafting is
  currently slower.
- **One-click installer.** Detect the GPU and memory through Vulkan, pick a model and settings that
  fit, and run locally by default with zero telemetry. Shared goal with Disconnect.
- **Upstream.** Send fixes and RDNA4 results that help everyone to llama.cpp.

### Future targets

As hardware access allows, this work extends to AMD workstation cards (Radeon AI PRO R9700, the same
RDNA4 Navi 48 chip as the RX 9070 XT, with 32 GB) and to AMD enterprise Instinct accelerators (CDNA)
through llama.cpp's ROCm/HIP backend.

## How progress is verified

- A planned item moves to "Works today" only when its code is in this repository and it has passed
  its gates on the RX 9070 XT.
- Gates used for each change: `test-backend-ops`, perplexity unchanged against the previous build,
  identical output at temperature 0, speculative acceptance not lower, and decode tokens per second
  on thinking, code, and edit prompts, three seeds each. The adaptive controller is also compared
  with the best fixed draft length and with #33429 where applicable.
- Every result row is published, including runs that did not help.
- Tracking issues #2, #3 and #4 record status and results for each item.
