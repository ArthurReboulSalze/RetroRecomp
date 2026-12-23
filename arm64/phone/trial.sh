#!/bin/bash
# trial.sh [game...]: the bench's runs on the phone itself (trial.tar of trial_pack.py), no picture, no sound, paused while the screen is on.
. "$(dirname "$(readlink -f "$0")")/phone.sh"; send "$OUT/trial.tar" "$OUT/device/veille.sh" || exit 5
phone "su -c sh" <<S
H=/data/data/com.termux/files/home/$INBOX; B=/data/local/retro-recomp; cp \$H/veille.sh \$B/; tar -C \$B/racine/home/joueur -xf \$H/trial.tar; chown -R 5900:5900 \$B/racine/home/joueur/trial
sh \$B/veille.sh /usr/bin/python3 /home/joueur/trial/trial.py $* < /dev/null; cp \$B/racine/home/joueur/trial/result.json \$H/; chmod 644 \$H/result.json
S
fetch result.json "$OUT/"
