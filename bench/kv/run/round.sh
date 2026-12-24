#!/usr/bin/env bash
# round.sh <label> <ctx> <workloads> [extra llama-server flags...]    env: as srv.sh (CTK, CTV, CTKD, CTVD, ...), QBENCH_ARGS, IDX, WIN
# One timed round: drop the n-gram table from the page cache, start the test server, run the workloads, stop the server.
# Run it under gpu.sh with QUIET=1. Rows go to bench/speed.tsv. workloads 'none' only loads (for the VRAM numbers).
# After the workloads the VRAM in use is printed again (the cache is filled then).
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; label=$1; ctx=$2; wl=$3; shift 3
pre=$(vram_used)
python3 $REPO/bench/speed2/tools/evict.py "${MODEL/00001-of-00002/00002-of-00002}"
[ -n "${IDX:-}" ] && export LLAMA_IDX_CACHE_TYPE="$IDX"
# WIN = cells of the F16 window next to the K/V cache types (LLAMA_KV_WINDOW; unset = the build's default, 0 = none)
[ -n "${WIN:-}" ] && export LLAMA_KV_WINDOW="$WIN"
if "$HERE/srv.sh" start "$label" "$ctx" "$@" > "$HERE/logs/$label.start" 2>&1; then
  post=$(vram_used)
  echo "$(printf '%-22s' "$label") ctx $ctx K ${CTK:-q4_0} V ${CTV:-q4_0} loaded: VRAM in use before $pre MiB, after $post MiB, server adds $(( post - pre )) MiB"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$label" "$ctx" "${CTK:-q4_0}" "${CTV:-q4_0}" "${CTKD:-q4_0}/${CTVD:-q4_0}" "${IDX:--}/w${WIN:-def}" "$pre" "$post" "$(date '+%F %T')" >> "$HERE/vram.tsv"
  [ "$wl" = none ] || { python3 "$HERE/qbench.py" "$label" "$wl" ${QBENCH_ARGS:-}; echo "$(printf '%-22s' "$label") after the workloads: VRAM in use $(vram_used) MiB, server adds $(( $(vram_used) - pre )) MiB"; }
  # NEEDLE="<label> <tokens>[;<label> <tokens>...]": retrieval tests on the same server, in this order
  if [ -n "${NEEDLE:-}" ]; then
    IFS=';' read -r -a _needles <<< "$NEEDLE"
    for n in "${_needles[@]}"; do python3 "$HERE/needle.py" $n; done
  fi
else echo "$(printf '%-22s' "$label") START FAILED: $(tail -n 3 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-240)"; fi
"$HERE/srv.sh" stop; sleep 2
