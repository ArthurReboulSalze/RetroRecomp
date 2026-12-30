package com.retrorecomp.app;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.text.Layout;
import android.text.StaticLayout;
import android.text.TextPaint;
import android.text.TextUtils;
import android.util.LruCache;
import android.util.TypedValue;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.VelocityTracker;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.GridView;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.BooleanSupplier;

/** A shelf of covers: a finger slides it, two fingers make the covers bigger or smaller, a cross or a keyboard goes from one to the next (GridView's own). */
final class Wall extends GridView {
    private static final float SLOT = 114, GAP = 14;                 // dp: seven covers across a phone lying down, three upright
    private final BaseAdapter adapter;
    private final ScaleGestureDetector pinch;
    private List<Library.Game> games = new ArrayList<>();
    private float slot, grown = 1;
    private int coverHeight;
    private boolean two;
    private String held;                                             // the game to have in sight once the columns are known
    Runnable resized = () -> { };

    Wall(Context c, float wanted) {
        super(c);
        slot = wanted >= 60 && wanted <= 410 ? wanted : SLOT;
        setSelector(new ColorDrawable(0));
        setClipToPadding(false); setClipChildren(false);                 // the frame of the chosen cover goes a little beyond its place
        setStretchMode(NO_STRETCH);
        setScrollBarStyle(SCROLLBARS_OUTSIDE_OVERLAY);
        setHorizontalSpacing(px(GAP)); setVerticalSpacing(px(12));
        adapter = new BaseAdapter() {
            @Override public int getCount() { return games.size(); }
            @Override public Object getItem(int at) { return games.get(at); }
            @Override public long getItemId(int at) { return at; }
            @Override public View getView(int at, View old, ViewGroup parent) { Cell cell = old instanceof Cell ? (Cell)old : new Cell(getContext()); cell.show(games.get(at), coverHeight); return cell; }
        };
        setAdapter(adapter);
        pinch = new ScaleGestureDetector(c, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScaleBegin(ScaleGestureDetector d) { grown = 1; return true; }
            @Override public boolean onScale(ScaleGestureDetector d) {
                grown *= d.getScaleFactor();
                int now = getNumColumns(), to = grown > 1.25f ? now - 1 : grown < 0.8f ? now + 1 : now;
                if (to != now && fits(to)) { grown = 1; slot = (room() + px(GAP)) / (float)to / getResources().getDisplayMetrics().density - GAP; arrange(); resized.run(); }
                return true;
            }
        });
        pinch.setQuickScaleEnabled(false);
    }
    float slot() { return slot; }
    Library.Game game(int at) { return at >= 0 && at < games.size() ? games.get(at) : null; }
    int count() { return games.size(); }

    void show(List<Library.Game> shelf, boolean fromTheTop) {
        games = shelf;
        arrange();
        if (fromTheTop) setSelection(0);
    }
    /** Keeps this game in sight: another order, or the same shelf on a screen turned. */
    void stay(String key) { held = key; settle(); }
    private void settle() {
        if (held == null || room() <= 0) return;
        for (int i = 0; i < games.size(); ++i) if (games.get(i).key.equals(held)) { if (i != getSelectedItemPosition()) setSelection(i); break; }
        held = null;
    }
    /** The chosen game, or for a finger the first one in sight. */
    String inSight() { Library.Game g = game(getSelectedItemPosition()); if (g == null && getChildCount() > 0) g = game(getFirstVisiblePosition()); return g == null ? null : g.key; }
    private int px(float dp) { return Math.round(dp * getResources().getDisplayMetrics().density); }
    private int room() { return getWidth() - getPaddingLeft() - getPaddingRight(); }
    private boolean fits(int columns) { float w = (room() + px(GAP)) / (float)Math.max(1, columns) - px(GAP); return columns >= 2 && w >= px(70) && w <= px(400); }

    private void arrange() {
        if (room() <= 0) return;
        int columns = Math.max(2, Math.round((room() + px(GAP)) / (float)px(slot + GAP)));
        int width = (room() - (columns - 1) * px(GAP)) / columns;
        // the slot has the shape of this shelf's covers: the one in the middle of them all, within the bounds of the PC's wall
        float[] shapes = new float[games.size()];
        int n = 0;
        for (Library.Game g : games) if (g.shape > 0) shapes[n++] = g.shape;
        Arrays.sort(shapes, 0, n);
        float shape = n == 0 ? 0.72f : Math.max(0.62f, Math.min(1.45f, shapes[n / 2]));
        coverHeight = Math.round(width / shape);
        setNumColumns(columns);
        setColumnWidth(width);
        adapter.notifyDataSetChanged();
        settle();
    }
    private int arranged;
    @Override protected void onLayout(boolean changed, int l, int t, int r, int b) { super.onLayout(changed, l, t, r, b); if (room() != arranged) { arranged = room(); post(this::arrange); } }

    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        pinch.onTouchEvent(e);
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN) two = false;
        if (e.getPointerCount() > 1 && !two) {                          // the slide or the press that began with one finger is no more
            two = true;
            MotionEvent stop = MotionEvent.obtain(e);
            stop.setAction(MotionEvent.ACTION_CANCEL);
            super.dispatchTouchEvent(stop);
            stop.recycle();
        }
        return two || super.dispatchTouchEvent(e);
    }

    /** One game: its cover standing on the shelf, its star, its title. */
    private static final class Cell extends View {
        private final Paint cover = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG), plain = new Paint(Paint.ANTI_ALIAS_FLAG), ring = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final TextPaint words = new TextPaint(Paint.ANTI_ALIAS_FLAG);
        private final RectF at = new RectF();
        private final Matrix fit = new Matrix();
        private final Drawable star;
        private volatile Library.Game game;
        private String shown = "";
        private Bitmap picture, drawn;
        private boolean asked;
        private StaticLayout title;
        private int shelf;
        private final float dp = getResources().getDisplayMetrics().density;

        Cell(Context c) {
            super(c);
            words.setTypeface(Shared.font);
            words.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 12, getResources().getDisplayMetrics()));
            ring.setStyle(Paint.Style.STROKE); ring.setStrokeWidth(3 * dp); ring.setColor(Shared.gold);
            star = c.getDrawable(R.drawable.i_star).mutate(); star.setTint(0xFFD4A737);
        }
        void show(Library.Game g, int height) {
            if (game != g) { game = g; picture = null; asked = false; }
            if (!g.title.equals(shown)) { shown = g.title; title = null; }
            setContentDescription(g.favorite ? g.title + ", " + Shared.say("favorites") : g.title);
            if (shelf != height) { shelf = height; title = null; requestLayout(); }
            invalidate();
        }
        @Override protected void onMeasure(int w, int h) { setMeasuredDimension(MeasureSpec.getSize(w), shelf + Math.round(2 * words.getFontSpacing() + 9 * dp)); }
        @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) { title = null; if (w > oldW) asked = false; }
        @Override protected void drawableStateChanged() { super.drawableStateChanged(); invalidate(); }
        @Override public void dispatchSetSelected(boolean selected) { super.dispatchSetSelected(selected); invalidate(); }

        @Override protected void onDraw(Canvas canvas) {
            if (game == null) return;
            if (!asked) {
                asked = true;
                Library.Game mine = game;
                Bitmap here = Pictures.of(getContext(), mine, getWidth(), () -> game == mine, found -> { if (game == mine) { picture = found; invalidate(); } });
                if (here != null) picture = here;
            }
            boolean art = game.shape > 0;
            float w = getWidth(), h = shelf, shape = art ? game.shape : 1, room = art ? 1 : 0.72f;
            float wide = Math.min(w * room, h * room * shape), high = wide / shape;
            at.set((w - wide) / 2, h - high, (w + wide) / 2, h);
            int alpha = isPressed() ? 170 : 255;
            if (picture != null) {
                if (drawn != picture) { drawn = picture; cover.setShader(new BitmapShader(picture, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP)); }
                fit.setRectToRect(new RectF(0, 0, picture.getWidth(), picture.getHeight()), at, Matrix.ScaleToFit.FILL);
                cover.getShader().setLocalMatrix(fit);
                cover.setAlpha(alpha);
                canvas.drawRoundRect(at, art ? 3 * dp : 0, art ? 3 * dp : 0, cover);
            } else if (art) { plain.setColor(Shared.panel); canvas.drawRoundRect(at, 3 * dp, 3 * dp, plain); }
            if (game.favorite) {
                float r = 11 * dp, x = at.right - 4 * dp - r, y = at.top + 4 * dp + r;
                plain.setColor(0xD0191919); canvas.drawCircle(x, y, r, plain);
                int s = Math.round(7 * dp); star.setBounds(Math.round(x) - s, Math.round(y) - s, Math.round(x) + s, Math.round(y) + s); star.draw(canvas);
            }
            if (isSelected()) { at.inset(-3.5f * dp, -3.5f * dp); canvas.drawRoundRect(at, 6 * dp, 6 * dp, ring); }
            if (title == null) title = StaticLayout.Builder.obtain(game.title, 0, game.title.length(), words, getWidth()).setAlignment(Layout.Alignment.ALIGN_CENTER)
                .setMaxLines(2).setEllipsize(TextUtils.TruncateAt.END).setIncludePad(false).build();
            words.setColor(isSelected() ? Shared.gold : Shared.text);
            canvas.save(); canvas.translate(0, shelf + 6 * dp); title.draw(canvas); canvas.restore();
        }
    }
}

/** The wall's place: a thumb that slides to the left or to the right brings the next machine or the one before (Arthur, 27 December 2026). Up and down stay the wall's, two fingers too. */
final class Shelves extends FrameLayout {
    interface Turn { void to(int by); }
    private final Turn turn;
    private final int slop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
    private final VelocityTracker speed = VelocityTracker.obtain();
    private float fromX, fromY;
    private boolean slides, refused;
    boolean fixed;                                                   // a search has no machine beside it

    Shelves(Context c, Turn turn) { super(c); this.turn = turn; }

    @Override public boolean onInterceptTouchEvent(MotionEvent e) { return follow(e); }
    @Override public boolean onTouchEvent(MotionEvent e) { follow(e); return true; }
    private boolean follow(MotionEvent e) {
        int what = e.getActionMasked();
        if (what == MotionEvent.ACTION_DOWN) { fromX = e.getX(); fromY = e.getY(); slides = false; refused = fixed; speed.clear(); }
        speed.addMovement(e);
        if (e.getPointerCount() > 1 && !slides) refused = true;
        float x = e.getX() - fromX, y = e.getY() - fromY;
        if (what == MotionEvent.ACTION_MOVE && !slides && !refused) {
            if (Math.abs(y) > slop && Math.abs(y) >= Math.abs(x)) refused = true;
            else if (Math.abs(x) > 1.5f * slop && Math.abs(x) > 1.7f * Math.abs(y)) slides = true;
        }
        if (!slides) return false;
        if (what == MotionEvent.ACTION_MOVE) for (int i = 0; i < getChildCount(); ++i) getChildAt(i).setTranslationX(x);
        if (what == MotionEvent.ACTION_UP || what == MotionEvent.ACTION_CANCEL) {
            slides = false;
            speed.computeCurrentVelocity(1000);
            float dp = getResources().getDisplayMetrics().density, fast = speed.getXVelocity();
            boolean goes = what == MotionEvent.ACTION_UP && (Math.abs(x) > getWidth() / 4f || Math.abs(fast) > 400 * dp && fast * x > 0 && Math.abs(x) > 24 * dp);
            if (!goes) { for (int i = 0; i < getChildCount(); ++i) getChildAt(i).animate().translationX(0).setDuration(140); return true; }
            turn.to(x < 0 ? 1 : -1);
            for (int i = 0; i < getChildCount(); ++i) { View one = getChildAt(i); one.setTranslationX(x < 0 ? getWidth() + x : x - getWidth()); one.animate().translationX(0).setDuration(170); }      // the new shelf comes from where the thumb went
        }
        return true;
    }
}

/** The covers and the machines' icons, read one after the other away from the screen's thread, the last ones kept. */
final class Pictures {
    interface Found { void take(Bitmap picture); }
    private static final LruCache<String, Bitmap> kept = new LruCache<String, Bitmap>((int)Math.min(96 << 20, Runtime.getRuntime().maxMemory() / 4)) { @Override protected int sizeOf(String k, Bitmap b) { return b.getAllocationByteCount(); } };
    private static final ExecutorService reader = Executors.newSingleThreadExecutor(r -> { Thread t = new Thread(r, "covers"); t.setPriority(Thread.MIN_PRIORITY); return t; });
    private static final Handler screen = new Handler(Looper.getMainLooper());

    private Pictures() { }
    /** A machine's icon, as its games without a cover have it; the app's own for a machine it does not know. */
    static Bitmap icon(Context c, Shared.Machine m, Found then) { Library.Game g = new Library.Game(); g.machine = m; return of(c, g, 0, () -> true, then); }
    /** The game's cover, or else its machine's icon; null while it is read (`then` is told) or when there is none. Not read any more once it is not `wanted`: the covers that slid by do not keep the next ones waiting. */
    static Bitmap of(Context c, Library.Game g, int width, BooleanSupplier wanted, Found then) {
        String name = g.shape > 0 ? g.cover.getPath() + "?" + g.cover.lastModified() : g.machine != null && g.machine.icon ? "icons/" + g.machine.id + ".webp" : "icon";
        int size = g.shape > 0 ? Math.max(1, width / 64) * 64 : 0;
        Bitmap here = kept.get(name + "@" + size);
        if (here != null) return here;
        Context app = c.getApplicationContext();
        reader.execute(() -> {
            if (!wanted.getAsBoolean()) return;
            Bitmap read = kept.get(name + "@" + size);
            if (read == null) try {
                if (g.shape > 0) read = cover(g, size);
                if (read == null) try (InputStream in = app.getAssets().open(name.startsWith("icons/") ? name : "icon.webp")) { read = BitmapFactory.decodeStream(in); }
                if (read != null) kept.put(name + "@" + size, read);
            } catch (IOException | OutOfMemoryError e) { android.util.Log.w("Retro-Recomp", name, e); }
            Bitmap found = read;
            if (found != null) screen.post(() -> then.take(found));
        });
        return null;
    }
    private static Bitmap cover(Library.Game g, int width) {
        BitmapFactory.Options how = new BitmapFactory.Options();
        how.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(g.cover.getPath(), how);
        how.inJustDecodeBounds = false;
        how.inSampleSize = Math.max(1, how.outWidth / Math.max(1, width));
        return BitmapFactory.decodeFile(g.cover.getPath(), how);
    }
}
