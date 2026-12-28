#!/usr/bin/env bash
# both.sh <label> <ctx> [collect.py arguments...]     env: as srv.sh (SPEC, NMAX, ENVS), SRVFLAGS, LLN (tokens per greedy prompt, 300),
#   LLWARM=1 (lossless.py twice, the first run as <label>-cold: the second one is free of kernel compiles and can be timed)
# One server start for two jobs: lossless.py (greedy streams with the top-2 probabilities, logs/ll_<label>.json; it also
# pays the first-shape kernel compiles) and then the timed round of collect.py.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; label=$1; ctx=$2; shift 2
pre=$(vram_used)
if "$HERE/srv.sh" start "$label" "$ctx" ${SRVFLAGS:-} > "$HERE/logs/$label.start" 2>&1; then
  me=$("$HERE/srv.sh" pid | head -1)
  own() { cat /proc/$me/fdinfo/* 2>/dev/null | awk '/^drm-client-id/ {id=$2} /^drm-memory-vram/ {m[id]=$2} END {s=0; for (i in m) s+=m[i]; print int(s/1024)}'; }
  echo "$label: SPEC ${SPEC:-launcher} NMAX ${NMAX:-5} ${SRVFLAGS:-} ctx $ctx: card VRAM $pre -> $(vram_used) MiB, the server holds $(own) MiB after load"
  [ -n "${LLWARM:-}" ] && LLAMA_CPP_SRC="$(dirname "$(dirname "$BIN")")" python3 "$HERE/lossless.py" run "$label-cold" "${LLN:-300}" > /dev/null
  LLAMA_CPP_SRC="$(dirname "$(dirname "$BIN")")" python3 "$HERE/lossless.py" run "$label" "${LLN:-300}"
  python3 "$HERE/collect.py" "$label" --port "$PORT" "$@"; rc=$?
  echo "$label: the server holds $(own) MiB after the requests, card $(vram_used) MiB"
  for k in draft-dflash2 ngram-mod; do grep -E "statistics +$k" "$HERE/logs/$label.log" | tail -n 1 | sed -E 's/^.*statistics +//' | cut -c1-330; done
  grep -E 'graphs reused' "$HERE/logs/$label.log" | tail -n 1 | sed -E 's/^.*\| +//'
else echo "$label START FAILED: $(tail -n 4 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-300)"; rc=1; fi
"$HERE/srv.sh" stop; sleep 2
exit $rc
