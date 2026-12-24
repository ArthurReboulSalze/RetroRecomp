#!/bin/bash
# make_root.sh (root, Debian 13 x86-64): the phone's own Debian 13 ARM64 root for Retro-Recomp: converter, compiler, window, sound, and the player's
# account. Packages from deb.debian.org, signatures checked by apt. Nothing of the bench (its cross compiler, its QEMU) goes in.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; R=$B/phone/root
[ "$1" = inside ] || { mkdir -p $B/phone; bash "$BENCH/ns.sh" bash "$PHONE/make_root.sh" inside && exec bash "$PHONE/helpers.sh" root; exit 1; }
set -e; [ -e $R ] && { echo "$R exists"; exit 0; }
PK=python3,python3-pil,python3-cryptography,python3-secretstorage,git,cmake,ninja-build,make,pkg-config,ca-certificates,curl,build-essential,gcc,g++,file,procps,\
libx11-dev,libxext-dev,libxcursor-dev,libxi-dev,libxinerama-dev,libxrandr-dev,libxss-dev,libxfixes-dev,libasound2-dev,libpulse-dev,libudev-dev,libwayland-dev,libxkbcommon-dev,\
wayland-protocols,libdecor-0-dev,libdbus-1-dev,libegl-dev,libgles-dev,libgl-dev,libdrm-dev,libgbm-dev,\
libxkbcommon-x11-0,libx11-xcb1,xkb-data,openbox,x11-utils,x11-xserver-utils,xdotool,pulseaudio-utils
mmdebstrap --mode=root --architectures=arm64 --variant=apt --include=$PK --aptopt='APT::Install-Recommends "false"' \
  --dpkgopt='path-exclude=/usr/share/man/*' --dpkgopt='path-exclude=/usr/share/locale/*' --dpkgopt='path-exclude=/usr/share/doc/*' \
  --dpkgopt='path-include=/usr/share/doc/*/copyright' trixie $R http://deb.debian.org/debian
rm -rf $R/var/lib/apt/lists/* $R/var/cache/apt/*
# Android gives the network and the input devices to its own groups (inet 3003, input 1004, media_rw 1023)
echo 'joueur:x:5900:5900::/home/joueur:/bin/bash' >> $R/etc/passwd; printf 'joueur:x:5900:\ninet:x:3003:joueur\nandinput:x:1004:joueur\nmedia_rw:x:1023:joueur\n' >> $R/etc/group
mkdir -p $R/home/joueur/ROMs $R/run/host; echo android-chroot > $R/run/host/container-manager
echo '127.0.0.1 localhost retro-recomp' > $R/etc/hosts; echo retro-recomp > $R/etc/hostname
rm -f $R/etc/resolv.conf; for server in ${RR_PHONE_DNS:-1.1.1.1 9.9.9.9}; do echo "nameserver $server"; done > $R/etc/resolv.conf
[ -s $R/etc/machine-id ] || head -c16 /dev/urandom | od -An -tx1 | tr -d ' \n' > $R/etc/machine-id
chown -R 5900:5900 $R/home/joueur; chroot $R dpkg-query -W -f '${Package} ${Version}\n' > $B/phone/packages.txt
wc -l < $B/phone/packages.txt; du -sh $R; echo ROOT-OK
