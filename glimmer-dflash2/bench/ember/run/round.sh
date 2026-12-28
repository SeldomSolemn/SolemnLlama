#!/usr/bin/env bash
# round.sh <label> <ctx> [collect.py arguments...]     env: as srv.sh (SPEC, NMAX, DUMP, PERF, ENVS), SRVFLAGS
# One round: start the test server, run collect.py, print the drafter's statistics lines, stop the server.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; label=$1; ctx=$2; shift 2
pre=$(vram_used)
if "$HERE/srv.sh" start "$label" "$ctx" ${SRVFLAGS:-} > "$HERE/logs/$label.start" 2>&1; then
  me=$("$HERE/srv.sh" pid | head -1)
  own() { cat /proc/$me/fdinfo/* 2>/dev/null | awk '/^drm-client-id/ {id=$2} /^drm-memory-vram/ {m[id]=$2} END {s=0; for (i in m) s+=m[i]; print int(s/1024)}'; }
  echo "$label: SPEC ${SPEC:-launcher} NMAX ${NMAX:-5} ctx $ctx: card VRAM $pre -> $(vram_used) MiB, the server holds $(own) MiB after load"
  python3 "$HERE/collect.py" "$label" --port "$PORT" "$@"; rc=$?
  echo "$label: the server holds $(own) MiB after the requests, card $(vram_used) MiB"
  grep -E 'statistics +draft-dflash2|statistics +ngram-mod' "$HERE/logs/$label.log" | sed -E 's/^.*statistics +//' | cut -c1-330
else echo "$label START FAILED: $(tail -n 4 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-300)"; rc=1; fi
"$HERE/srv.sh" stop; sleep 2
exit $rc
