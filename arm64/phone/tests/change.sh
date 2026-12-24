#!/bin/bash
# change.sh (any Linux user with unshare rights): device/change.sh on an invented phone's folder: a new version, back, twice, a broken archive, a name in the way, Retro-Recomp open.
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"; [ "$NS" ] || NS=1 exec unshare --mount --pid --fork --mount-proc bash "$0"
W=$(mktemp -d); export RR_BASE=$W; H=$W/racine/home/joueur; D=$H/Retro-Recomp; bad=0; C="${SH:-dash} $PHONE/device/change.sh"
same(){ [ "$2" = "$3" ] && echo "ok   $1" || { echo "BAD  $1: $3, wanted $2"; bad=1; }; }
version(){ mkdir -p $1/retrorecomp; echo $2 > $1/RetroRecomp.py; echo $2 > $1/retrorecomp/x; echo $2 > $1/.gitignore; cp /bin/true $1/RetroRecomp-gui; }
sum(){ (cd $D; find Export .build .deps -type f -exec sha256sum {} + | sort); }
mkdir $W/bin; printf '#!/bin/bash\necho ARGS; cat %s/runs 2>/dev/null\n' $W > $W/bin/ps; chmod 755 $W/bin/ps; PATH=$W/bin:$PATH      # Android's ps
version $D one; mkdir -p "$D/Export/Games/Game Boy/datas" $D/.build/player-gamepad $D/.deps; echo save > "$D/Export/Games/Game Boy/datas/a save.sav"; echo pad > $D/.build/player-gamepad/x; echo engine > $D/.deps/y
version $W/two two; echo more > $W/two/new-file; tar -C $W/two -cf $W/two.tar .; before=$(sum)
echo 'rr-x11 :6' > $W/runs; $C neuf $W/two.tar > $W/log; same "refused while it is open" "3 one" "$? $(cat $D/RetroRecomp.py)"; rm $W/runs
$C neuf $W/two.tar > $W/log; same "a new version" "0 two $before" "$? $(cat $D/RetroRecomp.py) $(sum)"
$C neuf $W/two.tar > $W/log; same "the earlier one is never lost" 5 $?
echo later > $D/Export/later; after=$(sum)
$C avant > $W/log; same "back, with what was played since" "0 one $after" "$? $(cat $D/RetroRecomp.py) $(sum)"; [ -e $D/new-file ]; same "nothing of the other version stays" 1 $?
head -c 700 $W/two.tar > $W/broken.tar; $C neuf $W/broken.tar > $W/log 2>&1; same "a broken archive changes nothing" "6 one $after" "$? $(cat $D/RetroRecomp.py) $(sum)"
mkdir $W/two/.deps; tar -C $W/two -cf $W/way.tar .; rm $H/apporte; printf '%s\n' .gitignore RetroRecomp.py RetroRecomp-gui retrorecomp > $H/apporte
$C neuf $W/way.tar > $W/log; same "a name in the way changes nothing" "7 one $after" "$? $(cat $D/RetroRecomp.py) $(sum)"
$C neuf $W/two.tar > $W/log; $C propre > $W/log; same "cleaned" "two 1" "$(cat $D/RetroRecomp.py) $(ls -d $H/Retro-Recomp* | wc -l)"; same "and all is there" "$after" "$(sum)"
rm -rf $W; exit $bad
