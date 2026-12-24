#!/system/bin/sh
# dans-racine.sh <program> [arguments]: runs it in Retro-Recomp's own Linux; mounts that it alone sees, no root rights
# RR_PAD=1: the program may make a pad (/dev/uinput); the pad on the screen only
B=/data/local/retro-recomp; R=$B/racine
[ "$RR_NS" ] || { export RR_NS=1; exec unshare -m sh "$0" "$@"; }
mount -o rprivate none / 2>/dev/null
mount -t tmpfs -o mode=755 tmpfs $R/dev || exit 90
for n in null zero full random urandom tty kgsl-3d0 ion; do [ -e /dev/$n ] && mknod -m 666 $R/dev/$n c $((0x$(stat -c %t /dev/$n))) $((0x$(stat -c %T /dev/$n))); done
[ "$RR_PAD" ] && [ -e /dev/uinput ] && mknod -m 666 $R/dev/uinput c $((0x$(stat -c %t /dev/uinput))) $((0x$(stat -c %T /dev/uinput)))
mkdir $R/dev/shm $R/dev/input; mount -t tmpfs -o mode=1777 tmpfs $R/dev/shm; mount -o bind /dev/input $R/dev/input
ln -s /proc/self/fd $R/dev/fd; ln -s /proc/self/fd/0 $R/dev/stdin; ln -s /proc/self/fd/1 $R/dev/stdout; ln -s /proc/self/fd/2 $R/dev/stderr
mount -t proc proc $R/proc; mount -o bind /sys $R/sys; mount -o remount,ro,bind $R/sys 2>/dev/null
mkdir -p /data/media/0/Retro-Recomp/ROMs; mount -o bind /data/media/0/Retro-Recomp/ROMs $R/home/joueur/ROMs
# the processor draws the picture and shared memory hands it to the display (partage.so): 60 pictures a second at 1600x720 on the phone this was
# made on, no gap in the sound; by the graphics chip (Turnip + zink, DESSIN=non) about 36: the copy to Termux:X11 is too slow
[ "$DESSIN" ] || DESSIN="SDL_RENDER_DRIVER=software SDL_FRAMEBUFFER_ACCELERATION=0 LD_PRELOAD=/usr/local/lib/partage.so"; [ "$DESSIN" = non ] && DESSIN=
exec env -i /system/bin/chroot $R /usr/bin/setpriv --reuid=5900 --regid=5900 --groups=3003,1004,1023 --no-new-privs --inh-caps=-all --bounding-set=-all \
  /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/home/joueur USER=joueur LANG=C.UTF-8 TERM=dumb XDG_RUNTIME_DIR=/tmp DISPLAY=:6 \
  SDL_VIDEODRIVER=${VIDEO:-x11} SDL_AUDIODRIVER=${AUDIO:-pulseaudio} PULSE_SERVER=tcp:127.0.0.1:4798 SDL_JOYSTICK_DISABLE_UDEV=1 \
  $DESSIN $EXTRA "$@"
