#!/bin/bash
# source_tar.sh (root, Debian; it only reads the bench): the version made by source.sh, as update.sh sends it: device/source.tar in the output folder.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; D=$B/phone/source; [ "$(od -An -tu2 -j18 -N2 $D/RetroRecomp-gui | tr -d ' ')" = 183 ] || { echo "no ARM64 window in $D"; exit 1; }
tar --numeric-owner --owner=5900 --group=5900 -C $D -cf "$OUT/device/source.tar" $(ls -A $D); ls -la "$OUT/device/source.tar"; git -c safe.directory=$D -C $D log -1 --oneline
