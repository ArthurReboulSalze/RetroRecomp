package com.retrorecomp.app;

import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.os.Bundle;
import org.libsdl.app.SDLSurface;

/** An LCD handheld over what the phone was showing: the window is clear, the game draws its console alone and leaves the rest at nothing (native/gamewatch_player). An ordinary page of the app:
 *  no right to draw over the others, and what is behind waits. */
public final class Clear extends Play {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (mBrokenLibraries) return;
        nativeSetenv("RR_ANDROID_CLEAR", "1");
        nativeSetenv("SDL_VIDEO_EGL_ALLOW_TRANSPARENCY", "1");       // SDL tells the phone that a game's surface is opaque, unless asked
        Rect from = getIntent().getSourceBounds();                   // where the sign that opened it stands, on the whole screen, which the surface covers
        if (from != null) nativeSetenv("RR_ANDROID_AT", from.left + "," + from.top + "," + from.right + "," + from.bottom);
    }
    /** Its page leaves the list of the last ones used with it: the sign on the home screen opens another. */
    @Override public void finish() {
        Open.plays(this, "");                                       // a touch that comes while it closes opens a new one, and does not wait for this one to come forward
        finishAndRemoveTask();
    }
    @Override void surface(SDLSurface s) {
        s.setZOrderOnTop(true);
        s.getHolder().setFormat(PixelFormat.TRANSLUCENT);
    }
    /** The phone's bars stay: this is not a screen of its own. */
    @Override void whole() { Bars.set(getWindow(), true, true, false); }
}
