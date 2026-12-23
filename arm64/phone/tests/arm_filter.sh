#!/bin/bash
# arm_filter.sh (root): the ARM64 key filter of helpers.sh itself, under QEMU, on a hidden screen; the virtual pad appears after 3 s and leaves after 6.
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"; R=$B/phone/root
if [ "$1" != inside ]; then unset WAYLAND_DISPLAY; Xvfb :66 -screen 0 800x360x24 -ac -nolisten tcp > /dev/null 2>&1 & X=$!; sleep 1; bash "$BENCH/ns.sh" bash "$0" inside; code=$?; kill $X; exit $code; fi
mount -t proc proc $R/proc; install -m 755 "$OUT/device/prises" $R/usr/local/bin/prises.trial; down() { xkbcomp :66 - 2>/dev/null | grep -m1 "key <DOWN>"; }
(sleep 3; cd "$PHONE/tests"; python3 -B -c "import virtual_pad, time; time.sleep(6)") &
timeout 14 chroot $R /usr/bin/env -i DISPLAY=:66 /usr/local/bin/prises.trial & sleep 1; a=$(down); sleep 5; b=$(down); sleep 6; c=$(down); wait; rm $R/usr/local/bin/prises.trial
echo "the down arrow before: $a"; echo "with the pad: ${b:-none}"; echo "after: $c"; [ "$a" ] && [ "$a" = "$c" ] && [ "$a" != "$b" ]
