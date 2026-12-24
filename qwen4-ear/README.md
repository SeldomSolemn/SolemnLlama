# qwen4-ear: speech for Qwen4-35B-A3B in llama.cpp

Qwen4-35B-A3B hears English speech through the Streaming Ear ("Hears" v2, `babybirdprd/Qwen4-35B-A3B-Streaming-Ear`).
There is no speech-to-text step and no change to the weights of Qwen4. These patches add the ear to the tuned
llama.cpp build of this repository: a library part, a test tool (`llama-ear`) and an audio API in `llama-server`.
The ear runs on Vulkan next to the model on one 16 GB card.

State: built and tested on the RX 9070 XT with the abliterated IQ3_XXS model. Nothing is installed: the build lives in
its own folder and the live server was not touched.

## What is here

| Path | Content |
| --- | --- |
| `patches/0001-*.patch` | libllama: rows that take the place of the output of a layer (`llama_set_layer_inject`) |
| `patches/0002-*.patch` | `common/ear`: mel, audio encoder, thinker layers, adapter, live sounds, flags |
| `patches/0003-*.patch` | `llama-ear`: runs and checks the ear, writes other quantizations |
| `patches/0004-*.patch` | `llama-server`: sounds in messages, live streams, pause detector |
| `patches/0005-*.patch` | the ear keeps the conv stem output of full chunks (speed, mostly on the CPU) |
| `patches/0006-*.patch` | server fixes after a review: rows as keys in kept prompts, `--ear-remote-audio`, stream delete, odd PCM16 bodies |
| `apply.sh` | adds the patches to a tree that `../apply.sh` made |
| `verify/` | scripts for the numeric check, the API test and the measurements |
| `results/` | the output of these scripts from the test machine |

The patches apply on `../BASE` plus `../patches` (0001 to 0006). The flags and the API are described in
`tools/ear/README.md` of the patched tree.

## Build

```sh
../apply.sh ~/src/llama.cpp ~/src/llama-ear-tree     # the tuned tree
./apply.sh ~/src/llama-ear-tree                      # plus the ear
cmake -S ~/src/llama-ear-tree -B ~/src/llama-ear-build -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON \
      -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF
cmake --build ~/src/llama-ear-build --target llama-server llama-ear
```

## Ear files

`convert_ear_to_gguf.py` writes Q8_0 and Q4_0. `llama-ear --requantize` writes other types from an F16 file
(`--type` for the thinker layers, `--type-enc` for the encoder). The table shows how close the rows for layer 3 are to
the PyTorch reference in FP32, on the three reference clips (cosine over all rows).

| File | Size | Rows vs FP32 reference | Experts (move to RAM with `--ear-experts-cpu`) |
| --- | --- | --- | --- |
| Q8_0 | 3.95 GiB | 0.99984 to 0.99989 | 2811 MiB |
| Q5_K | 2.53 GiB | 0.99807 to 0.99932 | 1907 MiB |
| Q4_K-encQ8 (thinker Q4_K, encoder Q8_0) | 2.39 GiB | 0.99821 to 0.99867 | 1530 MiB |
| Q4_K | 2.09 GiB | 0.99731 to 0.99805 | 1475 MiB |
| Q4_0 | 2.09 GiB | 0.99524 to 0.99667 | |

The reference harness itself runs in BF16, and its rows are 0.99962 to 0.99984 close to an FP32 run of the same
code. So Q8_0 is as close to FP32 as the reference is. A K-quant is better than Q4_0 at the same size.
Recommended: Q4_K-encQ8 with `--ear-experts-cpu`, or Q4_K where 300 MiB matter. The Q5_K and Q4_0 files were measured
on 2026-12-23 and are no longer in the model folder, the ear-alone table has no rows for them.

## Run

```sh
llama-server -m Qwen4-35B-A3B-IQ3_XXS.gguf -ngl 99 --n-cpu-moe 6 -ot per_layer_token_embd=CPU -fa on \
  -ctk q4_0 -ctv q4_0 -c 16384 -np 1 --jinja --host 127.0.0.1 --port 8097 \
  --ear qwen4-ear-v2-Q4_K-encQ8.gguf --ear-experts-cpu
```

A chat request with a sound, and the pause detector:

```sh
curl -s http://127.0.0.1:8097/v1/chat/completions -d '{
  "messages": [{"role": "user", "content": [
    {"type": "input_audio", "input_audio": {"data": "'$(base64 -w0 clip.wav)'", "format": "wav"}}]}],
  "audio_pause": true}'
```

Live speech:

```sh
ID=$(curl -s -X POST http://127.0.0.1:8097/v1/audio/streams | jq -r .id)
curl -s --data-binary @piece.pcm http://127.0.0.1:8097/v1/audio/streams/$ID          # PCM16, 16 kHz, mono
curl -s -X POST http://127.0.0.1:8097/v1/audio/streams/$ID/end
# in a message: {"type": "audio_stream", "audio_stream": {"id": "<ID>"}}
curl -s -X DELETE http://127.0.0.1:8097/v1/audio/streams/$ID                         # when the talk is over
```

Where a sound may come from: base64 in the request (`input_audio`, or a `data:` URL in `audio_url`) and `file://`
under `--media-path`. The server downloads a sound from a http(s) address only with `--ear-remote-audio`.

## Saved slots and prompt caches

Saved slots (`--slot-save-path`), the prompt cache in RAM and the prompt cache on the disk (`--cache-disk`) work with
sounds. A prompt that a slot keeps holds a key for each row of a sound, and the state of the model has the effect of
the rows. The rows that the model is given always come from the request. So:

- A request that brings the same sound again uses the saved state (in the test 65 of 69 tokens after a restore, and
  362 of 366 tokens from the disk cache after a restart of the server).
- Where a part of the prompt must be evaluated again, the rows of the request are used. The review saw that a
  restored prompt has no row numbers and expected such a request to fail. It does not, because a kept prompt is never
  the source of rows: the message "failed to give the sounds of the prompt to the model" guards the rows of the
  request. Before the fix a live slot kept the numbers and a restored one did not, now both keep keys only.
- A kept prompt costs 8 bytes per row, not 32 KB. This matters for the disk cache, which reads the prompts of all its
  files when the server starts.
- A request that names a stream the server has forgotten (deleted, idle for 10 minutes, or a new server) gets a 400
  "no such stream". A client that keeps a talk for longer sends its old sounds as `input_audio`.

## Measurements

RX 9070 XT (16304 MiB), Qwen4-35B-A3B IQ3_XXS abliterated, launcher flags of this repository (`-b 512 -ub 256`,
draft-mtp and ngram-mod drafting). The desktop was in use during the runs and held 1170 to 1340 MiB of the card, so the
table gives the VRAM that the server added, and the times are upper limits.

| Server | Context | `--n-cpu-moe` | VRAM ready | VRAM peak | Prompt | Reply |
| --- | --- | --- | --- | --- | --- | --- |
| Qwen4 alone | 16k | 0 | 14236 MiB | 14293 MiB | 2109 tok/s | 72 to 100 tok/s |
| Qwen4 alone | 16k | 6 | 12978 MiB | 13128 MiB | 932 to 946 tok/s | 52 to 67 tok/s |
| Qwen4 alone | 8k | 4 | 13419 MiB | 13520 MiB | 1071 tok/s | 65 to 70 tok/s |
| Qwen4 + ear Q4_K-encQ8, experts in RAM | 16k | 6 | 14188 MiB | 14360 MiB | 995 tok/s | 54 to 73 tok/s |
| Qwen4 + ear Q4_K, experts in RAM | 8k | 4 | 14309 MiB | 14484 MiB | 1062 tok/s | 71 to 80 tok/s |
| Qwen4 + ear Q4_K-encQ8, experts on the GPU | 16k | 13 | 13833 MiB | 14001 MiB | 707 tok/s | 44 to 45 tok/s |

- The ear costs 1210 MiB of VRAM (Q4_K-encQ8) or 890 MiB (Q4_K) with its experts in RAM. With the experts on the GPU
  it costs about 1530 MiB more, and Qwen4 must give up seven more expert layers for that.
- A context of 8k saves next to nothing against 16k (the KV cache is q4_0).
- The pause detector costs no speed that can be measured: 995 tok/s with it, 932 to 946 tok/s for Qwen4 alone.
- Qwen4 alone fills the card at `--n-cpu-moe 0`. With the ear and a desktop, `--n-cpu-moe 4` to `6` leaves 700 to
  800 MiB free. Each of these layers costs speed: the prompt goes from 2109 to about 1000 tok/s.

Times of the ear in the server (Q4_K-encQ8). A piece is 320 ms of speech, the value is the median and the worst
piece is next to it:

| | Experts in RAM | Experts on the GPU |
| --- | --- | --- |
| A piece, short sound | 26 ms, worst 31 ms | 13 ms, worst 16 ms |
| A piece, full window of 8 s | 40 ms, worst 48 ms | 28 ms, worst 31 ms |
| End of a stream | 30 to 40 ms | 16 to 28 ms |
| Pause check while the speaker talks (`max_tokens: 1`) | 266 to 305 ms | 328 to 455 ms |
| First token after the end, the sound already seen by a pause check | 61 ms | 81 ms |
| First token after the end, 23 s of sound not seen before | 752 ms | 966 ms |
| A clip of 23 s in a message, with the transcript | 3.2 s | 3.7 s |
| Load of the ear | 7 to 10 s | 7 to 9 s |

The ear alone on a clip of 7.68 s (`results/ear-alone.txt`, 8 threads, pieces of 320 ms):

| File | Placement | VRAM | Whole clip | Piece, mean | Worst piece | End of the stream |
| --- | --- | --- | --- | --- | --- | --- |
| Q4_K-encQ8 | all on the GPU | 2739 MiB | 392 ms | 17 ms | 26 ms | 29 ms |
| Q4_K-encQ8 | experts in RAM | 1231 MiB | 492 ms | 30 ms | 42 ms | 43 ms |
| Q4_K-encQ8 | all on the CPU | | 3011 ms | 132 ms | 225 ms | 231 ms |
| Q4_K | experts in RAM | 922 MiB | 549 ms | 31 ms | 45 ms | 45 ms |
| Q4_K | all on the CPU | | 2778 ms | 125 ms | 184 ms | 211 ms |
| Q8_0 | experts in RAM | 1481 MiB | 580 ms | 41 ms | 54 ms | 54 ms |
| Q8_0 | all on the CPU | | 3122 ms | 151 ms | 244 ms | 250 ms |

On the CPU the ear follows live speech without the card, but with little room: the worst piece takes 184 to 244 ms of
the 320 ms it has, and other work on the same cores (a front-end model) will push it over. Before the stem cache the
worst piece took 253 to 314 ms and the end of a stream 280 to 329 ms. What is left is the 32 encoder layers over the
window of 8 s, which every step must run again, because the attention spans the whole window. 8 threads are the
fastest on the 8 cores (12 and 16 are slower).

Pause detector in the server (Q4_K-encQ8): six finished sentences score 0.72 to 0.96, two sentences that are cut off
score 0.006 and 0.11. While a command of 3.7 s is spoken the score goes 0.02, 0.12, 0.19 and then 0.90 at its end.

## Checks

```sh
PY=~/src/qwen4-ear/.venv/bin/python
verify/reference_fp32.sh                                    # an FP32 run of the reference harness
llama-ear --ear qwen4-ear-v2-Q8_0.gguf --wav clip1_question.wav,clip2_command.wav,clip3_incomplete.wav --dump out/Q8_0
$PY verify/compare.py out/Q8_0 --ref ~/src/qwen4-ear/reference --ref32 ~/src/qwen4-ear/reference-fp32
$PY verify/probe.py probe.bin && llama-ear --ear qwen4-ear-v2-Q8_0.gguf --probe probe.bin
verify/serve_test.sh NAME --ear FILE --ear-experts-cpu --slot-save-path DIR --media-path DIR2 -- \
    verify/client_test.py --slots --media-file math.wav                           # the API, 41 checks
verify/serve_test.sh A --ear FILE --cache-disk DIR --cache-disk-min-tokens 0 -- verify/cache_test.py seed
verify/serve_test.sh B --ear FILE --cache-disk DIR --cache-disk-min-tokens 0 --ear-remote-audio \
    --media-allow-private-urls -- verify/cache_test.py check http://127.0.0.1:8098/math.wav   # disk cache, remote sound
verify/ear_bench.sh clip.wav FILE...                                              # the ear alone
```

Results:

- Mel: equal to the reference (largest difference 2e-5).
- Encoder rows, thinker states and rows for layer 3 match the reference for every clip and row count
  (`results/compare-cpu.txt`). On Vulkan the rows of Q8_0 are 0.99972 to 0.99992 close to the FP32 reference.
- Pause detector probe: 0.9732319713, the reference says 0.9732319117.
- End to end: "What is the capital of France?" gives "The capital of France is Paris.", and the timer command gives
  "I've set a timer for 5 minutes. I'll remind you to check the printer". Layer 3 takes the rows as they are: on the
  reference clips their mean L2 norm is 53 to 61 over 8192 numbers, as in the reference.
- The API test passes 41 of 41 checks in each of the three server setups above (`results/server-*.txt`). Among them:
  saved slots with sounds (restore and reuse, restore and evaluate again, a stream that is gone), stream delete, a body
  with an odd count of bytes, a http(s) address without `--ear-remote-audio`, `file://` inside and outside of
  `--media-path`.
- The disk cache test passes over two runs of a server (`results/server-disk-cache.txt`): the talk with a 23 s sound
  is loaded from the disk, and a sound from a http address is heard when both flags allow it.
- The test scripts do not start while another llama program runs, the card holds more than 3 GB, or less than 9 GB of
  RAM are available (`verify/gpu_free.sh`). The folder of `--cache-disk` and `--slot-save-path` must be on a disk: a
  saved prompt of this model takes 210 to 300 MiB, and `/tmp` is RAM on the test machine.

## Things that differ from the reference, and why

- The three clips of the first phase (`clip1_question.wav` and so on) are cut off after 1.4 to 2 s. An independent
  speech recognizer hears "What is the capital of the" in the first one. They are good for the numeric check, and the
  model answers them as cut sentences. The complete sentences for the end-to-end test are `full_*.wav`
  in `~/src/qwen4-ear/test_audio`, made with a local TTS and checked with a speech recognizer.
- `ear.py` scales the mel of a whole clip with the loudest frame of the clip. A live sound has no end yet, so its mel
  is scaled with the loudest frame so far. The rows of a live sound are 0.993 to 0.99999 close to the rows of the same
  clip in one piece, and the row count is the same.
- The schedule of `ear.py` runs the encoder again over a window of up to 8 s at every step of 320 ms. The port keeps
  this, because the rows depend on it. A clip in a message therefore costs 5 to 8 % of its length on the GPU. Only
  the conv stem of full chunks is kept from step to step (patch 0005), the rows are the same numbers.
- On a GPU the ear runs each pass shape once when it loads (4 to 6 s). Without this, the first sound of each new
  shape waits 0.3 to 0.5 s for a Vulkan kernel.

## Limits

- The server needs a Qwen4 model without `--mmproj`. Sounds are for the chat route in the OpenAI format.
- Not tested: the Anthropic and Responses formats with sounds, `--sleep-idle-seconds`, more than one slot, Q5_K and
  Q8_0 ears in the server (both pass the numeric check, and Q8_0 passed the end-to-end test in `llama-ear`).
- The token count route does not take sounds, and the router mode does not serve the routes of the ear.
- Next to a DFlash drafter the pause detector is off, because both read layer outputs of the model.
- Only English speech was tested. The ear has no voice of its own: speech output is another part.
