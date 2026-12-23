#!/usr/bin/env bash
# kcmp.sh: the same Q3_K matrix-vector products through the strip kernel, the default kernel of the new build and the base build
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh; mkdir -p logs/kcmp; OFF=0,0,0,0,0,0,0,0
for shape in "19968 6656" "8192 6656" "8200 6656" "8229 256" "9000 4096" "8192 19968"; do
  set -- $shape; m=$1; k=$2
  for n in 3 4 5 6 7 8; do
    $DEV/kcmp $m $k $n logs/kcmp/strip.bin >/dev/null 2>&1; GGML_VK_Q3K_STRIP=$OFF $DEV/kcmp $m $k $n logs/kcmp/default.bin >/dev/null 2>&1; $BASE/kcmp $m $k $n logs/kcmp/base.bin >/dev/null 2>&1
    python3 - $m $k $n <<'PY'
import sys, numpy as np
m, k, n = sys.argv[1:4]
s, d, b = (np.fromfile(f'logs/kcmp/{x}.bin', dtype=np.float32).astype(np.float64) for x in ('strip', 'default', 'base'))
rms = np.sqrt((b * b).mean())
print(f'm={m:>5} k={k:>5} n={n}  rms {rms:8.3f}  strip vs base: max |d| {np.abs(s - b).max():.2e} ({np.abs(s - b).max() / rms:.1e} of rms)   '
      f'default(new) vs base: {"identical" if np.array_equal(d, b) else "max |d| %.2e" % np.abs(d - b).max()}')
PY
  done
done
