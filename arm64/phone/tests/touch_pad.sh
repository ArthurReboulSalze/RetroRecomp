#!/bin/bash
# touch_pad.sh pad <a game's program> | gun <a light-gun game's program> | window (root): fingers on a hidden Xorg that has a touch screen made by uinput. pad: the pad on the screen (x86-64)
# with a real game: every button, two at once, the menu, the screen turned, a real pad plugged and taken away, the game closed. gun: a finger
# that aims has no crosshair, the drawn pad has. window: the converter's
# window, from the folder made by `pad_window.sh prepare <branch>`. In its own process and mount namespace; no window, no sound, no network. Needs
# xserver-xorg-core, xserver-xorg-video-dummy, xserver-xorg-input-evdev, x11-xserver-utils, xdotool, openbox.
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"; S=$B/touch-$1; H=$PHONE/tests; PY=${RR_ARM64_PYTHON:-python3}
[ "$NS" ] || { NS=1 exec unshare --mount --pid --fork --kill-child --mount-proc --propagation private setsid -w bash "$0" "$@"; }
modprobe -q uinput; modprobe -q evdev; mount -t tmpfs tmpfs /run/udev; mount -t tmpfs tmpfs /tmp; rm -rf "$S"; mkdir -p "$S/home" "$S/Games"
export DISPLAY=:67 HOME=$S/home XDG_RUNTIME_DIR=/tmp SDL_JOYSTICK_DISABLE_UDEV=1 SDL_AUDIODRIVER=dummy SDL_VIDEODRIVER=x11 SDL_RENDER_DRIVER=software PYTHONDONTWRITEBYTECODE=1; unset WAYLAND_DISPLAY WAYLAND_SOCKET
[ "$1" = window ] && exec nice "$PY" -B $H/touch_window.py "$S" "$B/pad-window/src"
cp -r "$(dirname "$2")" "$S/Games/"
"$PY" -I "$PHONE/pad/labels.py" "$TOP/assets/RetroRecomp-UI-SC.otf" "$S/labels.h" && gcc -O2 -Wall -Wextra "-I$S" -o "$S/manette" "$PHONE/pad/manette.c" -lX11 -lXext -lXi -lm || exit 1
exec nice "$PY" -B $H/touch_$1.py "$S" "$S/Games/$(basename "$(dirname "$2")")/$(basename "$2")"
