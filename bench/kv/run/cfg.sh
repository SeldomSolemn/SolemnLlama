# cfg.sh: the cache configurations of the measurement rounds, sourced by the queue scripts.
#   cfg_env <name>  prints the environment of a configuration for round.sh / srv.sh
# The draft context's cache has the types of the main one. w = the F16 window of the last 1024 cells (the build's default).
cfg_env() {
  case $1 in
    q4)      echo "CTK=q4_0 CTV=q4_0 CTKD=q4_0 CTVD=q4_0" ;;
    k4v4w)   echo "CTK=q4_kv CTV=q4_kv CTKD=q4_kv CTVD=q4_kv" ;;
    k3v3w)   echo "CTK=q3_kv CTV=q3_kv CTKD=q3_kv CTVD=q3_kv" ;;
    k3v3)    echo "CTK=q3_kv CTV=q3_kv CTKD=q3_kv CTVD=q3_kv WIN=0" ;;
    k3v3wd4) echo "CTK=q3_kv CTV=q3_kv CTKD=q4_0 CTVD=q4_0" ;;
    k2v3w)   echo "CTK=q2_kv CTV=q3_kv CTKD=q2_kv CTVD=q3_kv" ;;
    k2v3)    echo "CTK=q2_kv CTV=q3_kv CTKD=q2_kv CTVD=q3_kv WIN=0" ;;
    k2v3wd4) echo "CTK=q2_kv CTV=q3_kv CTKD=q4_0 CTVD=q4_0" ;;
    k2v2w)   echo "CTK=q2_kv CTV=q2_kv CTKD=q2_kv CTVD=q2_kv" ;;
    *) echo "unknown configuration $1" >&2; return 1 ;;
  esac
}
# R <label> <cfg> <ctx> <workloads> [expert layers in RAM] [minutes]: one timed round under the GPU lock
R() {
  local label=$1 cfg=$2 ctx=$3 wl=$4 ncmoe=${5:-0} mins=${6:-6} e
  e=$(cfg_env "$cfg") || return 1
  NEEDLE="${NEEDLE:-}" QUIET=1 "$KVROOT/run/gpu.sh" "$label" "$mins" env $e NCMOE=$ncmoe "$KVROOT/run/round.sh" "$label" "$ctx" "$wl" 2>&1 | grep --line-buffered -v -E '^gpu(-lock)?\.sh|^\[gpu-lock\]'
}
