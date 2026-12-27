# settings.sh: read by every script of arm64/ (bash, Linux side and Git Bash). Nothing of one computer or one phone is written here:
# put it in arm64/local.sh (git ignores it) as `export NAME=value` lines, or in the environment. arm64/README.md lists the names.
ARM64=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P); TOP=$(dirname "$ARM64"); BENCH=$ARM64/bench; PHONE=$ARM64/phone
[ -f "$ARM64/local.sh" ] && . "$ARM64/local.sh"
# The bench's Linux user (its programs never run as root) and its folder, outside the repository.
if [ -z "$RR_ARM64_WORK" ] && [ -z "$MSYSTEM" ]; then
  [ "$RR_ARM64_USER" ] || RR_ARM64_USER=$(getent passwd 1000 | cut -d: -f1)
  RR_ARM64_WORK=$(getent passwd "$RR_ARM64_USER" | cut -d: -f6)/arm64
fi
[ "$RR_ARM64_USER" ] || RR_ARM64_USER=$(basename "$(dirname "${RR_ARM64_WORK:-/arm64/x}")")
export RR_ARM64_USER RR_ARM64_WORK
B=$RR_ARM64_WORK
# The Python of the x86-64 tree (it needs Pillow); the ARM64 root has its own.
python_of() { if [ "$1" = arm ]; then echo python3; else echo "${RR_ARM64_PYTHON:-python3}"; fi; }
# What every conversion, build and run of the bench is given: the system's compiler, no window, no sound, scratch folders, few jobs.
quiet() {
  export HOME=$B/work-$1 RETRO_RECOMP_TOOLCHAIN=system RETRO_RECOMP_BUILD_JOBS=${JOBS:-3} SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy \
    RETRO_RECOMP_LIBRARY_DIR=$B/work-$1/library RETRO_RECOMP_DATA_DIR=$B/work-$1/data RETRO_RECOMP_STILL_ROUTE_OK=1 \
    PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1 LC_ALL=C.UTF-8
  mkdir -p "$HOME/logs" "$HOME/data" "$HOME/library" "$HOME/witness" "$HOME/out"
}
# The phone: what is prepared for it (a folder both Linux and Git Bash see), and the values prepare.sh puts in the scripts and the icon.
OUT=${RR_PHONE_OUT:-$TOP/.build/arm64-phone}
fill() {
  local one=${RR_PHONE_OTHER:-Un autre programme} display=${RR_PHONE_OTHER_DISPLAY:-no-other-display} folder=${RR_PHONE_OTHER_FOLDER:-/data/local/no-other}
  sed -e "s#@PACKAGE@#${RR_PHONE_PACKAGE:-com.retrorecomp.phone}#g; s#@SCREEN@#${RR_PHONE_SCREEN:-1280x720}#g; s#@SCALE@#${RR_PHONE_SCALE:-1.3}#g" \
    -e "s#@OTHER_DISPLAY@#$display#g; s#@OTHER_FOLDER@#$folder#g; s#@OTHER@#$one#g" "$1"
}
# The line of a program in programs.txt (authored) or programs.local.txt (yours): sets M (machine), L (scan level), F (frames, or -),
# X (more converter arguments, @roms/ being the bench's roms folder) and P (what the witness of a Sega 8-bit program plays).
program() {
  local line; line=$(cat "$BENCH/programs.txt" "$BENCH/programs.local.txt" 2>/dev/null | grep -E "^$1[[:space:]]" | head -1)
  [ "$line" ] || { echo "$1: in no programs file"; return 1; }
  IFS='|' read -r line X P <<< "$line"; read -r _ M L F <<< "$line"; X=${X//@roms/$B/roms}
}
