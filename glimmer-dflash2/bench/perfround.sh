#!/usr/bin/env bash
# perfround.sh <label> <ctx> <bin> [flags]: one short chat request with the Vulkan perf logger on; the log goes to logs/<label>.log
cd "$(dirname "$(readlink -f "$0")")"; . ./env.sh
label=$1; ctx=$2; export BIN=$3; shift 3
GGML_VK_PERF_LOGGER=1 GGML_VK_PERF_LOGGER_FREQUENCY=1 ./srv.sh start "$label" "$ctx" "$@" || { ./srv.sh stop; exit 1; }
./procvram.sh $(pgrep -f -- '--port 8091 ' | head -1)
curl -s http://127.0.0.1:8091/v1/chat/completions -H 'Content-Type: application/json' -d '{"messages":[{"role":"user","content":"Explain how a heat pump works, in about 150 words."}],"max_tokens":160,"temperature":0,"seed":1,"reasoning_effort":"low"}' | python3 -c "import json,sys; r=json.load(sys.stdin); print(json.dumps(r['timings']))"
./srv.sh stop
