# Benchmark results, Loyal 6GB

Measured on 2026-12-16 on one machine: Ryzen 7 5800X, Radeon RX 9070 XT 16 GB, Vulkan on Mesa RADV 26.3.1.
Server flags as in `../launcher/loyal-stack` (q8_0 KV cache, flash attention, 131,072 context, one slot), unless noted.
"tok/s" is the server's decode speed (`predicted_per_second`, generation only, thinking tokens included).

## Kernel: time per matrix-vector pass (llama-bench, TQ2_0 file, no drafting)

From `kernel-steps.csv`. A pass with n tokens is what speculative decoding does when it checks n tokens at once.

| Tokens in the pass | Old kernel | New kernel |
|---|---:|---:|
| 1 | 26.8 ms | 20.1 ms |
| 2 | 43.8 ms | 24.8 ms |
| 3 | 53.9 ms | 28.6 ms |
| 4 | 66.7 ms | 32.7 ms |
| 6 | 86.2 ms | 37.2 ms |
| 8 | 107.9 ms | 44.3 ms |
| tg128 (decode) | 56.8 tok/s | 60.8 tok/s |

For reference, the original TQ1_0 file on the unpatched Loyal build: `llama-bench` tg128 40.8 tok/s, server decode
about 38.4 tok/s.

## App-shaped requests (temp 1.0)

`appbench.py` sends the kind of request a chat app sends: streaming, a system prompt and tool definitions, up to 600
tokens. Three chat prompts and two coding prompts; the rate is total tokens over total time. Rows are in the order
they were run. "accept" is the share of drafted tokens accepted.

| Label | Setup | Chat tok/s | Coding tok/s | Accept |
|---|---|---:|---:|---:|
| O-nsimple-live | old kernel, TQ2_0, ngram-simple (the live setup before this work) | 55.1 | 58.5 | 0.42 |
| N-nospec | new kernel, no drafting | 58.6 | 58.5 | - |
| N-nsimple | new kernel, ngram-simple | 58.6 | 61.0 | 0.31 |
| N-nsimple-m7 | new kernel, ngram-simple, m = 7 | 58.4 | 58.4 | 0.00 |
| N-d08q8-n3 | new kernel, Qwen3.5-0.8B Q8_0 draft model, 3 tokens | 21.5 | 26.8 | 0.45 |
| N-d08q8-n6 | same, 6 tokens | 18.3 | 23.9 | 0.25 |
| N-d08q4-n4 | Qwen3.5-0.8B Q4_0 draft model, 4 tokens | 19.8 | 29.1 | 0.35 |
| N-d08q8-n4-prob | 0.8B Q8_0, 4 tokens, probabilistic draft sampling | 16.6 | 22.8 | 0.25 |
| N-d08q8-n4 | 0.8B Q8_0, 4 tokens | 20.9 | 25.9 | 0.36 |
| N-d08q8-n4-t0.6 | 0.8B Q8_0, 4 tokens, temp 0.6 | 21.4 | 27.8 | 0.40 |
| N-dflash2-n7 | DFlash2 draft, 7 tokens | 65.8 | 87.1 | 0.26 |
| N-dflash2-n3 | DFlash2 draft, 3 tokens | 72.5 | 87.2 | 0.44 |
| N-d08q8-n4+nsimple | 0.8B Q8_0, 4 tokens + ngram-simple | 20.6 | 27.0 | 0.34 |
| D-nospec | new kernel, no drafting (repeat) | 58.7 | 58.5 | - |
| D-d08q8-n3 | 0.8B Q8_0, 3 tokens (repeat) | 21.9 | 27.5 | 0.46 |
| D-d08q8-n3-c16k | same, 16,384 context | 21.3 | 26.6 | 0.44 |
| D-dflash2-n3 | DFlash2, 3 tokens (repeat) | 69.5 | 89.6 | 0.42 |
| D-mtp-n1..n3 | MTP head as a separate draft file (`-md`) | failed to start | | |
| G-mtp-n1 | grafted MTP head, 1 token | 72.6 | 78.4 | 0.66 |
| G-mtp-n2 | grafted MTP head, 2 tokens | 77.0 | 85.0 | 0.51 |
| G-mtp-n3 | grafted MTP head, 3 tokens | 75.6 | 79.9 | 0.43 |
| G-nospec | grafted file, no drafting | 58.7 | 58.7 | - |
| E-dflash2-n2 | DFlash2, 2 tokens | 70.9 | 86.6 | 0.55 |
| E-dflash2-n4 | DFlash2, 4 tokens | 72.5 | 108.3 | 0.37 |
| E-dflash2-n3-t0.6 | DFlash2, 3 tokens, temp 0.6 | 77.2 | 97.9 | 0.52 |
| E-dflash2-n3+nsimple | DFlash2, 3 tokens + ngram-simple | 75.8 | 83.4 | 0.44 |
| G-mtp-n2-r2 | grafted MTP, 2 tokens (repeat 2) | 76.9 | 89.0 | 0.54 |
| E-dflash2-n3-r2 | DFlash2, 3 tokens (repeat 2) | 72.6 | 95.9 | 0.47 |
| E-dflash2-n4-r2 | DFlash2, 4 tokens (repeat 2) | 73.9 | 88.0 | 0.35 |
| G-mtp-n2-r3 | grafted MTP, 2 tokens (repeat 3) | 74.4 | 86.8 | 0.51 |
| E-dflash2-n3-r3 | DFlash2, 3 tokens (repeat 3) | 69.3 | 95.8 | 0.44 |
| E-dflash2-n4-r3 | DFlash2, 4 tokens (repeat 3) | 72.3 | 84.5 | 0.35 |
| G-mtp-n2+nsimple | grafted MTP, 2 tokens + ngram-simple | 75.6 | 78.0 | 0.45 |
| G-mtp-n2-t0.6 | grafted MTP, 2 tokens, temp 0.6 | 80.7 | 98.4 | 0.61 |
| E-dflash2-n5 | DFlash2, 5 tokens | 67.7 | 101.2 | 0.31 |
| live | final setup after switching the launcher over (server log) | 78.4 | 97.3 | 0.64 |

Averages of the three G-mtp-n2 runs: 76.1 chat, 86.9 coding, acceptance about 0.52. DFlash2 with 3 to 5 tokens gave
about 68-73 chat and 92-101 coding, but left only about 300 MB of VRAM free on the 16 GB card; the grafted MTP head
adds about 0.45 GB and leaves room at 131,072 context.

The Qwen3.5-0.8B draft model is fast on its own (`llama-bench` tg64 about 375 tok/s), but drafting with it through
llama.cpp's draft-simple path on this hybrid model was slow, about 17-22 tok/s.

## Quality (measured 2026-12-16)

- `test-backend-ops test -o MUL_MAT -b Vulkan0`: 48/48 passed.
- Perplexity on a fixed text (`llama-perplexity`, TQ2_0 file): 6.8789 old kernel, 6.8790 new kernel.
- Greedy output (temp 0), old kernel against new kernel, three prompts: identical on one; on the other two the
  outputs split after 302 and 366 characters, from the q8_1 rounding of the activations.
- Greedy output, new kernel without drafting against grafted MTP with 2 draft tokens: identical on all three.

## Speed build: patches 0003-0006 and the 65k shortlist (measured 2026-12-16)

"Previous" is the build from patches 0001 and 0002 with the full draft head (`~/.local/opt/loyal-llama-mmvq2/bin`).
"Speed build" is patches 0001-0006 with `LLAMA_MTP_SHORTLIST=ids-general-65k.bin`. Both ran with the same flags,
including `--spec-draft-sampling probabilistic`, at temperature 1.0 and 131,072 context. 10 prompts (6 chat, 2 coding,
2 edit), 2 seeds, 320 tokens each: 20 paired requests. tok/s is decode speed; the number in brackets is draft
acceptance.

| Build | Chat | Coding | Edit | All |
|---|---:|---:|---:|---:|
| Previous | 77.5 (0.512) | 79.9 (0.530) | 88.2 (0.658) | 79.9 (0.542) |
| Speed build | 82.5 (0.498) | 87.2 (0.573) | 92.6 (0.652) | 85.2 (0.540) |

Paired over the 20 requests: +6.7% (+/- 2.1%, 95%), faster in 19 of 20 (chat +6.5%, coding +9.2%, edit +4.9%).

Earlier runs of the same speed build with the `ids-64k.bin` shortlist, 6 prompts x 2 seeds:

| Run | Previous, all | Speed build, all | Paired |
|---|---:|---:|---|
| Temperature 1.0 | 79.2 | 84.6 | +6.9% (+/- 2.9%), faster in 11 of 12 |
| Temperature 0 | 88.4 | 93.9 | +6.4% (+/- 1.5%), faster in 12 of 12 |

Shortlists on the speed build, greedy (temperature 0), 8 prompts (6 chat, 1 coding, 1 edit) x 2 seeds x 320 tokens,
16 paired requests:

| Shortlist | Chat | Coding | Edit | All | Against the full draft head |
|---|---:|---:|---:|---:|---|
| Full draft head | 87.9 | 97.0 | 106.3 | 91.0 | |
| `ids-64k.bin` | 87.8 | 101.6 | 110.3 | 91.7 | +1.0% (+/- 1.6%) |
| `ids-general-65k.bin` | 92.0 | 101.6 | 114.0 | 95.4 | +5.1% (+/- 1.2%) |
| `ids-general-65k.bin` plus ASCII tokens with id below 80,000 | 91.7 | 100.2 | 110.1 | 94.7 | +4.1% (+/- 0.8%) |

Probabilistic against greedy draft sampling, on the build with the sign fusion only, 6 prompts x 2 seeds,
temperature 1.0: 75.2 -> 79.8 tok/s, +5.9% (+/- 4.5%).

Quality:

- Temperature 0: the warm-up output of the speed build was identical to the previous build, and in the greedy run
  with `ids-64k.bin` all 12 outputs were identical.
- Perplexity (`llama-perplexity`, 4 chunks of 512, `-ub 1`): 6.9569 before and after the sign fusion and with the
  speed build.
