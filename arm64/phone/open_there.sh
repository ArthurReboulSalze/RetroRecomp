#!/bin/bash
# open_there.sh <seconds> <name> [program and arguments]: takes the phone's screen, on its owner's word: opens Retro-Recomp (or this program) there as
# the icon does, media sound at 0, takes two pictures into the output folder, and leaves it open. The scripts are the installed ones.
. "$(dirname "$(readlink -f "$0")")/phone.sh"; T=$1; N=$2; C=${3:+\'$3\'}
phone "su -c sh" <<S
B=/data/local/retro-recomp; H=/data/data/com.termux/files/home/$INBOX
cmd media_session volume --stream 3 --set 0 > /dev/null 2>&1; input keyevent KEYCODE_WAKEUP
sh \$B/joue.sh $C; sleep $T; screencap -p \$H/$N-1.png; sleep 5; screencap -p \$H/$N-2.png; chmod 644 \$H/$N-*.png
cat \$B/joue.log \$B/openbox.log; tail -25 \$B/retro-recomp.log; top -b -n 2 -d 3 -q -o PID,USER,%CPU,ARGS -s 3 | tail -8 | cut -c1-90
S
mkdir -p "$OUT/pictures"; fetch "$N-*.png" "$OUT/pictures/"
