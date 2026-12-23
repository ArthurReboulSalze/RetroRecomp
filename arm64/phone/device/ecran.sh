#!/system/bin/sh
# ecran.sh on|off: Retro-Recomp's display (:6), by the app Termux:X11
B=/data/local/retro-recomp; R=$B/racine
case "$1" in
on)
  export TMPDIR=$R/tmp HOME=$R/root XKB_CONFIG_ROOT=$R/usr/share/X11/xkb CLASSPATH=$(pm path com.termux.x11 | head -1 | cut -d: -f2)
  chmod 1777 $TMPDIR; rm -rf $TMPDIR/.X11-unix $TMPDIR/.X6-lock
  setsid /system/bin/app_process -Xnoimage-dex2oat / --nice-name=rr-x11 com.termux.x11.CmdEntryPoint :6 -ac -nolisten tcp > $B/x11.log 2>&1 < /dev/null &
  echo $! > $B/x11.pid ;;
off) [ -f $B/x11.pid ] && kill $(cat $B/x11.pid) 2>/dev/null; rm -f $B/x11.pid; am force-stop com.termux.x11 ;;
esac
