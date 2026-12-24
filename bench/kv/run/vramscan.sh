#!/usr/bin/env bash
# vramscan.sh <ctx list, comma separated> <name:ctk:ctv[:idx]>...
# Loads the test server once per cache configuration and context with the launcher's flags (draft context included,
# its cache types the same as the main ones), records the VRAM in use before and after the load in vram.tsv and the
# cache sizes from the log, and stops it. No request is sent. Run under gpu.sh.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"
IFS=, read -r -a ctxs <<< "$1"; shift
for spec in "$@"; do
  IFS=: read -r name ctk ctv idx <<< "$spec"
  for ctx in "${ctxs[@]}"; do
    label="vram-$name-$ctx"
    CTK=$ctk CTV=$ctv CTKD=$ctk CTVD=$ctv IDX=${idx:-} "$HERE/round.sh" "$label" "$ctx" none -lv 4
    grep -h -E 'llama_kv_cache: size =|indexer' "$HERE/logs/$label.log" | sed 's/^[0-9. ]*[A-Z] //' | cut -c1-170 | sed 's/^/    /' | head -8
  done
done
