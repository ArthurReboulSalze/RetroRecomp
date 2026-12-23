#!/bin/bash
# witness.sh <x64|arm> <name...>: the witness of converted programs, each by the script of its machine; a failure stops that program only.
# witness/<name>.json of the two targets are then compared by compare.py.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; T=$1; shift; quiet $T; cd $B/$T || exit 9; bad=0
for N in "$@"; do program $N || { bad=1; continue; }; s=$(date +%s); log=$HOME/logs/witness-$N$WITNESS_TAG.txt
  case $M in
    sms|gg) set -- witness_sega.py $T $N $P;;
    gb|gbc|nes|pce) set -- witness_frames.py $T $N;;
    *) set -- witness_z80.py $T $N;;
  esac
  script=$1; shift; nice -n 12 $(python_of $T) -B "$BENCH/$script" "$@" > $log 2>&1; code=$?; [ $code = 0 ] || bad=1
  echo "$T $N witness exit $code in $(( $(date +%s)-s )) s: $(tail -n 1 $log | cut -c1-240)"
done; exit $bad
