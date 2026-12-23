#!/bin/bash
# update.sh [folder]: the icon, the scripts it starts and the key filter, on a phone that has Retro-Recomp already; on its owner's word, Retro-Recomp
# closed. The folder (default: the output folder's device/) holds the scripts, and prises and icon.apk when they change. Keep each
# delivered folder: update.sh <the earlier folder> goes back to it.
. "$(dirname "$(readlink -f "$0")")/phone.sh"; set -e
S=${1:-$OUT/device}; cd "$S"; L=; for f in joue.sh arrete.sh garde.sh etat.sh remplace.sh; do [ -f $f ] && L="$L $f"; done
phone "su -c sh" <<< "ps -A -o ARGS | grep -qx 'rr-x11.*' && { echo 'Retro-Recomp is open: nothing changed'; exit 3; }; rm -rf /data/local/tmp/rr-icone; mkdir /data/local/tmp/rr-icone; chmod 777 /data/local/tmp/rr-icone"
tar cf - $L $(ls prises icon.apk 2>/dev/null) | phone "cat > ~/rr-icone.tar"
phone "su -c sh" <<E2
set -e
H=/data/data/com.termux/files/home; B=/data/local/retro-recomp; N=/data/local/tmp/rr-icone; G=\$B/racine/usr/local/bin
tar xf \$H/rr-icone.tar -C \$N; rm \$H/rr-icone.tar
for f in $L; do sh -n \$N/\$f; done
for f in $L; do cp \$N/\$f \$B/\$f.neuf; chmod 755 \$B/\$f.neuf; mv \$B/\$f.neuf \$B/\$f; done
[ -f \$N/prises ] && { cp \$N/prises \$G/prises.neuf; chmod 755 \$G/prises.neuf; mv \$G/prises.neuf \$G/prises; }
[ -f \$N/icon.apk ] && pm install -r -d \$N/icon.apk
rm -rf \$N; cd \$B; sha256sum $L \$G/prises
E2
sha256sum $L $(ls prises 2>/dev/null)
