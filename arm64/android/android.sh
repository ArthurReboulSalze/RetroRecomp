# Shared by the scripts of arm64/android (sourced, on the PC's Linux): the NDK, where things are made, how many compilers at once.
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/../settings.sh"
AND=$ARM64/android; KIT=$TOP/assets/android; RR_ANDROID=${RR_ANDROID:-$B/android}; NDK=${RR_ANDROID_NDK:-$RR_ANDROID/ndk}; API=${RR_ANDROID_API:-29}; JOBS=${JOBS:-3}
NDK_ARGS=(-DCMAKE_TOOLCHAIN_FILE=$NDK/build/cmake/android.toolchain.cmake -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-$API -DANDROID_STL=c++_static -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON)
