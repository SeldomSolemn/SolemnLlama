# speed2: Qwen4-35B-A3B speed work of December 22

Scripts and raw rows of the second round of speed work on Qwen4-35B-A3B (Vulkan, one Radeon RX 9070 XT 16 GB, Mesa
RADV 26.3.1). Every request that was measured is a row in `results.tsv`, including rounds that failed or were spoiled.
The findings are in [RESULTS.md](RESULTS.md). The server logs and the gate outputs the scripts write to `logs/` are not in
the repository.

## Scripts

| File | What it does |
|---|---|
| `gpu-lock.sh <label> <minutes> <command…>` | Runs a command while holding the machine's GPU lock (`/run/user/1000/solemnbox-gpu.lock`), after waiting until no other model server holds VRAM and the CPU is quiet. Timed runs take the lock exclusively. Builds take it shared (`flock -s`). |
| `qsrv.sh start <name> <bin dir> <ctx> [flags…]`, `qsrv.sh stop` | Test server on port 8097 with the launcher's flags. `SPEC` replaces the speculative flags. |
| `round.sh <label> <bin dir> <ctx> <workloads> [flags…]` | One round: drop the n-gram table from the page cache, start the server, run `qbench.py`, stop the server. `GATE=1` also runs `qgate.py`. |
| `qbench.py <label> [workloads]` | The timed requests. Three seeds per prompt unless `--seeds` says otherwise. |
| `qgate.py run|cmp|show` | Quality gates: paired next-token log-probabilities, temperature-0 text, tool calls, thinking split, draft acceptance. |
| `qdist.py <label> [draws]` | Draws short continuations with host sampling and with backend sampling for the same seeds and compares them. |
| `report.py name='label regex' …` | Pooled speed per workload for groups of rounds in `results.tsv`. Leaves out the rounds in `spoiled.txt`. |
| `close3.sh <step>` | The closing run of the recorded build: `gate`, `kl`, `speed`, `deep`, `full`, `ops`. |
| `final-chain.sh <step>`, `kl-chain.sh <step>` | The same steps for the candidate without patch 0006, the paired perplexity comparison (`llama-perplexity --kl-divergence`), and the rounds with `-bs`. |
| `spoiled.txt` | Rounds that ran while another program used the CPU, with the reason. |
| `tools/evict.py <file>` | Drops a file from the page cache. |
| `tools/ple_io.py` | Times cold random reads of the n-gram table. |
| `tools/pstate.py <mode> [command…]` | Holds an amdgpu power state while a command runs. |

## Workloads

| Name | Request |
|---|---|
| `think` | One reasoning question, up to 1,200 tokens. Same prompt as `bench/bench.py`. |
| `chat` | Three chat turns with a system prompt and two tools, up to 600 tokens each. |
| `code` | About 7,000 tokens of C++ in, an explanation out, up to 800 tokens. Same prompt as `bench/bench.py`. |
| `edit` | Give a C++ file back with a rename, up to 3,500 tokens. Same prompt as `bench/bench.py`. The model thinks first, for a length that differs between builds, so tokens per pass differ between builds. |
| `copy` | The `edit` request with thinking off. The output is the copied file alone, so builds write nearly the same text. |
| `codegen` | Two short coding requests. |
| `deep30`, `deep`, `deep100` | A prompt of about 30,000, 59,000 or 104,000 tokens, one seed. |

## Columns of results.tsv

One row per request, tab-separated. Older rows stop at an earlier column, and the last column is always the time.

| # | Column |
|---|---|
| 1 | round label |
| 2 | workload (`name:first` is the first of two identical requests of a `--twice` run) |
| 3 | prompt index within the workload |
| 4 | seed |
| 5 | generated tokens per second |
| 6 | milliseconds per decode pass |
| 7 | tokens per pass |
| 8 | draft acceptance (accepted / drafted) |
| 9 | generated tokens |
| 10 | generation time, ms |
| 11 | drafted tokens |
| 12 | accepted draft tokens |
| 13 | prompt tokens |
| 14 | prompt tokens per second |
| 15 | GPU busy, percent (mean of samples) |
| 16 | CPU of the server process, percent of one core |
| 17 | major page faults of the server |
| 18 | VRAM left on the card, MiB |
| 19 | VRAM held by other model servers, MiB |
| 20 | finish reason |
| 21 | characters of reasoning |
| 22 | characters of content |
| 23 | tool calls |
| 24 | CPU of all other processes, percent of one core |
| 25 | MiB the server read from storage |
| 26 | minor page faults of the server |
| 27 | GPU core clock, MHz (mean of samples; rows from 11:15 on December 22) |
| 28 | lowest GPU core clock sample, MHz |
| 29 | board power, W (mean of samples) |
| last | date and time |

A row whose fifth column is `FAILED` holds the error. Rows that end in `INVALID: …` were measured while something
else used the machine and are kept for the record only.
