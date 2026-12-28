# Ember Engine's speed work on the Vulkan stack: results on Muse Glimmer 1.5, December 27

Ember Engine v2.2.0 runs the same model on an RTX 5070 Ti with its own CUDA kernels and reports 250-300 tok/s. Four
of its techniques were candidates for this stack (llama.cpp `6a72ead81` with the patches of this folder, Vulkan,
RX 9070 XT with 16,304 MiB, RADV). The stack was measured first, each technique was then judged on those numbers,
and one was ported. How to run everything again is in [`README.md`](README.md).

All figures are with the launcher's flags at 65,536 tokens of context, the `q3_kv` cache and the K/V on the card
unless a row says otherwise. The desktop held 1,140-1,270 MiB of VRAM during the runs.

## Summary

| Technique in Ember | Decision | Why |
|---|---|---|
| 1-bit screen in front of the drafter's output head | Not ported | The head is 2.1 ms of a 37 ms round. The best case is about 4% for 161 MiB of VRAM and new shaders. |
| Speculative tree | **Ported** as `--spec-draft-tree 6` (patch `0013`) | +12% on sampled chat with the same rows per pass, the same VRAM and the same output. |
| Checking 16 rows at a time | Not ported | 9 to 16 rows take 57-59 ms a pass against 30 ms for 6. No tree of 16 keeps twice the tokens. |
| Rejection sampling over the tree | Not ported | The tree checked by matching is already exact for sampling. Rejection would add about 4% on sampled chat only. |
| Vision encoder without VRAM | Not started | No vision projector file for this model is on the machine. A plan is below. |

Writing speed with the launcher's drafting (n-gram drafting, then the drafter), chain → tree of 6 rows:

| | Chain | Tree | |
|---|---|---|---|
| Sampled chat, 8 requests of 500 tokens | 59.4 tok/s | 66.7 tok/s | +12% |
| Code at temperature 0, 2 requests of 500 tokens | 74.2 tok/s | 77.0 tok/s | +4% |
| Summaries of a 55,000-token document, sampled | 50.0 tok/s | 54.5 tok/s | +9% |
| Summaries of a 100,000-token document, K/V in system memory, sampled | 38.1 tok/s | 39.7 tok/s | +4% |
| VRAM of the server after loading | 14,053 MiB | 14,054 MiB | |
| VRAM of the server at its peak, 55,000 tokens read | 14,207 MiB | 14,207 MiB | |

## The stack before any change

**Time of one pass of the main model by the rows it checks** (`vbench`, ms):

| Rows | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 12 | 16 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2,048 tokens in the context | 24.4 | 25.6 | 26.8 | 28.1 | 28.1 | 29.7 | 31.7 | 33.2 | 57.2 | 57.6 | 58.1 | 59.2 |
| 32,768 tokens | 27.7 | 31.5 | | 35.0 | | 41.9 | | 46.2 | | | 74.5 | 75.4 |

Up to 8 rows a pass costs about 1.3 ms a row. From 9 rows the matrix kernels change (matrix times matrix instead
of matrix times vector per row) and the pass costs twice as much.

**One drafting round** with the drafter alone and drafts of 5 tokens is 35-37 ms: 29.7 ms for the 6-row pass of the
main model, 6.0 ms for the drafter and 0.5 ms to hand the drafter the main model's hidden states. Inside the
drafter's 6.0 ms (Vulkan perf logger): the output head (202,048 x 6,656, Q6_K) 2.1 ms, the 5 layers 3.6 ms, the
top-16 and the selector under 0.1 ms. With 16 rows the drafter takes 9.7 ms, 2.6 of them in the head.

**Kept drafted tokens by position**, sampled chat, chain of 5: 64%, 36%, 22%, 14%, 10%, which is 2.25 tokens a
pass. Drafts of 7 tokens cost 38.4 ms a round and drafts of 15 cost 67 ms and are slower overall (27-55 tok/s).

**Where the first drafted token goes wrong.** The selector's first choice for slot 1 is the main model's token
58-61% of the time, its second choice 13-15%, its third 6%, and in 6% of rounds the token is not among its 16
candidates.

**VRAM of the server**, MiB, with the drafter: 14,053 after loading and 14,207 at the peak with 55,000 tokens
read at 64K; 14,281 and 14,497 at 128K; 14,683 and 14,877 at 256K (the last two from
[`bench/kv-offload`](../kv-offload/RESULTS.md), measured the same day). Without the drafter at 64K: 12,976 after
loading. With the desktop at 1,200 MiB that leaves about 900 MiB free at 64K with the drafter.

## 1-bit screen in front of the drafter's output head: not ported

Ember screens the 202,048 rows of the output head with a 1-bit copy and computes the exact logits of the
survivors only. Here the whole head costs 2.1 ms of a 37 ms round. A screen that removed 70% of that would save
1.5 ms, about 4%, and would need a second copy of the head (161 MiB of VRAM at 1 bit, where 900 MiB are free), a
new matrix kernel and a sparse second stage. A copy in system memory would be read over the bus every round, which
costs more than the head does now. The main model's own 30 ms pass is where the time is, and the screen does not
touch it.

## Speculative tree: ported

### Which tree

`treesim.py` replays drafting policies on the lattices of real rounds and scores them against the tokens the main
model went on to write. Rounds of 8 sampled chat requests and 2 code requests, tokens kept per round:

| Rows per pass | Chain | Tree | Predicted from the pass times |
|---|---|---|---|
| 6, chat | 1.11 | 1.38 | 59.0 → 66.4 tok/s |
| 6, code | 1.69 | 1.90 | 75.0 → 80.9 tok/s |
| 16, chat | | 1.95 | 45 tok/s |
| 16, code | | 2.66 | 56 tok/s |

A tree of 16 rows keeps more tokens but pays the 59 ms pass, so it loses to 6 rows. Widths 5 and 6 predict the
same speed. The tree's shape follows Ember's greedy tree kernel: a node's children are as likely as
softmax(beta x score), and the open child with the largest product along its path is added next. Beta 0.5 was the
best value on chat and within 1% of the best on code.

### How it maps to llama.cpp

Ember copies the kept path's K/V into place after each round. llama.cpp does not need the copy: cells of the cache
are not ordered, and the attention reads lists of cells. A tree is one batch in which every leaf has a sequence of
its own, a node carries the sequences of the leaves below it and sits at position `pos0 + depth`. The text so far
stays in the slot's sequence, and a new call, `llama_memory_seq_inherit`, lets the tree's rows attend to it. After
the check the kept path is added to the slot's sequence and the leaf sequences are removed, which frees the
other nodes' cells.

Checking is by matching. At each node the sampler draws from that row's logits exactly as it does without
drafting, and the walk continues only while the drawn token is one of the node's children. So the output is
distributed as without drafting at any temperature, and no proposal probabilities are involved.

### Costs found on the way and removed

| Cost | Cause | Now |
|---|---|---|
| 215 MiB more VRAM | The sequences of the branches raised `n_seq_max`, which sizes the sliding-window cache (46.6 → 253.8 MiB) | A single cache takes any sequence id, as `llama_context::decode` already allows. Same VRAM as the chain. |
| 2 ms a pass | The graph was rebuilt on two passes out of three, because the number of leaves changed (819 of 2,441 passes reused the graph) | Every tree uses the same number of sequences. 2,377 of 2,441 reused. |
| 4 ms a pass at 55,000 tokens, 7 ms at 100,000 | The attention mask was built in full for every branch | The rows of a tree share one pass over the prefix. |

What is left is 0.6 ms a pass (37.6 against 37.0 ms at a short context, 45.2-45.5 against 44.6-44.9 ms with
55,000 tokens in the context, drafter alone, 6 rows every pass).

### Speed

The drafter alone (`--spec-type draft-dflash2`), sampled chat, 8 requests of 500 tokens with seeds 1 and 2. The
chain was run before and after the trees (60.6 and 60.8 tok/s):

| | Chain of 5 | Tree, 5 rows | Tree, 6 rows | Tree, 8 rows |
|---|---|---|---|---|
| Tokens per pass | 2.25 | 2.39 | 2.57 | 2.79 |
| First drafted position kept | 64% | 80% | 83% | 86% |
| Time of a pass | 37.0 ms | 34.8-36.4 ms | 37.6 ms | 41.3 ms |
| Sampled chat | 60.6 tok/s | 67.6 tok/s | 68.2 tok/s | 67.5 tok/s |
| Code at temperature 0 (2 requests) | 74.2 tok/s | 80.0 tok/s | 77.2 tok/s | 78.3 tok/s |

The three widths are within the noise of each other. 6 rows is what the launcher's chain already checks, so the
pass, the buffers and the VRAM stay as they are.

With the launcher's drafting (`ngram-mod,draft-dflash2`) the tree is used whenever the drafter drafts, and n-gram
drafts stay chains: sampled chat 59.4 → 66.7 tok/s, code 74.2 → 77.0 tok/s. Six temperature 0 texts written a
second time in the same server, where n-gram drafting does most of the work: 130 → 148 tok/s on average, the two
texts that are almost all n-gram drafts 226 → 223 and 126 → 123 tok/s.

Per request the gain is uneven. Text where the chain already runs long (the second code prompt, 79 → 71 tok/s)
can lose, because the two runs part at a near-tie and write different text from there. On identical text the
simulation gives the tree more kept tokens for that prompt as well (1.99 → 2.08 per round).

Long context, drafter alone, 55,000 tokens of a document in the context: sampled summaries 50.3 → 58.2 tok/s,
the summary at temperature 0 57.7 → 65.1 tok/s. With the launcher's drafting: 50.0 → 54.5 tok/s at 55,000 tokens,
and 38.1 → 39.7 tok/s at 100,000 tokens with the K/V of the 13 whole-context layers in system memory (patch
`0012`). All 8 fact questions were answered from the document in every round.

One text of 6,000 tokens at temperature 0, drafter alone, written in three parts: the tree kept 34%, 38% and 35%
of its drafted tokens in the three parts and wrote at 68.8, 73.8 and 69.2 tok/s (chain: 65.1, 68.6, 64.3). The
sliding-window cache of the 39 windowed layers (2,048 tokens, 4,096 cells) turns over more than once in that text.

### Is the output the same

**Temperature 0** (`lossless.py`, 6 prompts of 300 tokens, the two most likely tokens and their probabilities at
every step). Against the run without drafting:

| Run | Texts identical for all 300 tokens | The others part where the gap between first and second choice is |
|---|---|---|
| Chain of 5 | 0 of 6 | 0.002-0.22 in the undrafted run, 0.004-0.05 in the drafted one |
| Tree, 6 rows | 2 of 6 | 0.004-0.23 and 0.02-0.27 |
| Tree, 5 rows | 1 of 6 | 0.002-0.23 and 0.007-0.06 |
| Tree, 4 rows | 2 of 6 | 0.002-0.23 and 0.02-0.03 |

The gaps are differences of log-probability. In every tree run each run's token at the parting step is the other
run's second choice. The chain has one text where it is not.

These gaps are not all small, so `llnoise.py` measured how far the gap moves between two runs while they still
write the same text: the median is 0.07, 90% of steps are under 0.19-0.23 and 99% under 0.38-0.52, the same for
the chain and for every tree. A row that attended to a cell it must not see would move every step by far more.
The README of this folder reports the same for the chain before this work (gaps up to 0.48).

**Sampling** (`seedcmp.py`). Matching uses the request's own random stream once per token, so with the same seed
a drafted run writes the text of plain sampling until rounding moves one draw. Against plain sampling read in the
same batches, the chain shares the first 237 characters on average over 8 requests and the trees 242 to 260, and
chain and tree part from plain sampling at the same character in 5 of the 8 requests. Two chain runs give
identical texts.

## Checking 16 rows at a time: not ported

Ember checks 16 rows a pass because its kernels make a 16-row pass cheap. Here 9 to 16 rows cost 57-59 ms against
29.7 ms for 6, and the drafter's own pass grows from 6.0 to 9.7 ms. A tree of 16 would have to keep twice the
tokens of a tree of 6, and it keeps 1.4 times as many (1.95 against 1.38 on chat). Even with a 16-row pass at the
price of 8 rows it would not win on this card.

## Rejection sampling over the tree: not ported

Ember draws the children of a node from the drafter's distribution and accepts them by recursive rejection
sampling, which keeps a drafted token more often than matching when the two distributions are close.

- llama.cpp already has the chain form (`--spec-draft-sampling probabilistic`). On 8 sampled chat requests it
  kept the first drafted token 65% of the time against 58% for matching, and wrote 67.7 against 63.5 tok/s. A
  flatter proposal (temperature x 1.5 and x 2) was worse.
- The tree with matching keeps the first position 83% of the time, so it already beats chain rejection.
- `rejsim.py`, from the recorded lattices and the distributions the tokens were drawn from: with 3 children the
  first position is kept 77.4% of the time by matching and 80.4% by rejection. Carried through the depths that is
  about 4-5% more tokens per pass on sampled text and nothing at temperature 0.
- The reason it is small: with the server's sampler settings the main model's distribution is peaked (a median of
  2 tokens with any probability at the first slot, the top one at 0.76 on average), so the best three candidates
  already cover most of it.

It needs children drawn at random, the proposal probabilities of every node and a residual distribution in the
sampler, and it puts the exactness of sampled output on new code. It can be added on top of the tree later.

## Vision encoder without VRAM: not started

`glimmer-stack` loads no vision projector and no projector file for this model is on the machine, so neither the
VRAM nor the encoding time could be measured. With 900 MiB free at 64K next to the drafter, a projector of about
925 MiB cannot stay loaded, so the question is real.

Ember keeps the encoder's weights in host memory and copies one matrix at a time to the card. Patch `0012` of
this folder already gives the Vulkan backend a buffer type in system memory that the card reads in place
(`ggml_backend_dev_sysmem_buffer_type`), and `mtmd` loads its weights into whatever buffer type it is given. The
plan that follows from that:

1. Load the projector's weights into the system-memory buffer type: no VRAM held, and each weight is read once
   per image over the bus.
2. Allocate the encoder's working buffers at the first image and free them after each one.
3. Keep the encoded embeddings in a host-side cache keyed by a hash of the image.

It needs the projector file to be tested.

## What is installed

- `patches/0013` (the tree) and `patches/0014` (the two measurement hooks) for llama.cpp `6a72ead81`.
- The build with patches `0001`-`0014` in `~/.local/opt/glimmer-llama-tree`, next to the earlier builds.
- `launcher/glimmer-stack` in this folder starts that build and passes `--spec-draft-tree 6` in all three modes.
  `GLIMMER_TREE=0 glimmer-stack` drafts a chain as before, `GLIMMER_TREE=4` or `5` uses a narrower tree, and
  `GLIMMER_BUILD=kvoff glimmer-stack` starts the build before this one.
- The launcher in `~/.local/bin` was not changed.

The launcher of this folder was started in each mode on a test port (`run/launchertest.sh`), with the desktop
holding 1,220 MiB of VRAM, and asked two questions each time:

| Start | Build it ran | Tree flag | K/V | VRAM of the server |
|---|---|---|---|---|
| `--64k` | `glimmer-llama-tree` | `--spec-draft-tree 6` | on the card | 14,151 MiB |
| `--128k` | `glimmer-llama-tree` | `--spec-draft-tree 6` | 1 layer in system memory | 14,352 MiB |
| `--256k` | `glimmer-llama-tree` | `--spec-draft-tree 6` | 10 layers in system memory | 14,279 MiB |
| `GLIMMER_TREE=0 ... --64k` | `glimmer-llama-tree` | none | on the card | |
| `GLIMMER_TREE=4 ... --64k` | `glimmer-llama-tree` | `--spec-draft-tree 4` | on the card | |
| `GLIMMER_BUILD=kvoff ... --64k` | `glimmer-llama-kvoff` | none | on the card | 14,151 MiB |
| `GLIMMER_DRAFT=ngram ... --64k` | `glimmer-llama-tree` | none | on the card | 13,067 MiB |

All seven gave the right answers (`391` and the three colours).
