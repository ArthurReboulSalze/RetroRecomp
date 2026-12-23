#!/bin/bash
# helpers.sh [root]: compiles prises, manette and partage.so for the phone with the cross compiler and the phone root's own headers and libraries. With « root »
# (as root) they also go into that root, with openbox's settings.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; R=$B/phone/root; L=$R/usr/lib/aarch64-linux-gnu; mkdir -p "$OUT/device"
cc() { aarch64-linux-gnu-gcc-14 -O2 -Wall -Wextra -idirafter $R/usr/include "$@" -Wl,--allow-shlib-undefined; }
cc -o "$OUT/device/prises" "$PHONE/prises.c" $L/libX11.so.6
${RR_ARM64_PYTHON:-python3} -I "$PHONE/pad/labels.py" "$TOP/assets/RetroRecomp-UI-SC.otf" "$OUT/labels.h"
cc -I"$OUT" -o "$OUT/device/manette" "$PHONE/pad/manette.c" $L/libX11.so.6 $L/libXext.so.6 $L/libXi.so.6 -lm
cc -shared -fPIC -o "$OUT/device/partage.so" "$PHONE/partage.c" $L/libX11-xcb.so.1 $L/libxcb-shm.so.0 $L/libxcb.so.1 $L/libX11.so.6 -Wl,-z,lazy
if [ "$1" = root ]; then
  install -m 755 "$OUT/device/prises" "$OUT/device/manette" $R/usr/local/bin/; mkdir -p $R/usr/local/lib; install -m 755 "$OUT/device/partage.so" $R/usr/local/lib/partage.so
  install -D -m 644 "$PHONE/openbox.xml" $R/etc/xdg/openbox/rc.xml
fi
sha256sum "$OUT/device/prises" "$OUT/device/manette" "$OUT/device/partage.so"
