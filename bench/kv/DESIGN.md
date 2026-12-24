# K/V cache below 4 bits: design

The K/V cache is what limits the context on a 16 GB card: with `-ctk q4_0 -ctv q4_0` Qwen4-35B-A3B takes 7,776 bytes
per context token (ten attention layers, their indexer keys and the draft head's block), 972 MiB at 131,072 context.
This is the design that replaces it and the evidence for each choice. The measurements on the running model are in
[`RESULTS.md`](RESULTS.md).

## What it is

- Three cache types, `q2_kv`, `q3_kv` and `q4_kv`, for `-ctk`, `-ctv`, `-ctkd` and `-ctvd`. Any pair can be mixed,
  with each other and with the existing types.
- A block is 64 values of one token (a quarter of one head of Qwen4): an f16 step `d` and 64 codes of 2, 3 or 4 bits.
  A value is `d * (code - (2^bits - 1) / 2)`: evenly spaced levels around zero, none at zero. 18, 26 and 34 bytes per
  block, so 2.25, 3.25 and 4.25 bits per value (`q4_0`: 4.5).
- The step is chosen per block when the token is written: five candidate steps around the best step for a Gaussian of
  the block's RMS, the one with the smallest squared error wins, and the stored step is then rescaled so that the
  block keeps its inner product with the original on average (`d = <x,x> / <x,c>`).
- K and V are rotated before they are stored (the Hadamard rotation that llama.cpp already applies for quantized
  caches), queries are rotated the same way, and the attention output is rotated back.
- Next to the quantized cache, the rows of the most recently written cells are also kept as F16 ("the window").
  Attention reads a cell from the window when it is there and from the quantized cache otherwise. The window is 1/32
  of the context, at least 1,024 and at most 4,096 cells: 22 MiB for Qwen4 at 32,768 context (ten layers and the
  draft head's block), 88 MiB from 131,072 on. `LLAMA_KV_WINDOW=<cells>` sets the size, 0 switches it off.
- No special handling of the first tokens ("sinks"), the same types in every layer.

Recommended pair: `q3_kv` for both, with the window. At 131,072 context that is 790 MiB against 972 MiB for `q4_0`
(702 MiB of cache, 28% less, and 88 MiB of window), and the model scores within 0.2% of perplexity of `q4_0`: inside
the measuring error at 65K and 131K, one to two standard errors behind at 32K. The smaller pair is `q2_kv` keys with
`q3_kv` values: 662 MiB (574 + 88), 0.3 to 0.6% of perplexity behind `q4_0`. `q4_kv` for both is 5.5% smaller than
`q4_0` at the same scores; with the window it scores a little better than `q4_0`, but then it is no longer smaller.

## How it was measured

Two levels. Offline: `llama-kv-dump` writes the K, V and query rows of real prompts (prose and code, 8,192 tokens,
every attention layer), and `analysis/kvsim.py` quantizes them with a candidate scheme and reports the relative error
of the attention output (softmax(QK)V against the unquantized result). That is fast enough for hundreds of schemes.
On the model: `llama-kv-eval` scores the second half of a long text chunk and stores the top-32 log-probabilities of
every position; `analysis/kvcmp.py` compares two runs position by position: the difference in negative
log-likelihood of the true token (dNLL) with its standard error, the KL divergence of the token distributions, and
how often the most likely token is the same. `q8_0` against F16 gives KL 0.004 on this model: that is the noise
floor, set by the model's sparse attention reacting to any small change.

Offline numbers below are the mean relative error of the attention output over the layers tested, lower is better.

## Bits for keys and bits for values

On the model, 65,536 context, prose, against `q8_0` (32,768 scored tokens, no window):

| K / V bits | bytes per token and layer | dNLL | KL | same top token |
|---|---|---|---|---|
| `q4_0` / `q4_0` | 720 | +0.0020 ± 0.0008 | 0.0072 | 97.9% |
| 4 / 4 | 680 | +0.0023 ± 0.0008 | 0.0075 | 97.7% |
| 3 / 4 | 584 | +0.0032 ± 0.0010 | 0.0106 | 97.2% |
| 3 / 3 | 520 | +0.0051 ± 0.0012 | 0.0137 | 96.9% |
| 2 / 4 | 488 | +0.0063 ± 0.0014 | 0.0202 | 96.2% |
| 4 / 2 | 552 | +0.0088 ± 0.0015 | 0.0241 | 96.0% |
| 2 / 3 | 424 | +0.0103 ± 0.0015 | 0.0228 | 96.0% |
| 3 / 2 | 456 | +0.0118 ± 0.0015 | 0.0261 | 95.8% |
| 2 / 2 | 360 | +0.0186 ± 0.0019 | 0.0360 | 95.0% |

Bytes count K, V and the indexer keys, which follow the K type (256 values per token and layer).

- Values need the bits at least as much as keys. 2-bit keys with 4-bit values beat 4-bit keys with 2-bit values and
  are smaller. This is the opposite of the "more bits for keys" split of the Fermion-KV modes (`k4v2`, `k3v2`) that
  this work started from. A likely reason: in Qwen4 the indexer picks the cells and the keys only weigh the 2,000
  or so that were picked, while every value lands in the output directly.
- The cost of a width grows with the context: `q3_kv`/`q3_kv` is +0.0027 at 32K, +0.0051 at 65K and +0.0071 at 131K.
- The type of the indexer keys makes no measurable difference (2-bit, 3-bit and `q4_0` indexer keys under a 3/3
  cache: KL 0.0106, 0.0118, 0.0108 at 32K), so it follows `-ctk`. `LLAMA_IDX_CACHE_TYPE` overrides it.
- The spread between layers is small (a factor of 2 to 3 in output error), too small for per-layer widths to pay.

## The step: scale rule

Offline, 64-value blocks, attention output error for K / V:

| Rule | 2 bits | 3 bits | 4 bits |
|---|---|---|---|
| step from the largest value (as `q4_0` does) | 0.0388 / 0.0558 | 0.0066 / 0.0088 | 0.0015 / 0.0019 |
| Gaussian-optimal step from the block's RMS | 0.0227 / 0.0404 | 0.0066 / 0.0098 | 0.0020 / 0.0027 |
| the same, step refitted by least squares | 0.0197 / 0.0403 | 0.0050 / 0.0097 | 0.0014 / 0.0026 |
| the same, step refitted to keep the inner product | 0.0165 / 0.0350 | 0.0045 / 0.0090 | 0.0014 / 0.0025 |
| best of five steps, least-squares refit (5 layers) | 0.0241 / 0.0372 | 0.0058 / 0.0080 | 0.0015 / 0.0018 |
| best of five steps, inner-product refit (5 layers) | 0.0201 / 0.0318 | 0.0054 / 0.0074 | 0.0015 / 0.0018 |
| `q4_0` (4.5 bits) | | | 0.0011 / 0.0014 |

The first four rows are over twenty layer dumps, the next two over five (on those five the RMS rule with the
least-squares refit measures 0.0248 / 0.0378 at 2 bits). At 2 bits the largest value is the wrong anchor: one outlier
makes the step too wide for the other 63 values. At 3 and 4 bits neither fixed rule wins for both keys and values,
which is why the step is searched. The refit that keeps the inner product beats the least-squares one because
attention uses inner products: least squares shrinks every row a little, which biases all scores the same way. Nine
candidate steps instead of five, or two rounds of alternating between codes and step, change the third digit.

Lloyd-Max levels (unevenly spaced, optimal for a Gaussian) gave nothing over evenly spaced levels with a searched
step: 0.0242 against 0.0241 for 2-bit keys, 0.0057 against 0.0057 at 3 bits, 0.0369 against 0.0371 for 2-bit values.
Even levels decode with one multiply and no table, so they stay.

## Block size

| Values per step | bits per value (2-bit codes) | 2 bits K / V | 3 bits K / V |
|---|---|---|---|
| 256 | 2.06 | 0.0204 / 0.0438 | 0.0053 / 0.0109 |
| 128 | 2.13 | 0.0201 / 0.0423 | 0.0052 / 0.0104 |
| 64 | 2.25 | 0.0197 / 0.0403 | 0.0050 / 0.0097 |
| 32 | 2.50 | 0.0188 / 0.0379 | 0.0047 / 0.0086 |

Flat: halving the block buys 4 to 11% of the error for a quarter of a bit. 64 was taken because it divides every head
size in use and keeps the overhead at 0.25 bits. One block belongs to one token, so a token is written in one step.

## Rotation

| Rotation before quantizing | 3-bit K | 3-bit V | 2-bit V | `q4_0` K / V |
|---|---|---|---|---|
| none | 0.0071 | 0.0302 | 0.0834 | 0.0013 / 0.0021 |
| Hadamard over 64 values | 0.0053 | 0.0098 | 0.0405 | 0.0012 / 0.0014 |
| Hadamard over 256 values (the head) | 0.0055 | 0.0091 | 0.0392 | 0.0012 / 0.0014 |

Values have a few large channels, and without the rotation a 3-bit step wastes its range on them: the error is three
times higher. Keys gain a quarter. llama.cpp already rotates for quantized caches (256 for keys, 64 for values on this
model); the new types use that unchanged.

## Per channel or per token

KIVI quantizes keys per channel over a group of tokens and values per token with a min/max range, and keeps the
tokens of the unfinished group at full precision. Fermion-KV seals blocks of 64 or 128 tokens in the same way. At
equal bits per value, five layers:

| Scheme | bits per value | K | V |
|---|---|---|---|
| this design, 2-bit | 2.25 | 0.0241 | 0.0371 |
| KIVI's layout, 2-bit: keys per channel over 128 tokens, values per token (min/max of 64 values), no rotation | 2.25 / 2.5 | 0.0288 | 0.0653 |
| per channel over 128 tokens for both, rotated, 2-bit | 2.25 | 0.0281 | 0.0481 |
| this design, 3-bit | 3.25 | 0.0057 | 0.0078 |
| KIVI's layout, 3-bit | 3.25 / 3.5 | 0.0052 | 0.0101 |
| per channel over 128 tokens for both, rotated, 3-bit | 3.25 | 0.0049 | 0.0071 |
| this design, 4-bit | 4.25 | 0.0014 | 0.0017 |
| per channel over 128 tokens for both, rotated, 4-bit | 4.25 | 0.0011 | 0.0015 |

The per-channel rows use a minimum and a maximum per channel and group, as KIVI does. The rows of this design use
the least-squares refit; the inner-product refit that is built in is better still at 2 bits (0.0201 / 0.0318).

Per-channel groups are 10 to 20% better at 3 and 4 bits and worse at 2 bits. A step from 3 to 4 bits is a factor of
four, so that gain is worth about a tenth of a bit. It would cost a cache that cannot store a token until its group of
128 is full: a second store for the open group, a sealing pass, and care with every operation that removes or
reuses single cells (rejected drafts, checkpoints, sequence removal). Per-token blocks need none of that, and the
window below gives recent tokens full precision without it.

## The window

Offline, the tokens nearest to the query matter most. Keeping the last n tokens at full precision, 3-bit keys with
2-bit values, attention output error:

| Tokens at full precision | 0 | 16 | 64 | 128 | 512 | 2,048 |
|---|---|---|---|---|---|---|
| output error | 0.0435 | 0.0310 | 0.0219 | 0.0178 | 0.0120 | 0.0056 |

Four leading tokens at full precision ("sinks") change next to nothing: 0.0431 against 0.0435, and 0.0173 against
0.0178 next to a 128-token window. So there is no sink handling.

On the model the window had to be larger than offline suggested. 32,768 context, `q3_kv` for both, prose, against
F16 (16,384 scored tokens; on the same text `q4_0` measures KL 0.0057 and `q8_0` 0.0042):

| Window | none | 128 (emulated) | 512 | 1,024 | 2,048 |
|---|---|---|---|---|---|
| KL | 0.0112 | 0.0102 | 0.0066 | 0.0061 | 0.0058 |
| same top token | 97.4% | 97.6% | 98.0% | 98.1% | 98.2% |

How large it has to be depends on the context. dNLL of `q3_kv` for both against the set's reference, by window:

| Set | none | 1,024 | 2,048 | 4,096 | `q4_0` |
|---|---|---|---|---|---|
| code, 32,768 | +0.0066 | +0.0028 | +0.0023 | +0.0030 | +0.0009 |
| prose, 65,536 | +0.0051 | +0.0018 | +0.0011 | +0.0017 | +0.0020 |
| prose, 131,072 | +0.0071 | +0.0024 | +0.0015 | +0.0005 | 0.0000 |
| code, 131,072 | | +0.0009 | | -0.0008 | -0.0014 |

The standard error of each number is 0.0008 to 0.0011. Up to 65K a window above 1,024 buys nothing. At 131K the
4,096 window is 0.002 better than the 1,024 one on both texts and comes within 0.0005 of `q4_0`. So the size follows
the context: 1/32 of it, rounded down to a power of two, 1,024 at least and 4,096 at most. 4,096 cells are 88 MiB
with the draft head's window, the price of 16,000 tokens of 3-bit cache. Sizes above 4,096 were not measured, and
neither was a window of `q8_0` rows, which would halve that.

A window is worth about one bit of the keys: 2-bit keys with 3-bit values and the window measure like 3/3 without it.
More bits for the values do not replace it: 3-bit keys with 4-bit values and a 1,024 window score +0.0022 at 131K,
the same as 3/3 with that window.

How it works: the window is a ring. Cell c lives in slot `c mod n` for a window of n cells; a table says which cell each slot holds.
Every pass writes the K and V rows of its tokens into the cache (quantized) and into their slots (F16), and attention
looks the cell up in the table before it reads. The quantized cache always holds every cell, so nothing else in
llama.cpp has to know about the window: state files, checkpoints, rejected drafts and sequence removal work on the
cache as before. After a state is restored the window is empty and fills again as tokens are written, so the first
replies after a restore read the last tokens at the cache's precision.

The first version of this idea was tested before any kernel was written: `LLAMA_KV_EMU=<k type>,<v type>,<window>`
runs an F16 cache and overwrites cells older than the window with what the given types would store. The real window
reproduced it (KL 0.0066 against 0.0066 at 512, 0.0058 against 0.0058 at 2,048, 0.0075 against 0.0077 at 65K).

One lookup per four values would be slow, so the table that is uploaded each pass ends with two numbers: the lowest
and the highest cell that any slot holds. A cell outside that range is read from the quantized cache without a
lookup.

## What was not taken from the notes on Fermion-KV

| Their design (as far as the public package shows) | Here |
|---|---|
| More bits for keys than for values (4/2, 3/2) | Equal widths, or fewer bits for keys (3/3, 2/3): values need them on this model |
| Blocks of 64 or 128 tokens, sealed when full, the open block at full precision | One block per token and head quarter, written at once, plus a ring of the last 1,024 to 4,096 cells at F16 |
| Four leading tokens kept apart | Nothing: no effect measured |
| 132 bytes per token, head and layer at 4 bits (head size 128) | `q4_kv`: 136 bytes for the same (64-value blocks) |
| Key sketching (QJL) as a test mode | Not tried |
| Drafts that avoid crossing a block seal | Not needed: no seals |

Their published sizes (131K context in 0.85 GB against 4.48 GB at FP16) are a factor of 5.3. On Qwen4 the same
factor against F16 is 3.6 for `q4_0`, 4.9 for 3/3 and 6.0 for 2/3 (16 bits against 4.5, 3.25 and 2.25 to 3.25).
