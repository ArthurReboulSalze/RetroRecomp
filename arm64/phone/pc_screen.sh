#!/bin/bash
# pc_screen.sh <seconds> <command...> (root, Debian): the phone's root on the PC, under QEMU, on a hidden screen of the phone's size; a picture at the end.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; R=$B/phone/root; O=$OUT/pc-screen; X11=${TMPDIR:-/tmp}/rr-phone-x
if [ "$1" != inside ]; then mkdir -p "$O" $X11; Xvfb :66 -screen 0 ${RR_PHONE_SCREEN:-1280x720}x24 -fbdir $X11 -ac -nolisten tcp > $X11/x.log 2>&1 & X=$!; sleep 1
  bash "$BENCH/ns.sh" bash "$PHONE/pc_screen.sh" inside "$@"; kill $X; exit; fi
shift; T=$1; shift
mount --rbind /dev $R/dev; mount -t proc proc $R/proc; mount -t tmpfs tmpfs $R/tmp; chmod 1777 $R/tmp; mkdir $R/tmp/.X11-unix; mount --bind /tmp/.X11-unix $R/tmp/.X11-unix
E="chroot $R /usr/bin/setpriv --reuid=5900 --regid=5900 --clear-groups /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/joueur LANG=C.UTF-8 XDG_RUNTIME_DIR=/tmp DISPLAY=:66 SDL_AUDIODRIVER=dummy SDL_JOYSTICK_DISABLE_UDEV=1"
$E openbox > "$O/openbox.log" 2>&1 &
$E prises > "$O/prises.log" 2>&1 &
$E "$@" > "$O/program.log" 2>&1 &
for i in $(seq $T); do sleep 1; $E xwininfo -root -tree 2>/dev/null | grep -qE "${WIN:-Retro-Recomp}" && { echo "window after $i s"; sleep ${EXTRA_WAIT:-15}; break; }; done
$E xwininfo -root -tree | grep '"' | grep -v -i openbox; python3 -I "$PHONE/tests/xwd.py" "$O/screen.png" < $X11/Xvfb_screen0
for f in program openbox prises; do echo "== $f"; tail -n 15 "$O/$f.log"; done
