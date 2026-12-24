#!/bin/bash
# mark_tools.sh (root): private copies, in the bench folder, of the only x86-64 programs the ARM root may start: QEMU itself,
# the cross compiler with its parts, and chroot. Each copy carries the byte 'R' in the last unused byte of its ELF identity
# (e_ident[15], which Linux ignores). ns.sh and enter.sh refuse every other x86-64 program: see enter.sh. Rebuilt when a source is newer.
set -e
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; M=$B/marked; mkdir -p $M
list() {
  readlink -f /usr/bin/qemu-aarch64; readlink -f /usr/sbin/chroot
  for f in /usr/bin/aarch64-linux-gnu-*; do readlink -f "$f"; done
  for f in cc1 cc1plus collect2 lto1 lto-wrapper g++-mapper-server; do echo /usr/libexec/gcc-cross/aarch64-linux-gnu/14/$f; done
}
: > $M/list.new
list | sort -u | while read -r f; do
  [ "$(head -c 4 "$f" | od -An -tx1 | tr -d ' ')" = 7f454c46 ] || continue            # a script needs no mark
  if [ ! "$M$f" -nt "$f" ]; then
    mkdir -p "$M$(dirname "$f")"; cp "$f" "$M$f.new"; printf R | dd of="$M$f.new" bs=1 seek=15 conv=notrunc status=none
    chmod 755 "$M$f.new"; touch "$M$f.new"; mv "$M$f.new" "$M$f"
  fi
  echo "$f" >> $M/list.new
done
mv $M/list.new $M/list
# What Linux is told to start in place of a refused program: a file of no known format, so that the answer is the one a real ARM
# computer gives, ENOEXEC, « Exec format error ».
printf '\001no x86-64 program here\n' > $M/refused; chmod 755 $M/refused
wc -l < $M/list
