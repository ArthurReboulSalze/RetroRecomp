#!/bin/bash
# engines.sh <name...> (the bench's user): what the AArch64 compiler says of an upstream engine: sweep.py, then fused.py, on a private copy of its sources.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; E=$B/engines; mkdir -p $E $B/sweeps; D=${RR_ARM64_SOURCES:?a .deps folder with the pinned engines}
for n in "$@"; do
  [ -d $E/$n ] || { mkdir -p $E/$n.part; tar -C "$D/$n" --exclude=.git --exclude='build*' --exclude='*.png' --exclude='*.json' --exclude='*.bin' -cf - . | tar -C $E/$n.part -xf - && mv $E/$n.part $E/$n; }
  timeout 900 python3 "$BENCH/sweep.py" $E/$n $n $B/x64/.deps/SDL/include > $B/sweeps/$n.txt 2>&1; head -1 $B/sweeps/$n.txt
  timeout 300 python3 "$BENCH/fused.py" $E/$n > $B/sweeps/$n-fused.txt 2>&1; head -1 $B/sweeps/$n-fused.txt
done
