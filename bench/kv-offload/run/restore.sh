#!/usr/bin/env bash
# restore.sh: start the systemd user units that clear.sh stopped (logs/stopped.txt), once the test runs are over.
# The llama-server processes it stopped are not started again: their owners start them by hand.
HERE=$(cd "$(dirname "$0")" && pwd)
for u in $(awk '$3 == "unit" {print $4}' "$HERE/logs/stopped.txt" 2>/dev/null | sort -u); do
  systemctl --user start "$u" && echo "restore.sh: started $u ($(systemctl --user is-active "$u"))"
done
