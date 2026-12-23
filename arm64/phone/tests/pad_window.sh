#!/bin/bash
# pad_window.sh prepare <branch> (the bench's user) | <none|current|a prises.c> [seconds] (root): the converter's real window (x86-64) on a hidden 1600x720
# screen, under openbox, with the virtual pad: no key filter, the present one, or another version of it. In its own process and mount namespace; no
# window, no sound, no network (the proxy leads nowhere), a scratch queue of authored files.
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"; S=$B/pad-window; H=$PHONE/tests; SDL=${RR_ARM64_SOURCES:?a .deps folder with player-sdl}/player-sdl/install
if [ "$1" = prepare ]; then set -e; . ~/.cargo/env; mkdir -p $S; rm -rf $S/src
  git clone -q --depth 1 --single-branch --branch "${2:?a branch}" "file://${RR_ARM64_REPOSITORY:-$TOP}" $S/src
  (cd $S/src/gui; CARGO_TARGET_DIR=$B/gui-target nice -n 19 cargo build --locked --release -j 3 2>&1 | tail -3); cp $B/gui-target/release/RetroRecomp-gui $S/src/
  mkdir -p $S/src/.build/player-gamepad/runtime $S/src/Export/datas
  gcc -O2 -shared -fPIC -I$SDL/include/SDL2 -I$S/src/native -o $S/src/.build/player-gamepad/runtime/libretro_gamepad.so $S/src/native/player_gamepad.c $SDL/lib/libSDL2.a -lm -ldl -lpthread
  echo PREPARED; exit
fi
[ "$NS" ] || { NS=1 exec unshare --mount --pid --fork --kill-child --mount-proc --propagation private setsid -w bash "$0" "$@"; }
mount -t tmpfs tmpfs /run/udev; mount -t tmpfs tmpfs /tmp; L=/usr/lib/x86_64-linux-gnu; I=$B/phone/root/usr/include; case=$(basename "$1" .c)
Xvfb :66 -screen 0 1600x720x24 -ac -nolisten tcp > $S/x.log 2>&1 & sleep 1
unset WAYLAND_DISPLAY WAYLAND_SOCKET; rm -f $S/prises.log $S/pad-events.txt
export DISPLAY=:66 HOME=$S/home XDG_RUNTIME_DIR=/tmp SDL_JOYSTICK_DISABLE_UDEV=1 SDL_AUDIODRIVER=dummy RETRO_RECOMP_DATA_DIR=$S/datas RETRO_RECOMP_LIBRARY_DIR=$S/library PYTHONDONTWRITEBYTECODE=1; mkdir -p $HOME
openbox --config-file "$PHONE/openbox.xml" > $S/openbox.log 2>&1 &
nice python3 -B $H/pad_window.py $case ${2:-12} $S & P=$!
c=$1; [ "$c" = current ] && c=$PHONE/prises.c
sleep 2; [ "$c" = none ] || { gcc -O2 -idirafter $I -o $S/prises "$c" $L/libX11.so.6 && $S/prises > $S/prises.log 2>&1 & }
python3 -B $H/pad_trace.py $S
(cd $S/src; export https_proxy=http://127.0.0.1:9 http_proxy=http://127.0.0.1:9; exec nice python3 -B RetroRecomp.py gui) > $S/gui.log 2>&1 &
wait $P; code=$?; cat $S/prises.log 2>/dev/null; tail -3 $S/gui.log; exit $code
