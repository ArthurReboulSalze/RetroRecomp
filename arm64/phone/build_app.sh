#!/bin/bash
# build_app.sh (Git Bash or Linux): the icon of the phone's home screen, a small Android app that starts the scripts as root through Magisk's su. No Android
# SDK: our own signatures of the few Android classes it uses (app/stubs), and three programs of Google's Maven repository, not in this one:
#   RR_ANDROID_TOOLS  folder with r8.jar, apksig.jar and aapt2 (com.android.tools:r8, com.android.tools.build:apksig and :aapt2)
#   RR_ANDROID_JAR    an android.jar, or a phone's framework-res.apk: the resources the icon is linked with
#   RR_APK_KEY        your own PKCS12 key (keytool -genkeypair -storetype PKCS12 ...), its password in RR_APK_KEY_PASSWORD
# Java 17 or later; RR_PILLOW_PYTHON: a Python with Pillow (python3).
. "$(dirname "$(readlink -f "$0")")/../settings.sh"; set -e
PY=${RR_PILLOW_PYTHON:-python3}; J=${RR_ANDROID_TOOLS:?}; X=$J/aapt2; [ -f "$X" ] || X=$J/aapt2.exe; W=$OUT/app; rm -rf "$W"; mkdir -p "$W"/{src,stubs,classes,dex,res/mipmap-anydpi-v26,res/mipmap-xxxhdpi,res/values,res/xml} "$OUT/device"
for f in "$PHONE"/app/src/*.java "$PHONE/app/AndroidManifest.xml"; do case $f in *.java) fill "$f" > "$W/src/${f##*/}";; *) fill "$f" > "$W/${f##*/}";; esac; done
cp "$TOP/assets/Retro-Recomp-icon-256.png" "$W/icon.png"; cp -r "$PHONE"/app/stubs/. "$W/stubs-src"; cp "$PHONE/app/Sign.java" "$W/"; cd "$W"
$PY -I -c "
from PIL import Image
i=Image.open('icon.png').convert('RGBA').resize((272,272),Image.LANCZOS)
f=Image.new('RGBA',(432,432),(0,0,0,0)); f.paste(i,(80,80),i); f.save('res/mipmap-xxxhdpi/devant.png')"
echo '<?xml version="1.0" encoding="utf-8"?><adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/noir"/><foreground android:drawable="@mipmap/devant"/></adaptive-icon>' > res/mipmap-anydpi-v26/icone.xml
echo '<?xml version="1.0" encoding="utf-8"?><resources><color name="noir">#000000</color><string name="ferme">Fermer</string></resources>' > res/values/couleurs.xml
fill /dev/stdin > res/xml/raccourcis.xml <<'S'
<?xml version="1.0" encoding="utf-8"?>
<shortcuts xmlns:android="http://schemas.android.com/apk/res/android">
  <shortcut android:shortcutId="ferme" android:enabled="true" android:icon="@mipmap/icone" android:shortcutShortLabel="@string/ferme">
    <intent android:action="@PACKAGE@.FERME" android:targetPackage="@PACKAGE@" android:targetClass="@PACKAGE@.Ouvre"/>
  </shortcut>
</shortcuts>
S
javac --release 11 -encoding UTF-8 -d stubs $(find stubs-src -name '*.java')
javac --release 11 -encoding UTF-8 -cp stubs -d classes src/*.java
java -cp "$J/r8.jar" com.android.tools.r8.D8 --release --min-api 26 --classpath stubs --output dex $(find classes -name '*.class')
"$X" compile --dir res -o res.zip; "$X" link -o base.apk -I "${RR_ANDROID_JAR:?}" --manifest AndroidManifest.xml res.zip
$PY -I -c "import zipfile; z=zipfile.ZipFile('base.apk','a',zipfile.ZIP_DEFLATED); z.write('dex/classes.dex','classes.dex')"
java -cp "$J/apksig.jar" Sign.java "${RR_APK_KEY:?}" base.apk "$OUT/device/icon.apk"
"$X" dump badging "$OUT/device/icon.apk" | grep -E "^package|application:|launchable"; sha256sum "$OUT/device/icon.apk"
