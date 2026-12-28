# Muse Glimmer: what of Ember Engine's speed work carries over, how it was measured

The results and the decisions are in [`RESULTS.md`](RESULTS.md). This file says how to run the measurements
again.

Ember Engine v2.2.0 is a CUDA engine for the same model on an RTX 5070 Ti. Four of its techniques were looked at
for this stack (llama.cpp `6a72ead81` with the patches of this folder, Vulkan, RX 9070 XT): a 1-bit screen in
front of the drafter's output head, a speculative tree checked 16 rows at a time, rejection sampling over that
tree, and a vision encoder that holds no VRAM. Only algorithms were taken, no code.

## Build

The test build is the patched tree (`patches/0001`-`0014`) with tests and examples, in
`~/src/kv-port/glimmer-ember/build`; `run/env.sh` points at it (`BIN`), at the model and at the drafter.
`bench/mk.sh` builds `vbench` into the same folder.

Two environment variables of patch `0014` record what the simulations below read. They cost nothing when unset:

- `LLAMA_DFLASH2_DUMP=<file>`: the drafter's lattice of every round (16 candidate tokens per slot and the 16x16
  scores between the candidates of neighbouring slots).
- `LLAMA_SAMPLER_DUMP=<file>`: the distribution every token was drawn from, after the sampler chain.

## Scripts

All of them start the test server on port 8091 through `run/srv.sh`, which first runs `clear.sh` of
`bench/kv-offload` at the top of the repository: it **stops every other llama-server and `duplex.service`** and
refuses to start unless the card is clear. `run/gpu.sh` wraps a job in the machine's GPU lock.

| Script | What it does |
|---|---|
| `run/srv.sh start <name> <ctx> [flags]` | The server with the launcher's flags. `SPEC=launcher` (n-gram drafting, then the drafter), `dflash2` (the drafter alone), `none`. `NMAX`, `DUMP=1`, `SDUMP=1`, `PERF=1`, `ENVS`. |
| `run/round.sh <label> <ctx>` | One server start, `collect.py`, the drafter's statistics, the server's own VRAM. |
| `run/both.sh <label> <ctx>` | One server start for `lossless.py` (greedy streams with the top-2 probabilities) and then `collect.py`. |
| `run/ctx.sh <label> <ctx> <document tokens>` | A long-context round with `gctx.py` of `bench/kv-offload`: a document read once, summaries, 8 fact questions. `OFFLOAD=1` puts the K/V of the 13 whole-context layers in system memory. |
| `run/collect.py <label>` | 4 chat prompts sampled at the server's defaults with seeds 1 and 2, 2 code prompts at temperature 0. One row per request in `run/requests.tsv`: label, kind, prompt, seed, tokens, tok/s, ms per pass, tokens per pass, drafted, kept. |
| `run/vrows.sh` | `vbench`: the time of one pass of the main model by the number of rows it checks. |
| `run/long.py <label>` | One text written in 3 parts of 2,000 tokens at temperature 0, each part continuing the conversation. |
| `run/longround.sh <label> <ctx>` | One server start for `long.py`, with the log checked for errors. |
| `run/launchertest.sh` | Starts `launcher/glimmer-stack` of this folder on port 8093 in each mode and with each switch, reads the flags and the VRAM of the server it started, asks two questions, stops it. |
| `run/queue-a.sh` ... `queue-g.sh` | The queues that produced `RESULTS.md`, in order. |
| `analysis/treesim.py` | Replays chain and tree drafting policies on recorded lattices and predicts tokens per pass and tok/s from the pass times by rows. |
| `analysis/rejsim.py` | From lattices and sampler distributions: the chance that the first drafted slot is kept under matching and under rejection sampling with 1 to 3 children. |
| `analysis/llnoise.py` | How far the gap between the first and second choice moves between two greedy runs on the same prefix. |
| `analysis/seedcmp.py` | Sampled texts of the same prompt and seed, drafted against plain sampling. |

`run/logs/` (not in git) holds the server logs, the dumps and the texts.

## Order of the measurements

1. `queue-a.sh`: pass time by rows at 2,048 and 32,768 tokens of context, chain rounds with drafts of 5, 7 and 15
   tokens with the lattices recorded, the drafter's time split (Vulkan perf logger).
2. `treesim.py` on those lattices: which tree shape and width would pay.
3. `queue-b.sh`: sampled chat with matching and with llama.cpp's chain rejection sampling
   (`--spec-draft-sampling probabilistic`), `rejsim.py` on its dumps.
4. `queue-c.sh`, `queue-d.sh`: the tree (`--spec-draft-tree`) against the chain and against no drafting.
5. `queue-e.sh`, `queue-f.sh`: the tree with the launcher's drafting, at 55,000 tokens of context, and at 100,000
   with the K/V in system memory.
6. `queue-g.sh`: the pass time at 55,000 tokens with the drafter alone, and the long text.
7. `launchertest.sh`: the launcher itself, every mode and switch.
