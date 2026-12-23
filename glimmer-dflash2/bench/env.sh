# source this: paths for the bench scripts of the kernel work (patches/)
#   GLIMMER_WORK: a folder with two builds of llama.cpp: base (6a72ead81, unpatched) and dev (the same with patches/ applied)
export GLIMMER_WORK=${GLIMMER_WORK:-$HOME/src/glimmer-work}
export GLIMMER_MODEL=${GLIMMER_MODEL:-$HOME/models/Muse-Glimmer-1.5-30B-Uncensored-Q3_K_M.gguf}
export GLIMMER_DRAFTER=${GLIMMER_DRAFTER:-$HOME/models/glimmer-dflash/dflash-Muse-Glimmer-1.5-30B-Q3_K_S.gguf}
export GLIMMER_DRM=${GLIMMER_DRM:-/sys/class/drm/card1}
export LLAMA_CPP_SRC=$GLIMMER_WORK/base
export BASE=$GLIMMER_WORK/base/build/bin DEV=$GLIMMER_WORK/dev/build/bin
# the launcher's drafting flags
export DRAFT="--spec-type ngram-mod,draft-dflash2 -md $GLIMMER_DRAFTER -ngld 99 --spec-draft-n-max 5 -b 512 -ub 256 --spec-draft-n-ubatch 32 -ctkd q8_0 -ctvd q8_0"
