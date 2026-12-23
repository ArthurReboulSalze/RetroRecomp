#!/bin/bash
# helpers.sh [root]: compiles prises and partage.so for the phone with the cross compiler and the phone root's own headers and libraries. With « root »
# (as root) they also go into that root, with openbox's settings.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; R=$B/phone/root; L=$R/usr/lib/aarch64-linux-gnu; mkdir -p "$OUT/device"
cc() { aarch64-linux-gnu-gcc-14 -O2 -Wall -Wextra -idirafter $R/usr/include "$@" -Wl,--allow-shlib-undefined; }
cc -o "$OUT/device/prises" "$PHONE/prises.c" $L/libX11.so.6
cc -shared -fPIC -o "$OUT/device/partage.so" "$PHONE/partage.c" $L/libX11-xcb.so.1 $L/libxcb-shm.so.0 $L/libxcb.so.1 $L/libX11.so.6 -Wl,-z,lazy
if [ "$1" = root ]; then
  install -m 755 "$OUT/device/prises" $R/usr/local/bin/prises; mkdir -p $R/usr/local/lib; install -m 755 "$OUT/device/partage.so" $R/usr/local/lib/partage.so
  install -D -m 644 "$PHONE/openbox.xml" $R/etc/xdg/openbox/rc.xml
fi
sha256sum "$OUT/device/prises" "$OUT/device/partage.so"
