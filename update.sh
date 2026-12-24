#!/usr/bin/env bash
# Keep the tuned llama-server current with upstream llama.cpp.
#
#   update.sh check          fetch upstream and record how far behind the build is and whether the patches still
#                            apply (git fetch only; nothing is built or installed). Run weekly by the user timer.
#   update.sh notice         print the one-line result of the last check, or nothing (no network).
#   update.sh update         fetch, apply the patches on the new upstream, build in a staging tree, check the new
#                            build against the installed one (perplexity, start, tool call, speed) and install it
#                            only if every check passes. Needs MODEL=<gguf> and the GPU with no llama-server running.
#   update.sh rollback       swap the installed build with the previous one.
#   update.sh install-timer  install and enable the weekly check (systemd user timer).
#
# The patches stay pinned to the copies in patches/: a pull request that changed upstream is not picked up
# automatically. A patch that upstream has merged is dropped; one that no longer applies stops the update.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
CLONE=${QWEN_LLAMA_CLONE:-$HOME/src/llama.cpp}          # a clone of upstream llama.cpp (remote: origin)
SRC=${QWEN_LLAMA_SRC:-$HOME/src/llama-final}            # worktree the installed build was made from
BRANCH=${QWEN_LLAMA_BRANCH:-final}                      # branch that names that tree
OUT=${QWEN_LLAMA_OUT:-$HOME/.local/opt/qwen-llama}      # where the launcher looks for the build
STATE=${QWEN_LLAMA_STATE:-$HOME/.local/state/qwen-stack}
STATUS=$STATE/update-status
GATE_PORT=${QWEN_GATE_PORT:-8091}
PPL_TOLERANCE=0.005     # the new build may be this much worse in perplexity than the installed one
SPEED_FLOOR=0.90        # and must reach this fraction of its decode speed

names() { local p out=""; for p in "$@"; do out+="${out:+ }$(basename "$p" .patch)"; done; echo "$out"; }

# sort the patches for upstream commit $1 into P_OK (apply in order), P_MERGED (already in it), P_CONFLICT
classify() {
  local tmp p; tmp=$(mktemp -d)
  P_OK=(); P_MERGED=(); P_CONFLICT=()
  GIT_INDEX_FILE=$tmp/index git -C "$CLONE" read-tree "$1"
  for p in "$HERE"/patches/*.patch; do
    if GIT_INDEX_FILE=$tmp/index git -C "$CLONE" apply --cached "$p" 2>/dev/null; then P_OK+=("$p")
    elif GIT_INDEX_FILE=$tmp/index git -C "$CLONE" apply --cached --check --reverse "$p" 2>/dev/null; then P_MERGED+=("$p")
    else P_CONFLICT+=("$p"); fi
  done
  rm -rf "$tmp"
}

# upstream commits in $1..$2 that touch code this build runs: the ggml core, the CPU and Vulkan backends, the llama
# library with this model's architecture files, common/, the server sources and vendored libraries. Other GPU
# backends, other model architectures, tests, CI, docs, the web UI and the conversion scripts are left out.
RELEVANT=(ggml/include ':(glob)ggml/src/*' ggml/src/ggml-vulkan ggml/src/ggml-cpu
          include ':(glob)src/*' src/models/models.h ':(glob)src/models/qwen4*' ':(glob)src/models/*-base.*'
          common vendor ':(glob)tools/server/*' ':(exclude,glob)**/*.md')
relevant_commits() { git -C "$CLONE" log --format='%h %s' "$1..$2" -- "${RELEVANT[@]}"; }

installed_base() { local b; b=$(sed -n 's/^base //p' "$OUT/SOURCE.txt" 2>/dev/null | head -1); echo "${b:-$(cat "$HERE/BASE")}"; }

do_check() {
  if ! git -C "$CLONE" fetch -q origin master 2>/dev/null; then
    echo "check: could not reach upstream; keeping the last result"; return 0
  fi
  local base head behind
  base=$(cat "$HERE/BASE"); head=$(git -C "$CLONE" rev-parse origin/master)
  behind=$(git -C "$CLONE" rev-list --count "$base..$head")
  classify "$head"
  local rel n_rel=0
  rel=$(relevant_commits "$base" "$head"); [ -n "$rel" ] && n_rel=$(wc -l <<<"$rel")
  mkdir -p "$STATE"
  { echo "checked=$(date +%F)"; echo "behind=$behind"; echo "relevant=$n_rel"; echo "head=$head"
    echo "merged=$(names "${P_MERGED[@]}")"; echo "conflict=$(names "${P_CONFLICT[@]}")"; } > "$STATUS.tmp"
  mv "$STATUS.tmp" "$STATUS"
  echo "upstream llama.cpp: $behind commits newer than the tuned build's base ($(git -C "$CLONE" rev-parse --short "$base") -> $(git -C "$CLONE" rev-parse --short "$head"))"
  if [ "$n_rel" -gt 0 ]; then
    echo "  commits in code this build runs (ggml core, CPU and Vulkan backends, llama library, this model, server): $n_rel"
    sed 's/^/    /' <<<"$rel" | cut -c1-140
  elif [ "$behind" -gt 0 ]; then
    echo "  none of them touch code this build runs (other backends, other models, tests, CI, docs, web UI)"
  fi
  [ "${#P_MERGED[@]}" -gt 0 ] && echo "  now part of upstream, would be dropped: $(names "${P_MERGED[@]}")"
  [ "${#P_CONFLICT[@]}" -gt 0 ] && echo "  NO LONGER APPLIES: $(names "${P_CONFLICT[@]}") (an update would stop there)"
  [ "${#P_CONFLICT[@]}" -eq 0 ] && [ "$behind" -gt 0 ] && echo "  the remaining patches apply cleanly: $(names "${P_OK[@]}")"
  return 0
}

do_notice() {
  [ -r "$STATUS" ] || return 0
  local behind checked merged conflict line relevant
  behind=$(sed -n 's/^behind=//p' "$STATUS"); checked=$(sed -n 's/^checked=//p' "$STATUS")
  relevant=$(sed -n 's/^relevant=//p' "$STATUS")
  merged=$(sed -n 's/^merged=//p' "$STATUS"); conflict=$(sed -n 's/^conflict=//p' "$STATUS")
  [[ "$behind" =~ ^[0-9]+$ ]] && [ "$behind" -gt 0 ] || return 0
  line="tuned build: upstream llama.cpp has $behind newer commits"
  [[ "$relevant" =~ ^[0-9]+$ ]] && line+=", $relevant in code this build runs"
  line+=" (checked $checked)."
  [ -n "$merged" ] && line+=" Merged upstream since: $merged."
  if [ -n "$conflict" ]; then line+=" A patch no longer applies ($conflict), so qwen-stack --update will stop and needs a hand."
  elif [ "$relevant" = 0 ] && [ -z "$merged" ]; then line+=" Nothing to gain from updating yet (details: qwen-stack --check-update)."
  else line+=" Details: qwen-stack --check-update. Update: qwen-stack --update (5-15 minutes, uses the GPU)."; fi
  echo "$line"
}

vram_free() {   # MiB free on the card with the most VRAM
  local d best=0 main="" v
  for d in /sys/class/drm/renderD*; do
    v=$(cat "$d/device/mem_info_vram_total" 2>/dev/null || echo 0)
    if [ "${v:-0}" -gt "$best" ]; then best=$v; main=$d; fi
  done
  [ -n "$main" ] || { echo 0; return; }
  echo $(( (best - $(cat "$main/device/mem_info_vram_used")) / 1048576 ))
}

run_ppl() {     # $1 = bin dir, $2 = K/V cache type (default q4_0); prints the perplexity or nothing
  local kv=${2:-q4_0}
  LD_LIBRARY_PATH="$1" "$1/llama-perplexity" -m "$MODEL" -f "$HERE/gate/ppl.txt" -c 4096 -b 512 \
    -dev Vulkan0 -ngl 99 -ot per_layer_token_embd=CPU -fa on -ctk "$kv" -ctv "$kv" --no-warmup 2>&1 \
    | sed -n 's/.*Final estimate: PPL = \([0-9.]*\).*/\1/p' | tail -1
}

# start a server from bin dir $1 with shortlist $2 on the gate port (the launcher's short-mode flags), run
# gate.py against it, stop it. Prints gate.py's JSON line, or nothing if the server did not come up. Log: $3
run_gate() {
  local pid i json=""
  env LD_LIBRARY_PATH="$1" LLAMA_MTP_SHORTLIST="$2" "$1/llama-server" -m "$MODEL" -dev Vulkan0 \
    -ngl 99 --n-cpu-moe 0 -ot per_layer_token_embd=CPU -fa on -ctk q4_0 -ctv q4_0 -c 32768 -np 1 -b 2048 -ub 512 \
    --spec-type draft-mtp,ngram-mod --spec-draft-sampling probabilistic --spec-draft-n-ubatch 64 -ctkd q4_0 -ctvd q4_0 \
    --jinja --reasoning-effort xhigh --temp 1.0 --top-p 0.95 --top-k 20 --min-p 0 \
    --host 127.0.0.1 --port "$GATE_PORT" > "$3" 2>&1 &
  pid=$!
  for i in $(seq 1 90); do
    curl -sf "http://127.0.0.1:$GATE_PORT/health" >/dev/null 2>&1 && { json=$(python3 -I "$HERE/gate/gate.py" "$GATE_PORT" || true); break; }
    kill -0 "$pid" 2>/dev/null || break
    sleep 2
  done
  kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true
  echo "$json"
}

field() { python3 -I -c 'import json,sys; print(json.loads(sys.argv[1]).get(sys.argv[2], ""))' "$1" "$2" 2>/dev/null || true; }

do_update() {
  : "${MODEL:?set MODEL to the model file (qwen-stack --update does this)}"
  [ -r "$MODEL" ] || { echo "model not readable: $MODEL"; exit 1; }
  [ -x "$OUT/bin/llama-server" ] || { echo "no installed build in $OUT to compare against"; exit 1; }
  if pgrep -x llama-server >/dev/null; then echo "a llama-server is running: stop it first (qwen-stack --stop). The checks need the GPU."; exit 1; fi
  local free; free=$(vram_free)
  [ "$free" -ge 14750 ] || { echo "only $free MiB of VRAM free; the checks need about 14,750. Close GPU-heavy apps and try again."; exit 1; }

  echo "[1/5] fetching upstream"
  git -C "$CLONE" fetch -q origin master || { echo "could not reach upstream"; exit 1; }
  local base head behind
  base=$(cat "$HERE/BASE"); head=$(git -C "$CLONE" rev-parse origin/master)
  behind=$(git -C "$CLONE" rev-list --count "$base..$head")
  if [ "$behind" -eq 0 ] && [ "$(installed_base)" = "$base" ]; then echo "already up to date ($(git -C "$CLONE" rev-parse --short "$base"))"; exit 0; fi
  classify "$head"
  echo "      $behind new commits; patches: apply $(names "${P_OK[@]}")${P_MERGED:+; merged upstream, dropped: $(names "${P_MERGED[@]}")}"
  if [ "${#P_CONFLICT[@]}" -gt 0 ]; then
    echo "STOPPED: $(names "${P_CONFLICT[@]}") no longer applies on upstream $(git -C "$CLONE" rev-parse --short "$head")."
    echo "Nothing was changed. The patch has to be refreshed by hand (see README: Moving to a newer upstream)."
    exit 1
  fi

  echo "[2/5] building in a staging tree (several minutes)"
  local stage="$SRC.next" log="$STATE/update-build.log" p
  mkdir -p "$STATE"
  git -C "$CLONE" worktree remove --force "$stage" 2>/dev/null || rm -rf "$stage"
  git -C "$CLONE" worktree prune
  git -C "$CLONE" worktree add -q --detach "$stage" "$head"
  for p in "${P_OK[@]}"; do git -C "$stage" apply --index "$p"; done
  git -C "$stage" commit -q -m "tuned build: $(git -C "$CLONE" rev-parse --short "$head") + $(names "${P_OK[@]}")"
  if ! { cmake -S "$stage" -B "$stage/build" -G Ninja -DGGML_VULKAN=ON -DGGML_NATIVE=ON -DCMAKE_BUILD_TYPE=Release \
           -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_USE_PREBUILT_UI=OFF \
         && nice -n 10 cmake --build "$stage/build" -j "$(nproc)" --target llama-server llama-perplexity; } > "$log" 2>&1; then
    echo "STOPPED: the build failed. Nothing was changed. Last lines of $log:"; tail -n 15 "$log"; exit 1
  fi
  local new="$stage/build/bin"

  echo "[3/5] quality check (perplexity on a fixed text)"
  local ppl_old ppl_new
  ppl_old=$(sed -n 's/^ppl=//p' "$OUT/gate-baseline" 2>/dev/null | head -1)
  if [ -z "$ppl_old" ]; then
    [ -x "$OUT/bin/llama-perplexity" ] || { echo "STOPPED: no perplexity baseline for the installed build ($OUT/gate-baseline)"; exit 1; }
    ppl_old=$(run_ppl "$OUT/bin")
  fi
  ppl_new=$(run_ppl "$new")
  [ -n "$ppl_new" ] && [ -n "$ppl_old" ] || { echo "STOPPED: perplexity could not be measured (new '$ppl_new', installed '$ppl_old'). Nothing was changed."; exit 1; }
  echo "      installed $ppl_old, new $ppl_new (allowed: up to +$PPL_TOLERANCE)"
  local ppl_first; ppl_first=$(sed -n 's/^first=//p' "$OUT/gate-baseline" 2>/dev/null | head -1); ppl_first=${ppl_first:-$ppl_old}
  awk -v a="$ppl_new" -v b="$ppl_first" 'BEGIN { exit !(a > b + 0.01) }' \
    && echo "      note: small steps have added up: the first build measured $ppl_first. Worth a closer look before relying on it."
  awk -v a="$ppl_new" -v b="$ppl_old" -v t="$PPL_TOLERANCE" 'BEGIN { exit !(a <= b + t) }' \
    || { echo "STOPPED: the new build predicts text worse than the installed one. Nothing was changed. Staging tree kept: $stage"; exit 1; }
  # qwen-stack --full runs the q3_kv cache (patches 0007 and 0011): the same text with that cache on the new build
  local ppl_q3; ppl_q3=$(run_ppl "$new" q3_kv)
  echo "      new with the q3_kv cache of the full mode: ${ppl_q3:-not measured} (allowed: up to +$PPL_TOLERANCE over $ppl_new)"
  [ -n "$ppl_q3" ] && awk -v a="$ppl_q3" -v b="$ppl_new" -v t="$PPL_TOLERANCE" 'BEGIN { exit !(a <= b + t) }' \
    || { echo "STOPPED: the q3_kv cache of the new build failed its check (qwen-stack --full uses it). Nothing was changed. Staging tree kept: $stage"; exit 1; }

  echo "[4/5] start, tool call and speed check: installed build, then new build (a few minutes)"
  local j_old j_new s_old s_new
  j_old=$(run_gate "$OUT/bin" "$OUT/ids-general-50k.bin" "$STATE/update-gate-installed.log")
  j_new=$(run_gate "$new" "$HERE/shortlist/ids-general-50k.bin" "$STATE/update-gate-new.log")
  s_old=$(field "$j_old" speed); s_new=$(field "$j_new" speed)
  echo "      installed: ${s_old:-?} tok/s, prompt $(field "$j_old" prefill)/s, answer $(field "$j_old" sanity), tool call $(field "$j_old" tool)"
  echo "      new:       ${s_new:-?} tok/s, prompt $(field "$j_new" prefill)/s, answer $(field "$j_new" sanity), tool call $(field "$j_new" tool)"
  local why=""
  [ -n "$j_new" ] || why="the new server did not start (see $STATE/update-gate-new.log)"
  [ -z "$why" ] && [ "$(field "$j_new" sanity)" != ok ] && why="the new build failed the simple answer check"
  [ -z "$why" ] && [ "$(field "$j_new" tool)" != ok ] && why="the new build failed the tool-call check"
  [ -z "$why" ] && grep -q 'LLAMA_MTP_SHORTLIST.*is not used' "$STATE/update-gate-new.log" && why="the new build did not accept the draft shortlist"
  [ -z "$why" ] && { [ -n "$s_old" ] && awk -v a="$s_new" -v b="$s_old" -v f="$SPEED_FLOOR" 'BEGIN { exit !(b > 0 && a >= b * f) }' \
    || why="the new build is slower than ${SPEED_FLOOR}x the installed one, or the installed one could not be measured"; }
  if [ -n "$why" ]; then echo "STOPPED: $why. Nothing was changed. Staging tree kept: $stage"; exit 1; fi

  echo "[5/5] installing"
  rm -rf "$OUT.prev"; cp -a "$OUT" "$OUT.prev"
  rm -rf "$OUT/bin"; mkdir -p "$OUT/bin"
  cp -a "$new/llama-server" "$new/llama-perplexity" "$new"/*.so* "$OUT/bin/"
  cp -a "$HERE/shortlist/ids-general-50k.bin" "$HERE/shortlist/coverage.txt" "$OUT/"
  { git -C "$stage" log --oneline -1; echo "base $head"; echo "patches $(names "${P_OK[@]}")"; echo "installed $(date +%F)"; } > "$OUT/SOURCE.txt"
  printf 'ppl=%s\nfirst=%s\n' "$ppl_new" "$ppl_first" > "$OUT/gate-baseline"
  # the staging tree becomes the source tree (its build directory is tied to the old path, so it goes)
  if [ -e "$SRC" ]; then git -C "$CLONE" worktree remove --force "$SRC" 2>/dev/null || rm -rf "$SRC"; fi
  git -C "$CLONE" worktree prune
  rm -rf "$stage/build"
  git -C "$CLONE" worktree move "$stage" "$SRC"
  git -C "$SRC" checkout -q -B "$BRANCH"
  # record the new state in this repo
  echo "$head" > "$HERE/BASE"
  for p in "${P_MERGED[@]}"; do git -C "$HERE" rm -q "$p"; done
  git -C "$HERE" add BASE
  git -C "$HERE" commit -q -m "Move to upstream $(git -C "$CLONE" rev-parse --short "$head") ($behind commits)${P_MERGED:+; merged upstream: $(names "${P_MERGED[@]}")}"
  if [ -z "${QWEN_UPDATE_NO_PUSH:-}" ]; then
    git -C "$HERE" push -q 2>/dev/null && echo "      patches repo updated and pushed" || echo "      patches repo updated locally; the push failed (run: git -C $HERE push)"
  fi
  { echo "checked=$(date +%F)"; echo "behind=0"; echo "relevant=0"; echo "head=$head"; echo "merged="; echo "conflict="; } > "$STATUS"
  echo "done: the tuned build is now upstream $(git -C "$CLONE" rev-parse --short "$head") + $(names "${P_OK[@]}")."
  echo "The previous build is kept in $OUT.prev; go back to it with: qwen-stack --rollback"
}

do_rollback() {
  [ -x "$OUT.prev/bin/llama-server" ] || { echo "no previous build in $OUT.prev"; exit 1; }
  local p
  for p in $(pgrep -x llama-server || true); do
    [[ "$(readlink "/proc/$p/exe" 2>/dev/null)" == "$OUT"*/bin/llama-server ]] && { echo "a tuned llama-server is running: stop it first (qwen-stack --stop)"; exit 1; }
  done
  mv "$OUT" "$OUT.swap"; mv "$OUT.prev" "$OUT"; mv "$OUT.swap" "$OUT.prev"
  echo "rolled back. Installed now:"; sed 's/^/  /' "$OUT/SOURCE.txt"
  echo "The newer build is kept in $OUT.prev (run --rollback again to return to it)."
  echo "The source tree and the patches repo stay at the newer upstream; only the installed binaries changed."
}

do_install_timer() {
  local d=$HOME/.config/systemd/user
  mkdir -p "$d"; cp "$HERE/systemd/qwen-llama-check.service" "$HERE/systemd/qwen-llama-check.timer" "$d/"
  systemctl --user daemon-reload
  systemctl --user enable --now qwen-llama-check.timer
  systemctl --user list-timers qwen-llama-check.timer --no-pager | head -3
}

case "${1:-}" in
  check)         do_check ;;
  notice)        do_notice ;;
  update)        do_update ;;
  rollback)      do_rollback ;;
  install-timer) do_install_timer ;;
  *) echo "usage: update.sh check | notice | update | rollback | install-timer"; exit 2 ;;
esac
