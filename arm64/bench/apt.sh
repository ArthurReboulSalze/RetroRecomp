#!/bin/bash
# apt.sh <package...> (root): more Debian packages inside the ARM64 root, in the private namespace.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; R=$B/rootfs
if [ "$1" != inside ]; then exec bash "$BENCH/ns.sh" bash "$BENCH/apt.sh" inside "$@"; fi
shift; mount --rbind /dev $R/dev; mount -t proc proc $R/proc; mount -t tmpfs tmpfs $R/tmp; chmod 1777 $R/tmp
[ -s $R/etc/resolv.conf ] || cat /etc/resolv.conf > $R/etc/resolv.conf
chroot $R /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME=/root DEBIAN_FRONTEND=noninteractive bash -c 'apt-get -o APT::Sandbox::User=root update -q | tail -2; apt-get -o APT::Sandbox::User=root install -y -q --no-install-recommends "$@" | grep -E "^Setting up|^E:" ' apt "$@"
