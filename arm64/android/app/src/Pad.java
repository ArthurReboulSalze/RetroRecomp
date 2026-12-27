package com.retrorecomp.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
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
import org.libsdl.app.SDLActivity;
import org.libsdl.app.SDLControllerManager;
import static com.retrorecomp.app.Console.*;

/** The pad on the touch screen, in the shapes of the console's own (Console.java), and a computer's keyboard. SDL is given the pad as one more Android pad, so a game sees an ordinary pad
 *  and nothing of the touch screen; the keys go to the machine as a key given to a button of a pad does (native/hostkit/shell/rrhk_padkeys.inc). */
final class Pad extends View {
    private static final int[][] CODES = {{A, KeyEvent.KEYCODE_BUTTON_A}, {B, KeyEvent.KEYCODE_BUTTON_B}, {Console.X, KeyEvent.KEYCODE_BUTTON_X}, {Console.Y, KeyEvent.KEYCODE_BUTTON_Y},
        {L1, KeyEvent.KEYCODE_BUTTON_L1}, {R1, KeyEvent.KEYCODE_BUTTON_R1}, {BACK, KeyEvent.KEYCODE_BUTTON_SELECT}, {START, KeyEvent.KEYCODE_BUTTON_START}, {HOME, KeyEvent.KEYCODE_BUTTON_MODE},
        {UP, KeyEvent.KEYCODE_DPAD_UP}, {DOWN, KeyEvent.KEYCODE_DPAD_DOWN}, {LEFT, KeyEvent.KEYCODE_DPAD_LEFT}, {RIGHT, KeyEvent.KEYCODE_DPAD_RIGHT}};
    private static final int ID = 0x5252;
    private static final String NAME = "Retro-Recomp touch pad";      // rrhk_touch.inc knows it
    /** Light and see-through: seen when looked for, never in the way (its owner, 26 December 2026); the keys lighter still, a menu's two buttons a little stronger. */
    private static final int EDGE = 0x66FFFFFF, WORD = 0x8CFFFFFF, HELD = 0x59FFFFFF, SHADE = 0x59000000, UNDER = 0x40000000, KEY_EDGE = 0x45FFFFFF, KEY_WORD = 0x7AFFFFFF, KEY_FILL = 0x12FFFFFF,
        MENU_EDGE = 0x85FFFFFF, MENU_WORD = 0xCCFFFFFF, FAINT = 0x45FFFFFF;
    /** The kinds of a part, after Console's of a button. */
    private static final int CROSS = 20, MENU = 21, BOARD = 22, KEY = 23, LAND = 24;

    private static final class Part { int kind, out; float x, y, w, h, angle, size; String word, small; int edge = EDGE, ink = WORD; Key key; }
    private final ArrayList<Part> parts = new ArrayList<>();
    private final Console console;
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG), edge = new Paint(Paint.ANTI_ALIAS_FLAG), word = new Paint(Paint.ANTI_ALIAS_FLAG), sign = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF box = new RectF();
    private final Part[] own = new Part[10];            // a finger that came down on the cross or on a key stays its own
    private float unit = 1;
    private int width, height, held, stickX, stickY;
    private boolean pad, board;                         // the pad is there (no real one is); the keyboard is out
    private int ways;                                   // start.c: the directions chosen, 0 the cross, 1 the floating stick, 2 none: a gun game
    private int state, laid = -1;                       // start.c: 0 the game plays, 1 one of its menus reads the pad, 2 a menu waits for a button to give to an action
    final Rect hole = new Rect();                       // the game's room
    final Thumb thumb;

    Pad(Context context, String folder) {
        super(context);
        thumb = new Thumb(context);
        console = Console.of(folder);
        edge.setStyle(Paint.Style.STROKE); edge.setStrokeJoin(Paint.Join.ROUND);
        word.setTextAlign(Paint.Align.CENTER); word.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        word.setShadowLayer(4, 0, 0, SHADE);                 // seen on a white picture too, nothing on a black one
        if (!OLD) for (Paint p : new Paint[] {edge, sign}) p.setShadowLayer(4, 0, 0, SHADE);
        setVisibility(GONE);
    }
    /** Android 10 draws a line that has a shadow far too dark, by the graphics chip as by the processor (seen on 10, right on 15): there the shadow is a wider dark line drawn first. */
    private static final boolean OLD = android.os.Build.VERSION.SDK_INT < 31;
    private static void line(Canvas canvas, Path path, RectF box, float r, Paint paint) {
        if (path != null) canvas.drawPath(path, paint); else canvas.drawRoundRect(box, r, r, paint);
    }
    private static void line(Canvas canvas, Path path, RectF box, float r, Paint paint, int color) {
        if (OLD) { float w = paint.getStrokeWidth(); paint.setStrokeWidth(w + 5); paint.setColor(UNDER); line(canvas, path, box, r, paint); paint.setStrokeWidth(w); }
        paint.setColor(color); line(canvas, path, box, r, paint);
    }
    private boolean keyboard() { return console.keysWhole != null; }

    /** on: no real pad is there. A computer keeps its keyboard's button beside a real pad. */
    void show(boolean on, int width, int height) {
        this.width = width; this.height = height;
        if (on != pad) {
            pad = on;
            if (on) {
                int buttons = 0;                         // SDL's order (SDL_sysjoystick.c): A B X Y back guide start sticks shoulders arrows, then sticks and triggers by axis
                for (int b = 0; b < 15; ++b) buttons |= 1 << b;
                rested = false;
                SDLControllerManager.nativeAddJoystick(ID, NAME, "retro-recomp-touch-pad", 0, 0, false, buttons, 6, 0x3F, 0, 0);
            } else { letGo(); removeCallbacks(later); told = toldX = toldY = 0; SDLControllerManager.nativeRemoveJoystick(ID); }
        }
        setVisibility(on || keyboard() ? VISIBLE : GONE);
        layOut();
        look();
    }
    private void letGo() { java.util.Arrays.fill(own, null); thumb.lift(); press(0, 0, 0); type(); }

    /** The game's menus are followed; what stands under a finger never changes. */
    private final Runnable again = this::look;
    private void look() {
        removeCallbacks(again);
        if (getVisibility() != VISIBLE) return;
        state = menu();
        if ((state != laid || ways() != ways) && held == 0 && thumb.finger < 0 && !typing()) layOut();
        postDelayed(again, 100);
    }

    private Part add(int kind, float x, float y, float w, float h, String text, int out, float size) {
        Part p = new Part(); p.kind = kind; p.x = x * unit; p.y = y * unit; p.w = w * unit; p.h = h * unit; p.word = text; p.out = out; p.size = size * unit; parts.add(p); return p;
    }
    private void put(Button b, float x, float y, float k) { add(b.kind, x + b.x * k, y + b.y * k, b.w * k, b.h * k, b.word, b.out, b.size * k).angle = b.angle; if (b.under != null) parts.get(parts.size() - 1).small = b.under; }
    /** The cross and the buttons, around the middles of the two thumbs' sides; in a menu, on every console, BACK on the left and OK on the right. */
    private void thumbs(float lx, float rx, float y, float k) {
        ways(lx, y, console.arms * k);
        if (laid != 1) { for (Button b : console.faces) put(b, rx, y, k); return; }
        for (Part p : new Part[] {add(ROUND, rx - 110 * k, y + 20 * k, 94 * k, 94 * k, "BACK", B, 46 * k), add(ROUND, rx + 108 * k, y - 20 * k, 94 * k, 94 * k, "OK", A, 60 * k)}) { p.edge = MENU_EDGE; p.ink = MENU_WORD; }
    }
    /** The directions: the console's cross, or the stick, which waits for the thumb anywhere on the left of the screen. The menus keep the cross: a list is walked by short presses,
     *  and a finger must reach its rows. */
    private void ways(float x, float y, float arm) {
        if (ways == 2 && laid == 0) return;              // the finger that aims has the whole screen
        if (!thumb.floats) add(CROSS, x, y, arm, arm, null, 0, 0);
        else { thumb.rest(x * unit, y * unit); add(LAND, x, y, 0, 0, null, 0, 0); }
    }
    private void sides(float lx, float rx, float y, float k) { for (Button b : console.left) put(b, lx, y, k); for (Button b : console.right) put(b, rx, y, k); }

    /** Rows of keys: how = -1 from the left edge x, 1 up to the right edge x, 0 around x. */
    private void keys(Key[][] rows, float[] steps, float x, float y, float pitch, float high, int how) {
        float gap = pitch * .045f;
        for (int r = 0; r < rows.length; ++r) {
            float all = 0, step = steps == null ? 0 : steps[r] * pitch, h = rows[r][0].height * high;
            for (Key k : rows[r]) all += k.width * pitch;
            float at = how < 0 ? x + step : how > 0 ? x - all - step : x - all / 2;
            for (Key k : rows[r]) {
                float w = k.width * pitch;
                if (k.word != null) {
                    Part p = add(KEY, at + w / 2, y + h / 2, w / 2 - gap, h / 2 - gap, k.word, 0, high);
                    p.small = k.small; p.key = k; p.edge = KEY_EDGE; p.ink = KEY_WORD;
                }
                at += w;
            }
            y += h;
        }
    }
    private static float wide(Key[][] rows) { float most = 0; for (Key[] r : rows) { float w = 0; for (Key k : r) w += k.width; most = Math.max(most, w); } return most; }
    private static float high(Key[][] rows) { float all = 0; for (Key[] r : rows) all += r[0].height; return all; }

    private void layOut() {
        if (width <= 0 || height <= 0) return;
        parts.clear(); laid = state; ways = ways(); thumb.floats = ways == 1 && pad && laid == 0;
        boolean typing = board && laid == 0, lying = width > height;
        if (lying) {                                     // the two bands beside the picture
            unit = height / 1080f;
            float W = width / unit, w = Math.min(1080 * console.ratio, W - 630), m = (W - w) / 2, k = Math.min(1, (m - 20) / 440), lx = Math.min(246, m / 2 + 6), rx = W - lx;
            thumb.land.set(0, 0, width / 2f, height);
            hole.set(0, 0, width, height);               // the whole screen: the picture stands in the middle, a wider one goes under the see-through buttons
            if (keyboard() && laid == 0) add(BOARD, 78, 87, 57, 57, null, 0, 0);
            if (typing) {
                boolean both = console.keysLeft != null;
                float across = both ? wide(console.keysLeft) + wide(console.keysRight) + 1 : 0, rows = high(console.keysRight), p = both ? Math.min(530 / rows, (W - 28) / across) : 138, h = both ? Math.min(118, 530 / rows) : 138;
                if (both && rows < 5) p = Math.min(118, (W - 28) / across);
                if (pad) { if (both) thumbs(lx - 14, rx + 14, 330, .68f * k); else { ways(lx - 14, 520, 150 * k); for (Button b : console.faces) put(b, rx, 330, .8f * k); } }
                if (both) { keys(console.keysLeft, console.stepsLeft, 14, 1068 - rows * h, p, h, -1); thumb.land.bottom = (1068 - rows * h) * unit; }
                keys(console.keysRight, console.stepsRight, W - 14, 1068 - rows * h, p, h, 1);
            } else if (pad) {
                thumbs(lx, rx, 600, k); sides(lx, rx, 600, k);
                for (Button b : console.tops) { boolean two = console.tops.size() > 2; put(b, b.x < 0 ? lx : Math.min(rx - 34, W - 177 - 105 * k), two ? 80 + 110 * b.y : 100, 0, k); }
            }
            if (pad) add(MENU, W - 78, 87, 57, 57, null, HOME, 0);
        } else {                                         // standing: the picture on top, the pad under it, then the keys: nothing covers the game
            unit = width / 1080f;
            float H = height / unit, h = 1080 / console.upright(), from = Math.min(H / 4 + h / 2, H / 2), base = 600 + h / 2, k = Math.min(1, (H - from) / (2400 - base));
            if (pad) hole.set(0, Math.max(0, Math.round((from - h) * unit)), width, Math.round(from * unit)); else { hole.set(0, 0, width, height); from = H / 2 + h / 2; }
            thumb.land.set(0, from * unit, width / 2f, height);
            if (keyboard() && laid == 0) add(BOARD, 90, 70, 54, 54, null, 0, 0);
            if (typing) {
                float n = wide(console.keysWhole), rows = high(console.keysWhole), p = Math.min(1060 / n, 200), space = H - 70 - from, tall = Math.min(Math.min(165, p * 1.42f), (space - (pad ? 300 : 0)) / rows), top = H - 70 - rows * tall;
                if (pad) thumbs(222, 858, (from + top) / 2, Math.min(.86f, (top - from - 20) / 420));
                keys(console.keysWhole, console.stepsWhole, 540, top, p, tall, 0); thumb.land.bottom = top * unit;
            } else if (pad) {
                float y = from + (1515 - base) * k, top = from + (1118 - base) * k;
                thumbs(258, 816, y, Math.min(1.06f * k, 1.05f)); sides(258, 816, y, Math.min(1.06f * k, 1.05f));
                for (Button b : console.tops) { boolean two = console.tops.size() > 2; put(b, two ? (b.x < 0 ? 135 + 218 * b.y : 945 - 218 * b.y) : b.x < 0 ? 180 : 900, top, 0, Math.min(1, k)); }
            }
            if (pad && keyboard()) add(MENU, 990, 70, 54, 54, null, HOME, 0);
            else if (pad) add(MENU, 540, from + (1995 - base) * k, 57 * k, 57 * k, null, HOME, 0);
        }
        ArrayList<Rect> kept = new ArrayList<>();         // the phone's own « back » swipe never starts on the cross
        for (Part p : parts) if (p.kind == CROSS) kept.add(new Rect(0, Math.round(p.y - p.h), Math.round(p.x + p.w), Math.round(p.y + p.h))); else if (p.kind == LAND) kept.add(new Rect(0, Math.round(thumb.land.top), Math.round(thumb.land.right), Math.round(thumb.land.bottom)));
        setSystemGestureExclusionRects(kept);
        thumb.setVisibility(thumb.floats && getVisibility() == VISIBLE ? VISIBLE : INVISIBLE);
        invalidate();
    }
    private void put(Button b, float x, float y, int unused, float k) { add(b.kind, x, y, b.w * k, b.h * k, b.word, b.out, b.size * k); }

    private void round(Canvas canvas, float x, float y, float w, float h, float r, int lit, int line) {
        box.set(x - w, y - h, x + w, y + h);
        if (lit != 0) { fill.setColor(lit); canvas.drawRoundRect(box, r, r, fill); }
        line(canvas, null, box, r, edge, line);
    }
    private void text(Canvas canvas, String t, float x, float y, float size, float most, int ink) {
        if (t == null) return;
        word.setColor(ink); word.setTextSize(size);
        float wide = word.measureText(t);
        if (wide > most) word.setTextSize(size * most / wide);
        canvas.drawText(t, x, y + word.getTextSize() * .355f, word);
    }
    private void arrow(Canvas canvas, float x, float y, float a, float angle, int ink) {
        canvas.save(); canvas.translate(x, y); canvas.rotate(angle);
        Path tip = new Path(); tip.moveTo(0, -a); tip.lineTo(a * .62f, a * .4f); tip.lineTo(-a * .62f, a * .4f); tip.close();
        sign.setColor(ink); canvas.drawPath(tip, sign); canvas.restore();
    }

    @Override protected void onDraw(Canvas canvas) {
        edge.setStrokeWidth(3.6f * unit);
        if (console.bands && laid != 1) for (Part p : parts) if (p.kind == ROUND && p.out == Console.X) {      // the Super Nintendo's two slanted bands: around X and Y, around A and B
            float k = p.w / 72, x = p.x, y = p.y + 141 * k;
            canvas.save(); canvas.translate(x, y); canvas.rotate(-45);
            for (int i = -1; i < 2; i += 2) round(canvas, 0, 100 * k * i, 205 * k, 86 * k, 86 * k, 0, FAINT);
            canvas.restore();
        }
        for (Part p : parts) draw(canvas, p);
    }
    private void draw(Canvas canvas, Part p) {
        boolean lit = p.key != null ? keyHeld(p.key.scan) : p.kind == BOARD ? board : (held & p.out) != 0;
        int light = lit ? HELD : 0;
        float x = p.x, y = p.y, w = p.w, h = p.h;
        switch (p.kind) {
            case CROSS: cross(canvas, p); return;
            case LAND: return;                           // drawn by itself
            case MENU: {
                round(canvas, x, y, w, h, h, light, p.edge); sign.setColor(p.ink); float s = w / 57;
                for (int i = -1; i < 2; ++i) canvas.drawRect(x - 25 * s, y + (18 * i - 3.7f) * s, x + 25 * s, y + (18 * i + 3.7f) * s, sign);
                return;
            }
            case BOARD: {
                round(canvas, x, y, w, h, h, light, p.edge); int ink = lit ? MENU_WORD : p.ink; float s = w / 57;
                round(canvas, x, y, 31 * s, 20 * s, 6 * s, 0, ink); sign.setColor(ink);
                for (int r = 0; r < 2; ++r) for (int c = 0; c < 5; ++c) { float a = x + (c * 9.7f - 22) * s, b = y + (r * 9.5f - 11) * s; canvas.drawRect(a, b, a + 5 * s, b + 5 * s, sign); }
                canvas.drawRect(x - 14 * s, y + 9 * s, x + 14 * s, y + 13.5f * s, sign);
                return;
            }
            case KEY: key(canvas, p, lit); return;
            case FRAMED: { float s = w / 80; round(canvas, x, y, 100 * s, 100 * s, 16 * s, 0, p.edge); round(canvas, x, y, w, h, w, light, p.edge); break; }
            case BAR: round(canvas, x, y, w, h, Math.min(w, h), light, p.edge); break;
            case SLOT: round(canvas, x, y, w, h, 14 * unit, light, p.edge); round(canvas, x, y, w * .71f, h * .45f, h * .45f, 0, p.edge); text(canvas, p.word, x, y - h - 22 * unit, p.size, 3 * w, p.ink); return;
            case THIN: round(canvas, x, y, w, h, h, light, p.edge); text(canvas, p.word, x, y - h - 26 * unit, p.size, 3 * w, p.ink); return;
            case ARROW: {
                Path tip = new Path(); tip.moveTo(x - w * .87f, y - h); tip.lineTo(x + w, y); tip.lineTo(x - w * .87f, y + h); tip.close();
                if (lit) { fill.setColor(HELD); canvas.drawPath(tip, fill); } line(canvas, tip, null, 0, edge, p.edge); text(canvas, p.word, x, y - h - 26 * unit, p.size, 3 * w, p.ink); return;
            }
            case LEANING:
                canvas.save(); canvas.translate(x, y); canvas.rotate(p.angle);
                round(canvas, 0, 0, w, h, h, light, p.edge); text(canvas, p.word, 0, h + 30 * unit, p.size, 3 * w, p.ink); canvas.restore(); return;
            case SIGN: {
                round(canvas, x, y, w, h, w, light, p.edge); float k = p.size; Path s = new Path();
                switch (p.out) {
                    case Console.X: s.addRect(x - k, y - k, x + k, y + k, Path.Direction.CW); break;
                    case Console.Y: s.moveTo(x, y - k * 1.15f); s.lineTo(x + k * 1.15f, y + k * .8f); s.lineTo(x - k * 1.15f, y + k * .8f); s.close(); break;
                    case A: s.moveTo(x - k, y - k); s.lineTo(x + k, y + k); s.moveTo(x + k, y - k); s.lineTo(x - k, y + k); break;
                    default: s.addCircle(x, y, k * 1.1f, Path.Direction.CW);
                }
                line(canvas, s, null, 0, edge, p.ink); return;
            }
            default: round(canvas, x, y, w, h, w, light, p.edge); text(canvas, p.small, x, y + h * 1.45f, h * .37f, 2 * w, p.ink);
        }
        canvas.save(); canvas.translate(x, y); canvas.rotate(p.angle); text(canvas, p.word, 0, 0, p.size, 1.6f * w, p.ink); canvas.restore();
    }
    private void key(Canvas canvas, Part p, boolean lit) {
        float x = p.x, y = p.y, w = p.w, h = p.h, most = 1.72f * w;
        edge.setStrokeWidth(2.6f * unit); round(canvas, x, y, w, h, Math.min(w, h) * (console.rubber ? .42f : .24f), lit ? HELD : KEY_FILL, p.edge); edge.setStrokeWidth(3.6f * unit);
        int way = p.word.equals("up") ? 0 : p.word.equals("right") ? 90 : p.word.equals("down") ? 180 : p.word.equals("left") ? 270 : -1, plus = p.word.length() > 1 ? p.word.indexOf('+') : -1;
        if (way >= 0) arrow(canvas, x, y, h * .36f, way, p.ink);
        else if (plus > 0) { text(canvas, p.word.substring(0, plus), x, y - h * .28f, h * .46f, most, p.ink); text(canvas, p.word.substring(plus + 1), x, y + h * .30f, h * .46f, most, p.ink); }
        else if (p.word.length() > 2) text(canvas, p.word, x, y, h * .50f, most, p.ink);
        else if (p.small == null) text(canvas, p.word, x, y, h * .84f, most, p.ink);
        else { text(canvas, p.word, x - w * .18f, y + h * .18f, h * .84f, most, p.ink); text(canvas, p.small, x + w * (p.small.length() > 1 ? .48f : .55f), y - h * .55f, h * (p.small.length() > 1 ? .32f : .48f), w * .86f, p.ink); }
    }
    private void cross(Canvas canvas, Part p) {
        float a = p.w, ring = a / 190;
        int style = console.cross;
        canvas.save(); canvas.translate(p.x, p.y);
        if (style == SQUARE) round(canvas, 0, 0, a * 1.06f, a * 1.06f, a * .3f, 0, p.edge);
        if (style == DISC || style == DISH) round(canvas, 0, 0, a * 1.12f, a * 1.12f, a * 1.12f, 0, p.edge);
        if (style == STICK) {                            // its head leans where the thumb goes
            float reach = a * .28f, x = console.analog ? stickX / 32767f : ((held & RIGHT) != 0 ? 1 : 0) - ((held & LEFT) != 0 ? 1 : 0), y = console.analog ? stickY / 32767f : ((held & DOWN) != 0 ? 1 : 0) - ((held & UP) != 0 ? 1 : 0);
            float far = Math.max(1, (float) Math.hypot(x, y)); x *= reach / far; y *= reach / far;
            round(canvas, 0, 0, a * 1.05f, a * 1.05f, a * 1.05f, 0, p.edge); round(canvas, x, y, a * .5f, a * .5f, a * .5f, x != 0 || y != 0 ? HELD : 0x14FFFFFF, p.edge); round(canvas, x, y, a * .32f, a * .32f, a * .32f, 0, FAINT);
        }
        float k = style == BARE || style == SPLIT ? a : a * .9f, b = k / 3;
        int[] arm = {UP, RIGHT, DOWN, LEFT};
        for (int i = 0; i < 4; ++i) {                    // each arm, turned: lit under a finger, then its arrow
            canvas.save(); canvas.rotate(90 * i);
            if (style != STICK) {
                Path one = new Path(); one.moveTo(-b, style == SPLIT ? -b * 1.25f : -b); one.lineTo(-b, -k); one.lineTo(b, -k); one.lineTo(b, style == SPLIT ? -b * 1.25f : -b);
                if (style == SPLIT) { one.lineTo(0, -b * .35f); one.close(); } else one.lineTo(b, -b);
                if ((held & arm[i]) != 0) { fill.setColor(HELD); canvas.drawPath(one, fill); }
                line(canvas, one, null, 0, edge, p.edge);
            }
            canvas.restore();
            double turn = Math.PI / 2 * i; float r = a * (style == STICK ? .82f : .70f);
            arrow(canvas, r * (float) Math.sin(turn), -r * (float) Math.cos(turn), 25 * ring, 90 * i, p.ink);
        }
        canvas.restore();
    }

    private static float box(float x, float y, float w, float h) {
        float r = Math.min(w, h), dx = Math.abs(x) - w + r, dy = Math.abs(y) - h + r;
        return (float) Math.hypot(Math.max(dx, 0), Math.max(dy, 0)) + Math.min(Math.max(dx, dy), 0) - r;
    }
    /** What a finger at x, y touches: a little around each button (between two, both), never less than a fingertip; a key by its own room, the keys stand side by side. */
    private boolean on(Part p, float x, float y) {
        x -= p.x; y -= p.y;
        if (p.kind == CROSS) return Math.hypot(x, y) < p.w * 1.3f;
        if (p.kind == LAND) return false;
        if (p.kind == KEY) return Math.abs(x) <= p.w + 7 * unit && Math.abs(y) <= p.h + 7 * unit;
        return box(x, y, Math.max(p.w, 34 * unit), Math.max(p.h, 34 * unit)) < 21 * unit;
    }

    private static final int[] WAY = {RIGHT, RIGHT | DOWN, DOWN, DOWN | LEFT, LEFT, LEFT | UP, UP, UP | RIGHT};       // eight directions, each as wide
    @Override public boolean onTouchEvent(MotionEvent e) {
        int action = e.getActionMasked(), at = e.getActionIndex(), id = e.getPointerId(at);
        if (action == MotionEvent.ACTION_DOWN) { java.util.Arrays.fill(own, null); thumb.lift(); }
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            look();                                      // a menu that opened just now
            Part found = null;
            for (Part p : parts) if (on(p, e.getX(at), e.getY(at)) && (found == null || found.kind == KEY)) found = p;      // where a pad's button and a key meet, the button
            if (found == null && id < own.length && thumb.floats && thumb.finger < 0 && thumb.land.contains(e.getX(at), e.getY(at)))
                for (Part p : parts) if (p.kind == LAND) { found = own[id] = p; thumb.down(id, e.getX(at), e.getY(at)); }
            if (action == MotionEvent.ACTION_DOWN && found == null) return false;     // beside every button: the game's picture, its menus take the finger
            if (id < own.length && found != null && (found.kind == CROSS || found.kind == KEY || found.kind == BOARD)) own[id] = found;
        }
        int now = 0, sx = 0, sy = 0;
        boolean gone = action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL;
        for (int i = 0; i < e.getPointerCount() && !gone; ++i) {
            if (action == MotionEvent.ACTION_POINTER_UP && i == at) continue;
            int finger = e.getPointerId(i);
            Part mine = finger < own.length ? own[finger] : null;
            if (mine == null) { for (Part p : parts) if (p.kind != CROSS && p.key == null && on(p, e.getX(i), e.getY(i))) now |= p.out; continue; }
            if (mine.kind == LAND) {
                float far = thumb.move(e.getX(i), e.getY(i));
                if (far == 0) continue;
                if (console.analog) { sx = (int) (32767 * thumb.x / thumb.reach); sy = (int) (32767 * thumb.y / thumb.reach); } else now |= WAY[thumb.way];
                continue;
            }
            if (mine.kind != CROSS) continue;
            float x = e.getX(i) - mine.x, y = e.getY(i) - mine.y, far = (float) Math.hypot(x, y);
            if (far < mine.w * .18f) continue;
            if (console.analog) { float reach = Math.min(1, far / (mine.w * .8f)); sx = (int) (32767 * reach * x / far); sy = (int) (32767 * reach * y / far); }
            else now |= WAY[(Math.round((float) Math.atan2(y, x) * 4 / (float) Math.PI) + 8) & 7];
        }
        boolean turn = false;
        if ((gone || action == MotionEvent.ACTION_POINTER_UP) && id < own.length) {
            turn = action != MotionEvent.ACTION_CANCEL && own[id] != null && own[id].kind == BOARD && on(own[id], e.getX(at), e.getY(at));
            own[id] = null;
            if (id == thumb.finger) thumb.lift();
        }
        if (gone) { java.util.Arrays.fill(own, null); thumb.lift(); }
        press(now, sx, sy); type();
        if (turn) { board = !board; letGo(); layOut(); }
        return true;
    }

    /** The keys the fingers hold, told to the machine: a press lasts four pictures at least (a computer looks at its keyboard fifty times a second, some of them twice before they believe it). */
    private static final long LEAST_KEY = 80;
    private final boolean[] keys = new boolean[256], keysTold = new boolean[256];
    private final long[] keysSince = new long[256];
    private final Runnable laterKeys = this::type;
    private boolean keyHeld(int scan) { return keys[scan]; }
    private boolean typing() { for (Part p : own) if (p != null && p.kind == KEY) return true; return false; }
    private void type() {
        long now = SystemClock.uptimeMillis(), wait = 0;
        boolean paint = false;
        removeCallbacks(laterKeys);
        for (int scan = 0; scan < keys.length; ++scan) {
            boolean down = false;
            for (Part p : own) down |= p != null && p.key != null && p.key.scan == scan;
            if (down != keys[scan]) { keys[scan] = down; paint = true; }
            if (down == keysTold[scan]) continue;
            if (!down && now - keysSince[scan] < LEAST_KEY) { wait = Math.max(wait, LEAST_KEY - now + keysSince[scan]); continue; }
            keysTold[scan] = down; keysSince[scan] = now;
            if (!console.typed) key(scan, down);
            else {                                       // SDL's numbers of 1 to 0 and of the two brackets, as Android has them
                int code = scan >= 47 ? KeyEvent.KEYCODE_LEFT_BRACKET + scan - 47 : scan == 39 ? KeyEvent.KEYCODE_0 : KeyEvent.KEYCODE_1 + scan - 30;
                if (down) SDLActivity.onNativeKeyDown(code); else SDLActivity.onNativeKeyUp(code);
            }
        }
        if (wait > 0) postDelayed(laterKeys, wait);
        if (paint) invalidate();
    }

    /** What SDL is told: a press lasts two pictures at least, or a game that reads its pad once a picture would miss a quick tap. */
    private static final long LEAST = 40;
    private final long[] since = new long[CODES.length];
    private int told, toldX, toldY;
    private boolean rested;
    private final Runnable later = this::tell;
    private static native boolean opened(String name);   // start.c
    private static native int menu();                   // start.c
    private static native int ways();                   // start.c
    private static native void key(int scan, boolean down);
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
        for (int i = 0; i < CODES.length; ++i) {
            int key = CODES[i][0];
            if (((held ^ told) & key) == 0) continue;
            if ((held & key) != 0) { SDLControllerManager.onNativePadDown(ID, CODES[i][1]); since[i] = now; told |= key; }
            else if (now - since[i] < LEAST) wait = Math.max(wait, LEAST - now + since[i]);
            else { SDLControllerManager.onNativePadUp(ID, CODES[i][1]); told &= ~key; }
        }
        if (wait > 0) postDelayed(later, wait);
    }

    private void press(int now, int x, int y) {
        boolean paint = now != held || x != stickX || y != stickY;
        held = now; stickX = x; stickY = y;
        tell();
        if (paint) invalidate();
    }

    /** The stick that comes where the thumb lands and goes along with it (Arthur, 27 December 2026): its middle never stays further behind than its reach, so turning back is always short.
     *  A picture of its own, small: the rest of the pad is not drawn again at every movement. Lengths by the phone's own dots, a thumb is as large on every screen. */
    static final class Thumb extends View {
        private final float dp = getResources().getDisplayMetrics().density, reach = 23 * dp, dead = 5.4f * dp, head = 22 * dp;      // 3.7, 0.9 and 3.5 mm
        final int side = 2 * (int) Math.ceil(reach + head + 3 * dp);
        final RectF land = new RectF();                 // where the thumb may land
        boolean floats;                                 // it is there now: the player's choice, never in a menu
        int finger = -1, way = -1;                      // which finger holds it; the direction, in eighths of a turn from the right, -1 none
        float x, y;                                     // how far it is pushed
        private float restX, restY, midX, midY;
        private final Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG), dots = new Paint(Paint.ANTI_ALIAS_FLAG), body = new Paint(Paint.ANTI_ALIAS_FLAG);

        Thumb(Context context) {
            super(context);
            for (Paint p : new Paint[] {ring, dots}) { p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(1.37f * dp); if (!OLD) p.setShadowLayer(4, 0, 0, SHADE); }
            ring.setColor(EDGE); dots.setColor(FAINT); dots.setPathEffect(new DashPathEffect(new float[] {5 * dp, 5 * dp}, 0)); body.setColor(HELD);
            setVisibility(INVISIBLE);                   // never GONE: it keeps the size it was given at the start
        }
        void rest(float x, float y) { restX = x; restY = y; if (finger < 0) place(x, y); }
        void down(int id, float atX, float atY) { finger = id; way = -1; x = y = 0; place(atX, atY); invalidate(); }
        void lift() { if (finger < 0) return; finger = way = -1; x = y = 0; place(restX, restY); invalidate(); }
        private void place(float atX, float atY) { midX = atX; midY = atY; setTranslationX(atX - side / 2f); setTranslationY(atY - side / 2f); }

        /** The thumb is there now: how far the stick is pushed, 0 in its middle. A direction begins at `dead` and holds until a little nearer, and gives way to the next one a little
         *  after the half: a thumb that trembles there presses nothing twice. */
        float move(float atX, float atY) {
            float dx = atX - midX, dy = atY - midY, far = (float) Math.hypot(dx, dy);
            if (far > reach) { dx *= reach / far; dy *= reach / far; far = reach; place(atX - dx, atY - dy); }
            if (dx != x || dy != y) { x = dx; y = dy; invalidate(); }
            if (far < (way < 0 ? dead : .7f * dead)) { way = -1; return 0; }
            double turn = Math.atan2(dy, dx) * 4 / Math.PI;
            if (way < 0 || Math.abs(Math.IEEEremainder(turn - way, 8)) > .62) way = ((int) Math.round(turn) + 8) & 7;
            return far;
        }
        @Override protected void onDraw(Canvas canvas) {
            float c = side / 2f;
            canvas.drawCircle(c, c, reach + head, finger < 0 ? dots : ring);
            if (finger >= 0) { canvas.drawCircle(c + x, c + y, head, body); canvas.drawCircle(c + x, c + y, head, ring); }
        }
    }
}
