# Notes from the measurements

One machine: Ryzen 7 5800X, 32 GB DDR4, Radeon RX 9070 XT 16 GB at PCIe Gen3, CachyOS, Mesa RADV, llama.cpp's
Vulkan backend. One model: Qwen4-35B-A3B, GSQ-RCO IQ3_XXS GGUF. Figures do not carry over to other cards or
models without measuring again.

## VRAM: the cliff

A server that starts with too little free VRAM runs at about a third of its speed from the first request
(prompt processing ~200 tok/s) and never recovers. Apps that take VRAM after a healthy start only cost 3-20%.

- Free VRAM a healthy all-GPU start needs: short 14,555 MiB (ub 512) / 14,404 (ub 256); everyday 14,952 / 14,741;
  full 15,258 (15,120 after load plus 138 that must still be free; the 138 is extrapolated from cliffs measured
  at 80-96 MiB for 73.7k context and 121-125 MiB for 114k).
- Full therefore needs the desktop at or below about 1,046 MiB. A lock screen (+190 MiB) or a browser at start
  pushes it over. At the context limit full needs about 15,300 MiB, slightly more than the card has beside a
  1,030 MiB desktop; stand-in sessions at that depth stayed healthy, a real 128k session has not been run.
- The launcher picks the number of expert layers to keep in RAM from the free VRAM, then checks the prompt
  speed right after the start and restarts with one more layer in RAM if the start collapsed.
  Full with layers in RAM (think / code tok/s): 1 layer 116 / 120, 2 layers 98 / 108, 3 layers 86 / 100.
  `QWEN_CPU_LAYERS=N qwen-stack --full` forces N layers.

## Checks that gate a change to this build

- Quality: `llama-perplexity` on `gate/ppl.txt` (`-c 4096 -b 512 -ctk q4_0 -ctv q4_0`): stock system
  package 1.5533, this build 1.5523 (each +-0.0146; reproduced by an independent audit). The stronger test is
  the paired per-token comparison on the same text: stock vs tuned mean KL 0.0076, same top token 98.6%,
  log perplexity ratio -0.0003 +- 0.0028; against a CPU reference stock is at KL 0.0109 and tuned at 0.0100.
- Task level (audit, 2026-12-13): 24 coding tasks x 2 seeds, old 45/48, new 46/48; 12/12 markers retrieved from
  a 63.6k-token prompt on both; tool calls 18/18 well-formed on both.
- Generated text is not a usable comparison: greedy text diverges after 69-420 characters between two correct
  builds, and between drafting on and off in either build (also with a 16-bit KV cache, so the cache is not
  the cause). Turning drafting on shifts the main model's own probabilities slightly (1.9 points of probability
  on average in 13 fixed contexts; the stock setup does the same, 1.6). The accept/resample step itself was
  tested against those probabilities and fits.
- Speed: `bench/sweep.sh` (one server at a time), three seeds, workloads think/code/edit plus a
  prompt near the context limit (deep30 / deep / deep100). The all-GPU modes are 3-17% slower per pass while the
  desktop is being used than when it is idle.

## Known limits

- Drafting is slower than no drafting for text outside the shortlist: Chinese ~40% slower, Russian ~30%.
- The server has no API key and answers any browser origin on 127.0.0.1 (same as the stock setup).
- The server's host prompt cache can grow to 8 GB of RAM in long sessions (`--cache-ram`, default 8192).

## Later measurements (desktop in use, raw completion prompts, 600 tokens)

- Keeping expert layers in RAM at 73,728 context, run back to back: all on the GPU 217 / 160 tok/s (code / prose),
  prompt 2,264 tok/s; 1 layer 136 / 101; 2 layers 126 / 93; 4 layers 116 / 79. The first layer off the GPU costs
  about 37% of decode speed and half of the prompt speed. Context size by itself does not change speed.
- `--moe-cache-mib` (the expert cache) at 131,072 context: 4 layers in RAM with a 400 MiB cache 125 / 93 tok/s and
  prompt 877, against 135 / 99.5 and prompt 1,138 for 1 plain layer in RAM. Hit rate 89.6%. It makes 4 layers in
  RAM decode like 2, for the VRAM of 2, and did not beat the control.
- n-gram drafting alone (`--spec-type ngram-mod`, no draft head): about 590 MiB more VRAM free, about 120 tok/s
  on new code and on prose. At 145,408 context, all on the GPU: 119 / 121 tok/s, a 140,000-token prompt read at
  2,100 tok/s, 150-280 MiB of VRAM left.
- A server that has been up for hours on a busy desktop reads 25-30% below a fresh one. Compare only runs made
  back to back.
