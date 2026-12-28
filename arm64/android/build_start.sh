#!/bin/bash
# build_start.sh (the PC's Linux): the starter of the app, and what build_app.sh packs beside it: $RR_ANDROID/app/{lib/arm64-v8a,java}. rr_run is the same starter for a shell.
. "$(dirname "$(readlink -f "$0")")/android.sh"; set -e; T=$(echo $NDK/toolchains/llvm/prebuilt/*/bin); O=$RR_ANDROID/app; rm -rf $O; mkdir -p $O/lib/arm64-v8a
CC="$T/clang --target=aarch64-linux-android$API -O2 -Wall -Wextra -Werror -fvisibility=hidden"
$CC -shared -fPIC -Wl,-z,max-page-size=16384 -Wl,-s -o $O/lib/arm64-v8a/librrstart.so $AND/start.c -llog
$CC -DRR_SHELL -pie -fPIE -Wl,-s -o $RR_ANDROID/rr_run $AND/start.c
$T/llvm-strip --strip-unneeded -o $O/lib/arm64-v8a/libSDL2.so $RR_ANDROID/sdl/lib/libSDL2.so; cp -r $RR_ANDROID/sdl/java $O/java; ls -la $O/lib/arm64-v8a
