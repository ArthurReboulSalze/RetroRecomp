#!/bin/bash
# update.sh (root, Debian): the whole of phone/update.sh on a simulated phone, there and back: ssh, su, ps and pm are stand-ins, the files are small. In its own
# process and mount namespace, no network.
. "$(dirname "$(readlink -f "$0")")/../../settings.sh"
[ "$NS" ] || { mkdir -p /data; NS=1 unshare --mount --pid --fork --kill-child --mount-proc bash "$0"; r=$?; rmdir /data; exit $r; }
mount -t tmpfs tmpfs /data; mount -t tmpfs tmpfs /tmp; B=/data/local/retro-recomp; H=$B/racine/home/joueur; T=/data/data/com.termux/files/home; X=/tmp/bin; N=/tmp/new; bad=0
mkdir -p $X $N /data/local/tmp $T $B/racine/usr/local/bin "$H/Retro-Recomp/Export/Games/NES"
stub() { cat > $X/$1; chmod 755 $X/$1; }
stub ssh <<'S'
#!/bin/bash
cd /data/data/com.termux/files/home; exec dash -c "${@: -1}"
S
stub su <<'S'
#!/bin/bash
cd /; exec dash -c "$2"
S
stub sh <<'S'
#!/bin/bash
exec dash "$@"
S
stub ps <<'S'
#!/bin/bash
echo ARGS; cat /data/runs 2>/dev/null
S
stub pm <<'S'
#!/bin/bash
echo "pm $*" >> /data/pm; [ -s "${@: -1}" ] && echo Success
S
export PATH=$X:$PATH; hash -r; [ "$(command -v ssh)" = $X/ssh ] || exit 9      # never the real phone
same() { [ "$2" = "$3" ] && echo "ok   $1" || { echo "BAD  $1: $3, wanted $2"; bad=1; }; }
for f in joue arrete ecran dans-racine; do echo "echo old $f" > $B/$f.sh; done; echo 'echo old window' > $H/retro-recomp.sh; echo old > $B/racine/usr/local/bin/prises
echo old > $H/Retro-Recomp/RetroRecomp.py; cp /bin/true $H/Retro-Recomp/RetroRecomp-gui; echo save > "$H/Retro-Recomp/Export/Games/NES/a save.sav"; chown -R 5900:5900 $H
chmod 755 $B/*.sh $H/retro-recomp.sh $B/racine/usr/local/bin/prises
state() { (cd $B; find . -type f ! -name 'apporte*' -printf '%p %m %u\n' | sort; find . -type f ! -name 'apporte*' -exec sha256sum {} + | sort -k2); }
for f in "$PHONE"/device/*.sh; do fill "$f" > $N/$(basename $f); done; rm $N/ecran.sh; echo new > $N/prises; echo new > $N/manette; echo apk > $N/icon.apk
mkdir /tmp/v; echo new > /tmp/v/RetroRecomp.py; cp /bin/true /tmp/v/RetroRecomp-gui; tar -C /tmp/v -cf $N/source.tar RetroRecomp.py RetroRecomp-gui
before=$(state); U="bash $PHONE/update.sh"
echo 'rr-x11 :6' > /data/runs; $U $N > /tmp/log 2>&1; same "refused while it is open" "3 $before" "$? $(state)"; rm /data/runs
$U $N > /tmp/log 2>&1; same "there" "0 UPDATED" "$? $(tail -1 /tmp/log)"
same "the version, the scripts, the pad, the icon" "new new new 1 1" "$(cat $H/Retro-Recomp/RetroRecomp.py $B/racine/usr/local/bin/prises $B/racine/usr/local/bin/manette | tr '\n' ' ')$(grep -c SCALE $H/retro-recomp.sh) $(wc -l < /data/pm)"
same "the save is there" save "$(cat "$H/Retro-Recomp/Export/Games/NES/a save.sav")"; same "ecran.sh is left alone" "echo old ecran" "$(cat $B/ecran.sh)"
same "whose files" 5900 "$(stat -c %u $H/Retro-Recomp/RetroRecomp.py)"; same "nothing left on the way" "" "$(find $T/rr-arrivee /data/local/tmp -mindepth 1)"
$U $N > /tmp/log 2>&1; same "a second time: refused, the earlier version is kept" "5 old" "$? $(cat $H/Retro-Recomp.avant/RetroRecomp.py)"
$U avant > /tmp/log 2>&1; r=$?; for f in change garde etat remplace; do rm -f $B/$f.sh; done; same "back, byte for byte" "0 $before" "$r $(state)"
exit $bad
