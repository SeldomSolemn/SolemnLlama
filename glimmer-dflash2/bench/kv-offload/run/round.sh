#!/usr/bin/env bash
# round.sh <label> <ctx> <document tokens | none> [extra llama-server flags...]     env: as srv.sh (MODE, DRAFT, LAYERS, KV, WIN)
# One round: start the test server, run gctx.py (short chat and code requests, then a document of the given length),
# stop the server. Run it under gpu.sh. Rows go to rounds.tsv and requests.tsv; the load figures go to load.tsv.
#   GCTX_ARGS  more arguments for gctx.py
HERE=$(cd "$(dirname "$0")" && pwd); source "$HERE/env.sh"; label=$1; ctx=$2; tokens=$3; shift 3
pre=$(vram_used); pregtt=$(gtt_used)
if "$HERE/srv.sh" start "$label" "$ctx" "$@" > "$HERE/logs/$label.start" 2>&1; then
  post=$(vram_used); postgtt=$(gtt_used)
  echo "$(printf '%-22s' "$label") mode ${MODE:-off} draft ${DRAFT:-drafter} ctx $ctx: card VRAM $pre -> $post MiB (server adds $(( post - pre ))), system memory on the card $pregtt -> $postgtt MiB"
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$label" "${MODE:-off}${LAYERS:+:$LAYERS}" "${DRAFT:-drafter}" "$ctx" "${KV:-q3_kv}/w${WIN:-def}" \
    "$pre" "$post" "$pregtt" "$postgtt" "$(date '+%F %T')" >> "$HERE/load.tsv"
  # watchdog: if another model program loads onto the card, stop this test server at once (two models on the card
  # can take the machine down); and stop a round that runs over the card (the prompt drops to about 200 tok/s)
  me=$("$HERE/srv.sh" pid | head -1)
  ( while kill -0 "$me" 2>/dev/null; do
      for p in $(ps -eo pid=,comm= | awk '$2 ~ /^(llama-|test-backend-op|whisper)/ {print $1}'); do
        [ "$p" = "$me" ] && continue
        v=$(cat /proc/$p/fdinfo/* 2>/dev/null | awk '/^drm-client-id/ {id=$2} /^drm-memory-vram/ {m[id]=$2} END {s=0; for (i in m) s+=m[i]; print int(s/1024)}')
        if [ "${v:-0}" -gt 1000 ]; then
          echo "$(printf '%-22s' "$label") WATCHDOG: process $p holds $v MiB of VRAM, stopping the test server (round spoiled)"
          kill "$me" 2>/dev/null; exit 0
        fi
      done
      t=$(grep 'prompt processing, n_tokens' "$HERE/logs/$label.log" 2>/dev/null | tail -1 | sed -E 's/.*n_tokens = *([0-9]+).* ([0-9]+)\.[0-9]+ tokens per second.*/\1 \2/')
      if [ -n "$t" ] && [ "${t% *}" -gt 20000 ] && [ "${t#* }" -lt "${CLIFF_TOKS:-250}" ]; then
        echo "$(printf '%-22s' "$label") OVER THE CARD: prompt at ${t#* } tok/s after ${t% *} tokens, card VRAM $(vram_used) MiB in use: stopping the test server"
        kill "$me" 2>/dev/null; exit 0
      fi
      sleep 1
    done ) &
  wd=$!
  rc=0
  [ "$tokens" = none ] || { python3 "$HERE/gctx.py" "$label" "$tokens" --port "$PORT" --text "$TEXT" --note "${MODE:-off}${LAYERS:+:$LAYERS},${DRAFT:-drafter}" ${GCTX_ARGS:-}; rc=$?; }
  kill -0 "$("$HERE/srv.sh" pid | head -1)" 2>/dev/null || echo "$(printf '%-22s' "$label") THE SERVER DIED: $(tail -n 4 "$HERE/logs/$label.log" | tr '\n' ' ' | cut -c1-300)"
  kill "$wd" 2>/dev/null
  grep -E 'KV buffer size|F16 window' "$HERE/logs/$label.log" | sed -E 's/^[^:]*: */    /' | cut -c1-200
else echo "$(printf '%-22s' "$label") START FAILED: $(tail -n 4 "$HERE/logs/$label.start" | tr '\n' ' ' | cut -c1-300)"; rc=1; fi
"$HERE/srv.sh" stop; sleep 2
exit $rc
