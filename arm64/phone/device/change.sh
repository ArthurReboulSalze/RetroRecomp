#!/system/bin/sh
# change.sh neuf <source.tar> | avant | propre (root, Retro-Recomp closed): the converter's folder of the phone, replaced by another version, or the earlier one taken back.
# What the player has there (games, saves, settings, tools, engines: everything a version does not bring itself) goes along from one to the other. The
# earlier version stays beside, in Retro-Recomp.avant, until « propre ». A step that fails leaves the folder in use as it was.
B=${RR_BASE:-/data/local/retro-recomp}; H=$B/racine/home/joueur; D=$H/Retro-Recomp; T=/data/data/com.termux/files/usr
[ -x $T/bin/tar ] && { export LD_LIBRARY_PATH=$T/lib; TAR=$T/bin/tar; } || TAR=tar
ps -A -o ARGS | grep -qx 'rr-x11.*' && { echo "Retro-Recomp est ouvert : rien de change"; exit 3; }
# what a version brings is written beside it as it arrives; everything else in the folder is the player's
apporte(){ grep -qxF "$1" "$2"; }
passe(){ # passe <from> <its list> <to>: the player's things
  for p in "$1"/* "$1"/.[!.]*; do [ -e "$p" ] || continue; n=${p##*/}
    apporte "$n" "$2" && continue
    [ -e "$3/$n" ] && { echo "deja la : $n"; return 1; }
    mv "$p" "$3/$n" || return 1; echo "garde : $n"
  done
}
case $1 in
neuf) [ -f "$2" ] || exit 4
  [ -e $D.avant ] && { echo "une version d'avant est deja gardee : change.sh avant, ou propre"; exit 5; }
  rm -rf $D.neuf; mkdir $D.neuf && $TAR --numeric-owner -C $D.neuf -xpf "$2" && [ -f $D.neuf/RetroRecomp.py ] && [ -x $D.neuf/RetroRecomp-gui ] || { rm -rf $D.neuf; echo "archive refusee"; exit 6; }
  chown -R 5900:5900 $D.neuf; ls -A $D.neuf > $H/apporte.neuf
  # the first version has no list of its own: the names both versions bring
  [ -f $H/apporte ] || cp $H/apporte.neuf $H/apporte
  if passe $D $H/apporte $D.neuf; then mv $D $D.avant && mv $D.neuf $D && mv $H/apporte $H/apporte.avant && mv $H/apporte.neuf $H/apporte && echo CHANGE
  else echo "rien n'est change : retour"; passe $D.neuf $H/apporte.neuf $D; rm -rf $D.neuf $H/apporte.neuf; exit 7; fi ;;
avant) [ -d $D.avant ] || { echo "pas de version d'avant"; exit 5; }
  passe $D $H/apporte $D.avant || { passe $D.avant $H/apporte.avant $D; exit 7; }
  rm -rf $D.neuf; mv $D $D.neuf && mv $D.avant $D && rm -rf $D.neuf && mv $H/apporte.avant $H/apporte && echo REVENU ;;
propre) rm -rf $D.avant $H/apporte.avant; echo PROPRE ;;
*) exit 2 ;;
esac
