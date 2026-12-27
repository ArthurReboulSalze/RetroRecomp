#!/system/bin/sh
# veille.sh <program...>: work without picture or sound in Retro-Recomp's Linux, paused while the phone's screen is on
# ESSAI=<file>: the screen counts as on while this file exists (to try the pause)
B=/data/local/retro-recomp
# toybox's pkill -U without a pattern stops nothing: the processes are looked for one by one
signal() { ps -A -o PID,UID | while read p u; do [ "$u" = 5900 ] && kill -$1 $p; done; echo "[veille] $1 $(date +%T)"; }
allume() { if [ "$ESSAI" ]; then [ -e "$ESSAI" ]; else case "$(dumpsys power)" in *mWakefulness=Awake*) return 0;; *) return 1;; esac; fi; }
AUDIO=dummy VIDEO=dummy nice -n 10 sh $B/dans-racine.sh "$@" & P=$!; E=non
while kill -0 $P 2>/dev/null; do
  if allume; then [ $E = non ] && signal STOP; [ $E = oui ] && signal STOP > /dev/null; E=oui; else [ $E = oui ] && signal CONT; E=non; fi
  sleep 3
done; wait $P
