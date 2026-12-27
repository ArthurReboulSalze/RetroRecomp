#!/system/bin/sh
# etat.sh: 0 = Retro-Recomp is closed, 3 = open, 4 = open and at work (a conversion, even paused).  Usage: su -c "sh /data/local/retro-recomp/etat.sh"
# At work: a program beside the window and the game (a compiler...), or the window's services above 20 % of a core for 1 s
# (at rest: 1 to 2 %).
ps -A -o ARGS | grep -qx 'rr-x11.*' || exit 0
pont=
for p in $(ps -A -o PID,UID | awk '$2==5900{print $1}'); do
  case "$(readlink /proc/$p/exe)" in
  ''|*/openbox|*/prises|*/manette|*/RetroRecomp-gui|*/Export/Games/*) ;;
  */python3*) if tr '\0' ' ' < /proc/$p/cmdline | grep -q ' _bridge'; then pont=$p; else exit 4; fi ;;
  *) exit 4 ;;
  esac
done
[ "$pont" ] || exit 3
t(){ awk '{print $14+$15}' /proc/$pont/stat 2>/dev/null; }
a=$(t); sleep 1; b=$(t)
[ "$a" ] && [ "$b" ] && [ $((b-a)) -ge 20 ] && exit 4
exit 3
