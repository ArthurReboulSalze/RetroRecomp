#!/bin/bash
# prepare.sh (Linux or Git Bash): the phone's scripts, with this phone's settings in them, into the output folder.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; mkdir -p "$OUT/device"
for f in "$PHONE"/device/*.sh; do fill "$f" > "$OUT/device/$(basename "$f")"; done
! grep -n '@[A-Z_]*@' "$OUT"/device/*.sh; for f in "$OUT"/device/*.sh; do sh -n "$f"; done; ls "$OUT/device"
