# Sourced by the test scripts: one model process at a time on this machine.
# gpu_free returns 1 and says why if another llama program runs, the card is in use, or RAM is short.
gpu_free() {
  local others card used avail
  others=$(pgrep -af 'llama-(server|ear|cli|tts|bench|mtmd)' | grep -v pgrep || true)
  if [ -n "$others" ]; then echo "another llama program is running, not starting:"; echo "$others" | cut -c1-160; return 1; fi
  card=$(for c in /sys/class/drm/card*/device/mem_info_vram_total; do echo "$(cat "$c") $(dirname "$c")"; done | sort -n | tail -1 | cut -d' ' -f2)
  used=$(( $(cat "$card/mem_info_vram_used") / 1048576 ))
  if [ "$used" -gt "${GPU_FREE_MAX_MIB:-3000}" ]; then echo "the card has $used MiB in use, not starting"; return 1; fi
  avail=$(awk '/MemAvailable/ {print int($2 / 1024)}' /proc/meminfo)
  if [ "$avail" -lt "${RAM_FREE_MIN_MIB:-9000}" ]; then echo "only $avail MiB of RAM are available, not starting"; return 1; fi
  return 0
}
