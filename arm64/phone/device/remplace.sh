#!/system/bin/sh
# remplace.sh: closes the other program that uses the display, by its own command (its folder's joue.sh, « ferme »), then opens Retro-Recomp.
# Only on the player's press (the icon's button).  Code 5: the other program did not close.
O=@OTHER_FOLDER@
sh $O/joue.sh ferme > /dev/null 2>&1 || exit 5
i=20; while ps -A -o ARGS | grep -qx '@OTHER_DISPLAY@.*'; do [ $i -gt 0 ] || exit 5; sleep 0.5; i=$((i-1)); done
exec sh /data/local/retro-recomp/joue.sh
