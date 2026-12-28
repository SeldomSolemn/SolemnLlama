# Muse Glimmer 1.5: faster writing with a DFlash2 drafter, n-gram drafting and Vulkan kernel patches

Speed work on Muse Glimmer 1.5 30B (uncensored, `Q3_K_M`, 12.73 GiB), served by
[llama.cpp](https://github.com/ggml-org/llama.cpp) b13559 (commit `6a72ead81`) through the Vulkan backend on one
Radeon RX 9070 XT 16 GB (Mesa RADV). Every layer is on the GPU. The two steps below ran an 8-bit KV cache (`-ctk q8_0 -ctv q8_0`).

It was done in two steps:

1. **2026-12-20, drafting.** Unpatched upstream with a DFlash2 drafter quantized to `Q3_K_S` (64K context only) and
   n-gram drafting (both modes). Chat went from 40 to 54-82 tok/s at 64K. That step is described from
   [Step 1](#step-1-2026-12-20-drafting) on.
2. **2026-12-22, kernels and the drafter at 128K.** Four patches on the same commit (`patches/`) and one launcher
   change. Described first.

Two later changes are about the KV cache, and the launcher runs both:

- **2026-12-24, `q3_kv` cache.** Patches `0005`-`0011` port the cache types below 4 bits of the Qwen4 series
  ([`bench/kv`](../bench/kv/RESULTS.md)). The 13 layers that attend to the whole context keep their K/V at 3.25
  bits per value, and the launcher got a `--256k` mode. The numbers are in the header of `launcher/glimmer-stack`.
- **2026-12-27, K/V in system memory.** Patch `0012` lets the K/V of those 13 layers live in system memory that
  the card reads in place (`--kv-offload-dir`). It takes 170 MiB (64K) to 675 MiB (256K) off the card with the
  same output bit for bit. Writing with a long context is slower from there, so the launcher moves only as many
  layers as the card is short of VRAM for. Results: [`bench/kv-offload/RESULTS.md`](bench/kv-offload/RESULTS.md).

One later change is about drafting again:

- **2026-12-27, a tree of drafts.** Patch `0013` adds `--spec-draft-tree N`: the 6 rows of a checking pass hold
  a tree of the drafter's candidates where they held one chain of 5 tokens. A pass costs the same and keeps 2.57
  tokens where it kept 2.25: sampled chat goes from 59 to 67 tok/s with the same VRAM, and every token is still
  the main model's choice. It came out of a look at four techniques of Ember Engine, a CUDA engine for the same
  model; the other three were left out, with the measurements that say why. Patch `0014` adds two recording
  hooks used for that. Results: [`bench/ember/RESULTS.md`](bench/ember/RESULTS.md).

This is one model on one card. Nothing here was tested on other hardware.

## Step 2 (2026-12-22): kernel patches, and the drafter at 128K

"Before" is the setup of step 1: unpatched b13559, the drafter and n-gram drafting at 64K, n-gram drafting only at
128K. "After" is the patched build with the drafter in both modes. Same prompts, base and patched build alternating,
each round run twice (the range is in brackets). Chat is sampled at temperature 1.0 with seeds 1 and 2; code, edits
and long context are at temperature 0.

| Mean tok/s while writing | 64K before | 64K after | 128K before | 128K after |
|---|---|---|---|---|
| Chat, temperature 1.0 (4 prompts) | 62.6 | 67.5 (+8%) | 41.7 | 67.5 (+62%) |
| Code (2 prompts) | 81.6 | 85.9 (+5%) | 41.1 | 86.3 (+110%) |
| A file given back edited (2 prompts) | 246.4 | 270.9 (+10%) | 155.6 | 271.9 (+75%) |
| Long context: 57K tokens read at 64K, 102K at 128K | 67.2 | 69.4 (+3%) | 38.7 | 69.0 (+78%) |
| 128K nearly full: 124.5K tokens read (one run, `X1-`) | | | 38.3 | 60.5 (+58%) |
| Prompt reading, 6.4K tokens, tok/s | 1,022 | 1,011 | 1,091 | 1,012 |
| Prompt reading, 57K / 102K / 124.5K tokens, tok/s | 972 | 972 | 930 / 891 | 913 / 841 |
| Server's own VRAM after load, MiB | 14,333 | 14,300 | 13,729 | 14,775 |
| Highest VRAM in use on the card, MiB (left) | 15,631 (673) | 15,594 (710) | 15,054 (1,250) | 16,116 (188) |

Per prompt, mean of the two rounds (range):

| 64K context | Before, tok/s | After, tok/s | Change | ms per pass | Tokens per pass |
|---|---|---|---|---|---|
| Chat 1 (heat pump) | 55.1 (54.3-55.9) | 58.7 (58.7) | +7% | 39.0 -> 36.0 | 2.15 -> 2.12 |
| Chat 2 (weekend plan) | 57.4 (56.6-58.2) | 61.7 (61.7) | +7% | 38.5 -> 35.4 | 2.21 -> 2.18 |
| Chat 3 (ferry puzzle) | 80.5 (79.7-81.3) | 88.3 (88.3-88.4) | +10% | 39.1 -> 35.7 | 3.14 -> 3.16 |
| Chat 4 (follow-up turn) | 57.6 (56.9-58.3) | 61.1 (61.1) | +6% | 38.4 -> 35.2 | 2.21 -> 2.15 |
| Code 1 (write a class) | 91.2 (90.9-91.6) | 97.3 (96.7-98.0) | +7% | 39.3 -> 37.4 | 3.58 -> 3.64 |
| Code 2 (explain 6.4K tokens of C++) | 71.9 (71.6-72.3) | 74.4 (74.0-74.8) | +3% | 39.2 -> 36.5 | 2.82 -> 2.72 |
| Edit 1 (file given back, 1.8K tokens) | 255.4 (254.8-256.0) | 261.8 (260.8-262.7) | +2% | 67.6 -> 65.9 | 17.26 -> 17.26 |
| Edit 2 (file given back, 2.7K tokens) | 237.4 (237.0-237.8) | 280.1 (278.9-281.3) | +18% | 60.2 -> 63.2 | 14.29 -> 17.70 |
| Long context (57K tokens read) | 67.2 (67.2) | 69.4 (69.1-69.7) | +3% | 43.1 -> 40.0 | 2.90 -> 2.78 |

| 128K context | Before, tok/s | After, tok/s | Change | ms per pass | Tokens per pass |
|---|---|---|---|---|---|
| Chat 1 (heat pump) | 41.5 (41.5) | 58.7 (58.6-58.8) | +41% | 24.4 -> 36.0 | 1.01 -> 2.12 |
| Chat 2 (weekend plan) | 41.5 (41.5) | 61.7 (61.7) | +49% | 24.2 -> 35.3 | 1.01 -> 2.18 |
| Chat 3 (ferry puzzle) | 42.4 (42.4) | 88.5 (88.4-88.6) | +109% | 24.4 -> 35.7 | 1.03 -> 3.16 |
| Chat 4 (follow-up turn) | 41.3 (41.3) | 61.0 (61.0-61.1) | +48% | 24.2 -> 35.2 | 1.00 -> 2.15 |
| Code 1 (write a class) | 41.3 (41.3) | 97.8 (97.8-97.9) | +137% | 24.3 -> 37.2 | 1.00 -> 3.64 |
| Code 2 (explain 6.4K tokens of C++) | 40.9 (40.9) | 74.7 (74.7) | +83% | 24.4 -> 36.4 | 1.00 -> 2.72 |
| Edit 1 (file given back, 1.8K tokens) | 137.3 (137.3) | 262.6 (262.4-262.8) | +91% | 32.7 -> 65.7 | 4.48 -> 17.26 |
| Edit 2 (file given back, 2.7K tokens) | 173.9 (173.8-174.1) | 281.2 (280.9-281.5) | +62% | 34.2 -> 62.9 | 5.96 -> 17.70 |
| Long context (102K tokens read) | 38.7 (38.7) | 69.0 (68.5-69.6) | +78% | 25.8 -> 43.7 | 1.00 -> 3.02 |

Reading the tables:

- **Edit 2 and the long-context rows are not the same text on both sides.** At temperature 0 the two builds part
  ways at the first near-tie (see Quality), and from there the text and the number of accepted drafts differ. Where
  tokens per pass differ, compare ms per pass. Edit 1 takes the same number of passes on both builds.
- **Edits gain little from the kernels.** They run on 64-token n-gram drafts, which take the matrix-matrix path that
  the patches do not touch.
- **128K gains come mostly from the drafter**, which the launcher left out at 128K before. The unpatched build with
  the drafter at 128K (`M1-base-128k-draft`, temperature 0) writes chat 1 at 57-58 tok/s and 61 tok/s with 102,000
  tokens read; the patches add the rest.
- **With the context nearly full** a round takes 48 ms instead of 36: checking 5 drafted tokens against 124,500
  tokens of context costs more than against a short one. It is still 58% faster than without the drafter.
- **Prompt reading is a few percent slower with the drafter** (the main model's hidden states are fed to it along the
  way), as it already was at 64K.

### What changed, and why

A pass of the main model for one token takes 24.0 ms: 12.2 GiB of weights read at about 510 GiB/s, on a card whose
memory delivers about 600. Nothing was found that makes that faster. What costs extra is checking drafted tokens: a pass
that checks 5 drafted tokens (6 columns) took 29.8 ms, and the drafter's own pass 6.9 ms. The patches shorten the
multi-column passes. One decode pass with 2,048 tokens of context, median of 7, ms (`bench/sweep.sh`):

| Columns (drafted tokens + 1) | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| b13559 | 24.0 | 24.9 | 26.9 | 30.0 | 28.5 | 29.8 | 32.6 | 35.4 |
| patched | 24.0 | 24.9 | 26.0 | 27.1 | 27.2 | 28.4 | 30.2 | 31.7 |

| Patch | What it does | Measured |
|---|---|---|
| `0001` Q3_K strip mode | A Q3_K block of 256 weights stores them in bit planes: a byte of low bits belongs to four weights that are 64 apart, a byte of high bits to eight weights that are 32 apart. The stock kernel gives each GPU thread one tile of 16 weights, so it loads 16 bytes of low bits and 16 bytes of high bits and uses a quarter of the first and an eighth of the second. In strip mode a thread computes the four tiles that share those bytes. Each cluster of 8 threads computes four rows and sums them with `subgroupClusteredAdd`, so a workgroup of 64 threads computes 32 rows. Used for 3 to 8 columns on matrices with at least 8192 rows (the feed-forward gate and up matrices: 104 of them in this model). Smaller Q3_K matrices get four rows per workgroup from 3 columns up instead of from 5. | 6 columns: 29.8 -> 28.6 ms. 4 columns: 30.0 -> 27.1 ms. Same results as the stock kernel to float rounding (`bench/kcmp.sh`: largest difference 3.8e-6 on values of size 4). |
| `0002` MMVQ for Q6_K from 5 columns | The 1 GiB output head (`Q6_K`, 202048 x 6656) used the float kernel on AMD. For one column that is as fast as the integer-dot kernel (1.85 against 1.88 ms), but its time grows with the columns and the integer one's hardly does: 6 columns 2.52 against 2.11 ms, 8 columns 3.39 against 2.09. The head runs in the checking pass and in the drafter's pass. | 6 columns: 28.6 -> 28.45 ms. 8 columns: 32.6-32.9 -> 31.6 ms. Time per draft in the server (drafter pass, head included): 6.86 -> 6.52 ms. |
| `0003` BF16 layer input buffer | Upstream PR #35373 (not merged yet): the buffer that carries the main model's hidden states to the drafter is stored as BF16. | 32 MiB less VRAM, same acceptance and speed. |
| `0004` `GGML_VK_FA_KV_SCRATCH_MAX_MB` | An off-by-default switch. Reading a prompt with a quantized KV cache keeps an f16 copy of the cache in a scratch buffer. With the variable set to 0 the cache is read as stored. | 110 MiB less VRAM at 128K, but a 102,000-token prompt is read at 706 tok/s instead of 914. Not used by the launcher. |

Patches 1 and 2 are switched on for RDNA4 with Mesa only, the one combination that was measured.
`GGML_VK_Q3K_STRIP=0,0,0,0,0,0,0,0`, `GGML_VK_MMVQ_ROWS_Q3_K=1,1,1,1,4,4,4,4` and `GGML_VK_MMVQ_Q6_K_MIN_COLS=0` give
the stock behaviour back, one by one.

**The drafter at 128K.** The launcher of step 1 left the drafter out at 128K. It does fit when the rest of the desktop
holds about 1,200 MiB or less: the server takes 14,775 MiB after loading and 14,970 at the most, with 102,000
tokens read and with 124,500 alike (the n-gram-only server: 13,730 and 13,910). The launcher now loads it at 128K
when 15,100 MiB of VRAM is free and falls back to n-gram drafting when not, as it already does at 64K. On the day
of the measurements the desktop held 1,146 MiB, which left 285 MiB free while writing and 188-200 MiB at the peak.

### Quality

Every token is still the main model's choice, and one- and two-column passes are untouched: their logits are
bit-identical on both builds. Passes with 3 to 8 columns compute the same sums in another order, and from 5 columns
the output head reads its input as 8-bit blocks like every other matrix already does.

| Check | Unpatched b13559 | Patched |
|---|---|---|
| Perplexity, 64 chunks of 256 tokens, read 256 at a time (untouched path) | 2.3058 | 2.3058 |
| Perplexity, read 4 at a time | 2.3024 | 2.3030 |
| Perplexity, read 6 at a time | 2.3024 | 2.3032 |
| Perplexity, read 8 at a time | 2.3024 | 2.3032 |
| Draft acceptance per position (6 texts at temperature 0 and the function checks) | 74.6, 52.1, 36.6, 28.1, 21.6% | 75.0, 52.7, 37.3, 27.5, 21.1% |
| Mean accepted draft length | 3.13 | 3.14 |
| Thinking split, tool calls, cache reuse (`check.py`) | all pass | all pass at 64K and at 128K with the drafter |
| Backend operator tests (`test-backend-ops`) | `MUL_MAT_ID_SHARED`: 24 of 25 pass (q4_K to bf16 gives NaN) | Full run: 27,734 of 27,736 pass. `MUL_MAT_ID_SHARED`: the same test fails |

- **Perplexity.** The uncertainty of each figure from the text is +/-0.048, and the unpatched build's own two paths
  differ by 0.0034.
- **Logits** (`bench/q1.sh`, `bench/logitcmp.py`): for the same tokens, patched against unpatched, 3 to 8 columns: the
  mean difference of a logit is 0.04-0.06 (largest 0.46) on logits from -18 to +19, the top token is the same at all
  66 positions compared, and the largest KL divergence is 0.002 nat. Two paths of the unpatched build, the same 8
  positions checked 8 at a time and 16 at a time, differ by just as much (mean 0.049, largest 0.40, KL 0.006). The
  output head change alone: mean 0.007, largest 0.06.
- **Temperature 0 texts** (`bench/lossless.py`, 6 texts of up to 500 tokens): none of the 6 texts is the same token
  for token on the two builds. Each pair parts after 23 to 285 tokens at a near-tie: the two top tokens are
  0.003-0.06 apart in log-probability in one run (up to 0.22 in the other), and in 5 of 6 texts each run's token is
  the other run's second choice. The unpatched build does the same between drafting and not drafting (2 of 6 texts
  the same; gaps of 0.02-0.07 in one run, up to 0.48 in the other), and so does the patched one (1 of 6). The two
  builds differ without drafting as well, because the server reads the last 4 tokens of a prompt as a batch of
  their own, which is a 4-column pass.
- **Backend tests.** The full suite was run on the patched build only. Its second failure, one `MUL_MAT_FUSION` test
  with an FP8 matrix (error 0.0064 against a limit of 0.005, random input), did not repeat: that group passes 2,089
  of 2,089 on both builds. Neither failing test uses the changed kernels.

### Tried on 2026-12-22 and left out

Rows are in `bench/results.tsv`; pass times by column count are in `bench/kernel-sweeps.txt`.

- **Upstream master** (`1e7cca681`): the same pass times within 0.3 ms and the same writing speed
  (`A1-up-64k`: chat 57.4 against 57.3 tok/s, code 94.8 against 94.5).
- **Command-buffer replay** (upstream PR #34011): it is already part of b13559 and on by default. Turning it off
  (`GGML_VK_DISABLE_GRAPH_REPLAY=1`) changes a pass by less than 0.1 ms on this card (24.07 against 23.98 ms for one
  column). Measured on whole passes only, not through the server.
- **Sampling on the GPU** (`--backend-sampling`, `A1-base-64k-bs`): the server's CPU use about halves, chat
  56.3 against 57.3 tok/s, code 94.7 against 94.5.
- **Full-block DFlash2 drafts** (upstream PR #35503, `D1-dev-64k-fb`): slightly more drafts accepted (mean length
  2.95 against 2.88) but the drafter's pass grows from 6.7 to 10.0 ms: chat 57.1 -> 54.9, code 94.8 -> 87.5 tok/s.
- **Sliced output rows in draft graphs** (upstream PR #33537): no change in VRAM or speed with DFlash2 here.
- **Other draft lengths on the patched build** (`N1-dev-64k-nmax4` to `nmax7`): chat 58.9 / 61.0 / 57.1 / 53.8 tok/s
  and code 93.8 / 102.3 / 101.1 / 100.7 for 4 / 5 / 6 / 7 tokens. 5 stays.
- **Other settings of the kernels**: 1, 2, 3, 6 and 8 rows per workgroup, the large workgroup, strip mode for every
  Q3_K matrix (slower on the 4096-row ones: too few workgroups to keep the GPU busy), 1 to 3 rows per cluster,
  clusters of 16, four rows for Q4_K, MMVQ for Q6_K from 2 or 3 columns (no different from 5).
- **Holding the card's "peak" power state** (amdgpu's stable power state): slower, 28.4 -> 30.5 ms for 6 columns.
- **128K with less memory**: `-b 256` saves 16 MiB. The scratch cap of patch 4 saves 110 MiB and costs 23% of the
  prompt reading speed. The drafter file is `Q3_K` throughout, so nothing in it
  can be made smaller without loss.

The per-operation times of the Vulkan perf logger were not used to decide anything by themselves: time moves between
neighbouring operations, and the logger adds 1-3 ms to a pass. Decisions were made on the time of whole passes.

### Not tested

- The multi-column kernels for 9 to 16 columns. On 2026-12-20 that was slower than the matrix-matrix path, but with
  the stock kernels. It would matter for drafts longer than 7 tokens, which do not pay with this drafter.
- A strip mode for `Q4_K` (two tiles share their bytes there, not four). A guess at the gain: under 0.5 ms of a
  6-column pass.
- A smaller output head for the drafter (upstream PR #31031): the head is about a third of the drafter's pass, but
  a second copy of its rows costs VRAM that is not there at 128K.
- An `IQ3_XXS` or `IQ2` drafter (roughly 150-250 MiB smaller) for more room at 128K: it needs the BF16 file and an importance
  matrix, and the speed of those kernels on this card is unknown.
- Converting the KV cache for prompt reading in pieces instead of whole, which would give patch 4's saving without
  its cost.
- Upstream PRs #31196, #25666, #35221, #35300, #28507 and #33429.

## Contents

| File | What it is |
|---|---|
| `patches/` | For llama.cpp `6a72ead81`: `0001`-`0004` are the four patches of step 2, `0005`-`0011` the `q3_kv` cache, `0012` the K/V in system memory, `0013` the tree of drafts, `0014` two recording hooks for measurements. |
| `launcher/glimmer-stack` | Starts the server on 127.0.0.1:8081 in `--64k` (default), `--128k` or `--256k`, and stops it with `--stop`. |
| `bench/kv-offload/` | The K/V in system memory: [results](bench/kv-offload/RESULTS.md), [how it was measured](bench/kv-offload/README.md), scripts and result rows. |
| `bench/ember/` | The tree of drafts and the Ember Engine techniques that were left out: [results](bench/ember/RESULTS.md), [how it was measured](bench/ember/README.md), scripts, simulations and result rows. |
| `bench/results.tsv` | Every result row of both steps, dead ends included. |
| `bench/kernel-sweeps.txt` | Step 2: pass times by column count for every kernel setting tried, the logits and perplexity comparisons, the kernel comparison and the backend tests. |
| `bench/bench.py` | The benchmark: chat, code and edit prompts, and long prompts of about 30K, 58K and 110K tokens. |
| `bench/srv.sh`, `bench/run.sh` | A test server on port 8091, and one run of the benchmark against it. |
| `bench/after.sh` | Step 1: the checks after the before/after runs: temperature 0 comparison, 128K, perplexity. |
| `bench/lossless.py`, `bench/check.py`, `bench/validate.py` | Temperature 0 comparison, function checks (thinking split, tool call, cache reuse), and validation. |
| `bench/batchcurve.py`, `bench/procvram.sh`, `bench/evict.py` | Pass time by batch size through the server, VRAM and GTT of one process, and dropping files from the page cache for cold loads. |
| `bench/env.sh` | Step 2: paths of the two builds and the model files; the other step 2 scripts source it. |
| `bench/vbench.cpp`, `bench/kcmp.cpp`, `bench/mk.sh` | Step 2: time of one decode pass by number of columns (and its logits), one Q3_K matrix product for comparing kernels, and how to compile both. |
| `bench/sweep.sh`, `bench/sweepperf.sh`, `bench/perfround.sh`, `bench/perfsum.py` | Step 2: pass times under a kernel setting, the same with the Vulkan perf logger, one server request with the logger, and its summary by kind of pass. |
| `bench/q1.sh`, `bench/logitcmp.py`, `bench/kcmp.sh`, `bench/q2.sh` | Step 2 quality checks: logits and perplexity through 4, 6 and 8 columns, strip kernel against the stock kernel, temperature 0 texts and function checks. |
| `bench/round.sh`, `bench/final.sh`, `bench/summ_md.py` | Step 2: one test-server round, the before/after rounds, and the tables above from their rows. |
| `bench/gpu.sh`, `bench/build.sh` | Step 2: run one GPU job, or one compile, under a lock file, so that two benchmark sessions on the same card do not time each other. |

Columns of `bench/results.tsv`: label, mode (`greedy` = temperature 0, `sample` = temperature 1.0), workload, decode
tok/s, end-to-end tok/s, ms per pass, tokens per pass, drafted tokens, accepted tokens, acceptance, prompt tokens,
prompt tok/s, GPU busy %, CPU %, peak VRAM MiB, VRAM left MiB, tokens written, runs, time.

Labels of step 2: `F1-`/`F2-` are the two repetitions behind the tables (`base` = unpatched, `new` = patched), `X1-`
is 128K with the context nearly full, `A1-` are unpatched builds (`up` = upstream master, `bs` = sampling on the GPU),
and `M1-` is the unpatched build with the drafter at 128K. `D1-` and `M2-` ran b13559 with the upstream PRs #35373,
#33537 and #35503 applied (`fb` = with `--spec-draft-full-block`); `N1-`, `M4-` and `M5-` ran that tree with the
kernel changes on top, before they were split into the patches.
Labels of step 1: `F-before` and `F-after` (64K), `H-before-128k` and `H-after-128k`, and `L64` (the wired launcher).

## Launcher

    GLIMMER_MODEL=/path/to/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf \
    GLIMMER_DRAFTER=/path/to/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf \
    launcher/glimmer-stack --64k

The defaults are `$HOME/models/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf` and
`$HOME/models/glimmer-dflash/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf`. The server binary with patches
`0001`-`0014` is expected in `~/.local/opt/glimmer-llama-tree/bin`. When it is not there the launcher falls back,
saying so, to `glimmer-llama-kvoff` (patches `0001`-`0012`, drafts a chain), then `glimmer-llama-kv` (patches
`0001`-`0011`), then `glimmer-llama-speed2` (`0001`-`0004`, 8-bit cache),
then the unpatched `glimmer-llama-speed`.

The cache is `q3_kv`. Free VRAM a start needs, in MiB, with the drafter / without it:

| Mode | All 13 whole-context layers in system memory | All on the card |
|---|---|---|
| `--64k` | 14,200 / 13,100 | 14,370 / 13,270 |
| `--128k` | 14,350 / 13,250 | 14,690 / 13,590 |
| `--256k` | 14,500 / 13,500 | 15,180 / 14,180 |

- **Where the K/V goes:** decided at each start from the free VRAM (`GLIMMER_KVOFF=auto`). The launcher moves as
  many of the 13 layers to system memory as it takes to fit the drafter with 400 MiB to spare, none when everything
  fits on the card. `GLIMMER_KVOFF=1` moves all 13, `GLIMMER_KVOFF=0` keeps the K/V on the card.
- **Drafter:** loaded when the figure above is free, otherwise the start goes with n-gram drafting only.
- **Start check:** if the server comes up slow with the drafter, it starts again without it.
- **Tree of drafts:** `--spec-draft-tree 6` in all three modes whenever the drafter is loaded. `GLIMMER_TREE=0`
  drafts a chain as before, `GLIMMER_TREE=4` or `5` checks a narrower tree.
- **Switches:** `GLIMMER_DRAFT=ngram` leaves the drafter out, `GLIMMER_DRAFT=0` turns all drafting off,
  `GLIMMER_KV=q4_kv` and `GLIMMER_KV=q8_0` change the cache type (`q8_0` has no `--256k`), `GLIMMER_BUILD=kvoff`,
  `kv`, `speed2`, `upstream` and `old` run the older builds.
- **Thin margin (8-bit cache, step 2):** with the drafter about 700 MiB of VRAM stay free at 64K and 190-290 MiB at
  128K, with a desktop that holds 1,150 MiB (on 2026-12-20, with a fuller desktop, 250-450 MiB at 64K). In a test at
  64K where another program asked for 700 MiB, the server kept its speed and the other program got system memory
  for the rest. That test was not repeated at 128K.

The launcher listens on loopback only. Put authentication in front of it before reaching it from another machine.

## Reproduce

    git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
    git checkout 6a72ead81
    git am /path/to/glimmer-dflash2/patches/*.patch
    cmake -S . -B build -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release
    cmake --build build --target llama-server llama-quantize
    ./build/bin/llama-quantize dflash-Muse-Glimmer-1.5-30B-BF16.gguf dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf Q3_K_S

To install it where the launcher looks, copy `build/bin` to `~/.local/opt/glimmer-llama-kvoff/bin`.
The benchmark reads source files of llama.cpp as prompt text; set `LLAMA_CPP_SRC` to that clone. The step 2 scripts
expect an unpatched build in `$GLIMMER_WORK/base` and a patched one in `$GLIMMER_WORK/dev` (`bench/env.sh`).

## Step 1 (2026-12-20): drafting

Two kinds of drafting, which propose several tokens that the main model then checks in one pass:

1. **DFlash2 speculative decoding** (`--spec-type draft-dflash2`) with Meta's DFlash-2 assistant for this model,
   quantized to `Q3_K_S` (1.11 GiB) so that it fits beside the model. Used at 64K only in this step.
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

### Why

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

### Acceptance

- Temperature 1.0 (`F-after-s`): the first drafted token is kept 67% of the time, then 40%, 24%, 16% and 11%; 32% of
  all drafted tokens are kept (34% at temperature 0, `F-after`).
- n-gram drafts (`F-after`): 72 of 73 drafts accepted, 81% of their tokens kept.

### Quality

Every token is still the main model's choice: a drafted token is kept only if the main model picks it too. The numbers
it computes differ in the last digits, because several tokens are checked in one pass, so the output is not always
bit-identical at temperature 0:

- The same build without drafting repeats itself exactly (6 of 6 texts).
- With drafting, 3 of 6 texts came out token for token the same; the other 3 parted ways where the top two tokens
  were 1-4% apart.
- On 1,604 shared steps the chosen token's log-probability differed by 0.0014 on average (0.15 at most).
- Perplexity is the same on both builds (2.3064 against 2.3058).

The server still returns the thinking (`to=self`) as `reasoning_content`, apart from the answer, and tool calls parse.

### Tried and left out

- The published Q4_0 and INT4 drafter files at 64K (did not fit, see above).
- Smaller drafter quants (`Q3_K_M`, `Q2_K`) and other draft lengths: rows `q-*` and `nmax*`.
- Raising the multi-column matrix-vector limit from 8 to 16: slower (79-85 ms against 68 ms per 16-token pass).
