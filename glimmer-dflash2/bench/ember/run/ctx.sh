#!/usr/bin/env bash
# ctx.sh <label> <ctx> <document tokens> [gctx.py arguments...]     env: as srv.sh (SPEC, NMAX, ENVS), SRVFLAGS, OFFLOAD=1
# A long-context round on the test server with gctx.py of bench/kv-offload: short requests, a document of the given
# length read once, summaries over it, and 8 fact questions that the reply must answer from the document.
# OFFLOAD=1: --kv-offload-dir, the K/V of the 13 whole-context layers pinned in system memory (patch 0012).
# Rows go to gctx/requests.tsv and gctx/rounds.tsv here, the temperature 0 texts to bench/kv-offload/run/logs.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; label=$1; ctx=$2; tokens=$3; shift 3
KVO="$HERE/../../kv-offload/run"; flags=${SRVFLAGS:-}
if [ -n "${OFFLOAD:-}" ]; then
  d="${XDG_CACHE_HOME:-$HOME/.cache}/glimmer-llama-kv-offload"; mkdir -p "$d"
  flags="$flags --kv-offload-dir $d"; export ENVS="${ENVS:-} LLAMA_KV_OFFLOAD_PINNED=1"
fi
if "$HERE/srv.sh" start "$label" "$ctx" $flags > "$HERE/logs/$label.start" 2>&1; then
  python3 "$KVO/gctx.py" "$label" "$tokens" --port "$PORT" --out "$HERE/gctx" --note "${SPEC:-launcher} ${SRVFLAGS:-} ${OFFLOAD:+offload}" "$@"; rc=$?
  for k in draft-dflash2 ngram-mod; do grep -E "statistics +$k" "$HERE/logs/$label.log" | tail -n 1 | sed -E 's/^.*statistics +//' | cut -c1-330; done
  grep -E 'graphs reused' "$HERE/logs/$label.log" | tail -n 1 | sed -E 's/^.*\| +//'
  grep -ciE 'failed to find|error|assert' "$HERE/logs/$label.log" | sed 's/^/log lines with error or assert: /'
else echo "$label START FAILED: $(tail -n 4 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-300)"; rc=1; fi
"$HERE/srv.sh" stop; sleep 2
exit $rc
