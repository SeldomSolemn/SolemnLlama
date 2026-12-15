#!/usr/bin/env bash
# sweep.sh <file with lines: name ctx ncmoe [flags...]>  [workloads]   -- one server at a time
cd ~/llm/bench; WL=${2:-think,code,answer}
while read -r name ctx n rest; do
  [ -z "$name" ] || [[ "$name" = \#* ]] && continue
  V=$(ls /sys/class/drm/card[0-9]/device/mem_info_vram_used | head -1); pre=$(( $(cat $V)/1048576 ))
  spec=draft-mtp; envs=()
  while [[ "$rest" =~ ^([A-Z_]+)=([^ ]*)( (.*))?$ ]]; do
    if [ "${BASH_REMATCH[1]}" = SPEC ]; then spec=${BASH_REMATCH[2]}; else envs+=("${BASH_REMATCH[1]}=${BASH_REMATCH[2]}"); fi; rest=${BASH_REMATCH[4]}
  done
  if env SPEC=$spec "${envs[@]}" ./srv.sh start "$name" "$ctx" "$n" $rest > logs/$name.start 2>&1; then
    V=$(ls /sys/class/drm/card[0-9]/device/mem_info_vram_used | head -1); echo "$(printf '%-28s' $name) loaded: desktop before start $pre MiB; vram left $(( 16304 - $(cat $V)/1048576 )) MiB"
    python3 bench.py "$name" "$WL"
  else echo "$(printf '%-28s' $name) START FAILED: $(tail -n 3 logs/$name.start | tr '\n' ' ' | cut -c1-200)"; fi
  ./srv.sh stop; sleep 2
done < "$1"
echo SWEEP_DONE
