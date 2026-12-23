#!/usr/bin/env bash
# sweepperf.sh <tag> <N list> [VAR=VAL ...]   like sweep.sh but with the perf logger: prints per-op microseconds of the big tensors for each N
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
tag=$1; ns=$2; shift 2
env "$@" GGML_VK_PERF_LOGGER=1 GGML_VK_PERF_LOGGER_FREQUENCY=1 $DEV/vbench $GLIMMER_MODEL $LLAMA_CPP_SRC/src/llama-context.cpp 65536 2048 3 $ns 512 256 2>logs/sweepperf-$tag.err >/dev/null
python3 - "$tag" "$ns" <<'PY'
import sys, re
tag, ns = sys.argv[1], [int(x) for x in sys.argv[2].split(',')]
L = open(f'logs/sweepperf-{tag}.err', errors='replace').read().split('\n'); blocks = []; cur = None
for l in L:
    if l.startswith('Vulkan Timings:'): cur = []; continue
    if cur is not None:
        if l.startswith('Total time:'): blocks.append((float(l.split()[2]), cur)); cur = None
        else: cur.append(l)
base = len(blocks) - 5 * len(ns)
keys = [('q3 19968x6656', r'^MUL_MAT_VEC q3_K m=19968 n=\d+ k=6656'), ('q4 6656x19968', r'^MUL_MAT_VEC q4_K m=6656 n=\d+ k=19968'), ('q5 6656x19968', r'^MUL_MAT_VEC q5_K m=6656 n=\d+ k=19968'),
        ('q3 4096x6656', r'^MUL_MAT_VEC q3_K m=4096 n=\d+ k=6656'), ('q3+sig 4096', r'^MUL_MAT\+SIGMOID MUL_MAT_VEC q3_K m=4096'), ('q4 6656x4096', r'^MUL_MAT_VEC q4_K m=6656 n=\d+ k=4096'),
        ('q3 256', r'^MUL_MAT_VEC q3_K m=256 '), ('q4 256', r'^MUL_MAT_VEC q4_K m=256 '), ('q6 head', r'q6_K m=202048'), ('rms+mul', r'^RMS_NORM\+MUL RMS_NORM\(6656'), ('FA', r'^FLASH_ATTN')]
print(f'{tag:14s} ' + ' '.join(f'{k:>13s}' for k, _ in keys) + '   total ms')
for g, N in enumerate(ns):
    t, ls = blocks[base + g * 5 + 4]; row = []
    for k, rx in keys:
        v = [float(re.search(r'x ([\d.]+) us', l).group(1)) for l in ls if re.search(rx, l.strip())]
        row.append(f'{v[0]:13.1f}' if v else ' ' * 13)
    print(f'  N={N:<10d} ' + ' '.join(row) + f'   {t/1000:7.2f}')
PY
