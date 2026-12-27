#!/bin/bash
# retro-recomp.sh: the converter's window, from its folder on the phone
cd ~/Retro-Recomp || exit 9
export RETRO_RECOMP_BUILD_JOBS=${JOBS:-6}
# words and icons larger, for a screen held in the hand; the window may be as narrow as the phone held upright
export WINIT_X11_SCALE_FACTOR=@SCALE@ RETRO_RECOMP_TURNING_SCREEN=1
exec python3 -B RetroRecomp.py gui
