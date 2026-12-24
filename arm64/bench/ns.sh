#!/bin/bash
# ns.sh <command...> (root): runs it where the kernel hands AArch64 programs to QEMU, in a private user + mount + pid namespace. The
# binfmt_misc registration lives in that namespace only (Linux 6.7 and later): no other session or distribution of the computer sees it.
# QEMU is the marked copy of mark_tools.sh: enter.sh then refuses every x86-64 program without the mark, and QEMU is one itself.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"
[ -x "$B/marked/usr/bin/qemu-aarch64" ] || bash "$BENCH/mark_tools.sh" > /dev/null || exit 9
QEMU=$B/marked/usr/bin/qemu-aarch64 exec nice -n 15 unshare --user --map-users=0:0:65536 --map-groups=0:0:65536 --mount --pid --fork --kill-child --propagation private \
  /bin/bash -c '
set -e
mount -t proc proc /proc
mount -t binfmt_misc binfmt_misc /proc/sys/fs/binfmt_misc
printf "%s" ":qemu-aarch64:M::\\x7fELF\\x02\\x01\\x01\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x00\\x02\\x00\\xb7\\x00:\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\x00\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xff\\xfe\\xff\\xff\\xff:$QEMU:F" > /proc/sys/fs/binfmt_misc/register
exec "$@"' ns "$@"
