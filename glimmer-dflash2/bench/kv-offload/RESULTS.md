# K/V cache in system memory: results on Muse Glimmer 1.5, December 27

Muse Glimmer 1.5 has 52 layers. 39 look back 2,048 tokens and keep a small K/V cache. 13 attend to the whole
context, and their `q3_kv` K/V is what grows with it: 2,704 bytes per token, 169 MiB at 65,536, 338 MiB at
131,072, 676 MiB at 262,144. Patch `0012` of this folder lets that K/V live in system memory that the card reads
in place (`--kv-offload-dir`). It is the Vulkan part of the Qwen4 patch
([`bench/kv-offload`](../../../bench/kv-offload/RESULTS.md)) with the llama.cpp side written for this model's
cache.

This file compares the K/V **on the card** (`off`, what `glimmer-stack` ran until now) with the K/V **in system
memory** (`pinned`), both with `-ctk q3_kv -ctv q3_kv` and the launcher's flags, on the RX 9070 XT (16,304 MiB,
RADV). How to run it again is in [`README.md`](README.md).

## Summary

With the DFlash2 drafter, on the card → in system memory:

| | 65,536 context | 131,072 | 262,144 |
|---|---|---|---|
| VRAM of the server after loading | 14,054 → 13,884 MiB | 14,281 → 13,942 MiB | 14,683 → 14,008 MiB |
| VRAM of the server at its peak, context full | 14,206 → 14,036 MiB | 14,497 → 14,158 MiB | 14,877 → 14,336 MiB |
| Short chat, 1,500 tokens written | 56.5 → 58.9 tok/s | 59.1 → 59.4 tok/s | 58.9 → 58.3 tok/s |
| Short code prompt, 1,500 tokens written | 81.8 → 86.0 tok/s | 85.8 → 86.4 tok/s | 85.8 → 84.7 tok/s |
| Document read into the context | 56,784 tokens | 119,648 tokens | 243,690 tokens |
| Reading it | 951 → 956 tok/s | 891 → 866 tok/s | 524 (over the card) → 723 tok/s |
| One pass while writing with it in the context | 43.2 → 48.4 ms | 49.3 → 61.1 ms | 60.4 → 87.8 ms |
| Writing with it in the context | 57.0 → 50.9 tok/s | 48.3 → 39.0 tok/s | 38.2 → 26.3 tok/s |
| Facts found in the document | 8 of 8, 8 of 8 | 8 of 8, 8 of 8 | 8 of 8, 8 of 8 |

Without the drafter (n-gram drafting only), on the card → in system memory:

| | 65,536 context | 131,072 | 262,144 |
|---|---|---|---|
| VRAM of the server after loading | 12,976 → 12,806 MiB | 13,235 → 12,896 MiB | 13,701 → 13,025 MiB |
| VRAM of the server at its peak, context full | 13,102 → 12,932 MiB | 13,424 → 13,085 MiB | 14,002 → 13,326 MiB |
| Short chat / short code prompt | 40.9 → 40.6 / 41.9 → 42.0 tok/s | 41.2 → 41.1 / 42.3 → 42.3 tok/s | 41.2 → 41.1 / 42.3 → 42.2 tok/s |
| Reading the document | 999 → 1,002 tok/s | 901 → 888 tok/s | 742 → 725 tok/s |
| One pass while writing with it in the context | 26.0 → 36.4 ms | 27.7 → 48.5 ms | 29.7 → 74.0 ms |
| Writing with it in the context | 38.5 → 27.5 tok/s | 36.3 → 20.7 tok/s | 33.7 → 13.5 tok/s |
| Facts found in the document | 8 of 8, 8 of 8 | 8 of 8, 8 of 8 | 8 of 8, 8 of 8 |

The desktop held 1,000 to 1,160 MiB of the card during these rounds (1,470 in the first on-card round at 64K,
which also had another program on 0.6 CPU cores: its short chat and code figures are low for that reason).

- **The output is the same bit for bit.** `llama-kv-eval` wrote the same file byte for byte with the K/V on the
  card, in system memory, and with 6 of the 13 layers in system memory. At temperature 0 the code text, the
  summary and all eight fact answers were the same in each of the six pairs of rounds.
- **It takes the K/V off the card**: 170 MiB at 64K, 339 at 128K, 675 at 256K, after loading and at the peak. The
  same amount of RAM is used instead (it shows as system memory on the card, not as memory of the process).
- **A short conversation and reading a prompt cost nothing.** Short chat and code are within 2% either way, and
  the prompt speed within 3%.
- **Writing with a long context is slower.** These 13 layers do dense attention: every pass reads all the K/V
  that is in use. From system memory that goes over the bus, and the slot of this board is PCIe 3.0 (8 GT/s x16,
  where the card could do 32 GT/s). A pass without the drafter takes 0.18 ms more per 1,000 tokens in the
  context: 44 ms more for the 628 MiB in use at 243,690 tokens, which is 14.8 GB per second, about what a PCIe 3.0
  x16 link carries. A pass with the drafter takes 0.09 to 0.11 ms more per 1,000 tokens. On Qwen4 the same patch costs nothing, because its sparse layers read about
  2,048 cached tokens per pass whatever the context holds.
- **So the K/V should move only when the card is short of VRAM, and only as much as it is short.**
  `LLAMA_KV_OFFLOAD_LAYERS=n` moves the first n of the 13 layers. The cost follows the share that moved: at 256K
  with 243,690 tokens, 60.4 ms a pass with none moved, 73.1 with 6, 87.8 with all 13.
- **What it buys is the drafter at 256K, and room at 128K.** On the card, 256K with the drafter needs 15,200 MiB
  free: the desktop may hold 1,100 MiB. In the on-card round here it held 1,030 and the server ran over the card
  while reading the document (818 tok/s fell to 344 after 115,000 tokens). With the K/V in system memory the same
  round kept 723 tok/s with 970 MiB of the card to spare. With the desktop at 1,300 MiB the launcher had to drop
  the drafter at 256K before (41 tok/s in a short chat); now it keeps it (58).
- **Past 256K**: 524,288 loads with the K/V in system memory (1,352 MiB of RAM). Without the drafter it ran to the
  end: a 499,706-token document read at 549 tok/s, 8 of 8 facts found, 13,839 MiB of VRAM at the peak, nothing
  pushed off the card. Writing at that depth is slow, 7.5 tok/s (133 ms a pass). With the drafter it loads (the
  server adds 14,136 MiB) and a short chat runs at 57 tok/s, but in the one round tried it ran over the card as the
  document went in, with the desktop at 1,340 MiB and a video playing, and was stopped at 318,000 tokens. On the
  card this K/V would take 1,352 MiB more, which was not free here (not run). The launcher has no mode for it.

## What the launcher does with it

`glimmer-stack` decides at each start (`GLIMMER_KVOFF=auto`, the default). It reads the free VRAM and moves as
many of the 13 layers as it takes to fit the drafter with 400 MiB to spare: none when everything fits on the card,
all 13 when that is what keeps the drafter. When the drafter has no room either way, it does the same for the
server without it. It prints what it chose. `GLIMMER_KVOFF=1` moves all 13 layers whatever is free,
`GLIMMER_KVOFF=0` keeps the K/V on the card. The K/V stays on the card by itself when less RAM is available than
the K/V and 4.6 GiB more, and with `GLIMMER_KV=q8_0`.

MiB of free VRAM a start needs (the server's peak with the context full, plus about 150):

| | all 13 layers in system memory | all on the card | all on the card, until now |
|---|---|---|---|
| 64K with the drafter / without | 14,200 / 13,100 | 14,370 / 13,270 | 14,400 / 13,300 |
| 128K with the drafter / without | 14,350 / 13,250 | 14,690 / 13,590 | 14,650 / 13,600 |
| 256K with the drafter / without | 14,500 / 13,500 | 15,180 / 14,180 | 15,200 / 14,100 |

What a start chooses, by the free VRAM (the card has 16,304 MiB; layers moved, and whether the drafter loads):

| Free VRAM | Desktop holds | 64K | 128K | 256K |
|---|---|---|---|---|
| 15,400 MiB | 900 | 0, drafter | 0, drafter | 4, drafter |
| 15,200 | 1,100 | 0, drafter | 0, drafter | 8, drafter |
| 15,000 | 1,300 | 0, drafter | 4, drafter | 12, drafter |
| 14,800 | 1,500 | 0, drafter | 12, drafter | 13, drafter |
| 14,500 | 1,800 | 13, drafter | 13, drafter | 13, drafter |
| 14,300 | 2,000 | 13, drafter | 0, no drafter | 6, no drafter |
| 13,700 | 2,600 | 0, no drafter | 12, no drafter | 13, no drafter |
| 13,300 | 3,000 | 13, no drafter | 13, no drafter | refuses to start |

The 400 MiB are there because a start that only just fits runs over the card once the desktop takes a little
more. The round with 6 layers moved shows it: by the launcher's figures it had 23 MiB to spare, a video was
playing in a browser, and the prompt speed fell from 993 tok/s to between 456 and 666 after 70,000 tokens (548 for
the whole document, where the round with all 13 layers moved kept 723).

Keeping the drafter by moving the K/V is the better trade for most of what a 256K server is asked. With all 13
layers moved and the drafter, writing is faster than on the card without the drafter (the choice the launcher had
before) up to about 125,000 tokens in the context for prose (2.3 tokens a pass) and at any length for code (3.1
tokens a pass). Past that, for prose, the server without the drafter and with the K/V on the card writes faster:
33.7 against 26.3 tok/s at 243,690 tokens. `GLIMMER_DRAFT=ngram GLIMMER_KVOFF=0 glimmer-stack --256k` starts that
one.

## Rounds

One round is one server start. `gctx.py` asks a chat and a code prompt with nothing else in the context (1,500
tokens each, seeds 1 and 2), then reads a document with eight one-line facts in it and writes a 256-token summary
three times (seeds 1 and 2, and temperature 0), then asks for each fact. A pass is one run of the main model: with
the drafter it checks up to five drafted tokens.

| Round | K/V | Drafting | Context | Prompt | Prompt tok/s | Chat tok/s | Code tok/s | Pass with the document | Writing with it | Facts | VRAM after load | VRAM peak | System memory on the card, load / peak | Card VRAM peak |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `A-off-64k-d` | card | drafter | 65,536 | 56,784 | 951 | 56.5 | 81.8 | 43.17 ms | 57.0 tok/s | 8/8 | 14,054 | 14,206 | 82 / 192 | 15,791 |
| `A-pin-64k-d` | system memory | drafter | 65,536 | 56,784 | 956 | 58.9 | 86.0 | 48.37 | 50.9 | 8/8 | 13,884 | 14,036 | 252 / 362 | 15,078 |
| `B-off-128k-d` | card | drafter | 131,072 | 119,648 | 891 | 59.1 | 85.8 | 49.28 | 48.3 | 8/8 | 14,281 | 14,497 | 114 / 231 | 15,653 |
| `B-pin-128k-d` | system memory | drafter | 131,072 | 119,648 | 866 | 59.4 | 86.4 | 61.08 | 39.0 | 8/8 | 13,942 | 14,158 | 453 / 570 | 15,314 |
| `B-off-256k-d` | card | drafter | 262,144 | 243,690 | 524 | 58.9 | 85.8 | 60.43 | 38.2 | 8/8 | 14,683 | 14,877 | 178 / 550 | 15,975 |
| `B-pin-256k-d` | system memory | drafter | 262,144 | 243,690 | 723 | 58.3 | 84.7 | 87.78 | 26.3 | 8/8 | 14,008 | 14,336 | 855 / 988 | 15,338 |
| `D-pin6-256k-d` | 6 layers in system memory | drafter | 262,144 | 243,690 | 548 | 56.4 | 81.8 | 73.07 | 31.6 | 8/8 | 14,371 | 14,677 | 491 / 863 | 16,001 |
| `B-off-64k-n` | card | n-gram | 65,536 | 56,784 | 999 | 40.9 | 41.9 | 25.97 | 38.5 | 8/8 | 12,976 | 13,102 | 134 / 225 | 14,228 |
| `B-pin-64k-n` | system memory | n-gram | 65,536 | 56,784 | 1,002 | 40.6 | 42.0 | 36.43 | 27.5 | 8/8 | 12,806 | 12,932 | 304 / 395 | 13,940 |
| `B-off-128k-n` | card | n-gram | 131,072 | 119,648 | 901 | 41.2 | 42.3 | 27.69 | 36.3 | 8/8 | 13,235 | 13,424 | 198 / 289 | 14,584 |
| `B-pin-128k-n` | system memory | n-gram | 131,072 | 119,648 | 888 | 41.1 | 42.3 | 48.51 | 20.7 | 8/8 | 12,896 | 13,085 | 537 / 628 | 14,245 |
| `B-off-256k-n` | card | n-gram | 262,144 | 243,690 | 742 | 41.2 | 42.3 | 29.67 | 33.7 | 8/8 | 13,701 | 14,002 | 326 / 417 | 15,162 |
| `B-pin-256k-n` | system memory | n-gram | 262,144 | 243,690 | 725 | 41.1 | 42.2 | 74.03 | 13.5 | 8/8 | 13,025 | 13,326 | 1,003 / 1,094 | 14,486 |
| `E-pin-524k-n` | system memory | n-gram | 524,288 | 499,706 | 549 | 38.8 | 40.0 | 133.39 | 7.5 | 8/8 | 13,283 | 13,839 | 1,935 / 2,026 | 15,596 |
| `E-pin-524k-d` | system memory | drafter | 524,288 | stopped at 318,098 | 403 to there | 57.5 | 85.5 | | | | 14,136 added at load | | 1,719 / 2,111 when stopped | |

Memory is in MiB. VRAM and system memory on the card are the server's own (`drm-memory-vram` and
`drm-memory-gtt`); the last column is the card's VRAM in use by all programs.

- `B-off-256k-d` and `D-pin6-256k-d` ran over the card while reading the document: the driver moved about 370 MiB
  of the server's buffers to system memory (its figure there rose by 372 in both), and the prompt speed is low for
  that reason. Their decode figures are in line with the others (73.07 ms is what 6/13 of the way from 60.43 to
  87.78 gives).
- `E-pin-524k-d` read the first 50,000 tokens at 963 tok/s, was at 699 by 125,000 (the 256K round: 745), at 416 by
  250,000 and at 130 by 300,000, while the server's system memory on the card rose from 1,719 to 2,111 MiB. It was
  stopped by hand and has no row in `rounds.tsv`. `E-pin-524k-n` kept 516 tok/s at 300,000 tokens and 415 at
  460,000.
- A browser played video during `D-pin6-256k-d` and the two 524K rounds (other programs used 0.35 to 0.46 CPU
  cores then, against 0.07 to 0.10 in the rounds before). Their short chat and code figures are 2 to 6% lower for
  that reason, and it is part of why two of them ran over the card.
- With the drafter the short rounds wrote 2.13 tokens a pass in chat and 3.10 in code, and kept 22% and 40% of the
  drafted tokens, the same in every round: where the K/V is does not change what the drafter proposes or what is
  kept.
- The resident memory of the server stayed between 0.8 and 1.9 GiB. The RAM available went down by the K/V in
  system memory and no further; nothing was swapped.

## Quality and checks

| Check | Result |
|---|---|
| `llama-kv-eval`, 4 chunks of 32,768 tokens, the last 16,384 of each scored (65,536 tokens) | perplexity 1.9514 with the K/V on the card, in system memory, with 6 of 13 layers in system memory, and with the build of patches `0001`-`0011`. The four `.kve` files are the same byte for byte (`cmp`). |
| Temperature 0 texts, six pairs of rounds (64K, 128K and 256K, with and without the drafter) | code text, summary and 8 of 8 fact answers the same in every pair; the same again between all 13 layers and 6 layers moved |
| `test-backend-ops -b Vulkan0 -o FLASH_ATTN_EXT,SET_ROWS,GET_ROWS,CPY` | 8,272 OK, 0 failed, 988 not supported by the backend |
| Slot save and restore, 6,039 tokens (140.1 MiB), then 40 tokens at temperature 0 | the same in both modes: 40 of 40 tokens equal to the run before the save, the restored run evaluated 1 prompt token, largest difference in log-probability 0.148 (mean 0.018). A restored cache is not bit-exact on this model with the K/V on the card either. |
| Patches `0001`-`0012` applied to `6a72ead81` with `git am` | the tree is identical to the branch that was built and measured |
| `--kv-offload-dir` on a model without a sliding window | refused at load, as upstream does for a model without sparse attention layers (code path; not run on such a model) |

## What was not measured

- A server left running for hours with the K/V in system memory, and sleep and wake (`--sleep-idle-seconds`) in
  that mode.
- `q4_kv` with the K/V in system memory (the launcher's figures for it are computed from the size of the cache).
- Speeds on a board with a PCIe 4.0 or 5.0 slot, where the cost per pass should be a half or a quarter.
- 524,288 with the drafter and a quiet desktop, and 524,288 with any of the K/V on the card.
- Layer counts other than 0, 6 and 13 in a timed round. The launcher's figures between them are a thirteenth of
  the K/V per layer.
- The launcher's choice under a desktop that grows after the start: the K/V placement is fixed when the server
  loads.
- Other models with a sliding window, and other Vulkan drivers than RADV on this card.
