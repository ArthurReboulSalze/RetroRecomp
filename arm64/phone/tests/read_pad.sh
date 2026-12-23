#!/bin/bash
# read_pad.sh (root): the converter's own reader of a pad (native/player_gamepad.c) on the virtual pad, button by button, without the computer's udev
# database, as on a phone (with it, SDL takes this pad for a keyboard and does not see it).
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"; [ "$NS" ] || { NS=1 exec unshare --mount --propagation private bash "$0" "$@"; }
mount -t tmpfs tmpfs /run/udev; SDL=${RR_ARM64_SOURCES:?a .deps folder with player-sdl}/player-sdl/install; D=$(mktemp -d)
gcc -O2 -shared -fPIC -I$SDL/include/SDL2 -I$TOP/native -o $D/libretro_gamepad.so $TOP/native/player_gamepad.c $SDL/lib/libSDL2.a -lm -ldl -lpthread &&
  RETRO_RECOMP_DATA_DIR=$D/datas SDL_JOYSTICK_DISABLE_UDEV=${UDEV:-1} nice python3 -B "$PHONE/tests/read_pad.py" $D/libretro_gamepad.so; code=$?; rm -rf $D; exit $code
