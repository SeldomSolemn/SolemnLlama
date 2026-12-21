#!/usr/bin/env bash
# the checks that follow the before/after speed runs: lossless at temperature 0, what Disconnect needs, 128k, perplexity
cd "$(dirname "$(readlink -f "$0")")"
M=${GLIMMER_MODEL:-$HOME/models/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf}; DR=${GLIMMER_DRAFTER:-$HOME/models/glimmer-dflash/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf}
NEW="-md $DR -ngld 99 -b 512 --spec-draft-n-ubatch 64 -ctkd q8_0 -ctvd q8_0 --spec-draft-n-max 5 --spec-type ngram-mod,draft-dflash2"
UP=${UP:-$HOME/.local/opt/glimmer-llama-speed/bin}; OLD=${OLD:-$HOME/.local/opt/glimmer-llama/bin}
echo "### lossless + checks, drafter on (64k)"
BIN=$UP ./srv.sh start G-draft 65536 $NEW; python3 -u lossless.py run draft 500; python3 -u check.py; ./srv.sh stop; sleep 2
echo "### lossless reference, same build, no drafting (64k)"
BIN=$UP ./srv.sh start G-nodraft 65536; python3 -u lossless.py run nodraft 500; ./srv.sh stop; sleep 2
python3 lossless.py cmp nodraft draft
echo "### lossless reference repeated (is one run the same as the next?)"
BIN=$UP ./srv.sh start G-nodraft2 65536; python3 -u lossless.py run nodraft2 500; ./srv.sh stop; sleep 2
python3 lossless.py cmp nodraft nodraft2
echo "### 128k BEFORE: current build, no drafting"
BIN=$OLD ./srv.sh start H-before-128k 131072; python3 -u bench.py H-before-128k chat1,edit1,edit2,deep110 greedy 2>&1 | cut -c1-300; ./srv.sh stop; sleep 2
echo "### 128k AFTER: upstream build, n-gram drafting"
BIN=$UP ./srv.sh start H-after-128k 131072 -lv 4 --spec-type ngram-mod; python3 -u bench.py H-after-128k chat1,edit1,edit2,deep110 greedy 2>&1 | cut -c1-300; ./srv.sh stop; sleep 2
grep statistics logs/H-after-128k.log | tail -1 | sed -E 's/.*statistics +//' | cut -c1-200
echo "### perplexity, same text, both builds (64 chunks of 256 tokens)"
for b in "$HOME/.local/opt/qwen-llama/bin" "$UP"; do
  LD_LIBRARY_PATH=$b $b/llama-perplexity -m $M -f gate/ppl.txt -c 256 -b 256 --chunks 64 -dev Vulkan0 -ngl 99 -fa on -ctk q8_0 -ctv q8_0 2>&1 | grep -E "Final estimate|^\[" | tail -1 | sed "s|^|$(basename $(dirname $b)): |"
done
echo "### done; vram $(( $(cat ${GLIMMER_DRM:-/sys/class/drm/card1}/device/mem_info_vram_used) / 1048576 )) MiB"
