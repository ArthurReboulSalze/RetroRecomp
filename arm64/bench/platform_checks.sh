#!/bin/bash
# platform_checks.sh (the bench's user): the host kit's POSIX file checks, which need no game, compiled for both processors; the ARM64 one under QEMU.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; N=$B/x64/native; T=$(mktemp -d); bad=0
for a in x86_64 aarch64; do
  $a-linux-gnu-gcc-14 -std=gnu11 -O2 -I$N $N/platform_posix_checks.c $N/platform_io.c -o $T/p-$a || { bad=1; continue; }
  r=; [ $a = aarch64 ] && r="qemu-aarch64 -L /usr/aarch64-linux-gnu"; $r $T/p-$a "$T/UTF-8 café $a" | sed "s/^/$a /"; code=${PIPESTATUS[0]}; [ $code = 0 ] || bad=1; echo "$a exit $code"
done; rm -rf $T; exit $bad
