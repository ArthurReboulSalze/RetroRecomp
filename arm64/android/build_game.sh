#!/bin/bash
# build_game.sh <name> <project folder> [target] [cmake arguments]: a converted game's own project (its C, unchanged) as a file the Android app loads: $RR_ANDROID/games/<name>
. "$(dirname "$(readlink -f "$0")")/android.sh"; N=$1; P=$2; G=${3:-game}; shift 3 2>/dev/null || shift $#; W=$RR_ANDROID/build/$N; mkdir -p $W $RR_ANDROID/games; s=$(date +%s)
{ cmake -S "$P" -B $W -G Ninja "${NDK_ARGS[@]}" -DCMAKE_BUILD_TYPE=Release -DCMAKE_PROJECT_INCLUDE=$TOP/native/cmake/build_common.cmake -DCMAKE_PROJECT_TOP_LEVEL_INCLUDES=$KIT/game.cmake \
    -DRR_ANDROID_HERE=$KIT -DRR_ANDROID_SDL=$RR_ANDROID/sdl -DRR_GAME_TARGET=$G "$@" && nice -n 12 cmake --build $W --parallel $JOBS --target $G; } > $W.log 2>&1 || { echo "BAD $N: $(grep -m6 -E 'error|Error' $W.log | cut -c1-300)"; exit 1; }
cp $(find $W -maxdepth 2 -name "$G.so" | head -1) $RR_ANDROID/games/$N; echo "ok $N $(stat -c %s $RR_ANDROID/games/$N) bytes in $(( $(date +%s)-s )) s"
