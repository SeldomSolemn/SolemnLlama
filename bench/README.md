# Benchmark scripts and results

Working scripts, as they were used: they read their input text from files of one Arch-based system (llama.cpp
sources under `/usr/src/debug`, Python's standard library, licence texts) and expect to live in `~/llm/bench`.
Change those paths to use them elsewhere.

- `srv.sh start <name> <ctx> <n-cpu-moe> [flags]` / `srv.sh stop`: one test server on its own port.
- `bench.py <label> [workloads]`: `think` (reasoning about a short question), `code` (about 7,000 tokens of C++ in,
  an explanation and code out), `edit` (change code it was just given), `answer`, and `deep30` / `deep` /
  `deep100` (a prompt of about 30k / 59k / 104k tokens). Appends to `results.tsv`.
- `sweep.sh <file>`: runs a list of configurations one after the other.
- `validate.py`: top-20 next-token probabilities at many context lengths, to compare two builds token by token.
- `tools/vramhog.c`: holds a given amount of VRAM for a while, to test what happens under memory pressure.

## results.tsv

No header. Columns: label, workload, decode tok/s, ms per pass, tokens per pass, share of drafted tokens accepted,
prompt tokens, prompt tok/s, GPU busy %, CPU %, page faults, VRAM left (MiB), tokens generated, time of day, and
(later rows) the number of seeds averaged. Rows are in the order they were run, dead ends included.

The rows behind the published before/after figures are `O_short`, `O_every`, `O_full` (stock package, the earlier
settings with 0 / 4 / 7 expert layers in RAM) and `N_short`, `N_every`, `N_full` (this build, all on the GPU):
three seeds each, idle desktop, run back to back.

One trap: do not repeat a prompt to average out noise while n-gram drafting is on. The drafter replays the
previous answer and the second run comes back several times faster.
