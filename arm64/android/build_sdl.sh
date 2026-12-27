#!/bin/bash
# build_sdl.sh: the pinned SDL2 as a shared library for Android (arm64-v8a), once for every game: $RR_ANDROID/sdl/libSDL2.so and SDL's own Java classes.
. "$(dirname "$(readlink -f "$0")")/android.sh"; S=$RR_ANDROID/sdl-source; O=$RR_ANDROID/sdl; set -e
[ -d $S ] || git clone -q $RR_ARM64_SOURCES/SDL $S; git -C $S checkout -q --detach $(sed -n 's/^SDL_REV *= *"\(.*\)"/\1/p' $TOP/retrorecomp/core.py)
cmake -S $S -B $RR_ANDROID/sdl-build -G Ninja "${NDK_ARGS[@]}" -DCMAKE_BUILD_TYPE=Release -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_TESTS=OFF \
  -DCMAKE_SHARED_LINKER_FLAGS="-Wl,--exclude-libs,ALL" -DCMAKE_C_FLAGS="-ffile-prefix-map=$S=SDL -ffp-contract=off -fsigned-char" -DCMAKE_INSTALL_PREFIX=$O > $RR_ANDROID/sdl.log
nice -n 12 cmake --build $RR_ANDROID/sdl-build --parallel $JOBS >> $RR_ANDROID/sdl.log; cmake --install $RR_ANDROID/sdl-build >> $RR_ANDROID/sdl.log
rm -rf $O/java; cp -r $S/android-project/app/src/main/java $O/java; ls -la $O/lib/*.so; echo SDL-OK
