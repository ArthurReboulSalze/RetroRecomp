#!/bin/bash
# install_games.sh: games.tar.xz and roms.tar (pack.sh games) into the copy already on the phone; files only, refused while its screen is on.
. "$(dirname "$(readlink -f "$0")")/phone.sh"; set -e
screen_on && { echo "refused: the screen is on"; exit 3; }
send "$OUT/games.tar.xz" "$OUT/roms.tar"
phone 'su -c sh' <<'S'
set -e; H=/data/data/com.termux/files/home/rr-arrivee; T=/data/data/com.termux/files/usr/bin; export LD_LIBRARY_PATH=/data/data/com.termux/files/usr/lib
G=/data/local/retro-recomp/racine/home/joueur/Retro-Recomp/Export/Games; D=/data/media/0/Retro-Recomp/ROMs
$T/xz -dc $H/games.tar.xz | $T/tar --numeric-owner -C $G -xpf -
mkdir -p $H/r; $T/tar -C $H/r -xf $H/roms.tar; cp $H/r/* $D/; chown -R 1023:1023 $D; chmod 664 $D/*
ls -la $D; ls $G/*
S
