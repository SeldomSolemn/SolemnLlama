#!/usr/bin/env bash
# longround.sh <label> <ctx> [n_predict]     env: as srv.sh, SRVFLAGS. One server start for long.py.
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; label=$1; ctx=$2; shift 2
if "$HERE/srv.sh" start "$label" "$ctx" ${SRVFLAGS:-} > "$HERE/logs/$label.start" 2>&1; then
  python3 "$HERE/long.py" "$label" "$@" --port "$PORT"; rc=$?
  grep -E "statistics +draft-dflash2" "$HERE/logs/$label.log" | tail -n 1 | sed -E 's/^.*statistics +//' | cut -c1-300
  grep -ciE 'failed to find|error|assert' "$HERE/logs/$label.log" | sed 's/^/log lines with error or assert: /'
else echo "$label START FAILED: $(tail -n 4 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-300)"; rc=1; fi
"$HERE/srv.sh" stop; sleep 2
exit $rc
