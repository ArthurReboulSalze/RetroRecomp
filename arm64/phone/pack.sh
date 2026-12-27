#!/bin/bash
# pack.sh root [name...] | games <name...> (root, Debian): what goes to the phone, in the output folder, never in the repository.
#   root  : the source, the window and these converted programs of the bench, in the phone's root; the whole root in root.tar.xz
#   games : these programs only, for a phone that has the root already: games.tar.xz
# The programs' own files, from the bench's roms folder, go in roms.tar (the player's own dumps, for a conversion on the phone).
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e; what=$1; shift; R=$B/phone/root; H=$R/home/joueur; G=$H/Retro-Recomp/Export/Games; made=()
if [ $what = root ]; then rm -rf $H/Retro-Recomp; cp -a $B/phone/source $H/Retro-Recomp; fill "$PHONE/device/retro-recomp.sh" > $H/retro-recomp.sh; chmod 755 $H/retro-recomp.sh; fi
rm -rf $B/phone/roms; mkdir -p $B/phone/roms $G
for n in "$@"; do
  # the machine's folder is the x86-64 conversion's; the program is the ARM64 one, converted there or shared (bench/share.sh)
  s=$(ls -d "$B/work-x64/out/$n"/*/ | grep -v /datas/ | head -1); m=$(basename "$s"); o=$B/work-arm/out/$n
  e=; for try in "$o/$m/$n" "$o/$n" "$o/game"; do [ -f "$try" ] && { e=$try; break; }; done
  [ "$e" ] && [ "$(od -An -tu2 -j18 -N2 "$e" | tr -d ' ')" = 183 ] || { echo "$n: no ARM64 program"; exit 1; }
  mkdir -p "$G/$m/datas"; cp "$e" "$G/$m/$n"; chmod 755 "$G/$m/$n"; made+=("$m/$n")
  [ -e "$G/$m/datas/Retro-Recomp.ini" ] || { cp "$s/datas/Retro-Recomp.ini" "$G/$m/datas/"; made+=("$m/datas/Retro-Recomp.ini"); }
  cp $B/roms/$n.* $B/phone/roms/; echo "$m/$n"
done
chown -R 5900:5900 $H; mkdir -p "$OUT"
if [ $what = root ]; then tar --one-file-system --numeric-owner --exclude='./proc/*' --exclude='./sys/*' --exclude='./dev/*' -C $R -cf - . | nice xz -T3 -2 > "$OUT/root.tar.xz"
else tar --numeric-owner -C "$G" -cf - "${made[@]}" | nice xz -T2 -2 > "$OUT/games.tar.xz"; fi
tar -C $B/phone/roms -cf "$OUT/roms.tar" .; ls -la "$OUT"; echo PACK-OK
