#!/system/bin/sh
# garde.sh: started by joue.sh; closes Retro-Recomp when its window was swiped out of the recent apps, except during a conversion.
# Home, or the screen off: the app Termux:X11 stays in Android's list, nothing closes.
B=/data/local/retro-recomp; vue=; n=0
while sleep 3; do
  a=$(dumpsys activity activities 2>/dev/null | grep 'Hist ')
  [ "$a" ] || continue                       # Android gave no answer: conclude nothing
  if echo "$a" | grep -qF 'com.termux.x11/.MainActivity'; then vue=1; n=0; continue; fi
  [ "$vue" ] || continue
  sh $B/etat.sh; e=$?
  if [ $e = 4 ]; then [ $n = -1 ] || echo "$(date) fenetre balayee, conversion en cours : attente"; n=-1; continue; fi
  [ $n = -1 ] && n=0
  n=$((n+1)); [ $n -ge 2 ] || continue
  echo "$(date) fenetre balayee : fermeture"; exec sh $B/arrete.sh
done
