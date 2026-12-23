#!/bin/bash
# convertit.sh <name> <rom>: a real conversion on the phone, without picture or sound, in trial folders
W=$HOME/essai-conv; mkdir -p $W/out/$1 $W/data $W/library; cd ~/Retro-Recomp || exit 9
export RETRO_RECOMP_BUILD_JOBS=${JOBS:-6} RETRO_RECOMP_LIBRARY_DIR=$W/library RETRO_RECOMP_DATA_DIR=$W/data RETRO_RECOMP_STILL_ROUTE_OK=1 PYTHONUTF8=1 LC_ALL=C.UTF-8 SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy
s=$(date +%s); python3 -B RetroRecomp.py batch "$2" --output $W/out/$1 --scan-level standard --no-online-cover --no-shared-base --passes 3 > $W/$1.log 2>&1
echo "conversion $1 code $? en $(( $(date +%s)-s )) s"; tail -n 25 $W/$1.log | cut -c1-300; find $W/out/$1 -type f -size +1M | xargs -r ls -la
