# K/V cache in system memory: how it was measured

The results are in [`RESULTS.md`](RESULTS.md). This file says how to run the measurements again.

## What is compared

Three places for the K/V of Qwen4-35B-A3B's ten sparse attention layers (and of the draft head's block), all with
`-ctk q3_kv -ctv q3_kv` and the launcher's flags (`run/srv.sh`, `MODE=`):

| Mode | Flags | Where the K/V is |
|---|---|---|
| `off` | none | on the card, as the launcher runs it today |
| `file` | `--kv-offload-dir <dir>`, `LLAMA_KV_OFFLOAD_PINNED=0` | upstream llama.cpp #34174: a file mapped to host memory; the CPU gathers the rows attention needs |
| `pinned` | `--kv-offload-dir <dir>`, `LLAMA_KV_OFFLOAD_PINNED=1` | patch `0012`: system memory that the card reads in place |

Without the variable the build picks `pinned` when the K/V and 4 GiB more fit in the available RAM, and `file`
otherwise.

## Build

```
./apply.sh <llama.cpp clone> build/llama          # upstream at BASE + patches 0001-0012
cmake -S build/llama -B build/llama/build -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release \
      -DLLAMA_BUILD_TESTS=ON -DLLAMA_BUILD_EXAMPLES=ON -DLLAMA_USE_PREBUILT_UI=OFF
cmake --build build/llama/build -j 6 --target llama-server llama-kv-eval
```

`build/` is not in the repository. Nothing is installed: the test server runs from `build/llama/build/bin` on port
8099. Use few build jobs on a machine with 23 GiB of RAM when a model is loaded elsewhere: 16 jobs next to another
session's model ran the machine out of memory on December 25.

## Data

`data/prose.txt` is the rclone manual as Arch Linux installs it (rclone 1.76.1, `/usr/share/doc/rclone/MANUAL.txt`,
sha256 `f080b6ad…a389`, the text of `bench/kv`). It is about 737,000 tokens long; a longer prompt repeats it under
numbered part headers.

## Scripts (`run/`)

| Script | What it does |
|---|---|
| `clear.sh` | Frees the card before a start: stops `duplex.service`, its voice-model scopes and every other `llama-server` process, then waits until none is left and the card as a whole shows less than 1,500 MiB of VRAM and 1,000 MiB of system memory in use. Fails otherwise. What it stopped is listed in `logs/stopped.txt`. |
| `restore.sh` | Starts the systemd units that `clear.sh` stopped. |
| `gpu.sh` | Runs a job under the machine's GPU lock (`bench/speed2/gpu-lock.sh`), after `clear.sh` and a check of the available RAM. `QUIET=1` waits for a quiet CPU. |
| `srv.sh` | Starts and stops the test server. Runs `clear.sh` first and refuses to start if it fails. |
| `round.sh` | One round: start, `ctxbench.py`, stop. While the server is up a watchdog stops it if another model program takes more than 1,000 MiB of VRAM. |
| `ctxbench.py` | A document of the given length with eight one-line facts in it, a 256-token summary (prompt speed, decode speed), one more summary with another seed (decode speed over the cached document), then one question per fact. Samples memory twice a second. |
| `kveval.sh` | `llama-kv-eval` per mode on the same text; `../kv/analysis/kvcmp.py` compares the runs. |
| `statetest.sh` | Slot save and restore per mode. |
| `tbo.sh` | `test-backend-ops` on the operations a K/V cache goes through. |
| `queue-*.sh` | The rounds that were run, in order. |

## Result files (`run/`)

`rounds.tsv`, one row per round: label, target tokens, tokens before the request, prompt tokens evaluated, prompt
tok/s, decode tok/s (mean), decode tok/s per seed, ms per pass of the model, draft acceptance, facts found,
server VRAM after load, server VRAM peak, server system memory on the card after load and peak (MiB,
`drm-memory-vram` and `drm-memory-gtt` of `/proc/<pid>/fdinfo`), resident memory after load and peak, peak
anonymous / file / shmem resident memory, peak swap, RAM available after load and at its lowest, the card's VRAM in
use at its peak (all programs), the most VRAM another model program held, CPU cores the server used during the
prompt, CPU cores other programs used then, CPU cores during the later requests, note (mode, `-ub`, expert layers
in RAM), time.

`requests.tsv`, one row per request: label, target, tokens before the request, kind (summary or needle), seed or
depth, prompt tokens evaluated, prompt ms, prompt tok/s, tokens generated, ms, tok/s, draft tokens, draft tokens
accepted, CPU cores (server), CPU cores (others), finish reason, hit and expected code (needles), reply, time.

`load.tsv`, one row per start: label, mode, context, cache types, indexer type and window, `-ub`, expert layers in
RAM, card VRAM before and after the start, system memory on the card before and after, time.

Memory figures: the system memory a `pinned` cache takes is not part of the server's resident memory. The driver
owns those pages, so they show as `drm-memory-gtt` of the process and in `mem_info_gtt_used` of the card, and
`MemAvailable` goes down by the same amount. A `file` cache shows as file-backed resident memory as its pages are
touched.

`results/` holds what the scripts printed: `rounds.txt` (every round of the queues, the ones that failed included),
`quality-prose32k.txt` and `checks.txt`. `run/logs/` and `eval/` are not in the repository.

`clear.sh` stops other programs' model servers. Run `restore.sh` when the measurements are over, and start by hand
whatever else `logs/stopped.txt` lists.
