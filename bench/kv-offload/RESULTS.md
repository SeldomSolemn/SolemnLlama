# K/V cache in system memory: results on Qwen4-35B-A3B, December 26

Qwen4's ten sparse attention layers read at most about 2,048 cached tokens per pass, whatever the context holds.
`--kv-offload-dir` moves the K/V of those layers off the card. This file compares three places for it, all with
`-ctk q3_kv -ctv q3_kv`, on the RX 9070 XT (16,304 MiB, RADV) with the launcher's flags:

- **on the card** (`off`): what the launcher runs today.
- **file** : upstream llama.cpp #34174, which `BASE` already contains. The K/V is a file mapped to host memory and
  the CPU gathers the rows attention needs.
- **system memory** (`pinned`): patch `0012`. The K/V is in system memory that the card reads in place.

How to run it again is in [`README.md`](README.md).

## Summary

| | on the card | file (upstream) | system memory (`0012`) |
|---|---|---|---|
| VRAM the server adds per 1,000 context tokens | 5.9 MiB | 1.9 MiB | 1.9 MiB |
| 131,072 context: VRAM at the server's peak | 15,140 MiB | 14,444 MiB | 14,569 MiB |
| 131,072: a 124,754-token prompt | 1,697 tok/s | 812 tok/s | 1,676 tok/s |
| 131,072: one pass of the model while decoding | 26.73 ms | 36.57 ms | 26.11 ms |
| 262,144 context: expert layers that have to stay in RAM | 4 | 0 | 0 |
| 262,144: a 249,837-token prompt | 676 tok/s | 528 tok/s | 1,516 tok/s |
| 262,144: one pass of the model while decoding | 32.93 ms | 50.69 ms | 26.01 ms |
| 524,288 context: a 499,667-token prompt | not run | ran over the card | 829 tok/s, one expert layer in RAM |
| Log-perplexity against the on-card cache, 32,768 context | | +0.0030 ± 0.0012 | 0 (every token identical) |
| Facts found in the document, the complete rounds below | 32 of 32 | 24 of 24 | 40 of 40 |
| System memory the K/V takes at 262,144 context | none | up to 1,144 MiB, as pages are used | 1,144 MiB from the start |

The desktop held 712 to 902 MiB of the card during these rounds, not the 1,310 MiB of the December 24 results.

- The system-memory mode runs at the speed of the on-card cache. At 64K and 128K the prompt is about 1% slower and
  the decode pass is within about 2% either way. The output is the same token for token.
- It takes the K/V off the card: 4,576 bytes per context token with `q3_kv`. What stays on the card is the indexer
  keys (1,144 bytes per token) and a compute buffer that grows with the context.
- Largest context that ran with every layer on the card: 131,072 before, 262,144 after (the sizes between were not
  tried for the on-card cache; December 24 found 114,688 with the fuller desktop). A context of 262,144 on the card
  needs four expert layers in RAM, and that costs more than half of the prompt speed.
- 524,288 context ran to the end with one expert layer in RAM: 829 tok/s on a 499,667-token prompt, 8 of 8 facts
  found. With every layer on the card it ran over the card at this desktop state.
- 1,048,576 (the model's limit) loads, but does not fit: the driver had moved 0.2 to 1.0 GiB of the server's
  buffers to system memory before the first request, in each of the five settings tried.
- Upstream's file mode works on RADV with `q3_kv`, but it is the slow path here: about half the prompt speed at
  64K and 128K and a third at 256K, 32% to 95% more time per decode pass, seven CPU cores busy while decoding, and
  no F16 window.

## Why not the other ways

**Upstream #34174 (`--kv-offload-dir`, merged December 21)** is part of `BASE` (`1e7cca681`). It is not tied to
CUDA: the K/V is a `CPU_Mapped` buffer, the CPU gathers the rows of the selected groups (`ggml_get_rows` on a
raw-byte view; a `q3_kv` row is 208 bytes, which the view accepts), and the device runs dense attention on what was
gathered. Two things make it a poor fit here. The gather and the upload run every pass, and prompt batches copy
whole windows. And patch `0011` has to switch the F16 window off in this mode, because the window is addressed by
cache cell and gathered rows are not. Its open follow-ups #35383 and #35384 give CUDA a mapped and a pinned mode.

**Discussion #34013 (host memory imported with `VK_EXT_external_memory_host`, a row cache on the card)** is a
3,644-line branch on an older base with its own graph operation, tested on RADV in unit tests only. Upstream's
Vulkan backend refuses host-pointer imports on AMD (`ggml_vk_host_buffer_import_usable`: amdgpu faults all pages of
every imported allocation in again on each submission). Porting it would also mean a second copy of the `q3_kv`
kernels.

**What patch `0012` does instead.** RADV offers a memory heap that is not on the card (11.69 GiB here, "GTT") with
host-visible memory types. The patch adds a second buffer type per Vulkan device, `Vulkan0_Sysmem`, which
allocates there, and puts the K/V of the in-file layers into it. To the graph it is a device buffer: the existing
`set_rows` and flash-attention-rows kernels for `q2_kv`, `q3_kv` and `q4_kv` read and write it in place, the
F16 window stays, and nothing is gathered on the CPU (the graph has 2 splits, as with the on-card cache). It follows
#35384 in structure and in the name of its switch: `LLAMA_KV_OFFLOAD_PINNED=0` keeps the file, `=1` skips the RAM
check, and unset picks system memory when the K/V and 4 GiB more fit in the available RAM. 137 lines added in seven
files. Nothing changes without `--kv-offload-dir`.

## Rounds

One server per round on port 8099: `-ngl 99 -fa on -ctk q3_kv -ctv q3_kv -ub 256 -b 512 -bs -np 1`, drafting with
the MTP head (`q3_kv` too) and the n-gram table, shortlist `ids-general-50k.bin`. Each round sends a document with
eight one-line facts in it and asks for a 256-token summary (prompt speed), a second summary with another seed, then
one question per fact. Decode speed depends on how many drafted tokens are accepted, so the steadier figure is the
time for one pass of the model. No other model was on the card during a round, and other programs used at most one
CPU core.

| Context, prompt | Mode | Expert layers in RAM | Prompt tok/s | Decode tok/s (two seeds) | ms per pass | Facts | VRAM after load | VRAM peak | Card peak |
|---|---|---|---|---|---|---|---|---|---|
| 73,728, 63,891 | on the card | 0 | 1,736 | 97.9, 110.8 | 25.98 | 8/8 | 14,616 | 14,748 | 15,468 |
| | file | 0 | 916 | 72.4, 80.2 | 34.24 | 8/8 | 14,247 | 14,338 | 15,062 |
| | system memory | 0 | 1,714 | 94.9, 112.1 | 26.26 | 8/8 | 14,295 | 14,428 | 15,173 |
| 131,072, 124,754 | on the card | 0 | 1,697 | 117.8, 98.3 | 26.73 | 8/8 | 14,980 | 15,140 | 15,867 |
| | file | 0 | 812 | 77.4, 74.1 | 36.57 | 8/8 | 14,323 | 14,444 | 15,166 |
| | system memory | 0 | 1,676 | 131.6, 94.3 | 26.11 | 8/8 | 14,409 | 14,569 | 15,472 |
| 262,144, 249,837 | on the card | 3 | 641 | 88.9, 69.9 | 34.74 | 8/8 | 15,184 | 15,393 | 16,296 |
| | on the card | 4 | 676 | 71.7, 86.6 | 32.93 | 8/8 | 14,938 | 15,261 | 16,164 |
| | file | 0 | 528 | 51.5, 64.7 | 50.69 | 8/8 | 14,566 | 14,763 | 15,691 |
| | system memory | 0 | 1,516 | 99.6, 113.3 | 26.01 | 8/8 | 14,659 | 14,893 | 15,817 |
| 524,288, 499,667 | system memory | 1 | 829 | 63.1, 82.5 | 37.15 | 8/8 | 14,976 | 15,393 | 16,296 |
| | system memory | 2 | 645 | 74.4, 81.7 | 37.45 | 8/8 | 14,817 | 15,296 | 16,198 |

VRAM in MiB: the server's own (`drm-memory-vram`), and the whole card at its fullest moment.

With three expert layers in RAM the on-card cache at 262,144 filled the card to 16,296 of 16,304 MiB, so the round
was repeated with four.

Three rounds at 524,288 context with every layer on the card did not finish:

| Mode | `-ub` | Server adds at load | What happened |
|---|---|---|---|
| system memory | 256 | 15,175 MiB | 224 tok/s from the start; stopped by hand at 123,917 tokens (188 tok/s). The server's VRAM had gone from 15,175 to 14,795 MiB and its system memory from 2,468 to 2,948 MiB: the driver had moved buffers off the card. |
| system memory | 128 | 15,131 MiB | 198 tok/s after 20,493 tokens; stopped by the round script. |
| file | 256 | 15,080 MiB | 1,143 tok/s at 34K tokens, 843 at 126K, 337 at 245K with the card at 16,152 MiB; stopped by hand. |

This is the cliff of `docs/notes.md`: a server that leaves too little of the card free slows to about 200 tok/s.
The VRAM a system-memory server takes on top of its load grows with the context: 133 MiB at 73,728, 160 at
131,072, 234 at 262,144, and 417 to 479 at 524,288. By these figures a 524,288 server with every layer on the card
would peak near 15,600 MiB, which leaves room for a desktop of about 700 MiB. That was not run.

### Host memory

MiB. "System memory on the card" is `drm-memory-gtt` of the server: memory the driver allocated in RAM for it.
It is not part of the server's resident memory.

| Context | Mode | System memory on the card, after load / peak | Resident, after load / peak | of the peak: anonymous / file | RAM available, after load / lowest | CPU cores, prompt / later requests |
|---|---|---|---|---|---|---|
| 73,728 | on the card | 36 / 360 | 1,358 / 2,358 | 836 / 1,902 | 18,484 / 17,336 | 0.57 / 0.35 |
| | file | 36 / 129 | 1,367 / 3,226 | 763 / 2,627 | 18,348 / 17,709 | 2.67 / 7.17 |
| | system memory | 358 / 682 | 1,379 / 2,667 | 777 / 2,172 | 17,989 / 17,072 | 0.53 / 0.33 |
| 131,072 | on the card | 44 / 368 | 1,378 / 2,365 | 963 / 1,850 | 18,776 / 17,811 | 0.54 / 0.40 |
| | file | 44 / 137 | 1,402 / 3,618 | 904 / 3,109 | 18,699 / 18,060 | 2.33 / 6.68 |
| | system memory | 616 / 940 | 1,382 / 2,561 | 927 / 2,083 | 17,714 / 16,721 | 0.52 / 0.39 |
| 262,144 | on the card, 4 layers in RAM | 62 / 155 | 2,565 / 4,220 | 1,103 / 3,538 | 18,601 / 17,756 | 0.54 / 2.68 |
| | file | 86 / 179 | 1,495 / 3,908 | 999 / 3,306 | 18,404 / 17,783 | 1.79 / 6.73 |
| | system memory | 1,206 / 1,299 | 1,519 / 2,364 | 1,030 / 1,759 | 17,446 / 16,754 | 0.51 / 0.34 |
| 524,288 | system memory, 1 layer in RAM | 2,386 / 2,770 | 1,942 / 7,756 | 1,612 / 6,851 | 16,088 / 14,930 | 0.43 / 1.40 |
| | system memory, 2 layers in RAM | 2,386 / 2,711 | 2,158 / 4,868 | 1,621 / 3,247 | 16,075 / 15,001 | 0.42 / 1.63 |

- The system-memory K/V is allocated whole at load: 322 MiB at 73,728 context, 572 at 131,072, 1,144 at 262,144,
  2,288 at 524,288, 4,576 at 1,048,576 (4,576 bytes per token: ten layers and the draft head's block, K and V).
  The system memory on the card after load shows exactly that. The available RAM went down by roughly as much
  (other programs' use moved between rounds). The server's resident memory does not show it.
- The file's pages count as file-backed resident memory once they are used, and the kernel can write them back to
  the file. Most of the file-backed resident memory in every row is the model file (the token embeddings and the
  n-gram table that stay on the CPU, and expert layers kept in RAM); the kernel can drop those pages.
- No server used swap. The lowest available RAM in these rounds was 14,930 MiB of 23,943.

### What a context token costs on the card

Server VRAM after load, every layer on the card (MiB):

| Context | on the card | file | system memory |
|---|---|---|---|
| 73,728 | 14,613 | 14,243 | 14,307 |
| 131,072 | 14,954 | 14,323 | 14,409 |
| 262,144 | 15,745 (computed from the round with four layers in RAM) | 14,566 | 14,659 |
| 524,288 | | 15,080 | 15,175 |
| 1,048,576 | | | does not fit |

From 131,072 to 524,288 the system-memory server grows by 766 MiB: 2,043 bytes per token, of which 1,144 are the
indexer keys and the rest is the compute buffer (147 MiB at 131,072, 253 at 262,144, 481 at 524,288, 936 at
1,048,576 with `-ub 256`). The file mode is 64 to 95 MiB below it, which is the F16 window it does not have.

At 1,048,576 context every start ended with more system memory in use than the K/V accounts for (4,576 MiB and
about 100 more): the driver had already moved part of the server off the card.

| `-ub` | Indexer keys | Expert layers in RAM | Card after load | System memory on the card after load |
|---|---|---|---|---|
| 256 | `q3_kv` | 0 | 15,974 MiB (desktop 714) | 5,715 MiB |
| 128 | `q3_kv` | 0 | 16,175 MiB (desktop 902) | 5,617 MiB |
| 128 | `q2_kv` | 0 | 15,822 MiB | 5,617 MiB |
| 128 | `q2_kv` | 1 | 16,293 MiB | 4,936 MiB |
| 64 | `q2_kv` | 0 | 15,815 MiB | 5,545 MiB |

A smaller `-ub` barely helps: the compute buffer is 936, 860 and 821 MiB at `-ub` 256, 128 and 64. No request was
sent at this size.

## Quality

`llama-kv-eval` on prose, 32,768 context, 32,768 scored tokens, against the on-card cache (perplexity 1.9293):

| Run | Perplexity | Log-perplexity difference | Same top token |
|---|---|---|---|
| system memory | 1.9293 | 0.00000 (KL 0) | 100% |
| file | 1.9352 | +0.00304 ± 0.00118 | 96.7% |
| on the card, F16 window off | 1.9356 | +0.00324 ± 0.00120 | 96.7% |

The system-memory run is the on-card run token for token. The file mode scores like the on-card cache without its
window (−0.0002 ± 0.0011 against it): what it loses is the window, nothing else.

## Checks

- Patches `0001`-`0012` applied to `BASE` give the tree that was built and measured (same git tree id). The six
  `qwen4-ear` patches still apply on top.
- Slot save and restore (`run/statetest.sh`, 16,384 context, no drafting, window off): on the card and in system
  memory alike, the restored slot continues with the same 40 tokens and identical log-probabilities. The state file
  is the same size (38,118 bytes per token).
- `test-backend-ops`, Vulkan against the CPU implementation, operations `FLASH_ATTN_EXT`, `LIGHTNING_INDEXER`,
  `SET_ROWS`, `GET_ROWS`, `CPY`: 8,668 cases passed, none failed, 1,012 not supported, the counts of December 24.
  These tests use the card's own memory, so they show that the patch left that path alone, not that the new buffer
  type works. The model runs above show that.
- No amdgpu error in the kernel log during any round listed here.

## Tradeoffs and limits

- The K/V moves from VRAM to RAM, 4,576 bytes per context token, taken at load and held until the server exits.
  The server's resident memory does not count it, so tools that judge a process by its resident memory
  underestimate it. With expert layers in RAM as well, both come out of the same 23 GiB.
- The driver's heap for such memory is 11.69 GiB on this machine. The model's full context needs 4.6 GiB of it.
- Context still costs VRAM: about 2 MiB per 1,000 tokens against 5.9. The indexer keys are the larger part.
- The speed is that of the on-card cache only while the server fits on the card. Past that it falls to about
  200 tok/s like any other server here, and the VRAM a server needs beyond its load grows with the context.
- If the system-memory allocation fails, the load fails. It does not fall back to the file.
- The launcher and the installed build are unchanged. The launcher does not pass `--kv-offload-dir`.

## What went wrong on the way

- The first system-memory round (32,768 context) ended 1.3 seconds after the server came up, while another
  session's model was on the card and the machine was short of RAM; the kernel logged
  `amdgpu: Not enough memory for command submission`. The round's output had been cut, so whether the server died
  or the round's watchdog stopped it is not known. The same round passed on a clear card and was not seen to fail
  again. From then on `run/clear.sh` frees the card before every start.
- A rebuild with 16 jobs next to another session's loaded model ran the machine out of memory (774 MiB available,
  swap full) and earlyoom ended several desktop programs and an idle model server. Build with few jobs.

## Not tested

- The usual desktop load of 1,310 MiB. By the loads above, 262,144 context in system memory (14,659 MiB, peak
  14,893) should still fit with every layer on the card, and 131,072 (14,409) with room to spare where `full`
  keeps one expert layer in RAM today. Neither was run at that desktop state.
- 524,288 context with every layer on the card on a lighter desktop, or with `q2_kv` indexer keys (about 176 MiB
  less). Any request at 1,048,576.
- `q2_kv` and `q4_kv` K/V in system memory. The mechanism does not depend on the type, and `test-backend-ops`
  covers the kernels, but no model run used them.
- The automatic choice between file and system memory when RAM is short, and a failed allocation. `--fit`.
- A slot restored into a cache that has its window (the limit `docs/notes.md` lists applies as before).
- More than one slot or sequence, more than one GPU, a card other than this one, a driver other than RADV, and an
  integrated GPU (the buffer type is not offered there).
- Quality above 32,768 context. The modes differ in where the bytes are, not in what they hold.
- A long session: hours of requests, context shift, the server's VRAM growth over time.
