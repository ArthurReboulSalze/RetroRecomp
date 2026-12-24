#!/bin/bash
# update.sh [folder] | avant: a phone that has Retro-Recomp already, brought to what the folder holds (default: the output folder's device/): its scripts, and
# prises, manette, icon.apk and source.tar (a whole version of the converter: source_tar.sh) when they are there. On its owner's word, Retro-Recomp closed.
# What was there is kept on the phone first; « avant » takes it back, the icon excepted (update.sh <a folder with the earlier icon.apk> for it).
. "$(dirname "$(readlink -f "$0")")/phone.sh"; set -e; F=/data/data/com.termux/files/home/$INBOX
CLOSED="ps -A -o ARGS | grep -qx 'rr-x11.*' && { echo 'Retro-Recomp is open: nothing changed'; exit 3; }; B=/data/local/retro-recomp; H=\$B/racine/home/joueur; G=\$B/racine/usr/local/bin"
if [ "$1" = avant ]; then phone "su -c sh" <<E2
$CLOSED
set -e; [ -f \$B/avant.tar ]; [ -d \$H/Retro-Recomp.avant ] && sh \$B/change.sh avant; rm -f \$G/manette; tar -C \$B -xf \$B/avant.tar; rm \$B/avant.tar; chmod 755 \$B/*.sh \$H/retro-recomp.sh \$G/prises \$(ls \$G/manette 2>/dev/null); echo BACK
E2
exit; fi
cd "${1:-$OUT/device}"; L=; for f in joue.sh arrete.sh garde.sh etat.sh remplace.sh dans-racine.sh retro-recomp.sh change.sh; do [ -f $f ] && L="$L $f"; done
P=$(ls prises manette icon.apk source.tar 2>/dev/null || true); sha256sum $L $P > /tmp/rr-sums.$$; trap 'rm -f /tmp/rr-sums.$$' EXIT
phone "su -c sh" <<< "$CLOSED"
phone "mkdir -p $INBOX/new"; tar cf - $L $P -C /tmp --transform 's/rr-sums.*/sums/' rr-sums.$$ | phone "tar -C $INBOX/new -xf - && cd $INBOX/new && sha256sum -c sums | grep -v ': OK\$'; echo received"
phone "su -c sh" <<E2
$CLOSED
set -e; N=$F/new; cd \$N; sha256sum -c sums > /dev/null; for f in $L; do sh -n \$f; done
[ -e /dev/uinput ] || echo 'no /dev/uinput: no pad on the screen on this phone'
[ -f \$B/avant.tar ] || (cd \$B; tar -cf avant.neuf \$(ls -d *.sh racine/home/joueur/retro-recomp.sh racine/usr/local/bin/prises racine/usr/local/bin/manette 2>/dev/null); mv avant.neuf avant.tar)
put() { cp \$1 \$2.neuf; chmod 755 \$2.neuf; mv \$2.neuf \$2; }
[ -f source.tar ] && sh change.sh neuf \$N/source.tar
for f in $L; do [ \$f = retro-recomp.sh ] && put \$f \$H/\$f || put \$f \$B/\$f; done
for p in prises manette; do [ -f \$p ] && put \$p \$G/\$p; done || true
[ -f icon.apk ] && { cp icon.apk /data/local/tmp/rr-icon.apk; pm install -r -d /data/local/tmp/rr-icon.apk; rm /data/local/tmp/rr-icon.apk; }
cd \$B; rm -rf \$N; sha256sum *.sh \$G/prises \$(ls \$G/manette 2>/dev/null); ls \$H; echo UPDATED
E2
