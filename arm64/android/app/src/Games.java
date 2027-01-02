package com.retrorecomp.app;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.ImageDecoder;
import android.graphics.Insets;
import android.graphics.Paint;
import android.net.Uri;
import android.os.Bundle;
import android.text.Editable;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.text.format.Formatter;
import android.text.style.ForegroundColorSpan;
import android.text.style.RelativeSizeSpan;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.AdapterView;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.temporal.ChronoUnit;
import java.util.ArrayList;
import java.util.List;
import java.util.TreeMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** The front-end of the PC, made for a finger: the machines in a strip, their covers under it. A tap plays, a long press opens the game's actions; a pad or a keyboard has the PC's buttons. */
public class Games extends Activity {
    private static final int GAME = 1, PICTURE = 2, COPY = 3, BACK = 4;
    static final int CONTRACT = 2;                                   // android_build.contract: the games this app can start. 2: an LCD handheld has the whole screen
    private static final ExecutorService behind = Executors.newSingleThreadExecutor();
    private Library library;
    private Saves saves;
    static boolean moving;                                           // the saves go out or come back: no game starts meanwhile
    private FrameLayout root;
    private LinearLayout strip, info, empty;
    private HorizontalScrollView slide;
    private FrameLayout bar;
    private Shelves middle;
    private Wall wall;
    private Sheet sheet;
    private Link link;                                               // there while games may come from the computer
    private FromPc page;
    private Flow flow;
    private ImageView sync;
    private int heard;
    private Runnable reopen;                                         // the panel on the screen, for a screen that is drawn again
    private EditText typed;
    private TextView none, noneText, infoTitle, infoText;
    private String shelf = "", before = "", pictureFor, worn = "";  // worn: the computer's colours, as they were last read
    private Insets edges = Insets.NONE;
    private boolean quick, xHeld, yHeld;                             // the list of the systems is on the screen; the two buttons that open it together, as on the PC
    private boolean pad, starting, launched, read;                // launched: a second tap before the game covers the wall starts nothing

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (!isTaskRoot() && (getIntent().getFlags() & Intent.FLAG_ACTIVITY_NEW_TASK) != 0) { finish(); return; }          // started a second time over a game: the game comes back instead
        Shared.load(this);
        library = new Library(getFilesDir());
        library.phoneName = Link.name(this);
        saves = new Saves(getFilesDir(), console -> { Shared.Machine m = Shared.machine(console); return m == null ? null : m.id; });
        File[] left = getCacheDir().listFiles((in, name) -> name.startsWith("saves-"));
        if (left != null && state == null) for (File one : left) one.delete();
        behind.execute(() -> { try { saves.mend(); } catch (IOException e) { android.util.Log.w("Retro-Recomp", "the saves of an app that was closed in the middle", e); } });
        try { library.app = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (PackageManager.NameNotFoundException e) { /* it is this app */ }
        dress();
        if (state != null) { pictureFor = state.getString("picture"); shelf = state.getString("shelf", ""); }
        build();
    }
    @Override protected void onSaveInstanceState(Bundle state) { super.onSaveInstanceState(state); state.putString("picture", pictureFor); state.putString("shelf", launched || !shelf.equals("all") ? shelf : ""); }
    @Override protected void onResume() { super.onResume(); launched = false; look(); }
    @Override public void onConfigurationChanged(android.content.res.Configuration now) { super.onConfigurationChanged(now); if (library.kept("language").isEmpty()) dress(); redraw(); }
    private void dress() { worn = library.kept("pc_theme"); Shared.choose(library.kept("language"), library.kept("theme"), worn); }
    /** The same screen in other colours, or turned: what was open on it is open again. */
    private void redraw() { Runnable panel = sheet == null ? null : reopen; boolean had = page != null; java.util.Set<String> ticked = had ? page.ticked() : null; build(); fill(false); if (panel != null) panel.run(); if (had) fromPc(ticked); }

    /** Reads the folder again, away from the screen: a game may have come or gone. */
    private void look() {
        behind.execute(() -> {
            List<Library.Game> found = library.scan();
            runOnUiThread(() -> { if (isDestroyed()) return; library.take(found); Consoles.again(this); boolean first = !read; read = true; fill(first); });
        });
    }

    // ---- the screen

    private int dp(float v) { return Sheet.dp(this, v); }
    private void build() {
        sheet = null;
        String asked = typed == null ? null : typed.getText().toString();
        root = new FrameLayout(this);
        root.setBackgroundColor(Shared.header);
        LinearLayout all = Sheet.column(this);
        bar = new FrameLayout(this);
        all.addView(bar, new LinearLayout.LayoutParams(-1, dp(48)));
        View line = new View(this); line.setBackgroundColor(Shared.line); all.addView(line, new LinearLayout.LayoutParams(-1, Math.max(1, dp(1))));
        middle = new Shelves(this, this::next);
        middle.setBackgroundColor(Shared.background);
        String inSight = wall == null ? null : wall.inSight();
        wall = new Wall(this, library.number("slot"));
        wall.stay(inSight);
        wall.resized = () -> library.keep("slot", String.valueOf(wall.slot()));
        wall.setOnItemClickListener((list, v, at, id) -> play(wall.game(at)));
        wall.setOnItemLongClickListener((list, v, at, id) -> { actions(wall.game(at)); return true; });
        wall.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> list, View v, int at, long id) { tell(); }
            @Override public void onNothingSelected(AdapterView<?> list) { tell(); }
        });
        middle.addView(wall, new FrameLayout.LayoutParams(-1, -1));
        empty = Sheet.column(this);
        empty.setGravity(Gravity.CENTER);
        ImageView cartridge = new ImageView(this);
        try (java.io.InputStream in = getAssets().open("icon.webp")) { cartridge.setImageBitmap(android.graphics.BitmapFactory.decodeStream(in)); } catch (IOException e) { /* the words are enough */ }
        empty.addView(cartridge, new LinearLayout.LayoutParams(dp(96), dp(96)));
        none = Sheet.words(this, "", 21, Shared.gold); none.setGravity(Gravity.CENTER); none.setPadding(dp(24), dp(16), dp(24), dp(6)); empty.addView(none);
        noneText = Sheet.words(this, "", 15, Shared.text); noneText.setGravity(Gravity.CENTER); noneText.setPadding(dp(32), 0, dp(32), dp(16)); empty.addView(noneText);
        middle.addView(empty, new FrameLayout.LayoutParams(-1, -1));
        all.addView(middle, new LinearLayout.LayoutParams(-1, 0, 1));
        all.addView(hints());
        page = null; flow = null;
        if (link != null && link.count() > 0) { flow = new Flow(this, link, this::heard, this::unlink); all.addView(flow, new LinearLayout.LayoutParams(-1, -2)); }
        root.addView(all, new FrameLayout.LayoutParams(-1, -1));
        root.setOnApplyWindowInsetsListener((v, in) -> { edges = Bars.edges(in); fit(); return Bars.taken(in); });
        root.setKeepScreenOn(link != null && link.going());
        setContentView(root);
        typed = null;
        if (asked == null) strip(); else search(asked);
        bars();
        fit();
        info.setVisibility(pad ? View.VISIBLE : View.GONE);
    }
    private void fit() {
        boolean buttons = info.getVisibility() == View.VISIBLE || flow != null;       // each part goes under the camera and the bars with its colour, not with its words
        bar.setPadding(edges.left, edges.top, edges.right, 0); bar.getLayoutParams().height = dp(48) + edges.top;
        info.setPadding(dp(20) + edges.left, 0, dp(20) + edges.right, edges.bottom); info.getLayoutParams().height = dp(50) + edges.bottom;
        empty.setPadding(edges.left, 0, edges.right, buttons ? 0 : edges.bottom);
        boolean upright = getResources().getConfiguration().screenWidthDp < 600;
        int side = dp(upright ? 16 : 20);
        wall.setPadding(side + edges.left, dp(14), side + edges.right, dp(12) + (buttons ? 0 : edges.bottom));
        root.requestLayout();
        if (sheet != null) sheet.clear(edges.top, edges.right, edges.bottom);
        if (page != null) page.clear(edges);
        if (flow != null) { flow.clear(edges); info.setPadding(dp(20) + edges.left, 0, dp(20) + edges.right, 0); info.getLayoutParams().height = dp(50); }
    }
    /** A phone lying down has little height: its bars leave it to the covers, and come back at a slide from the edge. */
    private void bars() { Bars.set(getWindow(), getResources().getConfiguration().screenHeightDp >= 480, true, Shared.light()); }
    @Override public void onWindowFocusChanged(boolean focus) { super.onWindowFocusChanged(focus); if (focus) bars(); }

    private ImageView tool(int icon, String what, Runnable act) {
        ImageView t = new ImageView(this);
        t.setImageResource(icon); t.setColorFilter(Shared.text); t.setScaleType(ImageView.ScaleType.CENTER);
        t.setContentDescription(what); t.setFocusable(true); t.setBackground(Sheet.states(this, 0, false)); t.setOnClickListener(v -> act.run());
        return t;
    }
    private void strip() {
        typed = null; middle.fixed = false;
        bar.removeAllViews();
        LinearLayout row = new LinearLayout(this);
        row.addView(tool(R.drawable.i_search, Shared.say("search"), () -> search("")), new LinearLayout.LayoutParams(dp(48), -1));
        strip = new LinearLayout(this);
        slide = new HorizontalScrollView(this);
        slide.setHorizontalScrollBarEnabled(false); slide.setHorizontalFadingEdgeEnabled(true); slide.setFadingEdgeLength(dp(28)); slide.setOverScrollMode(View.OVER_SCROLL_NEVER);
        slide.addView(strip, new FrameLayout.LayoutParams(-2, -1));
        row.addView(slide, new LinearLayout.LayoutParams(0, -1, 1));
        sync = tool(R.drawable.i_sync, Shared.say("pc_games"), () -> fromPc(null));
        row.addView(sync, new LinearLayout.LayoutParams(dp(48), -1));
        row.addView(tool(R.drawable.i_menu, Shared.say("menu"), this::menu), new LinearLayout.LayoutParams(dp(48), -1));
        bar.addView(row, new FrameLayout.LayoutParams(-1, -1));
    }

    /** One machine of the strip; the one shown is in gold, a bar under it. */
    private static final class Tab extends TextView {
        final String shelf;
        private final Paint line = new Paint();
        Tab(Activity a, String shelf) { super(a); this.shelf = shelf; line.setColor(Shared.gold); }
        @Override protected void onDraw(Canvas c) { super.onDraw(c); int side = Sheet.dp(getContext(), 11); if (isSelected()) c.drawRect(side, getHeight() - Sheet.dp(getContext(), 3), getWidth() - side, getHeight(), line); }
    }
    private void tab(String name, String to, int count) {
        Tab t = new Tab(this, to);
        boolean on = to.equals(shelf);
        SpannableStringBuilder text = new SpannableStringBuilder(name).append(" ").append(String.valueOf(count));
        int from = name.length();
        text.setSpan(new RelativeSizeSpan(0.75f), from, text.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        text.setSpan(new ForegroundColorSpan(Shared.muted), from, text.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        t.setText(text); t.setTypeface(Shared.font); t.setTextSize(on ? 16 : 14); t.setTextColor(on ? Shared.gold : Shared.muted);
        t.setGravity(Gravity.CENTER); t.setPadding(dp(11), 0, dp(11), 0); t.setFocusable(true); t.setSelected(on); t.setBackground(Sheet.states(this, 0, false));
        t.setContentDescription(name + ", " + Shared.say(count == 1 ? "game" : "games", "count", count));
        if (to.equals("favorites")) {
            android.graphics.drawable.Drawable star = getDrawable(R.drawable.i_star).mutate();
            star.setTint(Shared.gold); star.setBounds(0, 0, dp(14), dp(14));
            t.setCompoundDrawables(star, null, null, null); t.setCompoundDrawablePadding(dp(4));
        }
        if (on) {                                                    // the one shown opens the list of them all, and says so
            android.graphics.drawable.Drawable more = getDrawable(R.drawable.i_down).mutate();
            more.setTint(Shared.gold); more.setBounds(0, 0, dp(16), dp(16));
            t.setCompoundDrawables(t.getCompoundDrawables()[0], null, more, null); t.setCompoundDrawablePadding(dp(4));
            t.setContentDescription(t.getContentDescription() + ", " + Shared.say("systems"));
        }
        t.setOnClickListener(v -> { if (on) systems(); else go(to); });
        t.setOnLongClickListener(v -> { systems(); return true; });
        strip.addView(t, new LinearLayout.LayoutParams(-2, -1));
    }
    /** The shelves in the PC's order: favourites, all, the light-gun games, then each machine that has games. */
    private List<String> shelves() {
        TreeMap<Integer, String> machines = new TreeMap<>();
        int unknown = 1000;
        for (Library.Game g : library.games) if (!machines.containsValue(g.console)) machines.put(g.machine == null ? unknown++ : g.machine.order, g.console);
        List<String> out = new ArrayList<>();
        out.add("favorites"); out.add("all");
        if (!library.on("shoot").isEmpty()) out.add("shoot");
        out.addAll(machines.values());
        return out;
    }
    private String called(String to) {
        if (to.equals("favorites") || to.equals("all") || to.equals("shoot")) return Shared.say(to);
        Shared.Machine m = Shared.machine(to);
        return m == null ? to : Shared.label(m);
    }

    private void go(String to) {
        shelf = to;
        if (!to.equals("all") && !to.startsWith("?")) library.keep("shelf", to);              // as on the PC, the app never opens on all the machines nor on a search
        fill(true);
    }
    /** Shows the shelf again: another one, or what changed in it. */
    private void fill(boolean fromTheTop) {
        if (!read) return;
        List<String> all = shelves();
        if (typed == null && !all.contains(shelf)) {
            String kept = library.kept("shelf");
            shelf = all.contains(kept) && !library.on(kept).isEmpty() ? kept : all.get(all.size() - 1).equals("all") ? "all" : first(all);
            fromTheTop = true;
        }
        Library.Game was = wall.game(wall.getSelectedItemPosition());
        List<Library.Game> games = library.on(typed == null ? shelf : "?" + typed.getText());
        wall.show(games, fromTheTop);
        if (!fromTheTop && was != null) wall.stay(was.key);
        if (typed == null) {
            boolean held = strip.hasFocus();
            boolean spoken = false;
            for (int i = 0; i < strip.getChildCount(); ++i) spoken |= strip.getChildAt(i).isAccessibilityFocused();
            strip.removeAllViews();
            for (String to : all) tab(called(to), to, library.on(to).size());
            int at = all.indexOf(shelf);
            View on = strip.getChildAt(at);
            if (held) on.requestFocus();
            if (spoken) on.post(() -> on.performAccessibilityAction(AccessibilityNodeInfo.ACTION_ACCESSIBILITY_FOCUS, null));
            slide.post(() -> slide.smoothScrollTo(on.getLeft() + on.getWidth() / 2 - slide.getWidth() / 2, 0));
        }
        empty.setVisibility(games.isEmpty() ? View.VISIBLE : View.GONE);
        boolean nothing = library.games.isEmpty();
        empty.getChildAt(0).setVisibility(nothing ? View.VISIBLE : View.GONE);
        none.setText(nothing ? Shared.say("none") : "");
        none.setVisibility(nothing ? View.VISIBLE : View.GONE);
        noneText.setText(nothing ? Shared.say("none_text") : typed == null ? Shared.say("favorites_empty")
            : typed.getText().toString().trim().isEmpty() ? Shared.say("search_hint") : Shared.say("search_none", "query", typed.getText().toString().trim()));
        if (pad && sheet == null && page == null && typed == null && !strip.hasFocus()) choose();
        tell();
        if (nothing) shelf = "";                                      // the first games to come open on their machine
    }
    private String first(List<String> all) { for (String s : all) if (!s.equals("favorites") && !s.equals("all") && !s.equals("shoot")) return s; return "all"; }

    private void search(String text) {
        if (typed == null) before = shelf;
        middle.fixed = true;
        bar.removeAllViews();
        LinearLayout row = new LinearLayout(this);
        row.addView(tool(R.drawable.i_back, Shared.say("back"), this::leaveSearch), new LinearLayout.LayoutParams(dp(48), -1));
        typed = new EditText(this);
        Sheet.dress(typed);
        typed.setHint(Shared.say("search")); typed.setSingleLine(true); typed.setBackground(null); typed.setPadding(dp(8), 0, dp(8), 0);
        typed.setImeOptions(EditorInfo.IME_ACTION_SEARCH | EditorInfo.IME_FLAG_NO_EXTRACT_UI); typed.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        typed.setText(text); typed.setSelection(text.length());
        typed.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) { }
            @Override public void afterTextChanged(Editable s) { fill(true); }
        });
        typed.setOnEditorActionListener((v, action, e) -> { keyboard(false); if (wall.count() > 0) choose(); return true; });
        row.addView(typed, new LinearLayout.LayoutParams(0, -1, 1));
        row.addView(tool(R.drawable.i_close, Shared.say("close"), () -> { if (typed.length() > 0) typed.setText(""); else leaveSearch(); }), new LinearLayout.LayoutParams(dp(48), -1));
        bar.addView(row, new FrameLayout.LayoutParams(-1, -1));
        fill(true);
        if (sheet == null && text.isEmpty()) { typed.requestFocus(); typed.post(() -> keyboard(true)); }
    }
    private void leaveSearch() { keyboard(false); strip(); shelf = before; fill(true); }
    private void keyboard(boolean show) {
        InputMethodManager m = getSystemService(InputMethodManager.class);
        if (show && typed != null) m.showSoftInput(typed, 0); else m.hideSoftInputFromWindow(root.getWindowToken(), 0);
    }

    // ---- a pad or a keyboard: the chosen game and the buttons at the bottom, as on the PC

    private View hints() {
        info = new LinearLayout(this);
        info.setGravity(Gravity.CENTER_VERTICAL); info.setBackgroundColor(Shared.header);
        LinearLayout left = Sheet.column(this);
        infoTitle = Sheet.words(this, "", 14, Shared.text); infoText = Sheet.words(this, "", 12, Shared.muted);
        for (TextView t : new TextView[] {infoTitle, infoText}) { t.setSingleLine(true); t.setEllipsize(TextUtils.TruncateAt.END); left.addView(t); }
        info.addView(left, new LinearLayout.LayoutParams(0, -2, 1));
        if (getResources().getConfiguration().screenWidthDp >= 600) { hint("A", 0xFF3E8E4E, "play"); hint("B", 0xFFA33F3F, "back"); hint("X", 0xFF3B6EA5, "systems"); hint("Y", 0xFF8F7A24, "actions"); }
        info.setLayoutParams(new LinearLayout.LayoutParams(-1, dp(50)));
        return info;
    }
    private void hint(String button, int colour, String what) {
        TextView b = Sheet.words(this, button, 12, 0xFFFFFFFF);
        b.setGravity(Gravity.CENTER); b.setBackground(Sheet.plate(this, colour, 0, 12));
        LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(dp(24), dp(24)); at.leftMargin = dp(20); at.rightMargin = dp(8);
        info.addView(b, at); info.addView(Sheet.words(this, Shared.say(what), 14, Shared.text));
    }
    private void tell() {
        Library.Game g = wall.game(wall.getSelectedItemPosition());
        infoTitle.setText(g == null ? "" : g.title);
        infoText.setText(g == null ? "" : about(g, " · ", false) + " · " + Shared.say("sorted", "order", Shared.say(library.order())));
    }
    private String about(Library.Game g, String between, boolean size) {
        StringBuilder s = new StringBuilder(called(g.console));
        if (!g.year.isEmpty()) s.append(between).append(g.year);
        if (!g.developer.isEmpty()) s.append(between).append(g.developer);
        s.append(between);
        if (g.played <= 0) s.append(Shared.say("never"));
        else {
            long days = Math.max(0, ChronoUnit.DAYS.between(Instant.ofEpochMilli(g.played).atZone(ZoneId.systemDefault()).toLocalDate(), LocalDate.now()));
            s.append(days == 0 ? Shared.say("today") : days == 1 ? Shared.say("yesterday") : Shared.say("days", "days", days));
        }
        if (size) s.append(between).append(Formatter.formatShortFileSize(this, g.size));
        return s.toString();
    }
    private void pad(boolean now) {
        if (pad == now) return;
        pad = now;
        info.setVisibility(now ? View.VISIBLE : View.GONE);
        fit(); tell();
    }
    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        boolean done = super.dispatchTouchEvent(e);
        if (e.getActionMasked() == MotionEvent.ACTION_UP || e.getActionMasked() == MotionEvent.ACTION_CANCEL) pad(false);       // not under the finger: the wall would move, and a long press be a tap
        return done;
    }
    @Override public boolean dispatchKeyEvent(KeyEvent e) {
        int key = e.getKeyCode();
        boolean down = e.getAction() == KeyEvent.ACTION_DOWN, once = down && e.getRepeatCount() == 0, way = key >= KeyEvent.KEYCODE_DPAD_UP && key <= KeyEvent.KEYCODE_DPAD_CENTER;
        if (down && (way || KeyEvent.isGamepadButton(key))) {
            boolean came = !pad, unseen = wall.getSelectedItemPosition() < 0;
            pad(true);
            if (came && sheet == null && typed == null && !strip.hasFocus()) { choose(); if (unseen && key == KeyEvent.KEYCODE_BUTTON_A) return true; }          // it shows the chosen game first
        }
        if (key == KeyEvent.KEYCODE_BUTTON_X) xHeld = down;
        if (key == KeyEvent.KEYCODE_BUTTON_Y) yHeld = down;
        if (key == KeyEvent.KEYCODE_BUTTON_X && page == null && typed == null) {
            if (once && quick) sheet.close(); else if (once && (sheet == null || yHeld)) systems();
            return true;
        }
        if (key == KeyEvent.KEYCODE_BUTTON_Y && xHeld && quick) return true;           // X and Y together: the list stays
        if (sheet != null) {                                         // its rows alone; the button that opened it closes it
            if (key == KeyEvent.KEYCODE_BUTTON_Y || key == KeyEvent.KEYCODE_BUTTON_START || key == KeyEvent.KEYCODE_MENU) { if (once) sheet.close(); return true; }
            if (key == KeyEvent.KEYCODE_ESCAPE) { if (once) onBackPressed(); return true; }
            return super.dispatchKeyEvent(e);
        }
        if (page != null) {
            if (key == KeyEvent.KEYCODE_ESCAPE) { if (once) onBackPressed(); return true; }
            if (key == KeyEvent.KEYCODE_BUTTON_START || key == KeyEvent.KEYCODE_BUTTON_Y) { if (once) page.end(); return true; }
            return super.dispatchKeyEvent(e);
        }
        switch (key) {
            case KeyEvent.KEYCODE_BUTTON_Y: case KeyEvent.KEYCODE_BUTTON_START: case KeyEvent.KEYCODE_MENU:
                if (once) { Library.Game g = wall.hasFocus() ? wall.game(wall.getSelectedItemPosition()) : null; if (g == null) menu(); else actions(g); }
                return true;
            case KeyEvent.KEYCODE_BUTTON_L1: case KeyEvent.KEYCODE_PAGE_UP: if (down) next(-1); return true;
            case KeyEvent.KEYCODE_BUTTON_R1: case KeyEvent.KEYCODE_PAGE_DOWN: if (down) next(1); return true;
            case KeyEvent.KEYCODE_BUTTON_SELECT: case KeyEvent.KEYCODE_SEARCH: if (once && typed == null) search(""); return true;
            case KeyEvent.KEYCODE_ESCAPE: if (once) onBackPressed(); return true;
            default: return super.dispatchKeyEvent(e);
        }
    }
    /** The wall takes the pad, and shows the chosen cover: Android leaves its finger mode at a cross, not at the other buttons of a pad. */
    private void choose() { wall.requestFocusFromTouch(); if (wall.getSelectedItemPosition() < 0 && wall.count() > 0) wall.setSelection(0); }
    private void next(int by) {
        if (typed != null || !read) return;
        List<String> all = shelves();
        go(all.get(Math.floorMod(all.indexOf(shelf) + by, all.size())));
    }
    @Override public void onBackPressed() {
        if (sheet != null) sheet.close();
        else if (page != null) leavePage();
        else if (typed != null) leaveSearch();
        else moveTaskToBack(true);
    }

    // ---- the panels

    private void open(Sheet s, Runnable again) {
        if (sheet != null) { root.removeView(sheet); }
        sheet = s; reopen = again; quick = false;
        root.getChildAt(0).setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        ((LinearLayout)root.getChildAt(0)).setDescendantFocusability(LinearLayout.FOCUS_BLOCK_DESCENDANTS);
        root.getChildAt(0).clearFocus();                             // the keys go to the panel, not to the wall behind it
        s.clear(edges.top, edges.right, edges.bottom);
        s.open(root);
    }
    private void shut() {
        sheet = null; reopen = null; quick = false;
        root.getChildAt(0).setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        ((LinearLayout)root.getChildAt(0)).setDescendantFocusability(LinearLayout.FOCUS_AFTER_DESCENDANTS);
        keyboard(false);
        if (pad) choose();
    }
    /** The PC's list « Systems »: every entry of the strip in its order, the machines under their family, the one shown marked and in sight. */
    private void systems() {
        if (!read || typed != null || sheet != null && sheet.firm) return;
        List<String> all = shelves();
        java.util.Set<String> families = new java.util.HashSet<>();
        for (String to : all) { Shared.Machine m = Shared.machine(to); if (m != null) families.add(m.family); }
        Sheet s = new Sheet(this, false, null, Shared.say("systems"), null, this::shut);
        String last = "";
        for (String to : all) {
            Shared.Machine m = Shared.machine(to);
            boolean every = to.equals("favorites") || to.equals("all") || to.equals("shoot");
            String part = every ? "" : m == null ? "?" : m.family;
            if (!part.equals(last)) { if (m != null && families.size() > 1) s.part(Shared.say("family_" + part)); else s.rule(); last = part; }
            s.pick(m, to.equals("favorites") ? R.drawable.i_star : to.equals("all") ? R.drawable.i_all : to.equals("shoot") ? R.drawable.i_shoot : 0, called(to), library.on(to).size(), to.equals(shelf), () -> { s.close(); if (!to.equals(shelf)) go(to); });
        }
        open(s, this::systems);
        quick = true;
    }
    private void actions(Library.Game of) {
        if (of == null) return;
        Library.Game g = library.now(of);
        keyboard(false);
        Sheet s = new Sheet(this, false, g, g.title, about(g, "\n", true), this::shut);
        s.row(R.drawable.i_play, Shared.say("play"), null, true, () -> { s.close(); play(g); });
        if (g.console.equals(Play.HANDHELDS)) {
            s.row(R.drawable.i_over, Shared.say("over_home"), null, false, () -> { s.close(); if (may(g)) { speak(g.console); Open.home(this, g); } });
            if (Consoles.can(this)) s.row(R.drawable.i_put, Shared.say("to_home"), null, false, () -> { s.close(); speak(g.console); Consoles.pin(this, g); });
        }
        s.row(R.drawable.i_star, Shared.say(g.favorite ? "favorite_remove" : "favorite_add"), null, false, () -> { s.close(); library.favorite(g); fill(false); });
        TextView[] order = new TextView[1];
        order[0] = s.row(R.drawable.i_sort, Shared.say("sort"), Shared.say(library.order()), false, () -> { library.nextOrder(); order[0].setText(Shared.say(library.order())); fill(false); wall.stay(g.key); });
        s.row(R.drawable.i_pen, Shared.say("rename"), null, false, () -> rename(g, g.title));
        s.row(R.drawable.i_picture, Shared.say("cover"), null, false, () -> {
            s.close(); pictureFor = g.card.getPath();
            try { startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*"), PICTURE); } catch (android.content.ActivityNotFoundException e) { say("bad_picture"); }
        });
        s.rule();
        s.row(R.drawable.i_trash, Shared.say("delete"), null, false, () -> delete(g));
        open(s, () -> actions(g));
    }
    private void delete(Library.Game g) {
        Sheet q = new Sheet(this, true, null, Shared.say("delete_question", "title", g.title), Shared.say("delete_note"), this::shut);
        q.buttons(Shared.say("cancel"), Shared.say("delete_yes"), () -> { q.close(); if (moving) return; library.delete(g); fill(false); Consoles.again(this); });
        open(q, () -> delete(g));
    }
    private void rename(Library.Game g, String text) {
        Sheet q = new Sheet(this, true, null, Shared.say("rename_title"), g.name, this::shut);
        EditText field = q.field(text);
        Runnable done = () -> { q.close(); library.rename(g, field.getText().toString()); fill(false); };
        field.setImeOptions(EditorInfo.IME_ACTION_DONE | EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        field.setOnEditorActionListener((v, action, e) -> { done.run(); return true; });
        q.buttons(Shared.say("cancel"), Shared.say("ok"), done);
        open(q, () -> rename(g, field.getText().toString()));
        field.post(() -> getSystemService(InputMethodManager.class).showSoftInput(field, 0));
    }
    private void menu() {
        keyboard(false);
        Sheet s = new Sheet(this, false, null, null, null, this::shut);
        TextView[] order = new TextView[1];
        s.row(R.drawable.i_sync, Shared.say("pc_games"), null, false, () -> { s.close(); fromPc(null); });
        order[0] = s.row(R.drawable.i_sort, Shared.say("sort"), Shared.say(library.order()), false, () -> { library.nextOrder(); order[0].setText(Shared.say(library.order())); fill(!pad); });
        s.row(R.drawable.i_out, Shared.say("copy_make"), null, false, () -> { s.close(); makeCopy(); });
        s.row(R.drawable.i_in, Shared.say("copy_back"), null, false, () -> { s.close(); pick(new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), BACK, "copy_back", "back_failed"); });
        s.row(R.drawable.i_theme, Shared.say("theme"), Shared.say("theme_" + Shared.theme), false, this::chooseTheme);
        s.row(R.drawable.i_globe, Shared.say("language"), Shared.languageName(Shared.language), false, this::chooseLanguage);
        s.row(R.drawable.i_info, Shared.say("about"), null, false, this::about);
        long size = 0;
        for (Library.Game g : library.games) size += g.size;
        int n = library.games.size();
        s.note(Shared.say(n == 1 ? "game" : "games", "count", n) + " · " + Formatter.formatShortFileSize(this, size) + " · " + Shared.say("free", "size", Formatter.formatShortFileSize(this, getFilesDir().getUsableSpace())));
        open(s, this::menu);
    }
    private void chooseTheme() {
        Sheet t = new Sheet(this, false, null, Shared.say("theme"), null, this::shut);
        List<String> all = new ArrayList<>(Shared.themes); all.add(0, Shared.PC);
        for (String one : all) {
            android.graphics.drawable.GradientDrawable colours = Sheet.plate(this, Shared.colourOf(one, "gold"), 0, 11);
            colours.setStroke(dp(6), Shared.colourOf(one, "background")); colours.setBounds(0, 0, dp(22), dp(22));
            mark(t, Shared.say("theme_" + one), one.equals(Shared.theme), () -> { library.keep("theme", one.equals(Shared.PC) ? "" : one); again(); }).setCompoundDrawables(null, null, colours, null);
        }
        open(t, this::chooseTheme);
    }
    private void chooseLanguage() {
        Sheet l = new Sheet(this, false, null, Shared.say("language"), null, this::shut);
        for (String one : Shared.languages) mark(l, Shared.languageName(one), one.equals(Shared.language), () -> { library.keep("language", one); again(); });
        open(l, this::chooseLanguage);
    }
    private void about() {
        String version = "";
        try { version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (PackageManager.NameNotFoundException e) { /* it is this app */ }
        Sheet a = new Sheet(this, false, null, "Retro-Recomp " + version, Shared.say("about_text") + "\nretro-recomp.com", this::shut);
        a.row(R.drawable.i_info, Shared.say("report"), null, false, this::report);
        a.row(R.drawable.i_page, Shared.say("licences"), null, false, this::licences);
        open(a, this::about);
    }
    /** What a player's report needs, given to the app of his choice: nothing leaves the phone by itself. */
    private void report() {
        Sheet q = new Sheet(this, true, null, Shared.say("report"), Shared.say("report_text"), this::shut);
        q.buttons(Shared.say("cancel"), Shared.say("share"), () -> {
            q.close();
            StringBuilder text = new StringBuilder("Retro-Recomp for Android\n");
            try { text.append("App: ").append(getPackageManager().getPackageInfo(getPackageName(), 0).versionName); } catch (PackageManager.NameNotFoundException e) { /* it is this app */ }
            text.append("\nPhone: ").append(android.os.Build.MANUFACTURER).append(' ').append(android.os.Build.MODEL).append(", Android ").append(android.os.Build.VERSION.RELEASE).append("\n\nThe last game:\n");
            try (java.io.InputStream in = new java.io.FileInputStream(new File(getFilesDir(), "logs/last-game.log"))) { String log = Shared.text(in); text.append(log.substring(Math.max(0, log.length() - 20000)).replace(getFilesDir().getPath(), "")); }
            catch (IOException e) { text.append("none was played"); }
            startActivity(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_SUBJECT, "Retro-Recomp for Android").putExtra(Intent.EXTRA_TEXT, text.toString()), Shared.say("report")));
        });
        open(q, this::report);
    }
    private void licences() {
        Sheet l = new Sheet(this, false, null, Shared.say("licences"), null, this::shut);
        try (java.io.InputStream in = getAssets().open("licences.txt")) { l.note(Shared.text(in)).setFocusable(true); } catch (IOException e) { throw new IllegalStateException("the app is not whole", e); }
        open(l, this::licences);
    }
    private TextView mark(Sheet s, String text, boolean on, Runnable act) {
        TextView set = s.row(on ? R.drawable.i_check : R.drawable.i_none, text, null, false, act);
        ((View)set.getParent()).setSelected(on);                     // said by a screen reader
        return set;
    }
    /** Another theme or language: the same screen, drawn again. */
    private void again() { dress(); sheet = null; build(); fill(false); }
    private void say(String word) { Toast.makeText(this, Shared.say(word), Toast.LENGTH_LONG).show(); }

    /** The picture the player chose becomes the game's cover, at the size the PC keeps its own. */
    private void cover(File card, Uri from) {
        behind.execute(() -> {
            File made = new File(card, "cover.png.part");
            boolean good = false;
            try {
                Bitmap picture = ImageDecoder.decodeBitmap(ImageDecoder.createSource(getContentResolver(), from), (d, about, source) -> {
                    int w = about.getSize().getWidth(), h = about.getSize().getHeight(), most = Math.max(w, h);
                    if (most > 512) d.setTargetSize(Math.max(1, Math.round(w * 512f / most)), Math.max(1, Math.round(h * 512f / most)));
                    d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                });
                card.mkdirs();
                try (FileOutputStream out = new FileOutputStream(made)) { good = picture.compress(Bitmap.CompressFormat.PNG, 100, out); }
                good = good && made.renameTo(new File(card, "cover.png"));
                if (good) new File(card, Link.OWN_COVER).createNewFile();
            } catch (IOException | SecurityException e) { android.util.Log.w("Retro-Recomp", "a cover", e); }
            made.delete();
            boolean ok = good;
            runOnUiThread(() -> { if (!ok) say("bad_picture"); look(); });
        });
    }

    // ---- the player's saves, in one file of his (Saves)

    /** Android's own window to choose a place: it asks for no permission. */
    private void pick(Intent what, int request, String title, String without) {
        if (moving) return;
        if (closing()) { say("busy"); return; }                      // a game writes its saves as it ends
        try { startActivityForResult(what, request); } catch (android.content.ActivityNotFoundException e) { tell(title, Shared.say(without)); }
    }
    private void makeCopy() {
        behind.execute(() -> {
            boolean any;
            try { any = saves.any(); } catch (IOException e) { any = true; }         // the copy itself will say why
            boolean some = any;
            runOnUiThread(() -> {
                if (isDestroyed() || sheet != null || page != null) return;
                if (!some) tell("copy_make", Shared.say("copy_none"));
                else pick(new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip").putExtra(Intent.EXTRA_TITLE, "Retro-Recomp saves " + LocalDate.now() + ".zip"), COPY, "copy_make", "copy_failed");
            });
        });
    }
    /** Made here and read whole before the player's file is opened: he may have chosen the copy he had. */
    private void copyTo(Uri place) {
        org.json.JSONObject mine = library.mine();
        away("copy_make", "copy_failed", () -> {
            File made = File.createTempFile("saves-", ".zip", getCacheDir());
            boolean good = false;
            try {
                Saves.Made what;
                try (FileOutputStream out = new FileOutputStream(made)) { what = saves.copy(out, mine, library.app); }
                if (what == null) return () -> tell("copy_make", Shared.say("copy_none"));
                saves.check(made);
                String sum;
                try (java.io.InputStream in = new java.io.FileInputStream(made)) { sum = Saves.pour(in, null, Long.MAX_VALUE); }
                good = true;
                return () -> put(place, made, what, sum);
            } catch (Saves.Refused e) { throw new Saves.Refused("copy_failed", e); }
            finally { if (!good) made.delete(); }
        });
    }
    /** To the player's place, then read back from there: he may be about to remove the app. */
    private void put(Uri place, File made, Saves.Made what, String sum) {
        apart("copy_make", "copy_failed", new Slow() {
            /** Whether the player's file was made for this copy: another one is never deleted. */
            private boolean empty(Uri place) throws IOException { try (android.os.ParcelFileDescriptor f = holds(getContentResolver().openFileDescriptor(place, "r"))) { return f != null && f.getStatSize() == 0; } catch (IOException | RuntimeException e) { return false; } }
            @Override public Runnable run() throws IOException {
                boolean good = false, empty = empty(place);
                try {
                    try (java.io.InputStream in = new java.io.FileInputStream(made); java.io.OutputStream out = holds(writing(place, this))) { Saves.pour(in, out, Long.MAX_VALUE); }
                    try (java.io.InputStream in = holds(getContentResolver().openInputStream(place))) { if (in == null || !Saves.pour(in, null, Long.MAX_VALUE).equals(sum)) throw new IOException("it is not read as it was written"); }
                    good = true;
                    late = null;
                    return () -> tell("copy_done", count(what.games) + " · " + Formatter.formatShortFileSize(Games.this, what.bytes) + "\n" + Shared.say("copy_done_text") + (what.disk ? "\n\n" + Shared.say("copy_done_disk") : ""));
                } catch (IOException | RuntimeException e) {
                    if (!opened || empty) throw e;
                    late = "copy_lost";                              // a copy he had there was opened to be written over
                    throw new Saves.Refused(late, e);
                } finally {
                    made.delete();
                    if (!good && empty) try { android.provider.DocumentsContract.deleteDocument(getContentResolver(), place); } catch (Exception e) { /* it stays, and is refused when it is read */ }
                }
            }
        });
    }
    private java.io.OutputStream writing(Uri place, Slow by) throws IOException {
        by.still();
        try { java.io.OutputStream out = getContentResolver().openOutputStream(place, "wt"); if (out != null) { by.opened = true; return out; } } catch (IOException | RuntimeException e) { /* a place that knows only « w » */ }
        by.still();
        java.io.OutputStream out = getContentResolver().openOutputStream(place, "w");
        if (out == null) throw new IOException("no place to write to");
        by.opened = true;
        return out;
    }
    private void copyFrom(Uri place) {
        apart("copy_back", "copy_unread", new Slow() {
            @Override public Runnable run() throws IOException {
                File here = File.createTempFile("saves-", ".zip", getCacheDir());
                boolean good = false;
                try (java.io.InputStream in = holds(getContentResolver().openInputStream(place))) {
                    if (in == null) throw new IOException("nothing to read");
                    Saves.fetch(in, here, getFilesDir().getUsableSpace());
                    good = !gone;
                } finally { if (!good) here.delete(); }
                return () -> open(here);
            }
        });
    }
    private void open(File copy) {
        away("copy_back", "copy_wrong", () -> {
            Saves.Plan p;
            try { p = saves.open(copy); } finally { copy.delete(); }
            boolean asks = p.count(Saves.Kept.NEW) + p.count(Saves.Kept.OTHER) + p.newSettings.size() + p.otherSettings.size() > 0;
            if (!asks) saves.bring(p, java.util.Set.of(), java.util.Set.of(), library::back);
            return () -> { if (asks) bringBack(p, new java.util.HashSet<>(), new java.util.TreeSet<>()); else { tell("copy_back", Shared.say("back_same")); look(); } };
        });
    }
    /** What comes back, and what is here already: nothing of the phone is replaced that was not ticked. */
    private void bringBack(Saves.Plan p, java.util.Set<String> games, java.util.Set<String> settings) {
        int fresh = p.count(Saves.Kept.NEW), other = p.count(Saves.Kept.OTHER) + p.otherSettings.size(), waiting = p.waiting();
        StringBuilder about = new StringBuilder(Shared.say("back_of", "date", date(p.made)));
        if (fresh > 0) about.append("\n").append(Shared.say("back_new", "games", count(fresh)));
        if (waiting > 0) about.append("\n").append(Shared.say("back_waiting", "games", count(waiting)));
        boolean[] yes = new boolean[1];
        Sheet q = new Sheet(this, true, null, Shared.say("back_question"), about.toString(), () -> { shut(); if (!yes[0]) behind.execute(saves::drop); });
        if (other > 0) {
            q.note(Shared.say(p.count(Saves.Kept.OTHER) > 0 ? "back_other" : "back_other_settings"));
            for (Saves.Kept k : p.games) if (k.state == Saves.Kept.OTHER) q.tick(titled(k, p), called(k.console) + "\n" + Shared.say("back_dates", "here", date(k.here), "there", date(k.there)), games.contains(k.id()), () -> flip(games, k.id()));
            for (String console : p.otherSettings) q.tick(called(console), Shared.say("back_settings"), settings.contains(console), () -> flip(settings, console));
        }
        q.buttons(Shared.say("cancel"), Shared.say("back_yes"), () -> {
            yes[0] = true; q.close();
            if (closing()) { behind.execute(saves::drop); say("busy"); return; }
            away("copy_back", "back_failed", () -> { Open.leave(this); Saves.Back back = saves.bring(p, games, settings, library::back); return () -> { came(p, back, settings); look(); }; });
        });
        open(q, () -> bringBack(p, games, settings));
    }
    /** What was done, and what was not. */
    private void came(Saves.Plan p, Saves.Back back, java.util.Set<String> settings) {
        int waiting = back.games == 0 ? 0 : p.waiting(), kept = p.count(Saves.Kept.NEW) + p.count(Saves.Kept.OTHER) - back.games;
        List<String> said = new ArrayList<>(), machines = new ArrayList<>();
        for (String console : settings) machines.add(called(console));
        if (back.games > 0) said.add(count(back.games));
        if (!machines.isEmpty()) said.add(Shared.say("back_settings_of", "machines", String.join(", ", machines)));
        if (waiting > 0) said.add(Shared.say("back_waiting", "games", count(waiting)));
        if (kept > 0) said.add(Shared.say("back_kept", "games", count(kept)));
        tell(back.games > 0 ? "back_done" : back.settings > 0 ? "back_done_settings" : "back_none", String.join("\n", said));
    }
    private static boolean flip(java.util.Set<String> in, String one) { if (in.remove(one)) return false; in.add(one); return true; }
    /** As the player knows it on this phone, else as he named it on the other one. */
    private String titled(Saves.Kept k, Saves.Plan p) {
        String key = k.system + ":" + k.identity;
        for (Library.Game g : library.games) if (g.key.equals(key)) return g.title;
        for (org.json.JSONObject player : new org.json.JSONObject[] {library.mine(), p.player}) { org.json.JSONObject names = player.optJSONObject("names"); String own = names == null ? "" : names.optString(key); if (!own.isEmpty()) return own; }
        return k.title;
    }
    private static String count(int n) { return Shared.say(n == 1 ? "game" : "games", "count", n); }
    private static String date(long when) { return java.text.DateFormat.getDateTimeInstance(java.text.DateFormat.MEDIUM, java.text.DateFormat.SHORT, new java.util.Locale(Shared.language)).format(new java.util.Date(when)); }
    private void tell(String title, String text) { Sheet q = new Sheet(this, true, null, Shared.say(title), text.isEmpty() ? null : text, this::shut); q.buttons(null, Shared.say("ok"), q::close); open(q, () -> tell(title, text)); }

    private Sheet waiting;
    private Runnable leave;                                          // what the player's « Cancel » does; null: what goes on is short, and is not left in the middle
    private void waits(Runnable cancel) {
        leave = cancel;
        Sheet w = new Sheet(this, true, null, Shared.say("copy_wait"), null, () -> { shut(); waiting = null; Runnable left = leave; leave = null; if (left != null) left.run(); });
        if (cancel != null) w.buttons(Shared.say("cancel"), null, null);
        w.firm = cancel == null;
        waiting = w;
        open(w, () -> waits(leave));                                 // a phone that is turned shows it again
    }
    private void waited() { leave = null; if (waiting != null) { waiting.firm = false; waiting.close(); } }
    private interface Work { Runnable run() throws IOException; }
    private Runnable done(String title, String otherwise, Work work) {
        try { return work.run(); }
        catch (Throwable e) { android.util.Log.w("Retro-Recomp", "the saves", e); String word = e instanceof Saves.Refused ? ((Saves.Refused)e).word : otherwise; return () -> tell(title, Shared.say(word)); }          // an Error too: no file ends the app
    }
    /** The phone's own files, away from the screen; what `work` gives back is then done on it. `otherwise`: what is said of an error that has no word of its own. */
    private void away(String title, String otherwise, Work work) {
        moving = true; waits(null);
        behind.execute(() -> { Runnable last = done(title, otherwise, work); runOnUiThread(() -> { moving = false; if (isDestroyed()) return; waited(); last.run(); }); });
    }
    /** The player's own place may be a cloud and take its time, or never answer: it has a thread of its own, holds nothing of the app, and he can leave it. */
    private abstract static class Slow implements Work {
        volatile boolean gone;
        boolean opened;                                              // his file, to be written
        volatile String late;                                        // what he is told even when he left
        void still() throws IOException { if (gone) throw new IOException("he left"); }
        private volatile java.io.Closeable open;
        <T extends java.io.Closeable> T holds(T one) throws IOException { open = one; if (gone && one != null) one.close(); return one; }
        void stop() { gone = true; java.io.Closeable one = open; if (one != null) try { one.close(); } catch (IOException | RuntimeException e) { /* it ends */ } }
        @Override public abstract Runnable run() throws IOException;
    }
    private void apart(String title, String otherwise, Slow work) {
        waits(() -> new Thread(work::stop, "saves-stop").start());
        new Thread(() -> { Runnable last = done(title, otherwise, work); runOnUiThread(() -> { if (isDestroyed()) return;
            if (!work.gone) { waited(); last.run(); }
            else if (work.late != null) { if (sheet == null && page == null) tell(title, Shared.say(work.late)); else say(work.late); }
        }); }, "saves-file").start();
    }

    // ---- games that come from the computer

    /** The page « My PC »: the phone listens from here on, and only then (Arthur, 27 December 2026: started by hand each time, even with a computer it knows). */
    private void fromPc(java.util.Set<String> ticked) {
        keyboard(false);
        if (page == null && link != null) { if (link.going()) return; if (ticked == null) unlink(); }        // games are coming: their bar says it; `ticked`: the same page on a screen turned
        if (link == null) { heard = 0; link = new Link(this, library, getFilesDir(), this::heard); if (!link.open()) { link = null; refused(); return; } }
        root.setKeepScreenOn(true);
        page = new FromPc(this, link, ticked, this::leavePage, () -> { leavePage(false); build(); fill(false); });
        cover(true);
        root.addView(page, new FrameLayout.LayoutParams(-1, -1)); page.clear(edges);
        root.removeCallbacks(tick); root.postDelayed(tick, 1000);
        turn();
    }
    /** Some phones keep a new app from the network until its owner lets it (LineageOS): said, with the way to the setting. */
    private void refused() {
        Sheet q = new Sheet(this, true, null, Shared.say("pc"), Shared.say("pc_refused"), this::shut);
        q.buttons(Shared.say("cancel"), Shared.say("pc_settings"), () -> {
            q.close();
            startActivity(new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null)));
        });
        open(q, this::refused);
    }
    private void cover(boolean on) {
        View all = root.getChildAt(0);
        all.setImportantForAccessibility(on ? View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS : View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        ((LinearLayout)all).setDescendantFocusability(on ? LinearLayout.FOCUS_BLOCK_DESCENDANTS : LinearLayout.FOCUS_AFTER_DESCENDANTS);
        if (on) all.clearFocus();
    }
    private void leavePage() { leavePage(true); }
    private void leavePage(boolean over) { if (page == null) return; root.removeView(page); page = null; cover(false); if (over) unlink(); if (pad) choose(); }
    /** Nothing more is awaited: the phone listens no more. */
    private void unlink() {
        if (link != null) { link.stop(); link.close(); link = null; }
        root.setKeepScreenOn(false); root.removeCallbacks(tick);
        if (flow != null) { ((LinearLayout)root.getChildAt(0)).removeView(flow); flow = null; fit(); }
        turn();
    }
    /** The computer said something, or a second went by. */
    private void heard() {
        if (link == null || isDestroyed()) return;
        if (!worn.equals(library.kept("pc_theme"))) { dress(); if (Shared.theme.equals(Shared.PC)) redraw(); }          // another theme on the computer: here too, at once
        if (page != null) page.changed();
        if (flow != null && !flow.changed()) { link.close(); root.setKeepScreenOn(false); }        // all came: its bar stays until it is closed
        if (link.arrived() != heard) { heard = link.arrived(); Open.leave(this); look(); }          // a handheld left over the home screen may be the one that came
        turn();
    }
    private final Runnable tick = new Runnable() { @Override public void run() { if (link == null) return; heard(); root.postDelayed(this, 1000); } };
    /** The sign in the bar: gold while the computer is there, turning while a game comes. */
    private void turn() {
        if (sync == null) return;
        boolean here = link != null && link.here(), moves = here && link.going();
        sync.setColorFilter(here ? Shared.gold : Shared.text);
        if (!moves) { sync.animate().cancel(); sync.setRotation(0); }
        else sync.animate().rotationBy(360).setDuration(1000).setInterpolator(new android.view.animation.LinearInterpolator());
    }
    @Override protected void onStop() { super.onStop(); if (link != null) link.close(); }
    @Override protected void onStart() { super.onStart(); if (link != null && (page != null || link.going())) link.open(); }

    // ---- a game

    private void play(Library.Game g) {
        if (may(g)) play(g.file.getPath(), null, 60);
    }
    private boolean may(Library.Game g) {
        if (g == null || starting || launched || moving) return false;
        if (g.contract > CONTRACT) { say("newer"); return false; }      // made by a computer that is ahead of this app
        library.played(g);
        return true;
    }
    /** Every game runs in the one process `:game`, which ends with it: the one before may still be closing, and would take this one with it. */
    private void play(String game, String[] args, int tries) {
        starting = true;
        if (tries > 0 && closing()) { root.postDelayed(() -> play(game, args, tries - 1), 50); return; }
        starting = false;
        if (closing()) { say("busy"); return; }                      // still there after three seconds: it is no game that closes, and two cannot share it
        launched = true;
        speak(new File(game).getParentFile().getName());
        startActivityForResult(new Intent(this, Play.class).putExtra("game", game).putExtra("args", args), GAME);
    }
    private void speak(String console) { try { saves.speak(console, Shared.language); } catch (IOException e) { android.util.Log.w("Retro-Recomp", "the games' language", e); } }      // it plays in English then
    private boolean closing() {
        List<ActivityManager.RunningAppProcessInfo> all = getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (all != null) for (ActivityManager.RunningAppProcessInfo one : all) if (one.processName.endsWith(":game")) return true;
        return false;
    }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result != RESULT_OK || data == null) return;
        if (request == GAME && data.getStringExtra("game") != null) play(data.getStringExtra("game"), data.getStringArrayExtra("args"), 60);
        if (request == PICTURE && data.getData() != null && pictureFor != null) cover(new File(pictureFor), data.getData());
        if (request == COPY && data.getData() != null) copyTo(data.getData());
        if (request == BACK && data.getData() != null) copyFrom(data.getData());
    }
}
