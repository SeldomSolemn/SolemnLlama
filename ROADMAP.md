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
| 1. Phone | Popular Android phones, models running on the phone itself | Works today on Pixel 9 Pro XL (tracked in [Disconnect](https://github.com/SeldomSolemn/disconnect/blob/main/ROADMAP.md)); mid-range phone testing planned |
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

- **Qwen4-35B-A3B on one 16 GB card** (patches `0001`-`0006`). One upstream pull request by another
  contributor (#34454) plus local patches: the MTP draft head scores a token shortlist, the rows of
  the model's n-gram table are read ahead of the pass that needs them, and flash attention keeps its
  scratch memory flat, with settings that keep every expert layer in VRAM. Decode speed in the
  long-context modes went from about 71-128 to about 158-274 tokens per second against the stock
  llama.cpp package with the earlier settings (December 13), and the December 22 round added about
  37% on thinking and chat and 18% on code against that build, with no measurable quality change
  (perplexity 1.5533 stock, 1.5523 and 1.5542 for the two builds, each ±0.0146). Rows are in
  `bench/results.tsv` and `bench/speed2/results.tsv`; the second round is written up in
  `bench/speed2/RESULTS.md`.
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

Done upstream: [#34011](https://github.com/ggml-org/llama.cpp/pull/34011) merged on December 19 and
is part of the base this repository builds on. Measured on the RX 9070 XT by switching it off in the
same build (`GGML_VK_DISABLE_GRAPH_REPLAY=1`, two rounds): it is worth 16% on thinking, 23% on chat,
12% on code and 7% on edits for Qwen4-35B-A3B. Rows and method are in `bench/speed2/`. Status:
works today, nothing left to build here.

### DMTP drafter on RDNA4 ([#3](https://github.com/SeldomSolemn/SolemnLlama/issues/3))

`--spec-type draft-dmtp`: the target's MTP head proposes the first token and a DMTP block drafter
proposes the rest of the block in one pass, for Qwen4-35B-A3B and Loyal. DMTP already runs on AMD
through Vulkan in third-party llama.cpp forks, benchmarked on RDNA3 cards and a Radeon 890M. It is
not in upstream llama.cpp, and there are no published RDNA4 results. Status: planned, and not
recommended for Qwen4-35B-A3B on this card as things stand. The December 22 measurements show that
longer drafts lose here (4 and 5 draft tokens are 7-20% slower than 3, acceptance falls from 0.48 to
0.39 and 0.32), the published gains are for batched serving, and the 73,728 mode has no VRAM for a
second drafter. The reasoning is in `bench/speed2/RESULTS.md`. It stays open for Loyal.

### Adaptive draft-length controller ([#4](https://github.com/SeldomSolemn/SolemnLlama/issues/4))

Choose how many draft tokens to verify each round from recent acceptance and the measured cost of
each verify width, without changing the output. Adaptive draft length already exists in llama.cpp
PRs [#25726](https://github.com/ggml-org/llama.cpp/pull/25726),
[#27210](https://github.com/ggml-org/llama.cpp/pull/27210) and
[#33429](https://github.com/ggml-org/llama.cpp/pull/33429). An experimental controller
(`--spec-adaptive`) is related to #33429 and differs in staying exact with sampled drafts, covering
ngram-mod drafting, and capping the draft before drafting. Status: experimental, not published in
this repository, and not recommended for Qwen4-35B-A3B now. Its gains on the RX 9070 XT were measured
on the December 13 build, where a shorter draft meant fewer n-gram table rows to wait for. With the
read-ahead of December 22 that wait is gone, draft lengths 2 and 3 are level and 4 and 5 are slower,
so a controller has little left to choose between (`bench/speed2/RESULTS.md`).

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
