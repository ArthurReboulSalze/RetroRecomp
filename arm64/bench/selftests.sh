#!/bin/bash
# selftests.sh <x64|arm> <tool...>: the repository's own authored self-tests (tools/<tool>.py) in one tree, scratch folders, one after another.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; T=$1; shift; quiet $T; cd $B/$T || exit 9; bad=0
export RETRO_RECOMP_LIBRARY_DIR=$HOME/self/library RETRO_RECOMP_DATA_DIR=$HOME/self/data; mkdir -p $HOME/self
for t in "$@"; do s=$(date +%s); log=$HOME/logs/self-$t.log; nice -n 12 $(python_of $T) -B tools/$t.py > $log 2>&1; code=$?; [ $code = 0 ] || bad=1
  echo "$T $t exit $code in $(( $(date +%s)-s )) s, PASS lines $(grep -c '^PASS' $log)"; tail -n 2 $log | cut -c1-220; done; exit $bad
