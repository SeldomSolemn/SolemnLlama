# K/V cache below 4 bits: results on Qwen4-35B-A3B, December 24

Three new cache types for `-ctk` and `-ctv` (`q2_kv`, `q3_kv`, `q4_kv`: 2.25, 3.25 and 4.25 bits per value) and an
F16 window of the most recent tokens beside them, in the llama.cpp Vulkan and CPU backends (patches `0007`-`0011`).
This file compares them with `-ctk q4_0 -ctv q4_0`, which the launcher ran in every mode until December 24 and
still runs outside `full`. Why the format is what it is, and the experiments behind each choice, is in
[`DESIGN.md`](DESIGN.md).

## Summary

| | `q4_0` | `q3_kv` | `q2_kv` keys, `q3_kv` values |
|---|---|---|---|
| Bytes per context token | 7,776 | 5,616 | 4,592 |
| Cache at 131,072 context, window included | 972 MiB | 790 MiB | 662 MiB |
| Log-perplexity against `q4_0` at 131,072, prose | | +0.0005 ± 0.0009 | +0.0045 ± 0.0010 |
| The same on code | | +0.0007 ± 0.0009 | not measured |
| Needles found, all runs (31K to 189K tokens) | 167 of 168 | 191 of 192 | 165 of 168 |
| 131,072 context: expert layers that have to stay in RAM | 2 | 1 | 0 |
| Prompt speed there, 103,803-token prompt | 866 tok/s | 1,274 tok/s | 1,835 tok/s |
| Decode speed after that prompt | 106 tok/s | 123 tok/s | 154 tok/s |
| Largest context with every layer on the GPU | 90,112 | 114,688 | 131,072 |
| Largest context with two expert layers in RAM | 131,072 | 163,840 | 192,512 |

All of this with the desktop running, which held 1,310 MiB of the card's 16,304 MiB. Without it about 1.2 GiB more
is free, and a GiB is 138,000 tokens of `q4_0` cache, 191,000 of `q3_kv` and 234,000 of the 2/3-bit pair (computed).

- `q3_kv` for keys and values scores the same as `q4_0` within the measuring error at 65K and 131K context, and
  0.0014 to 0.0019 behind it at 32K (one to one and a half standard errors). It found every needle in the four runs
  of the final build (72K to 161K tokens).
- The memory it frees is worth one expert layer at 131,072 context. With one layer in RAM instead of two, a
  104k-token prompt runs 47% faster and decode after it 16% faster, with the same VRAM left over (29 against 35 MiB).
  Spent on context instead, the same VRAM holds 163,840 tokens.
- `q2_kv` keys with `q3_kv` values keep the whole model on the GPU at 131,072 context, or hold 192,512 tokens with
  two layers in RAM. That costs 0.3 to 0.6% of perplexity against `q4_0`, and three needles of 168 were missed.
- At the same number of layers on the GPU the new types are up to 4% slower on prompts (the window's F16 rows are
  larger to read than the quantized ones) and the same on decode.
- `q4_kv` is 5.5% smaller than `q4_0` at the same scores. With the window it scores a little better than `q4_0`, but
  the window takes back the memory, so there is no reason to run it on this card.

## What the launcher runs

Applied to `full` on December 24: the build with patches `0001`-`0011` is installed, and `launcher/qwen-stack` runs
that mode with `q3_kv`. The checks of that change are in "The launcher after the change" below.

1. `full` (131,072): `-ctk q3_kv -ctv q3_kv`, and `-ctkd q3_kv -ctvd q3_kv` for the draft head. At the same free
   VRAM the launcher's own rule then keeps one expert layer less in RAM.
2. `everyday` (73,728) and `desk` (145,408): not changed. The same types would give headroom only. Both already run
   on the GPU at the free VRAM of these tests; they would need 110 MiB less (measured) and about 195 MiB less
   (computed), so they would stay on the GPU with more of the card taken by other programs. The price is up to 4% of
   prompt speed.
3. `short` (32,768): stays on `q4_0`. The saving is 46 MiB and nothing is gained from it.

Without the desktop (about 1.2 GiB more free) `full` already runs on the GPU with `q4_0`. The smaller cache is then
worth context, not speed: by the bytes per token, about 250,000 tokens fit on the GPU with `q4_0` and about 335,000
with `q3_kv`. That is computed from the launcher's numbers and was not run.

The numbers the launcher needs, from the VRAM measured after load (`REQ256` is that plus the launcher's margin):

| Mode | `REQ256` with `q4_0` | with `q3_kv` | with `q2_kv` keys, `q3_kv` values |
|---|---|---|---|
| short | 14,431 | 14,385 | 14,352 |
| everyday | 14,768 | 14,658 | 14,584 |
| full | 15,285 | 15,098 | 14,944 |
| desk | 14,730 | about 14,535 (computed) | not computed |

`REQ512` was not measured with the new types (`-ub 512` was never run); the same differences should hold: 14,536
for short and 14,869 for everyday with `q3_kv`.

The launcher passes `-bs` (backend sampling) since December 22, which none of the runs in the sections below used,
and all its figures are 60 higher for it. Its `full` figure therefore went from 15,345 to 15,158, the same 187 MiB
down as in the table.

Two larger modes fit where `full` fits today, if context is worth more than speed:

| Context | Cache | `REQ256` | Measured with two layers in RAM |
|---|---|---|---|
| 163,840 | `q3_kv` | 15,277 | 150k-token prompt 812 tok/s, decode 101 tok/s, 24 of 24 needles at 160,774 tokens |
| 192,512 | `q2_kv` keys, `q3_kv` values | 15,251 | 150k-token prompt 813 tok/s, decode 102 tok/s, 23 of 24 needles at 189,363 tokens |

`q4_0` needs four layers in RAM for 163,840 (729 tok/s on the same document, 23 of 24 needles) and five for 192,512
(674 tok/s, 24 of 24).

What the change costs: the build has to carry five more patches (155 KB; `0007` and `0011` change the Vulkan flash
attention kernels, `0009` and `0010` are measuring tools), and a slot restored from a file answers its first
requests from the quantized cache alone, see "Checks".

### The launcher after the change

Run on December 24 with the installed launcher on a test port (`run/launcher-test.sh`, `run/deeptest.sh`; every
line they printed is in `results/launcher-full.txt`). The launcher's flags, `-bs` included. One run each.

Old and new setting at the same desktop level (1,217 MiB of the card in use, 15,087 MiB free), on a 124,855-token
document, which is 95% of the context:

| | `q4_0`, figure 15,345 (before) | `q3_kv`, figure 15,158 (now) |
|---|---|---|
| Expert layers the rule keeps in RAM | 2 | 1 |
| The document is read at | 819 tok/s | 1,020 tok/s |
| Needles found in it | 24 of 24 | 24 of 24 |
| The server's own VRAM at its peak | 15,048 MiB | 15,042 MiB |
| Lowest free VRAM on the card | 38 MiB | 44 MiB |

With more of the card taken (1,354 to 1,362 MiB) the old setting kept three layers in RAM and the new one two: a
103,803-token prompt at 742 against 802 tok/s (the first of the two ran while another session used four CPU cores,
so the speeds are not a clean pair), and 24 of 24 needles at 124,811 tokens with the new one, with 18 MiB of the card
left at the lowest point.

- **The margin is the same as before, and it is thin.** The two peaks are equal, so the new figure leaves the room
  the old one left. That room is too small when layers are in RAM and a document fills the context, with either
  cache: the rule accepts one layer in RAM from 14,959 MiB free (two layers with `q4_0` from 14,964), and the server
  peaked at 15,042 (15,048). A start that lands less than about 85 MiB above such a threshold (about 140 by the
  two-layer run) runs out of card near the context limit, and the start check does not see it, because it reads a
  1,300-token prompt. This was not changed: it is how the figure has worked, in every mode, and the other modes
  were not measured at their limit.
- **Every layer on the GPU was not run.** `full` with `q3_kv` and `-bs` needs the desktop at or below about
  1,146 MiB for that, and it held 1,217 MiB or more during these tests. The figure 15,158 is the measured load
  difference applied to the old figure, not a measured all-GPU limit.
- **A build without the new types.** `qwen-stack --rollback` can bring back the build from before these patches.
  The launcher asks the build (`llama-server --help`) and then runs `full` with `q4_0` and the old figure. Run with
  the old build still installed: three layers in RAM at 14,949 MiB free, 111 MiB left at the lowest point.
- **The update gate.** `update.sh update` now also measures the perplexity of the new build with `q3_kv` and stops
  if it is more than 0.005 above the same build's `q4_0`. On this build: 1.5522 against 1.5542 (each ± 0.0146).
- **Before the install** the new build passed the checks `update.sh` runs: the same perplexity as the build it
  replaced (1.5542), a right answer, a well-formed tool call, and 114.9 against 104.1 tok/s on the gate's prompts.
- `short` and `desk` start as before, with `q4_0`.

## Setup

One machine: Ryzen 7 5800X, 24 GB RAM, one Radeon RX 9070 XT 16 GB, Mesa RADV, llama.cpp Vulkan backend. Model:
Qwen4-35B-A3B GSQ-RCO IQ3_XXS with the Q8_0 n-gram table. Build: upstream `1e7cca681` + patches `0001`-`0011`
(llama.cpp branch commit `32fb4ce3f`). Nothing here was tested on other hardware or on another model.

The test server is started as the launcher starts it: `-fa on -np 1 -b 512 -ub 256`, `--spec-type draft-mtp,ngram-mod
--spec-draft-sampling probabilistic --spec-draft-n-ubatch 64`, the 50k shortlist, `--reasoning-effort xhigh`,
temperature 1.0. The draft head's cache has the types of the main cache. Every timed round runs alone under the
machine's GPU lock with the n-gram table dropped from the page cache first. "Layers in RAM" is `--n-cpu-moe`.

The window is the build's default in every row unless a row names a size: 1,024 cells at 32,768 context, 2,048 from
65,536 and 4,096 from 131,072. The earlier rounds ran a build whose window was 1,024 cells at every context; they
are marked "window 1,024". The two builds give identical results at 32,768 context (the same quality run again:
KL 0).

## Memory

Bytes per context token: ten attention layers with 512 key values, 512 value values and 256 indexer key values
each (the indexer keys have the type of the keys), and one layer of keys and values for the draft head.

| Cache | per token | at 131,072 | window at 131,072 | total |
|---|---|---|---|---|
| `q4_0` | 7,776 B | 972 MiB | | 972 MiB |
| `q4_kv` | 7,344 B | 918 MiB | 88 MiB | 1,006 MiB |
| `q3_kv` | 5,616 B | 702 MiB | 88 MiB | 790 MiB |
| `q2_kv` keys, `q3_kv` values | 4,592 B | 574 MiB | 88 MiB | 662 MiB |

The window is 2,048 bytes per cell and layer: 22 MiB at 1,024 cells, 44 MiB at 2,048, 88 MiB at 4,096.

VRAM the server adds after load, MiB:

| Context | Layers in RAM | `q4_0` | `q4_kv` | `q3_kv` | `q2_kv` / `q3_kv` |
|---|---|---|---|---|---|
| 32,768 | 0 | 14,344 | 14,353 | 14,298 | 14,265 |
| 73,728 | 0 | 14,675 | 14,689 | 14,565 | 14,491 |
| 90,112 | 0 | 14,813 | | | |
| 114,688 | 0 | | | 14,824 | |
| 131,072 | 0 | | | | 14,839 |
| 131,072 | 1 | | | 14,791 | |
| 131,072 | 2 | 14,799 | | 14,612 | 14,414 (window 1,024) |
| 163,840 | 2 | | | 14,791 | |
| 163,840 | 4 | 14,598 | | | |
| 192,512 | 2 | | | | 14,765 |
| 192,512 | 5 | 14,604 | | | |

A server grows while it works: 54 MiB over the short workloads at 32,768, 91 MiB over a 104k-token prompt with every
layer on the GPU, 160 to 190 MiB with layers in RAM. VRAM left on the card after the long prompt:

| Round | Left |
|---|---|
| `q4_0`, 131,072, two layers in RAM | 35 MiB |
| `q3_kv`, 131,072, two layers in RAM | 223 MiB |
| `q3_kv`, 131,072, one layer in RAM | 29 MiB |
| `q2_kv` / `q3_kv`, 131,072, every layer on the GPU | 64 MiB |
| `q3_kv`, 163,840, two layers in RAM (150k-token prompt) | 35 MiB |
| `q2_kv` / `q3_kv`, 192,512, two layers in RAM (150k-token prompt) | 42 MiB |

## The largest context

With every layer on the GPU, a document that nearly fills the context, 24 needles:

| Cache | Context | After load | Prompt speed | Needles |
|---|---|---|---|---|
| `q4_0` | 90,112 | 14,813 MiB | 1,893 tok/s (87,956 tokens) | 24 of 24 |
| `q4_0` | 98,304 | 14,882 MiB | 201 tok/s | 24 of 24 |
| `q3_kv` | 114,688 | 14,824 MiB | 1,808 tok/s (112,246 tokens) | 24 of 24 |
| `q3_kv` | 122,880 | 14,876 MiB | 191 tok/s | 24 of 24 |
| `q2_kv` / `q3_kv` | 131,072 | 14,839 MiB | 1,790 tok/s (128,439 tokens) | 24 of 24 |

The two rows at about 200 tok/s loaded, then ran past the card's memory on the full prompt. At this desktop state
the limit is a load of about 14,840 MiB. The next step above 131,072 was not tried for the 2/3-bit pair.

With two expert layers in RAM, which is what `full` runs today, the contexts are 131,072, 163,840 and 192,512, each
with 35 to 42 MiB left after a long prompt (tables above and below).

## Speed

### 32,768 context, every layer on the GPU

Tokens per second pooled over the requests (three seeds per workload, two rounds; `q4_kv` one round):

| Workload | `q4_0` | `q4_kv` | `q3_kv` | `q2_kv` / `q3_kv` |
|---|---|---|---|---|
| think | 165.2 | 160.9 | 160.7 | 165.5 |
| code (7,027-token prompt) | 185.8 | 189.3 | 176.6 | 187.9 |
| copy | 292.1 | 283.6 | 284.0 | 298.7 |
| ms per pass: think / code | 14.29 / 13.99 | 14.86 / 13.93 | 14.48 / 14.69 | 14.67 / 14.04 |
| tokens per pass: think / code | 2.36 / 2.60 | 2.39 / 2.64 | 2.33 / 2.59 | 2.43 / 2.64 |
| the 7,027-token prompt | 2,112 tok/s | 2,109 tok/s | 2,057 tok/s | 2,129 tok/s |

Each cache writes its own text for a seed, the same in every round, and the time of a pass depends on that text, so
the decode columns differ by what three texts differ: no cache is reliably faster or slower. `q3_kv` without the
window measured 165.4 / 187.5 / 260.7 and 2,151 tok/s on the prompt (one round, previous build).

### Prompt speed by depth, every layer on the GPU

The first request of a retrieval run: one long document.

| Prompt tokens | `q4_0` | `q3_kv` | `q2_kv` / `q3_kv` | `q4_kv` |
|---|---|---|---|---|
| 30,852 | 1,968 | 1,843 (window 1,024) | 1,859 (window 1,024) | |
| 63,533 | 1,995 | 1,842 (window 1,024) | 1,852 (window 1,024) | |
| 71,814 | | 1,911 | 1,915 | 1,921 |
| 87,956 | 1,893 | | | |
| 112,246 | | 1,808 | | |
| 128,439 | | | 1,790 | |

The rows marked "window 1,024" are the previous build, which looked every read up in the window's table (7% behind
`q4_0`). The final build skips the lookup for cells older than the window with one compare: 1,911 tok/s at 71,814
tokens, 4% behind `q4_0` at 63,533.

### 131,072 context

A 103,803-token prompt, then 1,200 tokens of thinking, three seeds on the cached prompt:

| Cache | Layers in RAM | Prompt | Decode | ms per pass | Tokens per pass | VRAM left |
|---|---|---|---|---|---|---|
| `q4_0` | 2 | 866 tok/s | 105.8 tok/s | 28.10 | 2.97 | 35 MiB |
| `q3_kv` | 2 | 853 tok/s | 113.9 tok/s | 29.82 | 3.40 | 223 MiB |
| `q3_kv` | 1 | 1,274 tok/s | 122.9 tok/s | 29.46 | 3.62 | 29 MiB |
| `q2_kv` / `q3_kv` | 0 | 1,835 tok/s | 153.9 tok/s | 19.06 | 2.93 | 64 MiB |

Every expert layer that goes back to the GPU is worth far more than the cache type costs.

### 163,840 and 192,512 context

| Context | Cache | Layers in RAM | Prompt (149,567 tokens) | Decode | Document of the retrieval run |
|---|---|---|---|---|---|
| 163,840 | `q3_kv` | 2 | 812 tok/s | 101.2 tok/s | 160,818 tokens at 812 tok/s |
| 163,840 | `q4_0` | 4 | not run | not run | 160,818 tokens at 729 tok/s |
| 192,512 | `q2_kv` / `q3_kv` | 2 | 813 tok/s | 101.6 tok/s | 189,407 tokens at 808 tok/s |
| 192,512 | `q4_0` | 5 | not run | not run | 189,407 tokens at 674 tok/s |

## Quality

`llama-kv-eval` scores the second half of one long chunk of text and keeps the top-32 log-probabilities of every
position; `analysis/kvcmp.py` compares two runs position by position. dNLL is the difference in negative
log-likelihood of the true token (0.001 is 0.1% of perplexity), with its standard error. KL is the mean divergence
of the two token distributions. `q8_0` against F16 gives KL 0.004: that is the floor on this model, whose sparse
attention answers any small change. Texts: prose is a software manual, code is llama.cpp source (`run/mkdata.sh`).

Against `q4_0` directly, with the window the build picks for the context:

| Set | scored tokens | `q3_kv` | `q2_kv` / `q3_kv` | `q4_kv` |
|---|---|---|---|---|
| prose, 32,768 | 16,384 | +0.0014 ± 0.0012 | +0.0031 ± 0.0014 | +0.0015 ± 0.0013 |
| code, 32,768 | 32,768 | +0.0019 ± 0.0012 | +0.0058 ± 0.0015 | -0.0013 ± 0.0011 |
| prose, 65,536 | 32,768 | -0.0010 ± 0.0010 | +0.0005 ± 0.0012 (window 1,024) | |
| prose, 131,072 | 65,536 | +0.0005 ± 0.0009 | +0.0045 ± 0.0010 | 0.0000 ± 0.0008 (window 1,024) |
| code, 131,072 | 65,536 | +0.0007 ± 0.0009 | | |

Against the reference of each set (F16 at 32,768, `q8_0` above: F16 does not fit there):

Prose, 32,768 context, reference F16, perplexity 1.6179:

| Cache | perplexity | dNLL | KL | KL p99 | same top token |
|---|---|---|---|---|---|
| `q8_0` | 1.6188 | +0.0006 ± 0.0008 | 0.0042 | 0.053 | 98.7% |
| `q4_0` | 1.6178 | -0.0001 ± 0.0010 | 0.0057 | 0.092 | 98.1% |
| `q4_kv`, no window | 1.6200 | +0.0013 ± 0.0011 | 0.0060 | 0.101 | 98.1% |
| `q4_kv`, window 1,024 | 1.6201 | +0.0014 ± 0.0010 | 0.0041 | 0.067 | 98.4% |
| `q3_kv`, no window | 1.6222 | +0.0027 ± 0.0016 | 0.0118 | 0.173 | 97.5% |
| `q3_kv`, window 1,024 | 1.6200 | +0.0013 ± 0.0011 | 0.0066 | 0.104 | 98.1% |
| K `q2_kv`, V `q3_kv`, no window | 1.6293 | +0.0070 ± 0.0019 | 0.0171 | 0.278 | 96.7% |
| K `q2_kv`, V `q3_kv`, window 1,024 | 1.6228 | +0.0031 ± 0.0014 | 0.0095 | 0.146 | 97.8% |

Code, 32,768 context, two chunks, reference F16, perplexity 1.7153:

| Cache | perplexity | dNLL | KL | KL p99 | same top token |
|---|---|---|---|---|---|
| `q8_0` | 1.7161 | +0.0005 ± 0.0007 | 0.0047 | 0.068 | 98.5% |
| `q4_0` | 1.7169 | +0.0009 ± 0.0010 | 0.0092 | 0.138 | 97.9% |
| `q4_kv`, no window | 1.7176 | +0.0014 ± 0.0010 | 0.0100 | 0.156 | 97.7% |
| `q4_kv`, window 1,024 | 1.7146 | -0.0004 ± 0.0009 | 0.0074 | 0.113 | 98.0% |
| `q3_kv`, no window | 1.7266 | +0.0066 ± 0.0014 | 0.0191 | 0.278 | 96.8% |
| `q3_kv`, window 1,024 | 1.7201 | +0.0028 ± 0.0011 | 0.0123 | 0.192 | 97.4% |
| `q3_kv`, window 2,048 | 1.7191 | +0.0023 ± 0.0011 | 0.0116 | 0.173 | 97.4% |
| `q3_kv`, window 4,096 | 1.7204 | +0.0030 ± 0.0010 | 0.0106 | 0.162 | 97.7% |
| K `q2_kv`, V `q3_kv`, window 1,024 | 1.7269 | +0.0068 ± 0.0014 | 0.0201 | 0.309 | 96.7% |

Prose, 65,536 context, reference `q8_0`, perplexity 1.8492:

| Cache | perplexity | dNLL | KL | KL p99 | same top token |
|---|---|---|---|---|---|
| `q4_0` | 1.8529 | +0.0020 ± 0.0008 | 0.0072 | 0.109 | 97.9% |
| `q4_kv`, no window | 1.8534 | +0.0023 ± 0.0008 | 0.0075 | 0.115 | 97.7% |
| `q3_kv`, no window | 1.8587 | +0.0051 ± 0.0012 | 0.0137 | 0.203 | 96.9% |
| `q3_kv`, window 1,024 | 1.8524 | +0.0018 ± 0.0008 | 0.0075 | 0.110 | 97.7% |
| `q3_kv`, window 2,048 | 1.8511 | +0.0010 ± 0.0008 | 0.0073 | 0.113 | 97.7% |
| `q3_kv`, window 4,096 | 1.8523 | +0.0017 ± 0.0008 | 0.0070 | 0.105 | 97.8% |
| K `q2_kv`, V `q3_kv`, no window | 1.8682 | +0.0103 ± 0.0015 | 0.0228 | 0.336 | 96.0% |
| K `q2_kv`, V `q3_kv`, window 1,024 | 1.8539 | +0.0025 ± 0.0010 | 0.0117 | 0.174 | 97.1% |
| K `q3_kv`, V `q2_kv`, window 1,024 | 1.8566 | +0.0040 ± 0.0010 | 0.0119 | 0.182 | 97.2% |
| `q2_kv`, window 1,024 | 1.8602 | +0.0059 ± 0.0013 | 0.0157 | 0.236 | 96.8% |

Prose, 131,072 context, four expert layers in RAM, reference `q8_0`, perplexity 2.7243:

| Cache | perplexity | dNLL | KL | KL p99 | same top token |
|---|---|---|---|---|---|
| `q4_0` | 2.7243 | +0.0000 ± 0.0008 | 0.0109 | 0.143 | 96.7% |
| `q4_kv`, no window | 2.7239 | -0.0001 ± 0.0008 | 0.0120 | 0.155 | 96.5% |
| `q4_kv`, window 1,024 | 2.7243 | +0.0000 ± 0.0007 | 0.0087 | 0.112 | 97.0% |
| K `q3_kv`, V `q4_kv`, window 1,024 | 2.7302 | +0.0022 ± 0.0008 | 0.0114 | 0.148 | 96.6% |
| `q3_kv`, no window | 2.7436 | +0.0071 ± 0.0011 | 0.0222 | 0.286 | 95.3% |
| `q3_kv`, window 1,024 | 2.7309 | +0.0024 ± 0.0008 | 0.0130 | 0.169 | 96.2% |
| `q3_kv`, window 2,048 | 2.7283 | +0.0015 ± 0.0008 | 0.0124 | 0.162 | 96.3% |
| `q3_kv`, window 4,096 | 2.7257 | +0.0005 ± 0.0008 | 0.0117 | 0.150 | 96.6% |
| K `q2_kv`, V `q3_kv`, window 1,024 | 2.7384 | +0.0052 ± 0.0010 | 0.0207 | 0.267 | 95.3% |
| K `q2_kv`, V `q3_kv`, window 4,096 | 2.7367 | +0.0046 ± 0.0010 | 0.0182 | 0.240 | 95.7% |

Code, 131,072 context, four expert layers in RAM, reference `q8_0`, perplexity 1.3957:

| Cache | perplexity | dNLL | KL | KL p99 | same top token |
|---|---|---|---|---|---|
| `q4_0` | 1.3937 | -0.0014 ± 0.0008 | 0.0118 | 0.230 | 98.2% |
| `q3_kv`, window 1,024 | 1.3970 | +0.0009 ± 0.0009 | 0.0142 | 0.288 | 98.1% |
| `q3_kv`, window 4,096 | 1.3946 | -0.0008 ± 0.0009 | 0.0132 | 0.262 | 98.2% |

How to read it:

- Without the window a width costs more the longer the context is (`q3_kv`: +0.0027, +0.0051, +0.0071). With it
  the cost stays where `q4_0` is.
- The window is worth about one bit: 3 bits with it score like `q4_0`, 2-bit keys with it like 3 bits without.
- The window has to grow with the context. At 131,072 the step from 1,024 to 4,096 cells is worth 0.002 on both
  texts; up to 65,536 it is worth nothing. That is why the build picks the size from the context.
- Every pair of the three types, without the window, is in `DESIGN.md` (65,536 context).

## Retrieval

24 sentences of the form "the code for X is N" are spread through a document; each is then asked for in its own
request (thinking off, temperature 0), and the reply has to contain the six digits. Needles found of 24:

| Tokens before the question | Context | `q4_0` | `q3_kv` | `q2_kv` / `q3_kv` | `q4_kv` |
|---|---|---|---|---|---|
| 30,808 | 73,728 | 24 | 24 (window 1,024) | 24 (window 1,024) | |
| 63,502 | 73,728 | 24 | 24 (window 1,024) | 24 (window 1,024) | |
| 71,770 | 73,728 | | 24 | 23 | 24 |
| 87,912 | 90,112 | 24 | | | |
| 96,301 | 98,304 | 24 | | | |
| 112,202 | 114,688 | | 24 | | |
| 119,664 | 122,880 | | 24 | | |
| 128,395 | 131,072 | 24 | 24 (window 1,024) | 24, and 24 (window 1,024) | |
| 160,774 | 163,840 | 23 | 24, and 23 (window 1,024) | | |
| 189,363 | 192,512 | 24 | | 23, and 23 (window 1,024) | |

Each miss returned the number of another needle. `q4_0` misses one at 160,774 tokens as well, so a single miss at
that length is the model. The 2/3-bit pair missed in three of its seven runs, one needle each.

## Checks

- `test-backend-ops`, Vulkan against the CPU implementation, operations `FLASH_ATTN_EXT`, `LIGHTNING_INDEXER`,
  `SET_ROWS`, `GET_ROWS`, `CPY` on the final build: 8,668 cases passed, none failed. 1,012 cases are not supported
  by the Vulkan backend and stay on the CPU; 30 of them involve the new types, all plain copies (`CPY`). 110 of the
  passed cases are the window: K/V row lists, grouped queries, a ring that has wrapped, a ring that holds the newest
  cells. `test-quantize-fns` passes for the three types.
- `q4_0` is untouched: the repository's perplexity gate (`gate/ppl.txt`, 4,096 context) gives 1.5542 ± 0.0146 on the
  build without patches `0007`-`0011` and on the build with them, the same in every chunk (`run/gateppl.sh`).
- The quality run of `q3_kv` at 32,768 context was repeated on the final build and equals the previous build's
  token for token (KL 0).
- Patches `0001`-`0011` applied to `BASE` give the tree that was built and measured (same git tree id).
- Slot save and restore (`run/statetest.sh`, 16,384 context, no drafting, window off): `q4_0` and `q3_kv` continue
  bit-identically after a restore. With `q2_kv` keys the continuation had the same 40 tokens with log-probabilities
  0.03 apart on average. That is not the cache: the state file is byte-identical after save, restore and save.
  Qwen4 rebuilds its pooled indexer keys after a restore, and the fused Vulkan kernels round a few of them
  differently from the token-by-token path (2 of 15,000 keys here; 5 with `q4_0`, where the output happened to stay
  the same; none with `GGML_VK_DISABLE_FUSION=1`). It is a property of the build before these patches.
- With the window, a restored slot holds the quantized cache only (state files are unchanged), so until the window
  has filled again the last tokens are read at the cache's precision: 35 of 40 tokens the same as the live run,
  log-probabilities 0.045 apart on average.

## Not tested

- `-ub 512`, the `desk` mode's size, `--kv-offload-dir`, context shift, more than one slot or sequence.
- A model other than Qwen4. The window is wired into the generic attention path as well, and covered there by
  `test-backend-ops` only.
- The CPU backend on the model, and ARM. The CPU code is plain C and is the reference in `test-backend-ops`; its
  speed was not measured. The phone engine's llama.cpp (`6a72ead81`) is older than `BASE`; the patches were not
  ported to it.
- The whole of `test-backend-ops`: only the operations listed above.
- Windows above 4,096 cells, and a window of `q8_0` rows (half the memory and half the read cost).
- The 2/3-bit pair on code at 131,072 context, and any context above 192,512.
- The card without the desktop: every limit here has 1,310 MiB taken by it.
- `-bs` with the new types, apart from the launcher runs above (one run each). `full` with every layer on the GPU.

## Files

| File | What it is |
|---|---|
| `DESIGN.md` | The format, and the experiments behind each choice. |
| `run/` | The scripts as they ran, with paths changed to this repository's layout. `env.sh` and `cfg.sh` hold the settings; `queue-a.sh` to `queue-f.sh` are the measurement runs in order. `speed.tsv`, `needle.tsv` and `vram.tsv` are every row they wrote. |
| `run/mkdata.sh` | Builds the test texts; `data.sha256` has the checksums of the ones used. |
| `analysis/kvcmp.py`, `speedsum.py` | The tables above, from the `llama-kv-eval` outputs (670 MB, not in the repository) and from the rows. |
| `analysis/kvsim.py`, `sweep.py`, `results-*.tsv` | The offline design experiments and their rows. |
| `results/quality-*.txt` | `kvcmp.py` output for every quality set. |
| `results/queue-*.log` | What each queue printed. |
| `run/install-gate.sh`, `launcher-test.sh`, `deeptest.sh`, `results/launcher-full.txt` | The checks of the launcher change and what they printed. |

`queue-d.sh` was stopped after its first rounds to rebuild with the one-compare window check; `queue-d0.sh` checked
that build and `queue-d2.sh` ran the rest. Two of the earlier rounds ran while another program used the CPU
(`l131-k2v3w-m2` and `l131-k3v3w-m1` in `speed.tsv`); they were run again and are not in the tables. The error in
`queue-a.log` is from a script that was edited while the queue ran; that round's rows are complete.
