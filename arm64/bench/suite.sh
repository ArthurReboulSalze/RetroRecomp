#!/bin/bash
# suite.sh <x64|arm> [run_tests.py arguments]: the ROM-free suite in its own clone (trees.sh <branch> suite-<tree>), as the public CI runs it on Linux.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; T=$1; shift; cd $B/suite-$T || exit 9; PY=$(python_of $T)
export HOME=$B/work-suite-$T SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy PYTHONUTF8=1 LC_ALL=C.UTF-8; mkdir -p $HOME; $PY -V; uname -m
nice -n 15 $PY -B tools/run_tests.py "$@" > $B/suite-$T.log 2>&1; code=$?; echo "suite $T exit $code"; grep -E "tests in|^FAILED" $B/suite-$T.log; exit $code
