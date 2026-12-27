#!/bin/bash
# share.sh <name...> (arm, through enter.sh): takes the x86-64 tree's converted project, the same generated C, and compiles it for ARM64 as the
# converter does, for a witness without a second conversion. Marked « shared-project »: never taken for a conversion made on ARM64.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; quiet arm; cd $B/arm || exit 9; bad=0
for N in "$@"; do program $N || { bad=1; continue; }
  case $M in msx|msx2) steps="share build reference"; script=share_msx.py;; *) steps="share build"; script=witness_frames.py;; esac
  case $M in sms|gg|sg1000|coleco|zxs|cpc) echo "$N: convert it on ARM64 (convert.sh arm $N)"; bad=1; continue;; esac
  for step in $steps; do s=$(date +%s); log=$HOME/logs/$step-$N.txt
    nice -n 12 python3 -B "$BENCH/$script" arm $step $N > $log 2>&1; code=$?; echo "arm $N $step exit $code in $(( $(date +%s)-s )) s: $(tail -n 1 $log | cut -c1-240)"
    [ $code = 0 ] || { bad=1; break; }
  done
done; exit $bad
