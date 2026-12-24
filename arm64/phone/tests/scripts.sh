#!/bin/bash
# scripts.sh (root, Debian): the scripts the icon starts (joue, garde, etat, arrete, remplace) on a simulated phone: Android's commands, the display, the sound,
# openbox, the window with its services, a game, a compiler and the other program are stand-ins. No screen, no network, no phone. SH=bash: with bash
# instead of dash. In its own process and mount namespace: whatever is left ends with it.
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"
[ "$NS" ] || { mkdir -p /data; NS=1 unshare --mount --pid --fork --kill-child --mount-proc bash "$0" "$@"; r=$?; rmdir /data; exit $r; }
RR_PHONE_OTHER=Voisin RR_PHONE_OTHER_DISPLAY=voisin-x11 RR_PHONE_OTHER_FOLDER=/data/local/voisin
mount -t tmpfs tmpfs /data; B=/data/local/retro-recomp; O=/data/local/voisin; F=/data/faux
mkdir -p $B/racine/Export/Games/X $B/racine/usr/bin $O $F/bin /data/data/com.termux/files/usr/bin; chmod -R 777 /data
for f in joue garde etat arrete remplace; do fill "$PHONE/device/$f.sh" > $B/$f.sh; done
cp /bin/bash $B/racine/Export/Games/X/jeu; cp /bin/bash $B/racine/RetroRecomp-gui; cp /bin/sleep $B/racine/usr/bin/openbox; cp /bin/sleep $B/racine/usr/bin/prises; cp /bin/sleep $B/racine/usr/bin/manette; cp /bin/sleep $B/racine/clang
cat > $F/bin/ps <<'X'
#!/bin/bash
shift 2; exec /usr/bin/ps -A -ww -o "$(echo $1 | tr A-Z a-z)"
X
cat > $F/bin/dumpsys <<'X'
#!/bin/bash
cat /data/faux/activites 2>/dev/null
X
cat > $F/bin/am <<'X'
#!/bin/bash
echo "$(date +%s) am $*" >> /data/faux/am.log
case "$*" in "start -n com.termux.x11"*) echo '* Hist  #0: ActivityRecord{1 u0 com.termux.x11/.MainActivity t1}' > /data/faux/activites;;
"force-stop com.termux.x11") echo '* Hist  #0: ActivityRecord{2 u0 launcher3/.Q t2}' > /data/faux/activites;; esac
X
cat > $B/ecran.sh <<'X'
case $1 in on) bash -c 'exec -a rr-x11 sleep 9999' & echo $! > /data/local/retro-recomp/x11.pid;; off) kill $(cat /data/local/retro-recomp/x11.pid); rm -f /data/local/retro-recomp/x11.pid; am force-stop com.termux.x11;; esac
X
cat > /data/data/com.termux/files/usr/bin/pulseaudio <<'X'
#!/bin/bash
exec -a "pulseaudio port=4798" sleep 9999
X
# the stand-in for the root: openbox, prises, manette, the check of openbox, then the window with its services and, on request, a game
cat > $B/dans-racine.sh <<'X'
R=/data/local/retro-recomp/racine; j="setpriv --reuid=5900 --regid=5900 --clear-groups"
case "$1" in */openbox) exec $j bash -c "exec -a openbox $R/usr/bin/openbox 9999";; */prises) exec $j bash -c "exec -a prises $R/usr/bin/prises 9999";; */manette) exec $j bash -c "exec -a manette $R/usr/bin/manette 9999";; /bin/bash) sleep 0.5;; *) exec $j $R/RetroRecomp-gui /data/faux/gui.sh;; esac
X
cat > $F/gui.sh <<'X'
exec 7> >(exec python3 -B /data/faux/RetroRecomp.py _bridge)
mkfifo /tmp/rr-faux-g$$; exec 8<>/tmp/rr-faux-g$$; rm /tmp/rr-faux-g$$; while :; do read -t 0.2 -u 8; done
X
cat > $F/RetroRecomp.py <<'X'
import os, select, subprocess, sys, time
f='/data/faux/'; R='/data/local/retro-recomp/racine/'; kids={}
while True:
    if select.select([0],[],[],0.05)[0] and not os.read(0,100): break
    if os.path.exists(f+'joue') and 'j' not in kids: kids['j']=subprocess.Popen([R+'Export/Games/X/jeu',f+'jeu.sh'])
    if os.path.exists(f+'compile') and 'c' not in kids: kids['c']=subprocess.Popen([R+'clang','9999'])
    if not os.path.exists(f+'compile') and 'c' in kids: kids.pop('c').kill()
    if 'j' in kids: kids['j'].poll()
    while os.path.exists(f+'python'): pass
if 'c' in kids: kids['c'].kill()
time.sleep(1); open(f+'file-gardee','w').write('ok')
X
cat > $F/jeu.sh <<'X'
trap '[ -f /data/faux/fige ] || { echo ok > /data/faux/sauvegarde; exit 0; }' TERM
mkfifo /tmp/rr-faux-j$$; exec 8<>/tmp/rr-faux-j$$; rm /tmp/rr-faux-j$$; while :; do read -t 0.1 -u 8; done
X
cat > $O/joue.sh <<'X'
[ "$1" = ferme ] && [ ! -f /data/faux/tetu ] && (sleep 3; pkill -f '^voisin-x11') > /dev/null 2>&1 &
exit 0
X
chmod -R 777 /data; export PATH=$F/bin:$PATH RR_VUE=1
SH=${SH:-dash}; sed -i "s#^\#!.*#\#!/bin/$SH#" $B/*.sh; ln -sf /bin/$SH $F/bin/sh
ko=0; dit(){ if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "NO   $1: $2, expected $3"; ko=1; fi; }
proc(){ ps -A -o UID,ARGS | awk '$1==5900||$2=="rr-x11"||/pulseaudio.*port=479[8]/' | wc -l; }
balaye(){ echo '* Hist  #0: ActivityRecord{2 u0 launcher3/.Q t2}' > $F/activites; }
ouvre(){ rm -f $F/{joue,compile,python,fige,file-gardee,sauvegarde}; sh $B/joue.sh; dit "opens, code" $? 0; sleep 7; sh $B/etat.sh; dit "state: open" $? 3; }
ferme(){ i=0; while [ $i -lt $1 ] && { [ "$(proc)" != 0 ] || [ -f $B/ferme.pid ]; }; do sleep 1; i=$((i+1)); done; dit "all closed (in $i s)" "$(proc) $(ls $B/*.pid 2>/dev/null)" "0 "; }
sh $B/etat.sh; dit "state: closed" $? 0
echo "- a game open, Home, then swiped away"; ouvre; touch $F/joue; sleep 8; dit "the window is there: nothing closes" "$(sh $B/etat.sh; echo $?)" 3
: > $F/activites; sleep 8; dit "Android silent: nothing closes" "$(sh $B/etat.sh; echo $?)" 3
balaye; ferme 30; dit "the game's save" "$(cat $F/sauvegarde 2>&1)" ok; dit "the queue is kept" "$(cat $F/file-gardee 2>&1)" ok; dit "touch put back" "$(grep -c 'touchMode 1' $F/am.log)" 1; cat $B/garde.log
echo "- a conversion, then swiped away"; ouvre; touch $F/compile; sleep 1; sh $B/etat.sh; dit "state: converting (compiler)" $? 4; balaye; sleep 14; dit "the conversion goes on" "$(sh $B/etat.sh; echo $?)" 4
touch $F/python; rm $F/compile; sleep 1; dit "state: converting (Python only)" "$(sh $B/etat.sh; echo $?)" 4; sleep 8; dit "still goes on" "$(sh $B/etat.sh; echo $?)" 4; rm $F/python; ferme 30; cat $B/garde.log
echo "- a stuck game, the icon pressed while it closes"; ouvre; touch $F/fige $F/joue; sleep 1; a=$(cat $B/joue.pid); balaye; i=0; while [ ! -f $B/ferme.pid ] && [ $i -lt 40 ]; do sleep 0.5; i=$((i+1)); done; rm -f $F/joue
sh $B/joue.sh; dit "pressed while it closes, code" $? 0; sleep 7; b=$(cat $B/joue.pid 2>/dev/null); dit "opens anew" "$([ "$b" ] && [ "$a" != "$b" ] && echo oui)" oui
sh $B/joue.sh > $F/deux; dit "pressed twice" "$(cat $F/deux)" "deja ouvert"; dit "the log is kept" "$(grep -c deja $B/joue.log)" 0; sh $B/arrete.sh; ferme 1
echo "- a stale number"; echo $$ > $B/joue.pid; echo $$ > $B/ferme.pid; ouvre; sh $B/arrete.sh; ferme 1
echo "- the other program is open"; (exec -a voisin-x11 sleep 9999) & sleep 0.5; sh $B/joue.sh; dit "the other program is open, code" $? 3; touch $F/tetu; sh $B/remplace.sh; dit "it does not close, code" $? 5; rm $F/tetu; sh $B/remplace.sh; dit "replaced, code" $? 0; sleep 7; dit "Retro-Recomp is open" "$(sh $B/etat.sh; echo $?)" 3; sh $B/arrete.sh; ferme 1
pkill -f '^voisin-x11'; exit $ko
