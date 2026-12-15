# qwen-stack, the launcher

`qwen-stack` starts the tuned `llama-server` in one of four modes and then opens OpenCode against it. It is the
script from the machine this was measured on, with only the model path made settable, so read it before you run it:
the VRAM figures in it are for one 16 GB RX 9070 XT and this one GGUF.

    QWEN_MODEL=/path/to/model-00001-of-00002.gguf qwen-stack --everyday

| Mode | Context | Drafting |
|---|---|---|
| `--short` | 32,768 | draft head + n-gram |
| `--everyday` | 73,728 | draft head + n-gram |
| `--full` | 131,072 | draft head + n-gram |
| `--desk` | 145,408 | n-gram only (the draft head is not loaded) |

With no flag it runs the stock system `llama-server` with the experts of 10 layers in RAM: the setup all of this
started from, kept as it was.

What it does before and after the start:

- reads the free VRAM of the largest card and keeps as many expert layers in RAM as it takes to fit
  (`QWEN_CPU_LAYERS=N` forces a number);
- hides any second GPU from the server (needs `bwrap`);
- times prompt processing on a short probe right after the start, and starts again with one more layer in RAM if
  the server came up at the slow speed described in `docs/notes.md`;
- passes `--sleep-idle-seconds 300`, so an idle server gives its VRAM back (`QWEN_SLEEP_SECONDS=0` turns that off);
- tells OpenCode the context of the mode, and sets the environment variables that turn off OpenCode's update
  check and model list downloads.

Other switches: `--stop`, `--update`, `--rollback`, `--check-update` (see the main README), `QWEN_STACK_PORT` to try
the launcher beside a running server, `QWEN_STACK_NO_UI=1` to start the server without opening OpenCode.

The server listens on 127.0.0.1 only and has no API key. Do not put it on a network as it is.
