#!/usr/bin/env bash
# procvram.sh [pid]: the VRAM and the system memory used as graphics memory (GTT) of one process, from its DRM
# file descriptors (each client is counted once). Without a pid: the llama-server that is running.
# A server that fits has almost nothing in GTT; one that spilled over (and runs slow) has hundreds of MiB there.
pid=${1:-$(pgrep -x llama-server | head -1)}
[ -n "$pid" ] || { echo "no llama-server"; exit 1; }
cat /proc/$pid/fdinfo/* 2>/dev/null | awk '
  /^drm-client-id:/ { id = $2; seen = (id in done); done[id] = 1 }
  /^drm-memory-vram:/ && !seen { v += $2 }
  /^drm-memory-gtt:/  && !seen { g += $2 }
  END { printf "vram %d MiB  gtt %d MiB\n", v / 1024, g / 1024 }'
