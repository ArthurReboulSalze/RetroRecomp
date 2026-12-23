#!/bin/bash
# retro-recomp.sh: the converter's window, from its folder on the phone
cd ~/Retro-Recomp || exit 9
export RETRO_RECOMP_BUILD_JOBS=${JOBS:-6}
exec python3 -B RetroRecomp.py gui
