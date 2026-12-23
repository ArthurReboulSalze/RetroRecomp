#!/system/bin/sh
# arrete.sh: closes Retro-Recomp and everything it opened, even stuck; returns when it is done.  Usage: su -c "sh /data/local/retro-recomp/arrete.sh"
B=/data/local/retro-recomp; echo $$ > $B/ferme.pid
tous(){ ps -A -o PID,UID,ARGS | awk '$2==5900 && $3!="openbox" && $3!="prises" && $3!="manette"{print $1}'; }
jeux(){ for p in $(tous); do case "$(readlink /proc/$p/exe)" in */Export/Games/*) echo $p;; esac; done; }
fenetre(){ for p in $(tous); do case "$(readlink /proc/$p/exe)" in */RetroRecomp-gui) echo $p;; esac; done; }
joue(){ p=$(cat $B/joue.pid 2>/dev/null); [ "$p" ] && tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | grep -F retro-recomp/joue.sh; }
attend(){ i=$1; while [ $i -gt 0 ] && [ "$($2)" ]; do sleep 0.5; i=$((i-1)); done; }   # attend <half seconds> <list>
# the game first, which writes its save as it closes; then the window: its services keep the queue, stop the conversion and leave
r=$(jeux); [ "$r" ] && { kill $r 2>/dev/null; attend 10 jeux; }
r=$(fenetre); [ "$r" ] && { kill $r 2>/dev/null; attend 12 tous; }
r=$(tous); [ "$r" ] && { kill $r 2>/dev/null; attend 4 tous; }
r=$(tous); [ "$r" ] && kill -9 $r 2>/dev/null
# joue.sh then closes the display and the sound; else, here
attend 16 joue
r=$(ps -A -o PID,UID,ARGS | awk '$2==5900||$3=="rr-x11"||/pulseaudio.*port=479[8]/{print $1}'); [ "$r" ] && { kill -9 $r 2>/dev/null; am force-stop com.termux.x11; }
rm -f $B/joue.pid $B/ferme.pid; echo ferme
