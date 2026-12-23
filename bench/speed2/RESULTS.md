# speed2 results: Qwen4-35B-A3B, December 22

One machine: Ryzen 7 5800X, 24 GB RAM, one Radeon RX 9070 XT 16 GB, Mesa RADV 26.3.1, kernel 7.3.8, llama.cpp Vulkan
backend. Model: Qwen4-35B-A3B GSQ-RCO IQ3_XXS with the Q8_0 n-gram table (21.8 GB) on NVMe. Nothing here was tested on
other hardware. Every request is a row in `results.tsv`; the tables below are `report.py` over those rows (tokens per
second pooled over all requests of a group: total tokens / total time). Rounds that ran while another program used
the CPU are listed in `spoiled.txt` with the reason and are left out of the tables, not out of `results.tsv`.

All rounds use the launcher's everyday settings unless a row says otherwise: 73,728 context, every expert layer on the
card, `--spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic --spec-draft-n-ubatch 64`, the 50k
shortlist, temperature 1.0, three seeds per prompt. Each round starts its own server on port 8097 with the n-gram
table dropped from the page cache, under the machine's GPU lock, so no other benchmark or build ran at the same time.

## Builds

| Name | What it is |
|---|---|
| base | The installed build: upstream `e985837fb` (December 13) + the five patches of that date. |
| candidate | Upstream `1e7cca681` (December 22) + patches `0001`-`0006` of this repository (llama.cpp branch commit `e8bba2c32`). This is the build that is recorded. |
| candidate without 0006 | The same without the scratch limit (`81e1e9589`, and `a25db1c0c` without the prompt read-ahead as well). Most trials ran on it. |

The move to the newer upstream brings in pull requests #34202 and #34421 (were patches here, now merged) and #34011
(Vulkan command-buffer replay, merged December 19).

## Closing comparison, 73,728 context

Rounds of the three variants alternated. Seven rounds of the base build, three of each candidate variant, three
seeds per prompt. `-bs` is llama-server's backend sampling, see "Backend sampling" below.

| Workload | base tok/s | candidate tok/s | candidate with `-bs` tok/s | ms per pass: base / candidate / `-bs` | tokens per pass: base / candidate |
|---|---|---|---|---|---|
| think | 121.7 | 166.7 (+37%) | 171.5 (+41%) | 19.62 / 14.16 / 13.76 | 2.39 / 2.36 |
| chat | 110.8 | 152.3 (+37%) | 150.2 (+36%) | 19.93 / 15.11 / 15.32 | 2.21 / 2.30 |
| code | 150.8 | 177.8 (+18%) | 184.6 (+22%) | 17.75 / 14.97 / 14.41 | 2.68 / 2.66 |
| edit | 275.7 | 298.9 (+8%) | 353.9 (+28%) | 41.08 / 35.95 / 30.37 | 11.33 / 10.75 |
| copy | 280.6 | 293.3 (+5%) | 354.8 (+26%) | 52.03 / 54.18 / 44.79 | 14.60 / 15.89 |

Per round, tok/s:

| Workload | base (7 rounds) | candidate (3) | candidate with `-bs` (3) |
|---|---|---|---|
| think | 125 106 133 104 136 126 132 | 167 167 166 | 167 173 174 |
| chat | 119 99 123 97 118 114 110 | 152 153 152 | 146 152 152 |
| code | 160 143 163 140 150 152 150 | 175 180 178 | 183 187 184 |
| edit | 281 283 293 273 265 291 249 | 302 312 284 | 351 369 342 |
| copy | 270 290 288 286 286 304 248 | 305 317 263 | 360 380 328 |

How to read it:

- Speed is tokens per pass divided by time per pass. Time per pass fell by 16-28% on think, chat and code. Tokens
  per pass depend on the text a build writes for a seed, and each build writes its own text (see "Quality gates"),
  the same in every round. Three seeds are three texts, so the code figure moves with them: the candidate without
  patch 0006 wrote code answers that drafted better (2.87 tokens per pass) and measured 204.3 tok/s over five rounds
  (think 164.1, chat 150.3, edit 277.6, copy 297.8). The two candidates do the same work per decode pass.
- The base build's rounds spread from 104 to 136 tok/s on thinking. That is the GPU clock, see below.
- Chat requests carry tools, and a request with a grammar is sampled on the host whatever the flag says, so `-bs`
  changes nothing there.
- VRAM after load: base 15,818 MiB, candidate 15,821 MiB, candidate with `-bs` 15,872 MiB, each with 1,146 MiB used
  by the desktop.

## Long context

A 58,669-token prompt at 73,728 context (`deep`, one request per round, seeds 1 and 2):

| Build | prompt tok/s | decode tok/s (ms per pass x tokens per pass) | VRAM held by the server at the end, MiB |
|---|---|---|---|
| base | 1,768 / 1,769 | 128.4 (22.71 x 2.92) / 161.0 (24.57 x 3.95) | 14,744 / 14,744 |
| candidate | 1,903 / 1,904 | 167.5 (24.16 x 4.05) / 164.5 (16.69 x 2.75) | 14,755 / 14,736 |
| candidate without 0006 (seed 2, and seed 1 with the memory logger) | 1,897 / 1,890 | 130.5 (22.16 x 2.89) / 156.8 (25.65 x 4.02) | 14,909 / 14,911 |

Prompt processing is 8% faster. Decode at this depth depends on which text is written (passes that carry a long
n-gram draft take longer and deliver more), so the pairs to compare are the ones with like tokens per pass: 16.69 ms
against 22.71 ms, and 24.16 ms against 24.57 ms.

131,072 context with the experts of one layer in RAM (`--n-cpu-moe 1`, what the launcher picks at this desktop's VRAM
use), a thinking request, a code request and a 103,803-token prompt, two rounds each:

| Build | think tok/s | code tok/s | 104k prompt, tok/s | decode after it, tok/s |
|---|---|---|---|---|
| base | 95.6 / 98.1 | 114.4 / 115.6 | 942 / 965 | 94.5 / 97.3 |
| candidate | 112.9 / 112.7 | 124.5 / 124.2 | 1,166 / 1,168 | 123.6 / 122.9 |
| candidate without 0006 | 104.1 / 110.4 | 110.1 / 114.3 | 638 / 653 | 117.7 / 122.2 |

Thinking is 16% faster, code 8%, the long prompt 22%. Without patch 0006 the long prompt was a third slower than
the base build: that is what the patch is for (below). In this mode the CPU computes one layer's experts, the GPU
waits for it in every pass and its clock stays near 1,400 MHz, so the read-ahead has less to give than at 73,728.

131,072 with every expert layer on the card was tried once per build while the desktop held 1,032-1,101 MiB. It does
not fit then, and both builds ran at a third of their speed (51 and 59 tok/s on thinking), the known VRAM cliff. Those
two rounds are in `spoiled.txt` and say nothing about the builds.

## Quality gates

| Gate | Result |
|---|---|
| Perplexity, `gate/ppl.txt`, `-c 4096 -b 512`, q4_0 cache | base 1.5523 ± 0.0146, candidate 1.5542 ± 0.0146. `update.sh` accepts up to 0.005 worse. |
| The same text, token by token (`llama-perplexity --kl-divergence`) | ln(PPL candidate / PPL base) = 0.0015 ± 0.0012. Mean KL 0.0097 ± 0.0003, median KL 0.00009, same top token 98.13 ± 0.09%, RMS change of the token probability 3.47%. Without 0006: 0.0011 ± 0.0012, mean KL 0.0101, same top token 98.03%. |
| llama.cpp source at `-c 8192` (4 chunks), token by token | base 2.0054 ± 0.0273. ln ratio 0.0011 ± 0.0016, mean KL 0.0128 ± 0.0005, same top token 97.37 ± 0.13%. |
| Tool calls (10 cases: 8 must call the right tool with the right arguments, 2 must not call) | 10/10 on base, candidate, and candidate with `-bs`. |
| Thinking split | On all three: 6/6 requests have reasoning and answer apart, 10/10 tool requests carry reasoning, no tag in any answer. |
| Draft acceptance over the gate's requests | base 0.582 (2,467 / 4,238), candidate 0.577 (2,519 / 4,362), without 0006 0.592 (2,586 / 4,370). In the speed rounds: think 0.46 and 0.45, chat 0.39 and 0.40, code 0.55 and 0.52, edit 0.79 and 0.82, copy 0.80 and 0.81 (base, candidate). |
| Text at temperature 0 (6 prompts) | A build repeats its own text exactly (base twice, candidate without 0006 twice). The read-ahead on and off: identical. `-bs` on and off: identical. Base against candidate: the texts part after 46-210 characters. |
| Next-token probabilities at 39 fixed contexts (153 to 59,494 tokens) | Identical between two runs of a build, with the read-ahead on and off, and with `-bs` on and off. Base against candidate: same top token in 29 of 39, mean KL over the top 20 tokens 0.13. Against the candidate without 0006: 34 of 39, 0.11. |
| `test-backend-ops` on Vulkan0 | 27,889 of 27,889 pass on the candidate. On the candidate without 0006 one `MUL_MAT_FUSION` case of type `f8_e4m3`, a type this model does not use, missed its tolerance once (error 0.0056 against 0.005) and passed in two reruns. |

What the gates say:

- **The local patches do not change the output of a pass.** With the read-ahead switched off
  (`LLAMA_PREFETCH_TOKENS=0`) the probabilities at all 39 contexts and all six temperature-0 texts are the same to the
  last digit, and `-bs` gives the same.
- **The newer upstream computes slightly different numbers**, as two correct builds of this model always have
  (`docs/notes.md`: stock against the first tuned build was at mean KL 0.0076 and 98.6% same top token, and each was at
  about 0.010 from a CPU reference; greedy texts part after 69-420 characters). Fused expert kernels, generated
  epilogue fusion and new flash-attention kernels all arrived upstream in these nine days. The paired perplexity
  difference is 0.15% ± 0.12%: inside the existing gate and not distinguishable from none, and not evidence of a
  gain either.
- Patch 0006 changes which flash-attention path a long batch takes, so it shifts the numbers too. Its paired
  perplexity ratio against the base build is 0.0015 ± 0.0012, against 0.0011 ± 0.0012 without it.

## What changed, and why it is faster

### 1. Newer upstream (command-buffer replay and the rest)

Upstream between December 13 and 22 is worth about 20% on thinking and code with the old patch set (first table of
"Trials"): think 111.6 to 134.8, chat 98.3 to 114.3, code 153.6 to 185.0 tok/s. Most of it is #34011. With replay
switched off in the new build with patch 0004 (`GGML_VK_DISABLE_GRAPH_REPLAY=1`, two rounds) think fell from 164.5 to 142.1, chat from
148.5 to 121.2, code from 199.3 to 177.5 and edit from 271.9 to 253.7 tok/s: replay is worth 7-23% on this card, not
the 0.6% reported for an RX 7600 XT.

### 2. Read-ahead of the n-gram table (patches 0004 and 0005)

The model adds 16 rows of a 21.8 GB table to every token. The table is a mapped file and stays on the NVMe drive; the
rows of a token were asked for when the main model's pass was about to run, so every pass began by waiting for the
drive. The reads themselves are short: 0.3-0.5 ms to request the pages and 0.8-1.2 ms to copy them, per pass. What
made them expensive is the card. An RX 9070 XT lowers its core clock when it has nothing to do for a moment, and with a
gap before every pass the clock sat near 1,450 MHz on thinking and chat while it reaches 2,900 MHz on code. Pass time
followed the clock, not the read time: about 21 ms per pass with the gap, about 15 ms without it.

Patch 0004 moves the reads off the decode path. One worker thread reads the rows of tokens that are known before they
are decoded: the sampled token while the draft is made, each drafted token while the rest of the draft and the
previous pass run. Patch 0005 does the same for prompt tokens, one batch ahead. The rows read and the values gathered
are the same, so the output of a pass is unchanged; `LLAMA_PREFETCH_TOKENS=0` switches both off.

Same build, same prompts, read-ahead off and on (one round each, MTP drafting only in the first pair):

| Round | think tok/s | chat tok/s | ms per pass (think) | GPU clock, MHz (think / chat) | board power, W |
|---|---|---|---|---|---|
| read-ahead off (`cw_up_nopf`) | 117.0 | 112.4 | 20.93 | not recorded | not recorded |
| read-ahead on (`cw_up_pf`) | 175.3 | 167.3 | 13.97 | not recorded | not recorded |
| read-ahead off (`clk_nopf`) | 114.8 | 102.4 | 21.12 | 1,468 / 1,430 | 86 |
| read-ahead on (`clk_pf`) | 152.5 | 143.3 | 15.90 | 2,268 / 2,236 | 138-153 |

With the timing build (`qwen4-timing` branch, not part of the patch set) one thinking round of 14.70 ms is: main
model pass 11.48 ms for 4 tokens, draft head catch-up 0.77 ms, verification and sampling 0.61 ms, drafting 3 tokens
1.82 ms. Time spent waiting for table pages fell from 0.33-0.49 ms + 0.8-1.2 ms per pass to 0.07-0.10 ms + 0.29-0.87 ms.

Prompt read-ahead (0005), table dropped from the cache before each round, two rounds per build:

| Prompt | Without 0005, prompt tok/s | With 0005, prompt tok/s |
|---|---|---|
| code, 7,027 tokens, first request after load | 1,323 / 1,529 | 1,567 / 1,628 |
| edit, 3,264 tokens | 1,812 / 1,893 | 1,982 / 1,835 |
| deep30, 29,984 tokens | 1,942 / 1,985 | 2,052 / 2,021 |

That is 2-6% on a long prompt and more on the first prompt after a load. Decode speed is not changed by 0005.

The clock explains the spread between rounds of one build as well: rounds of the base build ran at 104-136 tok/s on
thinking with the mean clock between 1,511 and 2,214 MHz.

### 3. Flash-attention scratch limit (patch 0006)

The first 131,072 round of the candidate processed its 103,803-token prompt at 638 tok/s against 942 for the base
build, falling from 1,130 tok/s at the start of the prompt to 640 at the end. The memory logger
(`GGML_VK_MEMORY_LOGGER=1`) showed why: with a quantized K/V cache, flash attention in the newer upstream dequantizes
the cache into an f16 scratch buffer for batches of 64 tokens or more. The scratch grows with the depth of the
cache, in 16 MiB steps, and is kept. After a 58,669-token prompt it was 128 MiB in the main context and 80 MiB in
the draft context. At 73,728 there is room for that (247 MiB left instead of 412). At 131,072 there is not.

On this card the scratch buys nothing. Patch 0006 adds `GGML_VK_FA_SCRATCH_MAX_MIB`, the largest scratch that may be
taken, and sets it to 0 when unset, so the quantized cache is read directly as it was in the base build:

| Round | prompt tok/s | VRAM left at the end, MiB |
|---|---|---|
| 58,669-token prompt, scratch allowed (three rounds) | 1,890 / 1,897 / 1,905 | 247 |
| 58,669-token prompt, limit 0 (`facap0_deep_r1`) | 1,911 | 418 |
| 103,803-token prompt at 131,072, scratch allowed (two rounds) | 638 / 653 | 81-84 |
| 103,803-token prompt at 131,072, limit 0 (three rounds) | 1,190 / 1,166 / 1,168 | 71 (305 in the two rounds with a smaller desktop) |

A negative value removes the limit. Not measured: whether a small scratch helps short prompts. An A/B of limit 0
against no limit on the think and code prompts was started and cut short; the one pair that finished (thinking, no
drafting) read 131.8 tok/s with limit 0 and 138.4 without a limit, per seed 117 141 140 and 132 141 142.

## Trials

Pooled tok/s, 73,728 context. All of these ran before patches 0005 and 0006 existed. The first two rows are from
before the GPU clock was recorded.

| Variant | Rounds | think | chat | code | edit | Verdict |
|---|---|---|---|---|---|---|
| base (`base_every_r2`, `r3`) | 2 | 111.6 | 98.3 | 153.6 | 283.3 | reference of this table |
| new upstream + old patches (`up1222_every`) | 2 | 134.8 | 114.3 | 185.0 | 260.1 | adopted |
| + read-ahead 0004 (`pf_every`) | 3 | 164.5 | 148.5 | 199.3 | 271.9 | adopted |
| PR #33586 with `-bs` (`pfbs_r1`-`r4`) | 4 | 153.7 | 154.1 | 186.9 | 316.9 | left out, plain `-bs` is better |
| + PR #34121, IQ matrix-vector kernels (`pfmmvq_every`) | 2 | 146.8 | 141.5 | 195.6 | 270.0 | no gain, left out |
| amdgpu `peak` power state held (`pf_peak`) | 2 | 157.4 | 144.8 | 182.2 | 287.5 | slower on code, left out |
| command-buffer replay off (`pf_noreplay`) | 2 | 142.1 | 121.2 | 177.5 | 253.7 | replay stays on |
| `RADV_PERFTEST=cswave32` (`pf_wave32`) | 1 | 142.1 | 134.0 | 192.5 | 263.6 | no gain |
| `--spec-draft-n-max 2` (`pf_n2`) | 1 | 167.7 | 155.2 | 194.8 | - | level with 3 |
| `--spec-draft-n-max 4` (`pf_n4`) | 1 | 134.8 | 137.4 | 165.3 | - | slower |
| `--spec-draft-n-max 5` (`pf_n5`) | 1 | 134.1 | 135.6 | 161.0 | - | slower |

Notes on the rows:

- **edit.** The request lets the model think before it copies the file. The base build happens to think for a shorter
  time on these three seeds, so its passes carry 11.33 tokens against 8.42 and its tok/s reads higher at the same or
  a longer time per pass (40.0 ms against 31.0 ms). The `copy` workload (thinking off) was added for the closing rounds
  to compare the two on nearly the same text.
- **PR #34121.** Passes `test-backend-ops` for `MUL_MAT` and `MUL_MAT_ID`. The IQ expert products are about 32% of
  the GPU time of a pass in the op profile, and the PR did not make the pass shorter here.
- **`peak` power state.** `tools/pstate.py` asks the kernel driver for a fixed state through the DRM context ioctl,
  which needs no root. `peak` holds the clock at about 2,490 MHz, which is above what thinking reaches by itself and
  below the 2,870 MHz code reaches, so code lost 9% and thinking gained nothing over the read-ahead. Board power was
  232-258 W throughout.
- **Draft length.** Before the read-ahead, shorter drafts looked better (earlier rows of this repository's
  adaptive-length experiment: n=1 +6% think, +19% chat) because every pass paid the gap. Without the gap, 2 and 3 are
  level within the round-to-round spread and 4 and 5 lose 7-20%.

## Backend sampling (`-bs`) and backend draft verification (PR #33586)

`-bs` is in upstream: the sampler chain runs on the GPU and only the chosen token comes back, instead of the
logits of every row of the pass (608 KiB per row). It is not used for a request with a grammar (tool calls) or a
reasoning budget; such a request is sampled on the host as before.

- **Same output.** For the same seeds, all 21 requests of a round have the same number of tokens, drafted tokens,
  accepted tokens and characters with and without `-bs`, in each of three round pairs. The quality gates are
  identical to the last digit. `qdist.py` drew 500 six-token continuations for each of three prompts with the
  request field `backend_sampling` on and off: 1,500 of 1,500 are the same tokens.
- **Speed.** Closing table above: +3% on thinking, +4% on code, +18% on edit, +21% on copy over the candidate
  without it. The gain grows with the number of rows a pass verifies.
- **Cost.** 51 MiB more VRAM after load and about 58 MiB less left during a round (410 against 468 MiB).

PR #33586 (open) adds draft verification on the GPU on top of `-bs`. Four rounds on the candidate without 0006:

| Variant | think | chat | code | edit | copy |
|---|---|---|---|---|---|
| host sampling (5 rounds) | 164.1 | 150.3 | 204.3 | 277.6 | 297.8 |
| PR #33586 with `-bs` (4 rounds, copy 2) | 153.7 | 154.1 | 186.9 | 316.9 | 360.4 |
| `-bs` alone (`bsup_r3`, one clean round) | 171.1 | 149.9 | 180.6 | 330.4 | 367.5 |

The pull request is slower than plain `-bs` on thinking and no faster on edits, so it is left out. The code figure of
the `bsup_r3` row had one slow seed (205 216 141).

## Assessment of the three roadmap items

- **Command-buffer replay (#2).** Done upstream by #34011. Measured here at 7-23% (above). Nothing left to build.
- **DMTP drafter (#3).** Not built, and the measurements above argue against it for this model on this card. The
  published gains over the model's own MTP head (13-19%) are for batch 32 on a server engine, with little gain in
  chat, and there are no single-stream numbers on a consumer card. A block drafter proposes more tokens per round,
  and here longer drafts lose: 4 and 5 draft tokens are 7-20% slower than 3, because acceptance falls from 0.48 to
  0.39 and 0.32 on thinking while each extra token widens the main model's pass. A DMTP drafter would also need
  VRAM that the 73,728 mode does not have (about 370-460 MiB left after load). Not recommended before someone
  publishes acceptance figures for this model.
- **Adaptive draft-length controller (#4).** The experimental controller was measured on the old build, where its
  three variants gained up to 21% on chat and two of them lost 24-37% on edit. Those gains came from the same gap the
  read-ahead removes: a shorter draft meant fewer table rows to wait for. On the candidate the best fixed length (3)
  and its neighbour (2) are level, so a controller that chooses between them has a ceiling inside the noise, and it
  costs graph rebuilds when the width changes. Not recommended for this model now.

## Untested ideas

None of these were measured. They are listed so that they are not mistaken for results.

- **Keep the clock up through the kernel.** `pp_power_profile_mode` (the COMPUTE profile) and
  `power_dpm_force_performance_level` are root-only sysfs files and were not touched. Thinking and chat still run at
  2,300-2,700 MHz against 2,850-3,000 MHz on code, so up to about 15% may be left there. The unprivileged `peak` state
  is not the answer (above).
- **Fewer gaps per round.** One round still makes five submissions with host work between them (main pass, catch-up,
  three draft steps), and the GPU is busy 78-83% of the time. Recording catch-up and the draft steps as one submission
  would remove gaps of the kind that lowered the clock.
- **Updated MTP head.** The model's authors published new MTP weights on December 7. The GGUF metadata does not say
  which head this file carries. A better head raises acceptance (0.45-0.48 on thinking today) without any engine change.
- **Open upstream pull requests** that touch this path and were not tried: #35000, #35040, #35221, #35544, #35102,
  #31031.
- **A small scratch for short prompts.** Patch 0006 sets the flash-attention scratch limit to 0. Whether a limit of
  a few tens of MiB is faster on prompts of a few thousand tokens was not measured (the A/B was cut short).
- **`-bs` in the 131,072 mode.** It needs 51 MiB more after load. It was measured at 73,728 only.

## Reproduce

    ./gpu-lock.sh qwen4-speed 6 ./round.sh <label> <bin dir> 73728 think,chat,code,edit,copy
    ./close3.sh gate | kl | speed | deep | full | ops          # the closing run of the recorded build
    python3 report.py base='base_fin_r\d' new='final3_r\d' bs='final3bs_r\d'
    python3 qgate.py cmp gate_base gate_final3

`final-chain.sh` and `kl-chain.sh` are the same for the candidate without patch 0006. The build directories the
scripts name (`~/src/qwen4-builds/<name>`) are copies of `build/bin` of the llama.cpp tree at the commit given under
"Builds".
