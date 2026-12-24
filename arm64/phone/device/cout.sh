#!/system/bin/sh
# cout.sh <Machine/game> <seconds> [VAR=x...]: opens a game, then the CPU time of each thread and the end of the log (sound gaps); PHOTO=<name>: a picture too.
# The CPU time is the game's and the display's work; it says nothing of the latency.
B=/data/local/retro-recomp; H=/data/data/com.termux/files/home/rr-arrivee; g=$1; n=${g##*/}; T=$2; shift 2; input keyevent KEYCODE_WAKEUP
rm -f $B/racine/tmp/temps.json; EXTRA="RETRORECOMP_TIMING_REPORT=/tmp/temps.json $*" sh $B/dans-racine.sh ${AVANT} "/home/joueur/Retro-Recomp/Export/Games/$g" > $B/v-c.log 2>&1 & sleep 8
p=$(ps -A -o PID,ARGS | awk -v n="$n" '$2==n{print $1}' | head -1); f() { for t in /proc/$p/task/* /proc/$(cat $B/x11.pid)/task/*; do echo "${t##*/} $(cat $t/comm | tr ' ' '_') $(cut -d')' -f2 $t/stat | cut -d' ' -f13,14,38)"; done; }
f > $B/c1; sleep $T; f > $B/c2; echo "== $g $* $AVANT (sur $T s)"
awk -v T=$T 'NR==FNR{a[$1]=$3+$4;next} ($1 in a){d=($3+$4-a[$1])/T; if (d>=2) printf "%s %.0f%%(c%s) ", $2, d, $5} END {print ""}' $B/c1 $B/c2
[ "$PHOTO" ] && screencap -p $H/$PHOTO.png && chmod 644 $H/$PHOTO.png
kill $p; sleep 2; kill -9 $p 2>/dev/null; grep -vE "sync to|Resume|Bluetooth|renderer=" $B/v-c.log | tail -${LIGNES:-1}
[ -f $B/racine/tmp/temps.json ] && cut -c1-${LONG:-900} $B/racine/tmp/temps.json; echo
