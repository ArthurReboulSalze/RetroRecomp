#!/bin/bash
# convert_there.sh <name> <rom file name>: one real conversion on the phone, from its own ROMs folder, paused while the screen is on.
. "$(dirname "$(readlink -f "$0")")/phone.sh"; send "$OUT/device/convertit.sh" "$OUT/device/veille.sh" || exit 5
phone "su -c sh" <<S
H=/data/data/com.termux/files/home/$INBOX; B=/data/local/retro-recomp; J=\$B/racine/home/joueur; cp \$H/veille.sh \$B/; cp \$H/convertit.sh \$J/; chmod 755 \$J/convertit.sh; chown 5900:5900 \$J/convertit.sh
sh \$B/veille.sh /home/joueur/convertit.sh '$1' '/home/joueur/ROMs/$2' < /dev/null
S
