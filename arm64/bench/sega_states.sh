#!/bin/bash
# sega_states.sh <x64|arm> <name...>: the repository's save-state checks (the two runs of tools/linux_sms_selftest.py) on converted Master System or Game Gear programs.
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; T=$1; shift; quiet $T; bad=0
for N in "$@"; do q=$(ls -d $B/$T/.build/*_${N}_*_banked | head -1); w=$HOME/states-$N; c=$q/build-native/CMakeCache.txt; v() { grep -m1 -E "^$1:" $c | cut -d= -f2-; }
  rm -rf $w; mkdir -p $w/run; src=$(v CMAKE_HOME_DIRECTORY)
  # the check starts a Master System: for a Game Gear, a copy of it that starts one
  if [ $(v GAME_SYSTEM) = gg ]; then cp -r $src $w/source; src=$w/source; sed -i 's/glue_init(false,/glue_init(true,/' $src/gamestate_checks.c; fi
  nice -n 12 cmake -S $src -B $w/b -G Ninja -DCMAKE_BUILD_TYPE=Release -DENGINE_DIR=$(v ENGINE_DIR) -DGAME_DIR=$q -DGAME_SYSTEM=$(v GAME_SYSTEM) -DSMSRECOMP_BANKED_AOT=ON -DGAME_NAME=$(v GAME_NAME) -DCMAKE_PREFIX_PATH=$(v CMAKE_PREFIX_PATH) -DSMSRECOMP_STATE_CHECKS=ON > $w/log 2>&1 &&
    nice -n 12 cmake --build $w/b --target smsrecomp_state_checks --parallel ${JOBS:-3} >> $w/log 2>&1 || { echo "$T $N: the checks do not build, $w/log"; bad=1; continue; }
  for p in 1 2; do (cd $w/run; $w/b/smsrecomp_state_checks $p 2>&1 | tail -n 3 | cut -c1-300; exit ${PIPESTATUS[0]}); code=$?; [ $code = 0 ] || bad=1; echo "$T $N states run $p exit $code"; done
  (cd $w/run; find . -type f -exec sha256sum {} +)
done; exit $bad
