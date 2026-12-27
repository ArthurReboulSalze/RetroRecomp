#!/bin/bash
# fetch_kit.sh: what pack_kit.py packs, out of Android's public source repositories (not out of the NDK's own archive, which comes under Google's SDK agreement): the
# headers and libraries that the NDK of android_kit.NDK_VERSION holds, each repository at that tag, and the kernel headers' originals, read for their licences alone.
. "$(dirname "$(readlink -f "$0")")/android.sh"; set -e
G=https://android.googlesource.com/platform; TAG=ndk-r$(sed -n "s/^NDK_VERSION *= *'\([^']*\)'.*/\1/p" "$TOP/retrorecomp/android_kit.py"); O=$RR_ANDROID/public; mkdir -p $O; L=clang-r530567e; A=aarch64-linux-android; I=/platform/sysroot/usr/include
get() { # folder, repository, branch or tag, its commit, what to take
  local d=$O/$1 r=$2 t=$3 c=$4; shift 4
  [ -d $d ] || git clone -q --depth 1 --filter=tree:0 --no-checkout -b $t $G/$r $d
  [ "$(git -C $d rev-parse HEAD)" = $c ] || { echo "$r: $t is not $c any more"; exit 1; }
  git -C $d sparse-checkout set --no-cone "$@"; git -C $d checkout -q; echo "$r $t $c"; }
get sysroot prebuilts/ndk $TAG 35fbbcd449f03cbb515538d0572d564e9984ef13 /platform/sysroot/NOTICE $I/ "!$I/arm-linux-androideabi/" "!$I/i686-linux-android/" "!$I/x86_64-linux-android/" "!$I/riscv64-linux-android/" /platform/sysroot/usr/lib/$A/$API/
get clang prebuilts/clang/host/linux-x86 $TAG bcc4cf4001bbf1b4a1c21a67d0bb6438d3a43d1e /$L/NOTICE /$L/android_libc++/ndk/aarch64/ /$L/include/c++/v1/ /$L/lib/clang/19/lib/linux/libclang_rt.builtins-aarch64-android.a /$L/lib/clang/19/lib/linux/aarch64/libunwind.a
get kernel external/kernel-headers android15-release 6e3b18d3c62356da79a9bb481c20445de2555a3a /original/uapi/linux/ /original/uapi/asm-generic/ /original/uapi/asm-arm64/ /NOTICE
echo KIT-SOURCES-OK
