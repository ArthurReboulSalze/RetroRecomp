#!/bin/bash
# enter.sh <command...> (root): runs a command as the bench's user inside the emulated Debian 13 ARM64 root. Every program there is an
# AArch64 one under QEMU, except the compiler: `cc`/`c++` are the computer's cross gcc of the same Debian version (an x86-64 program that
# writes AArch64 code), so a build runs at full speed.
# No other x86-64 program starts there (since 23 December 2026: the converter's own x86-64 UPX ran through the PC and hid what a real ARM
# computer refuses): the last registration below hands them to a file of no format, « Exec format error » as there. The compiler's
# programs are the marked copies of mark_tools.sh, laid over the computer's in this private root only.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; R=$B/rootfs
if [ "$1" != inside ]; then exec bash "$BENCH/ns.sh" bash "$BENCH/enter.sh" inside "$@"; fi
shift; set -e
mkdir -p $R/host/usr $R/usr/lib/x86_64-linux-gnu $R/lib64 $R/opt/cross/bin $R$B "$R$ARM64"
mount --rbind /dev $R/dev; mount -t proc proc $R/proc; mount -t tmpfs tmpfs $R/tmp; chmod 1777 $R/tmp
mount --rbind /usr $R/host/usr; mount --rbind /usr/lib/x86_64-linux-gnu $R/usr/lib/x86_64-linux-gnu
mount --rbind $B $R$B
for folder in "$ARM64" $RR_ARM64_FIRMWARE; do            # by path, read only, never copied into the bench
  mkdir -p "$R$folder"; mount --bind "$folder" "$R$folder"; mount -o remount,ro,bind "$R$folder"
done
ln -sfn /usr/lib/x86_64-linux-gnu/ld-linux-x86-64.so.2 $R/lib64/ld-linux-x86-64.so.2
ln -sfn /host/usr/aarch64-linux-gnu $R/usr/aarch64-linux-gnu
grep -q "^$RR_ARM64_USER:" $R/etc/passwd || echo "$RR_ARM64_USER:x:1000:1000::/tmp:/bin/bash" >> $R/etc/passwd
for p in cc:gcc c++:g++ gcc:gcc g++:g++; do ln -sfn /host/usr/bin/aarch64-linux-gnu-${p#*:}-14 $R/opt/cross/bin/${p%:*}; done
while read -r f; do case $f in /usr/bin/aarch64*|/usr/libexec/*) mount --bind $B/marked$f $R/host$f;; esac; done < $B/marked/list
# QEMU makes a plain fork of vfork: posix_spawn then says « exit 127 » where a real computer raises OSError. The root's Python goes without it.
sed -i 's/^_USE_POSIX_SPAWN = _use_posix_spawn()$/_USE_POSIX_SPAWN = False  # bench/' $R/usr/lib/python3.*/subprocess.py
grep -q '^_USE_POSIX_SPAWN = False  # bench$' $R/usr/lib/python3.*/subprocess.py
Z='\x00\x00\x00\x00\x00\x00\x00\x00'; X='\xff\xff\xff\xff\xff\xff\xff\xff'       # bytes 8 to 15: all zero but in a marked copy
printf '%s' ":no-x86-64:M::\\x7fELF\\x02\\x01\\x01\\x00${Z//\\/\\}\\x02\\x00\\x3e\\x00:\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\x00$X\\xfe\\xff\\xff\\xff:$B/marked/refused:F" > /proc/sys/fs/binfmt_misc/register
exec $B/marked/usr/sbin/chroot --userspec=1000:1000 $R /usr/bin/env -i PATH=/opt/cross/bin:/usr/bin:/bin HOME=/tmp TERM=dumb RR_ARM64_USER="$RR_ARM64_USER" \
  RR_ARM64_WORK="$B" JOBS="${JOBS:-3}" WITNESS_TAG="$WITNESS_TAG" WITNESS_CFLAGS="$WITNESS_CFLAGS" "$@"
