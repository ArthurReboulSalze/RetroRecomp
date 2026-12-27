#!/bin/bash
# convert.sh <x64|arm> <name...>: real conversions of the bench's programs, one after another, headless and silent, in scratch folders. The
# same script on both targets: x64 as the bench's user, arm through enter.sh.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; T=$1; shift; quiet $T; cd $B/$T || exit 9; W=$HOME; bad=0
for N in "$@"; do program $N || { bad=1; continue; }; R=$(ls $B/roms/$N.* | head -1)
  [ "$F" = - ] && F= || F="--frames $F"
  rm -rf $W/out/$N; mkdir -p $W/out/$N; start=$(date +%s)
  nice -n 12 $(python_of $T) -B "$BENCH/run_converter.py" batch "$R" --system $M --output $W/out/$N --scan-level $L $F --passes 3 --jobs 1 \
    --no-online-cover --no-shared-base --no-compress --keep-build $X > $W/logs/$N.log 2>&1; code=$?; [ $code = 0 ] || bad=1
  echo "$T $N ($M) exit $code in $(( $(date +%s) - start )) s"; tail -n ${TAIL:-2} $W/logs/$N.log | cut -c1-300
done; exit $bad
