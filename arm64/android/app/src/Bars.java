package com.retrorecomp.app;

import android.graphics.Insets;
import android.graphics.Rect;
import android.os.Build;
import android.view.DisplayCutout;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;

/** The phone's own bars around our screens. Android 11 brought another way to ask for the same things: this is the one place that knows both. */
@SuppressWarnings("deprecation")
final class Bars {
    private static final boolean NEW = Build.VERSION.SDK_INT >= 30;
    private Bars() { }

    /** What the bars, the camera and the keyboard cover. */
    static Insets edges(WindowInsets in) {
        if (NEW) return in.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
        DisplayCutout c = in.getDisplayCutout();
        Insets bars = in.getSystemWindowInsets();
        return c == null ? bars : Insets.max(bars, Insets.of(c.getSafeInsetLeft(), c.getSafeInsetTop(), c.getSafeInsetRight(), c.getSafeInsetBottom()));
    }
    static WindowInsets taken(WindowInsets in) { return NEW ? WindowInsets.CONSUMED : in.consumeSystemWindowInsets().consumeDisplayCutout(); }

    /** We draw under them, they have no colour of their own. `status`, `navigation`: seen, or back for a moment at a slide from the edge. `light`: dark signs, on a light theme. */
    static void set(Window w, boolean status, boolean navigation, boolean light) {
        View decor = w.getDecorView();
        decor.setForceDarkAllowed(false);                           // a phone in dark mode (Xiaomi's, Android 10) paints every app's white lines nearly black: our colours are our themes'
        w.setStatusBarColor(0); w.setNavigationBarColor(0); w.setNavigationBarContrastEnforced(false); w.setStatusBarContrastEnforced(false);
        if (!NEW) {
            decor.setSystemUiVisibility(View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | (status ? 0 : View.SYSTEM_UI_FLAG_FULLSCREEN) | (navigation ? 0 : View.SYSTEM_UI_FLAG_HIDE_NAVIGATION) | (light ? View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : 0));
            return;
        }
        w.setDecorFitsSystemWindows(false);
        WindowInsetsController c = decor.getWindowInsetsController();
        if (c == null) return;
        c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
        if (status) c.show(WindowInsets.Type.statusBars()); else c.hide(WindowInsets.Type.statusBars());
        if (navigation) c.show(WindowInsets.Type.navigationBars()); else c.hide(WindowInsets.Type.navigationBars());
        int dark = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
        c.setSystemBarsAppearance(light ? dark : 0, dark);
    }

    /** The whole screen, bars included. */
    static Rect screen(WindowManager m) {
        if (NEW) return m.getCurrentWindowMetrics().getBounds();
        android.graphics.Point p = new android.graphics.Point();
        m.getDefaultDisplay().getRealSize(p);
        return new Rect(0, 0, p.x, p.y);
    }
}
