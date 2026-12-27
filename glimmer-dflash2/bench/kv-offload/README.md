# Muse Glimmer: K/V cache in system memory, how it was measured

The results are in [`RESULTS.md`](RESULTS.md). This file says how to run the measurements again. The same work
for Qwen4 is in [`bench/kv-offload`](../../../bench/kv-offload); the scripts here follow those.

## What is compared

Two places for the K/V of the 13 layers of Muse Glimmer 1.5 that attend to the whole context, both with
`-ctk q3_kv -ctv q3_kv` and the flags of the `glimmer-stack` launcher (`run/srv.sh`, `MODE=`):

| Mode | Flags | Where the K/V is |
|---|---|---|
| `off` | none | on the card, as the launcher ran it until December 27 |
| `pinned` | `--kv-offload-dir <dir>`, `LLAMA_KV_OFFLOAD_PINNED=1` | patch `0012`: system memory that the card reads in place |
| `auto` | `--kv-offload-dir <dir>` | system memory when the K/V and 4 GiB more fit in the available RAM, on the card otherwise |

`LAYERS=n` with `pinned` or `auto` sets `LLAMA_KV_OFFLOAD_LAYERS=n`: the first n of the 13 layers go to system
memory and the rest stay on the card. The launcher picks n at each start from the free VRAM.

The 39 layers that look back 2,048 tokens, the drafter's 5 layers and the F16 window stay on the card in every
mode. This build has no mapped file (upstream llama.cpp #34174 is newer than its base), so nothing is written to
the directory.

`DRAFT=drafter` loads the DFlash2 drafter with n-gram drafting, `DRAFT=ngram` runs n-gram drafting alone, as the
launcher does when the drafter has no room.

## Build

```
git clone https://github.com/ggml-org/llama.cpp && cd llama.cpp
git checkout 6a72ead81
git am /path/to/glimmer-dflash2/patches/*.patch          # 0001-0012
cmake -S . -B build -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release \
      -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_UI=OFF
cmake --build build -j 6 --target llama-server llama-kv-eval test-backend-ops
```

`run/env.sh` expects the binaries in `~/src/kv-port/glimmer-kvoff/build/bin` (`BIN=` names another folder). Use
few build jobs on a machine with 23 GiB of RAM when a model is loaded elsewhere.

## Data

The document is the rclone manual as Arch Linux installs it (`/usr/share/doc/rclone/MANUAL.txt`, rclone 1.76.1),
the text of `bench/kv-offload`. A prompt longer than the text repeats it under numbered part headers.

## Scripts (`run/`)

| Script | What it does |
|---|---|
| `gpu.sh` | Runs a job under the machine's GPU lock through `bench/kv-offload/run/gpu.sh`: `clear.sh` first, then a check of the available RAM. `QUIET=1` waits for a quiet CPU, `SHARED=1` takes the lock shared (checks that are not timed). |
| `srv.sh` | Starts and stops the test server on port 8091 with the launcher's flags. Runs `bench/kv-offload/run/clear.sh` first and refuses to start if it fails. |
| `round.sh` | One round: start, `gctx.py`, stop. While the server is up a watchdog stops it if another model program takes more than 1,000 MiB of VRAM, or if the prompt runs below 250 tok/s (over the card). |
| `gctx.py` | Short context: the chat and the code prompt of the q3_kv port's benchmark, 1,500 tokens each with seeds 1 and 2, and the code prompt once at temperature 0. Then a document of the given length with eight one-line facts in it: a 256-token summary (prompt speed, decode speed with the context full), a second summary with another seed, one at temperature 0, and one question per fact. Samples memory twice a second. |
| `cmpgreedy.py` | Compares the temperature 0 texts of two rounds. |
| `kveval.sh` | `llama-kv-eval` per mode on the document text; `bench/kv/analysis/kvcmp.py` compares the runs. `pinned6` moves 6 of the 13 layers, `base` runs another build (`BINX=`). |
| `statetest.sh` | Slot save and restore per mode. |
| `tbo.sh` | `test-backend-ops` on the operations a K/V cache goes through. |
| `launchertest.sh` | Starts `launcher/glimmer-stack` on port 8093 in each mode and prints what it chose, what the server took and one answer. |
| `queue-*.sh` | The rounds that were run, in order: `a` the checks and 64K with the drafter, `b` and `c` 128K and 256K and the rounds without the drafter, `d` 6 of 13 layers and the load at 524,288, `e` a round at 524,288. |

`clear.sh` stops other programs' model servers (the live server on 8081 and `duplex.service` included). Run
`bench/kv-offload/run/restore.sh` when the measurements are over, and start by hand whatever else its
`logs/stopped.txt` lists.

## Result files (`run/`)

`rounds.tsv`, one row per round: label, target document tokens, tokens before the request, prompt tokens
evaluated, prompt tok/s; chat: tok/s, ms per pass, tokens per pass, share of drafted tokens kept; code: the same
four; document: decode tok/s (mean), per seed, ms per pass, tokens per pass, share of drafted tokens kept; facts
found; the server's VRAM after load, after the short requests and at its peak; its system memory on the card after
load and at its peak (MiB, `drm-memory-vram` and `drm-memory-gtt` of `/proc/<pid>/fdinfo`); resident memory after
load and peak, peak anonymous and file-backed resident memory, peak swap; RAM available after load and at its
lowest; the card's VRAM and system memory in use at their peaks (all programs); the most VRAM another model program
held; CPU cores the server used during the document, CPU cores other programs used then; note (mode, with `:n`
when `LAYERS=n`, and drafting); time.

A pass is one run of the main model: with the drafter it checks up to five drafted tokens, so tokens per pass is
above 1 and decode speed is tokens per pass divided by the time of a pass (the drafter's own pass included).

`requests.tsv`, one row per request: label, target, tokens before the request, kind (`chat`, `code`, `code-t0`,
`summary`, `summary-t0`, `fact`), seed or depth, prompt tokens evaluated, prompt ms, prompt tok/s, tokens
generated, ms, tok/s, draft tokens, draft tokens accepted, CPU cores (server), CPU cores (others), finish reason,
hit and expected code (facts), end of the reply, time.

`load.tsv`, one row per start: label, mode (with `:n` when `LAYERS=n`), drafting, context, cache type and window, card VRAM before and after
the start, system memory on the card before and after, time.

Memory figures: the system memory a `pinned` cache takes is not part of the server's resident memory. The driver
owns those pages, so they show as `drm-memory-gtt` of the process and in `mem_info_gtt_used` of the card, and
`MemAvailable` goes down by the same amount.

`results/` holds what the scripts printed: `rounds.txt` (the queues), `quality-prose32k.txt` (`llama-kv-eval` and
the temperature 0 texts), `checks.txt` (slot save and restore, backend tests, the patch series) and `launcher.txt`
(`launchertest.sh`). `run/logs/` and `eval/` are not in the repository.
