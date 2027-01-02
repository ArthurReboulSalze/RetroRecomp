package com.retrorecomp.app;

import android.content.Context;
import android.content.Intent;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.hardware.input.InputManager;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.SurfaceHolder;
import android.view.View;
import android.view.WindowManager;
import android.widget.RelativeLayout;
import java.io.File;
import org.libsdl.app.SDLActivity;
import org.libsdl.app.SDLSurface;

/** One game: SDL draws straight into this window, in a process of its own that ends with the game. The pad on the screen stands beside or under it while no real pad is there. */
public class Play extends SDLActivity implements InputManager.InputDeviceListener {
    static final String HANDHELDS = "LCD handhelds";        // the picture is the whole console, pressed where its buttons are drawn: no pad of ours
    private Pad pad;                                        // null there
    private String game;

    @Override protected String[] getLibraries() { return new String[] {"SDL2", "rrstart"}; }
    @Override protected String getMainFunction() { return "rr_start"; }
    @Override protected String[] getArguments() {
        String[] more = getIntent().getStringArrayExtra("args");                     // a trial's; this activity is not open to other apps
        String[] all = new String[1 + (more == null ? 0 : more.length)];
        all[0] = game;
        if (more != null) System.arraycopy(more, 0, all, 1, more.length);
        return all;
    }

    @Override protected void onCreate(Bundle state) {
        game = getIntent().getStringExtra("game");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        super.onCreate(state);
        if (mBrokenLibraries) return;
        File logs = new File(getFilesDir(), "logs");
        logs.mkdirs();
        nativeSetenv("RR_ANDROID_LOG", new File(logs, "last-game.log").getPath());
        nativeSetenv("HOME", getFilesDir().getPath());
        nativeSetenv("TMPDIR", getCacheDir().getPath());
        nativeSetenv("RR_ANDROID_REFRESH_HZ", String.valueOf(getWindowManager().getDefaultDisplay().getRefreshRate()));      // the game follows the screen from its first picture
        String console = new File(game).getParentFile().getName();
        if (console.equals(HANDHELDS)) { Open.alone(this, game, !(this instanceof Clear)); Open.plays(this, game); }
        for (String one : new String[] {"MSX", "MSX2", "MSX2+", "ZX Spectrum", "Amstrad CPC", HANDHELDS})      // a computer takes the mouse at a click, a handheld the fingers themselves: a finger is no mouse there
            if (one.equals(console)) nativeSetenv("SDL_TOUCH_MOUSE_EVENTS", "0");
        String[] set = getIntent().getStringArrayExtra("env");
        if (set != null) for (String one : set) { int at = one.indexOf('='); if (at > 0) nativeSetenv(one.substring(0, at), one.substring(at + 1)); }
        mSurface.setDefaultFocusHighlightEnabled(false);
        if (!console.equals(HANDHELDS)) {
            pad = new Pad(this, console);
            mLayout.addView(pad.thumb, new RelativeLayout.LayoutParams(pad.thumb.side, pad.thumb.side));      // under the pad, which takes the fingers
            mLayout.addView(pad, new RelativeLayout.LayoutParams(-1, -1));
        }
        mLayout.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> { if (r - l != or - ol || b - t != ob - ot) arrange(); });
        getSystemService(InputManager.class).registerInputDeviceListener(this, null);
        whole();
        mLayout.post(shine);
    }

    /** A look darkens the picture as a tube's mask does: the screen gives that light back while it is on, from what the phone's own setting is now. Nothing is written in the phone's settings. */
    private final Runnable shine = this::shine;
    private float shown = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
    private void shine() {
        long time = SystemClock.uptimeMillis();
        int kept = time < free ? 100 : light(), now = Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, 0);
        float wanted = kept <= 0 || kept >= 100 || now <= 0 ? WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE : Math.min(1f, now / 255f * 100 / kept);
        if (wanted != shown) {
            WindowManager.LayoutParams at = getWindow().getAttributes();
            at.screenBrightness = shown = wanted;
            getWindow().setAttributes(at);
        }
        boolean auto = shown >= 0 && Settings.System.getInt(getContentResolver(), Settings.System.SCREEN_BRIGHTNESS_MODE, 0) == Settings.System.SCREEN_BRIGHTNESS_MODE_AUTOMATIC;
        if (auto != watching) watch(auto);
        if (!auto || lux < 0) other = 0;
        else if (first < 0) first = lux;
        else if (Math.max(lux, first) + 5 < 2.5f * (Math.min(lux, first) + 5)) other = 0;
        else if (other == 0) other = time;
        else if (time - other > 2000) { free = time + 2500; other = 0; }
        mLayout.postDelayed(shine, 400);
    }
    /** The phone's automatic brightness stops while a window asks for its own: when the room's light has changed for good, it is let free for a moment and its new level taken. */
    private void watch(boolean on) {
        SensorManager sensors = getSystemService(SensorManager.class);
        Sensor sensor = sensors.getDefaultSensor(Sensor.TYPE_LIGHT);
        watching = on; first = lux = -1; other = 0;
        if (!on) sensors.unregisterListener(room); else if (sensor != null) sensors.registerListener(room, sensor, SensorManager.SENSOR_DELAY_NORMAL);
    }
    private boolean watching;
    private float lux = -1, first = -1;                     // the room's light now, and when the screen's level was taken
    private long other, free;                               // since when it is another; until when the phone chooses
    private final SensorEventListener room = new SensorEventListener() {
        @Override public void onSensorChanged(SensorEvent e) { lux = e.values[0]; }
        @Override public void onAccuracyChanged(Sensor s, int a) { }
    };
    private static native int light();                      // start.c

    /** Where the game's picture goes: the whole screen with a real pad, else the room the pad on the screen leaves. */
    private void arrange() {
        if (pad == null) return;
        mLayout.removeCallbacks(place);
        boolean real = realPad();
        long now = SystemClock.uptimeMillis();
        if (hadReal && !real) notBefore = now + 3500;      // SDL looks for pads every 3 s: ours comes once the one that left is forgotten, and is player 1's
        hadReal = real;
        mLayout.postDelayed(place, real ? 0 : Math.max(0, notBefore - now));
    }
    private boolean hadReal;
    private long notBefore;                                 // kept from one call to the next: a turned phone asks again meanwhile
    private final Runnable place = () -> {
        boolean own = !realPad();
        pad.show(own, mLayout.getWidth(), mLayout.getHeight());
        RelativeLayout.LayoutParams at = new RelativeLayout.LayoutParams(-1, -1);
        if (own) { at = new RelativeLayout.LayoutParams(pad.hole.width(), pad.hole.height()); at.leftMargin = pad.hole.left; at.topMargin = pad.hole.top; }
        mSurface.setLayoutParams(at);
    };

    private static boolean realPad() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d != null && !d.isVirtual() && isPad(d)) return true;
        }
        return false;
    }
    /** What SDL may take for a pad (build_app.sh asks this in its SDLControllerManager): something with a pad's buttons. A Xiaomi's fingerprint reader says it is a joystick,
     *  and was player 1 in the place of the pad on the screen (Redmi Note 8 Pro, « uinput-fpc », 27 December 2026). */
    public static boolean isPad(InputDevice d) {
        int s = d.getSources();
        if ((s & InputDevice.SOURCE_GAMEPAD) != InputDevice.SOURCE_GAMEPAD && (s & InputDevice.SOURCE_JOYSTICK) != InputDevice.SOURCE_JOYSTICK) return false;
        for (boolean has : d.hasKeys(KeyEvent.KEYCODE_BUTTON_A, KeyEvent.KEYCODE_BUTTON_1)) if (has) return true;
        return false;
    }
    @Override public void onInputDeviceAdded(int id) { arrange(); }
    @Override public void onInputDeviceRemoved(int id) { arrange(); }
    @Override public void onInputDeviceChanged(int id) { arrange(); }

    /** The phone's own Back opens and closes the game's menu, as Escape does on a computer. */
    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        if (!mBrokenLibraries && e.getKeyCode() == KeyEvent.KEYCODE_BACK && (e.getSource() & InputDevice.SOURCE_GAMEPAD) != InputDevice.SOURCE_GAMEPAD) {
            if (e.getAction() == KeyEvent.ACTION_DOWN && e.getRepeatCount() == 0) onNativeKeyDown(KeyEvent.KEYCODE_ESCAPE);
            if (e.getAction() == KeyEvent.ACTION_UP) onNativeKeyUp(KeyEvent.KEYCODE_ESCAPE);
            return true;
        }
        return super.dispatchKeyEvent(e);
    }

    /** The game is told the size of the whole screen: SDL gives it the size of the game's room, so it could not know a screen held upright (its own size of the picture there). */
    @Override protected SDLSurface createSDLSurface(Context context) {
        SDLSurface made = new SDLSurface(context) {
            @Override public void surfaceChanged(SurfaceHolder holder, int format, int w, int h) {
                super.surfaceChanged(holder, format, w, h);
                if (isFinishing()) return;
                Rect all = Bars.screen(getWindowManager());
                nativeSetScreenResolution(w, h, all.width(), all.height(), mDisplay.getRefreshRate());
                onNativeResize();
            }
        };
        surface(made);
        return made;
    }

    /** SDL asks for an orientation that fits its window: the phone's owner decides here. */
    @Override public void setOrientationBis(int w, int h, boolean resizable, String hint) { }
    @Override public void onWindowFocusChanged(boolean focus) { super.onWindowFocusChanged(focus); if (focus) whole(); }
    void whole() { Bars.set(getWindow(), false, false, false); }
    /** The surface SDL will draw into, before the phone makes it. */
    void surface(SDLSurface s) { }

    /** A game that must start again another way (the Neo Geo's « Arcade -> Home ») says how: the list does it once this process is gone. */
    @Override public void finish() {
        String again = System.getenv("RR_ANDROID_AGAIN");
        // "=": as it was started (rrhk_restart.inc)
        if (again != null) setResult(RESULT_OK, new Intent().putExtra("game", game).putExtra("args", again.equals("=") ? getIntent().getStringArrayExtra("args") : new String[] {again}));
        super.finish();
    }

    /** SDL waits here for the game to end (it writes its saves); a game leaves state behind, so its process goes with it. */
    @Override protected void onDestroy() {
        if (!mBrokenLibraries) { mLayout.removeCallbacks(shine); watch(false); }
        if (!mBrokenLibraries) getSystemService(InputManager.class).unregisterInputDeviceListener(this);
        super.onDestroy();
        System.exit(0);
    }
}
