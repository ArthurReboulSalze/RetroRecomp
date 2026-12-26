package com.retrorecomp.app;

import android.hardware.input.InputManager;
import android.os.Bundle;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.widget.RelativeLayout;
import java.io.File;
import org.libsdl.app.SDLActivity;

/** One game: SDL draws straight into this window, in a process of its own that ends with the game. The pad on the screen stands beside or under it while no real pad is there. */
public class Play extends SDLActivity implements InputManager.InputDeviceListener {
    private Pad pad;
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
        String[] set = getIntent().getStringArrayExtra("env");
        if (set != null) for (String one : set) { int at = one.indexOf('='); if (at > 0) nativeSetenv(one.substring(0, at), one.substring(at + 1)); }
        mSurface.setDefaultFocusHighlightEnabled(false);
        pad = new Pad(this, new File(game).getParentFile().getName());
        mLayout.addView(pad, new RelativeLayout.LayoutParams(-1, -1));
        mLayout.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> { if (r - l != or - ol || b - t != ob - ot) arrange(); });
        getSystemService(InputManager.class).registerInputDeviceListener(this, null);
        whole();
    }

    /** Where the game's picture goes: the whole screen with a real pad, else the room the pad on the screen leaves. */
    private void arrange() {
        mLayout.post(() -> {
            boolean own = !realPad();
            pad.show(own, mLayout.getWidth(), mLayout.getHeight());
            RelativeLayout.LayoutParams at = new RelativeLayout.LayoutParams(-1, -1);
            if (own) { at = new RelativeLayout.LayoutParams(pad.hole.width(), pad.hole.height()); at.leftMargin = pad.hole.left; at.topMargin = pad.hole.top; }
            mSurface.setLayoutParams(at);
        });
    }

    private static boolean realPad() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d != null && !d.isVirtual() && (d.getSources() & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD && d.hasKeys(KeyEvent.KEYCODE_BUTTON_A)[0]) return true;
        }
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

    /** SDL asks for an orientation that fits its window: the phone's owner decides here. */
    @Override public void setOrientationBis(int w, int h, boolean resizable, String hint) { }
    @Override public void onWindowFocusChanged(boolean focus) { super.onWindowFocusChanged(focus); if (focus) whole(); }
    private void whole() { hideBars(getWindow().getDecorView()); getWindow().setDecorFitsSystemWindows(false); }
    static void hideBars(View v) {
        WindowInsetsController c = v.getWindowInsetsController();
        if (c == null) return;
        c.hide(WindowInsets.Type.systemBars());
        c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
    }

    /** SDL waits here for the game to end (it writes its saves); a game leaves state behind, so its process goes with it. */
    @Override protected void onDestroy() {
        if (!mBrokenLibraries) getSystemService(InputManager.class).unregisterInputDeviceListener(this);
        super.onDestroy();
        System.exit(0);
    }
}
