#!/bin/bash
# rootfs.sh (root, Debian 13 x86-64): the bench's own Debian 13 ARM64 root, from deb.debian.org (signatures checked by apt with Debian's keyring).
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e
R=$B/rootfs; mkdir -p "$B"
[ -e "$R" ] && { echo "$R exists"; exit 0; }
PK=python3,python3-pil,git,cmake,ninja-build,pkg-config,ca-certificates,gcc,g++,file,libx11-dev,libxext-dev,libxcursor-dev,libxi-dev,libxrandr-dev,libxss-dev,libxfixes-dev,libasound2-dev,libpulse-dev,libudev-dev,libwayland-dev,libxkbcommon-dev,wayland-protocols,libdecor-0-dev,libdbus-1-dev,libegl-dev,libgles-dev,libgl-dev,libdrm-dev,libgbm-dev
mmdebstrap --mode=root --architectures=arm64 --variant=apt --include=$PK \
  --aptopt='APT::Install-Recommends "false"' trixie "$R" http://deb.debian.org/debian
echo done
