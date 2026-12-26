package com.retrorecomp.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import java.util.ArrayList;
import org.libsdl.app.SDLControllerManager;

/** The pad on the touch screen: the buttons of the game's console, drawn and laid out as arm64/phone/pad/manette.c does (its owner's mock-up of 23 December 2026). SDL is given it as one more
 *  Android pad, so a game sees an ordinary pad and nothing of the touch screen. */
final class Pad extends View {
    private static final int A = 1, B = 2, X = 4, Y = 8, L1 = 16, R1 = 32, BACK = 64, START = 128, HOME = 256, L2 = 512, R2 = 1024, UP = 2048, DOWN = 4096, LEFT = 8192, RIGHT = 16384;
    private static final int[][] KEYS = {{A, KeyEvent.KEYCODE_BUTTON_A}, {B, KeyEvent.KEYCODE_BUTTON_B}, {X, KeyEvent.KEYCODE_BUTTON_X}, {Y, KeyEvent.KEYCODE_BUTTON_Y},
        {L1, KeyEvent.KEYCODE_BUTTON_L1}, {R1, KeyEvent.KEYCODE_BUTTON_R1}, {BACK, KeyEvent.KEYCODE_BUTTON_SELECT}, {START, KeyEvent.KEYCODE_BUTTON_START}, {HOME, KeyEvent.KEYCODE_BUTTON_MODE},
        {UP, KeyEvent.KEYCODE_DPAD_UP}, {DOWN, KeyEvent.KEYCODE_DPAD_DOWN}, {LEFT, KeyEvent.KEYCODE_DPAD_LEFT}, {RIGHT, KeyEvent.KEYCODE_DPAD_RIGHT}};
    private static final int ID = 0x5252, CROSS = 0, ROUND = 1, PILL = 2, MENU = 3, TWO = 0, SIX = 1, DIAMOND = 2, FOUR = 3;
    private static final String NAME = "Retro-Recomp touch pad";      // rrhk_touch.inc knows it
    private static final int EDGE = 0x4DFFFFFF, WORD = 0x73FFFFFF, HELD = 0x40FFFFFF, SHADE = 0x59000000;      // light and see-through: seen when looked for, never in the way (its owner, 26 December 2026)

    /** What a console's games take from a pad (native/hostkit/adapters), with the words of the real one. */
    private static final class Console {
        final String folder; final float ratio; final int face; final Object[] keys, side; final int shoulders; final boolean stick;
        Console(String folder, float ratio, int face, Object[] keys, Object[] side, int shoulders, boolean stick) {
            this.folder = folder; this.ratio = ratio; this.face = face; this.keys = keys; this.side = side; this.shoulders = shoulders; this.stick = stick;
        }
    }
    private static Object[] of(Object... o) { return o; }
    private static final float TV = 4 / 3f;
    private static final Console[] CONSOLES = {
        new Console("Nintendo NES", TV, TWO, of("B", B, "A", A), of("SELECT", BACK, "START", START), 0, false),
        new Console("Master System", TV, TWO, of("A", A, "B", B), of(null, 0, "PAUSE", START), 0, false),
        new Console("Game Gear", TV, TWO, of("A", A, "B", B), of(null, 0, "START", START), 0, false),
        new Console("SG-1000", TV, TWO, of("A", A, "B", B), of(null, 0, "PAUSE", START), 0, false),
        new Console("ColecoVision", TV, TWO, of("A", A, "B", B), of(null, 0, "KEYPAD", Y), 0, false),
        new Console("Game Boy", 10 / 9f, TWO, of("B", A, "A", B), of("SELECT", BACK, "START", START), 0, false),
        new Console("Game Boy Color", 10 / 9f, TWO, of("B", A, "A", B), of("SELECT", BACK, "START", START), 0, false),
        new Console("Game Boy Advance", 3 / 2f, TWO, of("B", A, "A", B), of("SELECT", BACK, "START", START), 1, false),
        new Console("PC Engine", TV, TWO, of("II", A, "I", B), of("SELECT", BACK, "RUN", START), 0, false),
        new Console("PC Engine CD", TV, TWO, of("II", A, "I", B), of("SELECT", BACK, "RUN", START), 0, false),
        new Console("MSX", TV, TWO, of("A", A, "B", B), of("F1", BACK, "SPACE", START), 0, false),
        new Console("MSX2", TV, TWO, of("A", A, "B", B), of("F1", BACK, "SPACE", START), 0, false),
        new Console("MSX2+", TV, TWO, of("A", A, "B", B), of("F1", BACK, "SPACE", START), 0, false),
        new Console("ZX Spectrum", TV, TWO, of("A", A, "B", B), of("SPACE", BACK, "ENTER", START), 0, false),
        new Console("Amstrad CPC", TV, TWO, of("A", A, "B", B), of("RETURN", BACK, "SPACE", START), 0, false),
        new Console("Mega Drive", TV, SIX, of("A", A, "B", B, "C", X, "X", Y, "Y", L1, "Z", R1), of("MODE", BACK, "START", START), 0, false),
        new Console("Super Nintendo", TV, DIAMOND, of("Y", Y, "X", X, "B", B, "A", A), of("SELECT", BACK, "START", START), 1, false),
        new Console("PlayStation", TV, DIAMOND, of("\u25A1", X, "\u25B3", Y, "\u2715", A, "\u25CB", B), of("SELECT", BACK, "START", START), 2, false),
        new Console("Neo Geo", TV, FOUR, of("A", A, "B", B, "C", X, "D", Y), of("COIN", BACK, "START", START), 0, false),
        new Console("CPS-1", TV, SIX, of("4", Y, "5", L1, "6", R1, "1", A, "2", B, "3", X), of("COIN", BACK, "START", START), 0, false)};
    /** Any other machine: a plain pad, by the buttons' places. */
    private static final Console OTHER = new Console("", TV, DIAMOND, of("X", X, "Y", Y, "A", A, "B", B), of("SELECT", BACK, "START", START), 2, true);
    private static final float[][][] FACES = {{{-72, 20}, {72, -20}}, {{-100, 75}, {0, 45}, {100, 15}, {-100, -55}, {0, -85}, {100, -115}}, {{-94, 0}, {0, -94}, {0, 94}, {94, 0}},
        {{-66, 66}, {66, 40}, {-66, -66}, {66, -92}}};

    private static final class Part { int kind, out; float x, y, w, h, size; String text; }
    private final ArrayList<Part> parts = new ArrayList<>();
    private final Console console;
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), edge = new Paint(Paint.ANTI_ALIAS_FLAG), word = new Paint(Paint.ANTI_ALIAS_FLAG), sign = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final int[] cross = new int[10];            // the fingers that started on the cross stay the cross's
    private float unit = 1;
    private int held, stickX, stickY;
    private boolean shown;
    final Rect hole = new Rect();                       // the game's room

    Pad(Context context, String folder) {
        super(context);
        Console found = OTHER;
        for (Console c : CONSOLES) if (c.folder.equals(folder)) found = c;
        console = found;
        edge.setStyle(Paint.Style.STROKE); edge.setColor(EDGE);
        word.setColor(WORD); word.setTextAlign(Paint.Align.CENTER); word.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        sign.setColor(WORD);
        for (Paint p : new Paint[] {edge, word, sign}) p.setShadowLayer(4, 0, 0, SHADE);      // seen on a white picture too, nothing on a black one
        java.util.Arrays.fill(cross, -1);
        setVisibility(GONE);
    }

    void show(boolean on, int width, int height) {
        if (on) { layOut(width, height); invalidate(); }
        if (on == shown) return;
        shown = on;
        if (on) {
            int buttons = 0;                             // SDL's order (SDL_sysjoystick.c): A B X Y back guide start sticks shoulders arrows, then sticks and triggers by axis
            for (int b = 0; b < 15; ++b) buttons |= 1 << b;
            rested = false;
            SDLControllerManager.nativeAddJoystick(ID, NAME, "retro-recomp-touch-pad", 0, 0, false, buttons, 6, 0x3F, 0, 0);
        } else { press(0, 0, 0); removeCallbacks(later); told = toldX = toldY = 0; SDLControllerManager.nativeRemoveJoystick(ID); }
        setVisibility(on ? VISIBLE : GONE);
    }

    private void add(int kind, float x, float y, float w, float h, String text, int out, float size) {
        Part p = new Part(); p.kind = kind; p.x = x * unit; p.y = y * unit; p.w = w * unit; p.h = h * unit; p.text = text; p.out = out; p.size = size * unit; parts.add(p);
    }
    private void faces(float x, float y, float k) {
        float r = console.face == SIX ? 47 : 54;
        for (int i = 0; i < console.keys.length / 2; ++i)
            add(ROUND, x + FACES[console.face][i][0] * k, y + FACES[console.face][i][1] * k, r * k, r * k, (String) console.keys[2 * i], (Integer) console.keys[2 * i + 1], 40 * r / 54 * k);
    }
    private String side(int i) { return (String) console.side[2 * i]; }
    private int sideOut(int i) { return (Integer) console.side[2 * i + 1]; }

    private void layOut(int width, int height) {
        parts.clear();
        if (width > height) {                            // lying: the two bands beside the picture
            unit = height / 720f;
            float W = width / unit, w = Math.min(720 * console.ratio, W - 420), m = (W - w) / 2, cx = Math.min(160, m / 2 + 12), rx = W - cx - 4, k = Math.min(1, (m - 16) / 308), a = Math.min(136, m / 2 - 10);
            add(CROSS, console.ratio > 1.4f ? m / 2 : cx + 4, 400, a, a, null, 0, 0); faces(rx, 400, k);
            if (console.shoulders == 1) { add(PILL, cx - 44 * k, 58, 90 * k, 35, "L", L1, 27); add(PILL, rx - 38 * k, 58, 75 * k, 35, "R", R1, 27); }
            if (console.shoulders == 2) { add(PILL, cx - 74 * k, 58, 62 * k, 35, "L2", L2, 27); add(PILL, cx + 74 * k, 58, 62 * k, 35, "L1", L1, 27);
                add(PILL, rx - 70 * k, 58, 62 * k, 35, "R2", R2, 27); add(PILL, rx - 70 * k, 150, 62 * k, 35, "R1", R1, 27); }
            add(MENU, W - 52, 58, 38, 38, null, HOME, 0);
            if (side(0) != null) add(PILL, cx, 652, 85 * k, 30, side(0), sideOut(0), 27);
            add(PILL, rx, 652, 85 * k, 30, side(1), sideOut(1), 27);
            hole.set(0, 0, width, height);               // the whole screen: the picture stands in the middle, a wider one goes under the see-through buttons
        } else {                                         // standing: the picture on top, the pad under it
            unit = width / 720f;
            float H = height / unit, h = 720 / console.ratio, base = 400 + h / 2, from = Math.min(H / 4 + h / 2, H / 2), k = Math.min(1, (H - from) / (1600 - base)), big = Math.min(1, k + .1f);
            float pad = from + (1010 - base) * k, top = from + (745 - base) * k, low = from + (1330 - base) * k;
            add(CROSS, 172, pad, 146 * big, 146 * big, null, 0, 0); faces(544, pad, 1.06f * k);
            if (console.shoulders == 1) { add(PILL, 120, top, 95, 38 * k, "L", L1, 27); add(PILL, 600, top, 95, 38 * k, "R", R1, 27); }
            if (console.shoulders == 2) { add(PILL, 90, top, 65, 38 * k, "L2", L2, 27); add(PILL, 235, top, 65, 38 * k, "L1", L1, 27);
                add(PILL, 485, top, 65, 38 * k, "R1", R1, 27); add(PILL, 630, top, 65, 38 * k, "R2", R2, 27); }
            if (side(0) != null) add(PILL, 172, low, 95, 32 * k, side(0), sideOut(0), 27);
            add(PILL, 544, low, 95, 32 * k, side(1), sideOut(1), 27); add(MENU, 360, low, 38 * k, 38 * k, null, HOME, 0);
            hole.set(0, Math.round((from - h) * unit), width, Math.round(from * unit));
        }
        edge.setStrokeWidth(2.5f * unit);
        for (Part p : parts) if (p.kind == CROSS)            // the phone's own « back » swipe never starts on the cross
            setSystemGestureExclusionRects(java.util.Collections.singletonList(new Rect(0, Math.round(p.y - p.h), Math.round(p.x + p.w), Math.round(p.y + p.h))));
    }

    @Override protected void onDraw(Canvas canvas) {
        RectF box = new RectF();
        for (Part p : parts) {
            if (p.kind == CROSS) {
                float a = p.w, b = p.w / 3;
                path.reset(); path.moveTo(-b, -a); path.lineTo(b, -a); path.lineTo(b, -b); path.lineTo(a, -b); path.lineTo(a, b); path.lineTo(b, b); path.lineTo(b, a); path.lineTo(-b, a); path.lineTo(-b, b);
                path.lineTo(-a, b); path.lineTo(-a, -b); path.lineTo(-b, -b); path.close();
                canvas.save(); canvas.translate(p.x, p.y);
                int[] arm = {UP, RIGHT, DOWN, LEFT};
                for (int i = 0; i < 4; ++i) {            // each arm, turned: lit under a finger, then its arrow
                    canvas.save(); canvas.rotate(90 * i);
                    if ((held & arm[i]) != 0 || lit(arm[i])) { fill.setColor(HELD); canvas.drawRect(-b, -a, b, -b, fill); }
                    Path tip = new Path(); tip.moveTo(0, -a * .84f); tip.lineTo(a * .15f, -a * .57f); tip.lineTo(-a * .15f, -a * .57f); tip.close(); canvas.drawPath(tip, sign);
                    canvas.restore();
                }
                canvas.drawPath(path, edge); canvas.restore(); continue;
            }
            float r = Math.min(p.w, p.h); box.set(p.x - p.w, p.y - p.h, p.x + p.w, p.y + p.h);
            if ((held & p.out) != 0) { fill.setColor(HELD); canvas.drawRoundRect(box, r, r, fill); }
            canvas.drawRoundRect(box, r, r, edge);
            if (p.kind == MENU) { float s = p.w / 38; for (int i = -1; i < 2; ++i) canvas.drawRect(p.x - 17 * s, p.y + (12 * i - 2.5f) * s, p.x + 17 * s, p.y + (12 * i + 2.5f) * s, sign); }
            else {
                word.setTextSize(p.size * 1.25f); float most = 1.7f * p.w, wide = word.measureText(p.text);
                if (wide > most) word.setTextSize(word.getTextSize() * most / wide);
                canvas.drawText(p.text, p.x, p.y - (word.ascent() + word.descent()) / 2 - word.descent() * .1f, word);
            }
        }
    }
    private boolean lit(int way) { return console.stick && (way == UP ? stickY < -9000 : way == DOWN ? stickY > 9000 : way == LEFT ? stickX < -9000 : stickX > 9000); }

    private static float box(float x, float y, float w, float h) {
        float r = Math.min(w, h), dx = Math.abs(x) - w + r, dy = Math.abs(y) - h + r;
        return (float) Math.hypot(Math.max(dx, 0), Math.max(dy, 0)) + Math.min(Math.max(dx, dy), 0) - r;
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        int action = e.getActionMasked(), at = e.getActionIndex(), id = e.getPointerId(at);
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            boolean on = false;
            for (Part p : parts) {
                float x = e.getX(at) - p.x, y = e.getY(at) - p.y;
                if (p.kind == CROSS ? Math.hypot(x, y) < p.w * 1.3f : box(x, y, p.w, p.h) < 14 * unit) { on = true; if (p.kind == CROSS && id < 10) cross[id] = id; }
            }
            if (action == MotionEvent.ACTION_DOWN && !on) return false;     // beside every button: the game's picture, its menus take the finger
        }
        int now = 0, sx = 0, sy = 0;
        boolean gone = action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL;
        for (int i = 0; i < e.getPointerCount() && !gone; ++i) {
            if (action == MotionEvent.ACTION_POINTER_UP && i == at) continue;
            int finger = e.getPointerId(i); boolean own = finger < 10 && cross[finger] == finger;
            for (Part p : parts) {
                float x = e.getX(i) - p.x, y = e.getY(i) - p.y;
                if (p.kind == CROSS) {
                    float far = (float) Math.hypot(x, y);
                    if (!own || far < p.w * .18f) continue;
                    int[] way = {RIGHT, RIGHT | DOWN, DOWN, DOWN | LEFT, LEFT, LEFT | UP, UP, UP | RIGHT};       // eight directions, each as wide
                    if (console.stick) { float reach = Math.min(1, far / (p.w * .8f)); sx = (int) (32767 * reach * x / far); sy = (int) (32767 * reach * y / far); }
                    else now |= way[(Math.round((float) Math.atan2(y, x) * 4 / (float) Math.PI) + 8) & 7];
                } else if (!own && box(x, y, p.w, p.h) < 14 * unit) now |= p.out;       // a little around: between two buttons, both
            }
        }
        if (gone) java.util.Arrays.fill(cross, -1);
        else if (action == MotionEvent.ACTION_POINTER_UP && id < 10) cross[id] = -1;
        press(now, sx, sy);
        return true;
    }

    /** What SDL is told: a press lasts two pictures at least, or a game that reads its pad once a picture would miss a quick tap. */
    private static final long LEAST = 40;
    private final long[] since = new long[KEYS.length];
    private int told, toldX, toldY;
    private boolean rested;
    private final Runnable later = this::tell;
    private static native boolean opened(String name);   // start.c
    private void tell() {
        long now = SystemClock.uptimeMillis(), wait = 0;
        removeCallbacks(later);
        int turned = held ^ told;
        if (turned == 0 && stickX == toldX && stickY == toldY) return;
        if (!opened(NAME)) { postDelayed(later, 30); return; }      // the game is still starting: what is held then is told once it listens
        if (!rested) {                                               // SDL takes an axis' first value for its rest: the two triggers let go
            SDLControllerManager.onNativeJoy(ID, 4, -1); SDLControllerManager.onNativeJoy(ID, 5, -1); rested = true;
        }
        if (stickX != toldX) SDLControllerManager.onNativeJoy(ID, 0, stickX / 32767f);
        if (stickY != toldY) SDLControllerManager.onNativeJoy(ID, 1, stickY / 32767f);
        toldX = stickX; toldY = stickY;
        if ((turned & L2) != 0) SDLControllerManager.onNativeJoy(ID, 4, (held & L2) != 0 ? 1 : -1);
        if ((turned & R2) != 0) SDLControllerManager.onNativeJoy(ID, 5, (held & R2) != 0 ? 1 : -1);
        told = told & ~(L2 | R2) | held & (L2 | R2);
        for (int i = 0; i < KEYS.length; ++i) {
            int key = KEYS[i][0];
            if (((held ^ told) & key) == 0) continue;
            if ((held & key) != 0) { SDLControllerManager.onNativePadDown(ID, KEYS[i][1]); since[i] = now; told |= key; }
            else if (now - since[i] < LEAST) wait = Math.max(wait, LEAST - now + since[i]);
            else { SDLControllerManager.onNativePadUp(ID, KEYS[i][1]); told &= ~key; }
        }
        if (wait > 0) postDelayed(later, wait);
    }

    private void press(int now, int x, int y) {
        boolean paint = now != held || x != stickX || y != stickY;
        held = now; stickX = x; stickY = y;
        tell();
        if (paint) invalidate();
    }
}
