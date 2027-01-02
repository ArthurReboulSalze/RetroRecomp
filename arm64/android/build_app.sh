#!/bin/bash
# build_app.sh (Git Bash or Linux): the Android app, without the games: SDL's Java classes, ours (app/src), SDL2 and the starter (build_start.sh). Same programs and names as
# arm64/phone/build_app.sh (RR_ANDROID_TOOLS, RR_ANDROID_JAR, RR_APK_KEY, RR_PILLOW_PYTHON), and
#   RR_ANDROID_CLASSES  a jar of Android's own classes to compile against (an SDK's android.jar, or a phone's framework.jar)
#   RR_ANDROID_ICONS    the machines' icons (the converter's datas/BoxArt/MachineIcons); without it a game without a cover shows the cartridge
#   RR_ANDROID_BETA     which beta of the converter's version this is (1)
#   RR_ANDROID_PACKAGE  another name for the phone: a trial app stands beside the player's, with files of its own
#   RR_ANDROID_LIBS     the folder build_start.sh filled (lib/arm64-v8a and java), seen from here      RR_ANDROID_DEBUG=true: a trial build that can be looked into, its games started from a cable
. "$(dirname "$(readlink -f "$0")")/android.sh"; set -e
PY=${RR_PILLOW_PYTHON:-python3}; J=${RR_ANDROID_TOOLS:?}; X=$J/aapt2; [ -f "$X" ] || X=$J/aapt2.exe; L=${RR_ANDROID_LIBS:?}; C=${RR_ANDROID_CLASSES:?}; W=$TOP/.build/arm64-android/app
# Its version: the converter's, and which beta of it. The number Android compares grows with both (1.20.0-beta.2: 1200002), so an update is never taken for an older app.
VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$TOP/retrorecomp/__init__.py"); BETA=${RR_ANDROID_BETA:-1}
CODE=${RR_ANDROID_CODE:-$(echo "$VERSION" | awk -F. -v b="$BETA" '{print $1 * 1000000 + $2 * 10000 + $3 * 100 + b}')}; VERSION=$VERSION-beta.$BETA
rm -rf "$W"; mkdir -p "$W"/{src,classes,dex,res/mipmap-anydpi-v26,res/mipmap-xxxhdpi,res/values,res/xml,res/layout,lib/arm64-v8a,R}
cp "$ARM64"/android/app/src/*.java "$W/src/"; cp -r "$L/java" "$W/sdl"; cp "$L"/lib/arm64-v8a/*.so "$W/lib/arm64-v8a/"; cp "$TOP/assets/Retro-Recomp-icon-256.png" "$W/icon.png"; cp "$PHONE/app/Sign.java" "$W/"
MORE=(); [ -z "${RR_ANDROID_PACKAGE:-}" ] || MORE=(--rename-manifest-package "$RR_ANDROID_PACKAGE")
sed -e "s/@CODE@/$CODE/; s/@VERSION@/$VERSION/; s/@LABEL@/${RR_ANDROID_LABEL:-Retro-Recomp Beta}/; s/@API@/$API/; s/@DEBUG@/${RR_ANDROID_DEBUG:-false}/g" "$ARM64/android/app/AndroidManifest.xml" > "$W/AndroidManifest.xml"; cd "$W"
$PY -I -c "
from PIL import Image
i=Image.open('icon.png').convert('RGBA').resize((272,272),Image.LANCZOS)
f=Image.new('RGBA',(432,432),(0,0,0,0)); f.paste(i,(80,80),i); f.save('res/mipmap-xxxhdpi/front.png')"
echo '<?xml version="1.0" encoding="utf-8"?><adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/black"/><foreground android:drawable="@mipmap/front"/></adaptive-icon>' > res/mipmap-anydpi-v26/icon.xml
cat > res/values/values.xml <<'V'
<?xml version="1.0" encoding="utf-8"?><resources><color name="black">#000000</color>
<style name="App" parent="@android:style/Theme.DeviceDefault.NoActionBar"><item name="android:windowBackground">@color/black</item><item name="android:isLightTheme">false</item><item name="android:forceDarkAllowed">false</item><item name="android:windowLayoutInDisplayCutoutMode">shortEdges</item></style>
<style name="Clear" parent="@style/App"><item name="android:windowIsTranslucent">true</item><item name="android:windowBackground">@android:color/transparent</item><item name="android:backgroundDimEnabled">false</item></style></resources>
V
# A console on the home screen (Consoles.java). It is put there from a game's own panel alone: the phone's list of widgets does not offer one with no game in it.
for one in console:180:110 console_tall:110:180; do IFS=: read -r name wide high <<< "$one"
  echo '<?xml version="1.0" encoding="utf-8"?><appwidget-provider xmlns:android="http://schemas.android.com/apk/res/android" android:minWidth="'$wide'dp" android:minHeight="'$high'dp" android:minResizeWidth="60dp" android:minResizeHeight="60dp" android:resizeMode="horizontal|vertical" android:widgetCategory="home_screen" android:widgetFeatures="hide_from_picker" android:updatePeriodMillis="0" android:initialLayout="@layout/console" android:previewImage="@mipmap/icon"/>' > res/xml/$name.xml
done
echo '<?xml version="1.0" encoding="utf-8"?><FrameLayout xmlns:android="http://schemas.android.com/apk/res/android" android:id="@android:id/background" android:clipToOutline="true" android:layout_width="match_parent" android:layout_height="match_parent"><ImageView android:id="@+id/console" android:layout_width="match_parent" android:layout_height="match_parent" android:scaleType="fitCenter"/></FrameLayout>' > res/layout/console.xml
# One change in SDL's own classes, marked there: what is a pad is ours to say (Play.isPad). The build stops when the line is not found.
$PY -I - "$W/sdl/org/libsdl/app/SDLControllerManager.java" <<'P'
import sys
path = sys.argv[1]; text = open(path, encoding='utf-8').read(); line = '        int sources = device.getSources();\n'
start = text.index('boolean isDeviceSDLJoystick('); at = text.index(line, start); assert at - start < 600
open(path, 'w', encoding='utf-8', newline='\n').write(text[:at] + '        if (device.isVirtual() || !com.retrorecomp.app.Play.isPad(device)) return false;     // Retro-Recomp: altered from SDL 2\n' + text[at:])
P
(cd "$TOP" && $PY -B "$ARM64/android/app/shared.py" "$W" "$RR_ANDROID_ICONS")
"$X" compile --dir res -o res.zip; "$X" link -o base.apk -I "${RR_ANDROID_JAR:?}" --manifest AndroidManifest.xml --java R "${MORE[@]}" res.zip
javac --release 11 -nowarn -encoding UTF-8 -cp "$C" -d classes $(find sdl src R -name '*.java') > javac.log 2>&1 || { cat javac.log; exit 1; }
java -cp "$J/r8.jar" com.android.tools.r8.D8 --release --min-api $API --classpath "$C" --output dex $(find classes -name '*.class') > d8.log 2>&1 || { cat d8.log; exit 1; }
$PY -I -c "
import zipfile,glob
z=zipfile.ZipFile('base.apk','a',zipfile.ZIP_DEFLATED,compresslevel=9); z.write('dex/classes.dex','classes.dex')
for f in sorted(glob.glob('lib/arm64-v8a/*.so')+glob.glob('assets/**/*.*',recursive=True)): z.write(f,f.replace(chr(92),'/'))"
java -cp "$J/apksig.jar" Sign.java "${RR_APK_KEY:?}" base.apk ../retro-recomp.apk 2> sign.log || { cat sign.log; exit 1; }
"$X" dump badging ../retro-recomp.apk | grep -E "^package|application:|launchable"; ls -la ../retro-recomp.apk
