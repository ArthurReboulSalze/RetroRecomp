#!/bin/bash
# install.sh: puts Retro-Recomp's files on the phone, on its owner's word. Only adds: /data/local/retro-recomp and /sdcard/Retro-Recomp/ROMs.
# Files only: starts no program with a picture or a sound, installs no app (update.sh does).
# Works while the phone's screen is off: refuses when it is on; the transfer stops, and the unpacking pauses, when it lights up.
# Refuses when an earlier copy is there (nothing is overwritten).
. "$(dirname "$(readlink -f "$0")")/phone.sh"
screen_on && { echo "refused: the screen is on"; exit 3; }
phone 'su -c "[ ! -e /data/local/retro-recomp ]"' || { echo "refused: a copy is there already (or the phone does not answer)"; exit 4; }
phone "mkdir -p ~/$INBOX" || exit 5
send "$OUT"/device/*.sh || exit 5
sum=$(sha256sum < "$OUT/root.tar.xz" | cut -d' ' -f1)
if ! phone "echo '$sum  $INBOX/root.tar.xz' | sha256sum -c - >/dev/null 2>&1"; then
  send "$OUT/root.tar.xz" & c=$!
  while kill -0 $c 2>/dev/null; do screen_on && { kill $c; echo "stopped: the screen came on during the copy"; exit 3; }; sleep 5; done
  wait $c || { echo "the copy failed"; exit 5; }
  phone "echo '$sum  $INBOX/root.tar.xz' | sha256sum -c -" || exit 5
fi
echo "copied: $(date +%T)"
phone 'su -c sh' <<'S' || exit 6
set -e; H=/data/data/com.termux/files/home/rr-arrivee; T=/data/data/com.termux/files/usr/bin; B=/data/local/retro-recomp
mkdir -p $B/racine
( LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib nice -n 19 $T/xz -dc -T2 $H/root.tar.xz ) | LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib nice -n 19 $T/tar --numeric-owner -C $B/racine -xpf - &
t=$!
while kill -0 $t 2>/dev/null; do
  x=$(ps -A -o PID,ARGS | grep "rr-arrivee/root.tar.xz" | grep -v grep | awk '{print $1}')
  if dumpsys power | grep -q mWakefulness=Awake; then [ -n "$x" ] && kill -STOP $x 2>/dev/null; else [ -n "$x" ] && kill -CONT $x 2>/dev/null; fi || true
  sleep 3
done
wait $t
for f in dans-racine ecran joue garde etat arrete remplace veille; do cp $H/$f.sh $B/; done; chmod 755 $B/*.sh; mkdir -p $B/racine/dev $B/racine/proc $B/racine/sys
mkdir -p /data/media/0/Retro-Recomp/ROMs; chown -R 1023:1023 /data/media/0/Retro-Recomp
du -sh $B/racine; ls $B $B/racine
S
echo "INSTALLED $(date +%T)"
