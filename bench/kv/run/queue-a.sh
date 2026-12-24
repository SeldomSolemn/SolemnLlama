#!/usr/bin/env bash
# queue-a.sh: VRAM after load at three contexts, then decode and prompt speed at 32,768 context. Rows: vram.tsv, speed.tsv.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; source "$HERE/cfg.sh"; cd "$KVROOT"
V() { local nc=$1 ctxs=$2; shift 2; NCMOE=$nc run/gpu.sh vram 8 run/vramscan.sh "$ctxs" "$@" 2>&1 | grep -v -E '^gpu(-lock)?\.sh|^\[gpu-lock\]'; }
echo "== VRAM after load, all experts on the GPU"
V 0 32768,73728 q4:q4_0:q4_0 k3v3w:q3_kv:q3_kv k2v3w:q2_kv:q3_kv
echo "== VRAM after load, two expert layers in RAM"
V 2 131072 q4:q4_0:q4_0 k3v3w:q3_kv:q3_kv k2v3w:q2_kv:q3_kv
echo "== speed at 32,768"
i=0
for cfg in q4 k3v3w k3v3 k2v3w q4 k3v3w; do
  i=$((i + 1)); R "s32-$cfg-$i" "$cfg" 32768 think,code,copy 0 6
done
echo "queue-a done"
