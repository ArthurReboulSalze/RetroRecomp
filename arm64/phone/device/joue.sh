#!/system/bin/sh
# joue.sh: opens Retro-Recomp (sound, display, window) and closes everything when the player leaves it.  Usage: su -c "sh /data/local/retro-recomp/joue.sh"
# started by the icon, Android hides the other apps' files, Termux's sound server among them: take the phone's general view back
if [ -z "$RR_VUE" ] && [ "$(readlink /proc/self/ns/mnt)" != "$(readlink /proc/1/ns/mnt)" ]; then RR_VUE=1 exec nsenter -t 1 -m -- /system/bin/sh /data/local/retro-recomp/joue.sh "$@"; fi
B=/data/local/retro-recomp; T=/data/data/com.termux/files/usr; S=$B/son
# Termux:X11 shows one display only: never close another program's
if ps -A -o ARGS | grep -qx '@OTHER_DISPLAY@.*'; then echo "@OTHER@ est ouvert"; exit 3; fi
# is the number in the file still this script's? (after a restart another program may have it)
vit(){ p=$(cat $B/$1.pid 2>/dev/null); [ "$p" ] && [ "$p" != $$ ] && tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -qF "retro-recomp/$2.sh"; }
montre(){ am start -n com.termux.x11/com.termux.x11.MainActivity > /dev/null; }
if [ -z "$RR_FOND" ]; then
  i=60; while vit ferme arrete && [ $i -gt 0 ]; do sleep 0.5; i=$((i-1)); done   # it is being closed: let that finish
  vit joue joue && { echo "deja ouvert"; montre; exit 0; }
  RR_FOND=1 setsid sh "$0" "$@" > $B/joue.log 2>&1 < /dev/null & exit 0
fi
vit joue joue && { echo "deja ouvert"; montre; exit 0; }
echo $$ > $B/joue.pid; date
# what a brutal end left behind: Retro-Recomp's own display, sound and windows only
r=$(ps -A -o PID,ARGS | awk '$2=="rr-x11"||$2=="openbox"||$2=="prises"||$2=="manette"||/pulseaudio.*port=479[8]/{print $1}' | grep -vx $$); [ "$r" ] && { echo "restes fermes : $r"; kill -9 $r; am force-stop com.termux.x11; sleep 1; }
mkdir -p $S; rm -f $S/log
HOME=$S TMPDIR=$S PULSE_RUNTIME_PATH=$S PULSE_STATE_PATH=$S PULSE_COOKIE=$S/cookie $T/bin/pulseaudio -n --daemonize=no --use-pid-file=no --exit-idle-time=-1 \
  --log-target=file:$S/log -L "module-aaudio-sink sink_name=tel" -L "module-native-protocol-tcp listen=127.0.0.1 port=4798 auth-anonymous=1" > /dev/null 2>&1 & P=$!
sh $B/ecran.sh on; sleep 2; montre; sleep 1
am broadcast -a com.termux.x11.CHANGE_PREFERENCE -p com.termux.x11 --es displayResolutionMode custom --es displayResolutionCustom @SCREEN@ --es touchMode 3 --es adjustResolution true > /dev/null; sleep 1
# (touch 3: the fingers themselves; the resolution turns with the phone)
sh $B/dans-racine.sh /usr/bin/openbox > $B/openbox.log 2>&1 & O=$!
sh $B/dans-racine.sh /usr/local/bin/prises > $B/prises.log 2>&1 & G=$!
RR_PAD=1 sh $B/dans-racine.sh /usr/local/bin/manette > $B/manette.log 2>&1 & M=$!
# a window asked for while openbox starts is never shown: wait until it is ready
sh $B/dans-racine.sh /bin/bash -c 'for i in $(seq 40); do xprop -root _NET_CLIENT_LIST _NET_SUPPORTING_WM_CHECK 2>/dev/null | grep -c "window id" | grep -q 2 && break; sleep 0.25; done; echo "openbox pret apres $i essais"; sleep 0.5'
sh $B/garde.sh > $B/garde.log 2>&1 & W=$!   # window swiped away: close everything, except during a conversion
if [ $# -gt 0 ]; then sh $B/dans-racine.sh "$@" > $B/retro-recomp.log 2>&1
else sh $B/dans-racine.sh /home/joueur/retro-recomp.sh > $B/retro-recomp.log 2>&1; fi
echo "ferme, code $?"
grep -q arrete.sh /proc/$W/cmdline 2>/dev/null || kill $W 2>/dev/null   # garde.sh becomes arrete.sh when it closes: let it finish
kill $G $M $O $P 2>/dev/null; sleep 1; kill -9 $P 2>/dev/null   # pulseaudio sometimes stays after a plain kill
# touch and turning go back to the app's own settings: another program may use the app too
am broadcast -a com.termux.x11.CHANGE_PREFERENCE -p com.termux.x11 --es touchMode 1 --es adjustResolution false > /dev/null; sleep 0.5
sh $B/ecran.sh off; rm -f $B/joue.pid
