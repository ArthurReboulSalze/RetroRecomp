"""check_screens.py [folder for pictures, or ''] [names of tests]: the app's own screen (src/Games.java and what it opens) run on this computer, without a phone: fingers, Back, a pad's
buttons, a phone that is turned, the eight languages; and drawn, when a folder is given. What it looks like on one real phone stays to be seen there.
Needs what build_app.sh left in .build/arm64-android/app, a JDK, and Robolectric (MIT) from Maven Central:  RR_ROBOLECTRIC=<folder>  holding
lib/ (org.robolectric:robolectric and what it asks for, junit:junit) and dl/ (org.robolectric:android-all-instrumented, one for each Android of SDKS); and RR_ANDROID_CLASSES, as build_app.sh."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILT = HERE.parents[2] / '.build/arm64-android/app'

TEST = r'''
package com.retrorecomp.app;
import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;
import android.content.res.Configuration; import android.graphics.*; import android.os.*; import android.view.*; import android.widget.*;
import java.io.*; import java.time.Duration; import java.util.*; import org.junit.*; import org.junit.runner.RunWith;
import org.robolectric.*; import org.robolectric.android.controller.ActivityController; import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class) @GraphicsMode(GraphicsMode.Mode.NATIVE) @Config(sdk = {@SDKS@})
public class Screens {
    static final String UPRIGHT = "w393dp-h851dp-port-440dpi", LYING = "w851dp-h393dp-land-440dpi", SMALL = "w320dp-h568dp-port-320dpi";
    /** The machines whose games run on Android, with how many games each, in no order. */
    static final String[] ALL = {"zxs 4", "sms 12", "nes 31", "msx2 3", "gb 18", "pce 7", "coleco 5", "gg 9", "sg1000 2", "msx 6", "gbc 14", "cpc 8"};
    /** « My colours » of a computer: a grey of middle lightness under a green, the hardest to read on; then a dark blue under an orange. As the window derives them. */
    static final String MINT = "{\"name\":\"custom\",\"colours\":{\"background\":7303023,\"header\":5131854,\"panel\":7631988,\"button\":6645093,\"border\":4539717,\"subtle_border\":6381921,\"text\":16514042,\"muted\":13750736,\"disabled\":11447982,\"gold\":2883525,\"gold_text\":1644825,\"selected\":7108211}}", MINE = "{\"name\":\"custom\",\"colours\":{\"background\":1054752,\"header\":725270,\"panel\":1581095,\"button\":2436147,\"border\":6777969,\"subtle_border\":3028284,\"text\":16119284,\"muted\":11580340,\"disabled\":7830399,\"gold\":15903308,\"gold_text\":1644825,\"selected\":4799787}}";
    ActivityController<Games> made; Games app;
    String theme = "", pc = "";

    static String folder(String id) { for (Shared.Machine m : Shared.machines) if (m.id.equals(id)) return m.folder; throw new AssertionError(id); }
    void write(File to, String text) throws IOException { to.getParentFile().mkdirs(); try (FileOutputStream out = new FileOutputStream(to)) { out.write(text.getBytes("UTF-8")); } }
    void start(String how, String language, String shelf, String... machines) throws Exception {
        RuntimeEnvironment.setQualifiers(how);
        File files = RuntimeEnvironment.getApplication().getFilesDir();
        Shared.load(RuntimeEnvironment.getApplication());
        for (String one : machines) {
            String id = one.split(" ")[0], in = folder(id);
            for (int i = 1; i <= Integer.parseInt(one.split(" ")[1]); ++i) {
                write(new File(files, "Games/" + in + "/Game " + i), "\u007fELF");
                write(new File(files, "Cards/" + in + "/Game " + i + "/card.json"), "{\"title\":\"Game " + i + "\",\"identity\":\"" + id + i + "\",\"contract\":1,\"gun\":" + (id.equals("nes") && i < 3) + "}");
            }
        }
        write(new File(files, "player.json"), "{\"language\":\"" + language + "\",\"shelf\":\"" + (shelf.contains(" ") || shelf.equals("favorites") ? shelf : folder(shelf)) + "\",\"theme\":\"" + theme + "\",\"pc_theme\":" + org.json.JSONObject.quote(pc) + ",\"favorites\":{\"gb:gb1\":true,\"sms:sms2\":true}}");
        made = Robolectric.buildActivity(Games.class).setup(); app = made.get();
        for (int i = 0; i < 200 && tabs().isEmpty(); ++i) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idle(); }          // the folder is read away from the screen
        settle();
    }
    @After public void end() { if (made != null) made.pause().stop().destroy(); }
    void settle() throws Exception {
        for (int i = 0; i < 12; ++i) { Thread.sleep(15); shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(60)); }
        // the strip brings the one shown to its middle with a post(), which comes after the layout on a phone and before it here; and it glides as it is drawn
        for (HorizontalScrollView strip : all(screen(), HorizontalScrollView.class)) { TextView on = shown(); if (on != null) strip.smoothScrollTo(on.getLeft() + on.getWidth() / 2 - strip.getWidth() / 2, 0); }
        Canvas nowhere = new Canvas(Bitmap.createBitmap(screen().getWidth(), screen().getHeight(), Bitmap.Config.ARGB_8888));
        for (int i = 0; i < 3; ++i) { shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(200)); screen().draw(nowhere); }
    }

    View screen() { return app.getWindow().getDecorView(); }
    <T extends View> List<T> all(View from, Class<T> kind) {
        List<T> out = new ArrayList<>();
        if (kind.isInstance(from)) out.add(kind.cast(from));
        if (from instanceof ViewGroup) for (int i = 0; i < ((ViewGroup)from).getChildCount(); ++i) out.addAll(all(((ViewGroup)from).getChildAt(i), kind));
        return out;
    }
    Sheet sheet() { List<Sheet> found = all(screen(), Sheet.class); assertTrue(found.size() < 2); return found.isEmpty() ? null : found.get(0); }
    /** The strip's entries: name and count, the one shown first told apart. */
    List<TextView> tabs() { List<TextView> out = new ArrayList<>(); for (TextView t : all(all(screen(), HorizontalScrollView.class).get(0), TextView.class)) out.add(t); return out; }
    TextView shown() { TextView on = null; for (TextView t : tabs()) if (t.isSelected()) { assertNull(on); on = t; } return on; }
    static String name(View row) { return String.valueOf(row.getContentDescription()).split(",")[0]; }
    List<View> rows() { List<View> out = new ArrayList<>(); for (int i = 0; i < sheet().rows.getChildCount(); ++i) if (sheet().rows.getChildAt(i).isFocusable()) out.add(sheet().rows.getChildAt(i)); return out; }
    List<String> names(List<? extends View> of) { List<String> out = new ArrayList<>(); for (View v : of) out.add(name(v)); return out; }
    View row(String named) { for (View v : rows()) if (name(v).equals(named)) return v; throw new AssertionError(named + " in " + names(rows())); }
    TextView tab(String named) { for (TextView v : tabs()) if (name(v).equals(named)) return v; throw new AssertionError(named); }
    Rect place(View v) { int[] at = new int[2]; v.getLocationInWindow(at); return new Rect(at[0], at[1], at[0] + v.getWidth(), at[1] + v.getHeight()); }
    void tap(float x, float y) throws Exception { touch(x, y, 40); }
    void touch(float x, float y, long held) throws Exception {
        long now = SystemClock.uptimeMillis();
        app.dispatchTouchEvent(MotionEvent.obtain(now, now, MotionEvent.ACTION_DOWN, x, y, 0));
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(held));
        app.dispatchTouchEvent(MotionEvent.obtain(now, now + held, MotionEvent.ACTION_UP, x, y, 0));
        settle();
    }
    void tap(View v) throws Exception { Rect at = place(v); Rect seen = new Rect(); assertTrue(name(v), v.getGlobalVisibleRect(seen)); assertTrue(name(v) + " is hidden", seen.height() > at.height() / 2); tap(seen.exactCenterX(), seen.exactCenterY()); }
    void key(int action, int code) { long now = SystemClock.uptimeMillis(); app.dispatchKeyEvent(new KeyEvent(now, now, action, code, 0, 0, 1, 0, 0, InputDevice.SOURCE_GAMEPAD)); }
    void press(int... codes) throws Exception { for (int code : codes) { key(KeyEvent.ACTION_DOWN, code); key(KeyEvent.ACTION_UP, code); settle(); } }
    void draw(String named) throws Exception {
        String to = System.getProperty("pictures", "");
        if (to.isEmpty() || Build.VERSION.SDK_INT != @DRAWN@) return;
        Bitmap b = Bitmap.createBitmap(screen().getWidth(), screen().getHeight(), Bitmap.Config.ARGB_8888);
        screen().draw(new Canvas(b));
        try (FileOutputStream out = new FileOutputStream(new File(to, named + ".png"))) { b.compress(Bitmap.CompressFormat.PNG, 100, out); }
    }
    void inSight(View row) {
        Rect seen = new Rect();
        assertTrue(row.getGlobalVisibleRect(seen));
        assertEquals(name(row) + " is whole", row.getHeight(), seen.height());
    }

    @Test public void theNameShownOpensTheListOfThemAll() throws Exception {
        for (String how : new String[] {UPRIGHT, LYING}) {
            start(how, "en", "gb", ALL);
            assertEquals("Game Boy", name(shown()));
            assertNotNull("a sign says it opens", shown().getCompoundDrawables()[2]);
            for (TextView t : tabs()) if (t != shown()) assertNull(t.getCompoundDrawables()[2]);
            draw(how == UPRIGHT ? "upright-closed" : "sideways-closed");
            tap(shown());
            assertNotNull(sheet());
            assertEquals("the strip's entries, in its order", names(tabs()), names(rows()));
            assertEquals(Arrays.asList("Favorites", "All machines", "Shoot", "ColecoVision", "PC Engine", "NES", "Master System", "SG-1000", "Game Boy", "Game Boy Color", "Game Gear", "CPC", "MSX", "MSX2", "ZX Spectrum"), names(rows()));
            for (View v : rows()) { assertEquals(name(v).equals("Game Boy"), v.isSelected()); assertTrue(v.getHeight() >= 48 * app.getResources().getDisplayMetrics().density); }
            inSight(row("Game Boy"));
            draw(how == UPRIGHT ? "upright-open" : "sideways-open");
            end(); made = null;
        }
    }
    int colour(String json, String name) throws Exception { return 0xFF000000 | new org.json.JSONObject(json).getJSONObject("colours").getInt(name); }
    int ground() { return ((android.graphics.drawable.ColorDrawable)((ViewGroup)((ViewGroup)screen().findViewById(android.R.id.content)).getChildAt(0)).getBackground()).getColor(); }
    void menuRow(String word) throws Exception { for (View v : rowsSaying(word)) { tap(v); return; } throw new AssertionError(word); }
    List<View> rowsSaying(String word) { List<View> out = new ArrayList<>(); for (int i = 0; i < sheet().rows.getChildCount(); ++i) for (TextView t : all(sheet().rows.getChildAt(i), TextView.class)) if (t.getText().toString().equals(word)) out.add(sheet().rows.getChildAt(i)); return out; }
    void openThemes() throws Exception { press(KeyEvent.KEYCODE_BUTTON_START); if (sheet() != null && rowsSaying(Shared.say("theme")).isEmpty()) { app.onBackPressed(); settle(); } if (sheet() == null) { for (ImageView v : all(screen(), ImageView.class)) if (Shared.say("menu").contentEquals(String.valueOf(v.getContentDescription()))) { tap(v); break; } } menuRow(Shared.say("theme")); }
    @Test public void whoChoseNoThemeWearsTheComputerS() throws Exception {
        for (String one : new String[] {MINT, MINE, ""}) {
            pc = one; start(UPRIGHT, "en", "gb", ALL);
            assertEquals("pc", Shared.theme);
            assertEquals(one.isEmpty() ? Shared.colourOf("retro", "header") : colour(one, "header"), ground());
            if (one == MINT) { draw("theme-mint"); tap(shown()); draw("theme-mint-list"); app.onBackPressed(); settle(); openThemes(); assertTrue(rowsSaying("Same as my PC").get(0).isSelected()); draw("theme-choice"); }
            if (one == MINE) { draw("theme-mine"); tap(shown()); draw("theme-mine-list"); }
            end(); made = null;
        }
        pc = "{\"name\":\"x\",\"colours\":{\"gold\":5}}"; start(UPRIGHT, "en", "gb", ALL);              // kept by something else: not twelve colours
        assertEquals(Shared.colourOf("retro", "header"), ground());
    }
    @Test public void whoChoseOneKeepsItAndMayFollowTheComputerAgain() throws Exception {
        pc = MINT; theme = "daylight"; start(UPRIGHT, "en", "gb", ALL);
        assertEquals(Shared.colourOf("daylight", "header"), ground()); assertTrue(Shared.light());
        draw("theme-light"); tap(shown()); draw("theme-light-list"); app.onBackPressed(); settle();
        openThemes();
        assertEquals("the computer's comes first", "Same as my PC", all(sheet().rows.getChildAt(0), TextView.class).get(0).getText().toString());
        menuRow("Same as my PC");
        assertEquals(colour(MINT, "header"), ground()); assertFalse(Shared.light()); assertEquals("Game Boy", name(shown()));
        openThemes(); menuRow("Lava"); assertEquals(Shared.colourOf("lava", "header"), ground());
        java.lang.reflect.Field kept = Games.class.getDeclaredField("library"); kept.setAccessible(true); assertEquals("lava", ((Library)kept.get(app)).kept("theme"));
    }
    @Test public void anotherThemeOnTheComputerIsWornAtOnce() throws Exception {
        pc = MINT; start(UPRIGHT, "en", "gb", ALL);
        for (ImageView v : all(screen(), ImageView.class)) if (Shared.say("pc_games").contentEquals(String.valueOf(v.getContentDescription()))) { tap(v); break; }
        FromPc page = all(screen(), FromPc.class).get(0);
        java.lang.reflect.Field one = Games.class.getDeclaredField("link"), kept = Games.class.getDeclaredField("library"); one.setAccessible(true); kept.setAccessible(true);
        Object link = one.get(app); assertNotNull(link);
        java.lang.reflect.Method heard = Games.class.getDeclaredMethod("heard"); heard.setAccessible(true);
        ((Library)kept.get(app)).keep("pc_theme", MINE); heard.invoke(app); settle();
        assertEquals(colour(MINE, "header"), ground());
        List<FromPc> pages = all(screen(), FromPc.class);
        assertEquals("its page is still open, in the new colours", 1, pages.size()); assertNotSame(page, pages.get(0)); assertSame("on the same link", link, one.get(app));
        app.onBackPressed(); settle();
        openThemes(); menuRow("Lava");                               // he chose one: the computer's change nothing any more
        for (ImageView v : all(screen(), ImageView.class)) if (Shared.say("pc_games").contentEquals(String.valueOf(v.getContentDescription()))) { tap(v); break; }
        ((Library)kept.get(app)).keep("pc_theme", MINT); heard.invoke(app); settle();
        assertEquals(Shared.colourOf("lava", "header"), ground());
    }
    @Test public void everyThemeIsRead() throws Exception {
        start(UPRIGHT, "en", "gb", ALL);
        List<String> themes = new ArrayList<>(Shared.themes); themes.add("mint"); themes.add("mine");
        for (String one : themes) {
            Shared.choose("en", Shared.themes.contains(one) ? one : "", one.equals("mint") ? MINT : MINE);
            for (int under : new int[] {Shared.background, Shared.header, Shared.panel, Shared.button, Shared.selected}) assertTrue(one, Shared.contrast(Shared.text, under) >= 4.4);
            for (int under : new int[] {Shared.background, Shared.header, Shared.panel}) { assertTrue(one, Shared.contrast(Shared.gold, under) >= 3); assertTrue(one, Shared.contrast(Shared.muted, under) >= 3); }
            assertTrue(one, Shared.contrast(Shared.onGold, Shared.gold) >= 4.4); assertTrue(one, Shared.contrast(Shared.marked, Shared.selected) >= 3);
            assertEquals(one, one.equals("daylight") || one.equals("polar"), Shared.light());
        }
    }
    @Test public void aTapGoesStraightToIt() throws Exception {
        start(UPRIGHT, "en", "gb", ALL);
        tap(shown()); tap(row("Master System"));
        assertNull(sheet()); assertEquals("Master System", name(shown()));
        assertEquals(12, all(screen(), GridView.class).get(0).getAdapter().getCount());
        tap(shown()); assertTrue(row("Master System").isSelected()); tap(row("Master System"));          // the same: it only closes
        assertNull(sheet()); assertEquals("Master System", name(shown()));
        tap(tab("SG-1000"));                                         // another name of the strip: straight there, as ever
        assertNull(sheet()); assertEquals("SG-1000", name(shown()));
    }
    @Test public void besideItAndBackChangeNothing() throws Exception {
        for (String how : new String[] {UPRIGHT, LYING}) {
            start(how, "en", "nes", ALL);
            tap(shown()); assertNotNull(sheet());
            tap(20, how == UPRIGHT ? 60 : 500);
            assertNull(sheet()); assertEquals("NES", name(shown()));
            tap(shown()); app.onBackPressed(); settle();
            assertNull(sheet()); assertEquals("NES", name(shown())); assertFalse(app.isFinishing());
            end(); made = null;
        }
    }
    @Test public void theLastOfManyIsInSight() throws Exception {
        for (String how : new String[] {UPRIGHT, LYING, SMALL}) for (String shelf : new String[] {"zxs", "favorites", "sms"}) {
            start(how, "en", shelf, ALL);
            tap(shown()); inSight(row(shelf.equals("zxs") ? "ZX Spectrum" : shelf.equals("sms") ? "Master System" : "Favorites"));
            if (shelf.equals("zxs")) draw((how == UPRIGHT ? "upright" : how == LYING ? "sideways" : "small") + "-last");
            end(); made = null;
        }
    }
    @Test public void aLongPressOpensItToo() throws Exception {
        start(UPRIGHT, "en", "gb", ALL);
        Rect at = place(shown()); touch(at.exactCenterX(), at.exactCenterY(), 900);
        assertNotNull(sheet()); assertTrue(row("Game Boy").isSelected());
        app.onBackPressed(); settle();
        TextView other = tab("Game Boy Color"); Rect there = new Rect(); assertTrue(other.getGlobalVisibleRect(there)); touch(there.exactCenterX(), there.exactCenterY(), 900);
        assertNotNull(sheet()); assertEquals("Game Boy", name(shown()));
    }
    @Test public void aPadOpensItMovesInItAndLeavesIt() throws Exception {
        start(LYING, "en", "gb", ALL);
        press(KeyEvent.KEYCODE_BUTTON_X); assertNotNull(sheet());
        assertTrue("it begins on the one shown", row("Game Boy").isFocused());
        draw("sideways-pad");
        press(KeyEvent.KEYCODE_BUTTON_X); assertNull(sheet());
        press(KeyEvent.KEYCODE_BUTTON_X, KeyEvent.KEYCODE_DPAD_DOWN); assertTrue(row("Game Boy Color").isFocused()); assertEquals("Game Boy", name(shown()));
        press(KeyEvent.KEYCODE_DPAD_CENTER); assertNull(sheet()); assertEquals("Game Boy Color", name(shown()));
        press(KeyEvent.KEYCODE_BUTTON_X); for (int i = 0; i < 8; ++i) press(KeyEvent.KEYCODE_DPAD_DOWN);
        assertTrue(row("ZX Spectrum").isFocused()); inSight(row("ZX Spectrum"));
        app.onBackPressed(); settle(); assertEquals("Game Boy Color", name(shown()));
    }
    @Test public void bothButtonsTogetherAsOnThePC() throws Exception {
        for (int[] two : new int[][] {{KeyEvent.KEYCODE_BUTTON_X, KeyEvent.KEYCODE_BUTTON_Y}, {KeyEvent.KEYCODE_BUTTON_Y, KeyEvent.KEYCODE_BUTTON_X}}) {
            start(LYING, "en", "gb", ALL);
            for (int code : two) key(KeyEvent.ACTION_DOWN, code);
            settle();
            assertEquals(15, rows().size());
            for (int code : two) key(KeyEvent.ACTION_UP, code);
            settle(); assertNotNull(sheet());
            press(KeyEvent.KEYCODE_BUTTON_Y); assertNull(sheet());
            press(KeyEvent.KEYCODE_BUTTON_Y); assertNotNull("the actions, as ever", sheet()); press(KeyEvent.KEYCODE_BUTTON_X); assertNotNull(sheet());
            end(); made = null;
        }
    }
    @Test public void aPhoneThatIsTurnedKeepsIt() throws Exception {
        start(UPRIGHT, "en", "zxs", ALL);
        tap(shown());
        RuntimeEnvironment.setQualifiers(LYING);
        made.configurationChange(new Configuration(RuntimeEnvironment.getApplication().getResources().getConfiguration()));
        settle();
        assertNotNull(sheet()); inSight(row("ZX Spectrum"));
        tap(row("CPC")); assertNull(sheet()); assertEquals("CPC", name(shown()));
    }
    // ---- the player's saves in one file

    static final String SONIC = "57ce6da52ee100000000", MARIO = "68a22b12bbdc00000000", TETRIS = "dd605c17c8d200000000";
    File files() { return RuntimeEnvironment.getApplication().getFilesDir(); }
    String read(String path) throws IOException { File f = new File(files(), path); if (!f.isFile()) return null; try (InputStream in = new FileInputStream(f)) { return Shared.text(in); } }
    void game(String id, String file, String identity, boolean here) throws IOException {
        if (here) write(new File(files(), "Games/" + folder(id) + "/" + file), "\u007fELF");
        write(new File(files(), "Cards/" + folder(id) + "/" + file + (here ? "/card.json" : "/former.json")), "{\"title\":\"" + file + "\",\"identity\":\"" + identity + "\",\"contract\":1,\"saves\":[\"" + file.replace(' ', '_') + "\",\"" + file + "\"]}");
    }
    void save(String id, String path, String text, long when) throws IOException { File f = new File(files(), "Games/" + folder(id) + "/datas/" + path); write(f, text); f.setLastModified(when); }
    void clear(File of) { File[] all = of.listFiles(); if (all != null) for (File one : all) clear(one); of.delete(); }
    void menu(String word) throws Exception { openMenu(); menuRow(word); }
    void openMenu() throws Exception { for (ImageView v : all(screen(), ImageView.class)) if (Shared.say("menu").contentEquals(String.valueOf(v.getContentDescription()))) { tap(v); return; } }
    String said() { StringBuilder out = new StringBuilder(); if (sheet() != null) for (TextView t : all(sheet(), TextView.class)) out.append(t.getText()).append('\n'); return out.toString(); }
    void button(String word) throws Exception { for (TextView t : all(sheet(), TextView.class)) if (t.isClickable() && t.getText().toString().equals(word)) { tap(t); return; } throw new AssertionError(word + " in " + said()); }
    /** Android's own window answers `place`; then what the app says, once its work is done. */
    String chosen(File place) throws Exception {
        settle();
        org.robolectric.shadows.ShadowActivity.IntentForResult asked = shadowOf(app).getNextStartedActivityForResult();
        assertNotNull("Android is asked for a place", asked);
        shadowOf(app).receiveResult(asked.intent, android.app.Activity.RESULT_OK, new android.content.Intent().setData(android.net.Uri.fromFile(place)));
        for (int i = 0; i < 300 && (sheet() == null || said().startsWith(Shared.say("copy_wait"))); ++i) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idle(); }
        settle();
        return said();
    }
    static final long NOON = 1798714800000L, DAY = 86400000L;
    File copied(String how, String language) throws Exception {
        start(how, language, "gb");
        game("sms", "Sonic the Hedgehog", SONIC, true); game("nes", "Super Mario Bros. 3", MARIO, true); game("gb", "Tetris", TETRIS, false);
        save("sms", "games/Sonic_the_Hedgehog-" + SONIC.substring(0, 12) + "/Sonic_the_Hedgehog-quicksave.state", "sonic", NOON - 5 * DAY); save("sms", "games/Sonic_the_Hedgehog-" + SONIC.substring(0, 12) + "/Sonic_the_Hedgehog-quicksave.state.slot1", "sonic ".repeat(30000), NOON - 6 * DAY);
        save("nes", "games/Super_Mario_Bros._3-" + MARIO.substring(0, 12) + ".sav", "mario", NOON - 2 * DAY); save("nes", "Retro-Recomp.ini", "[NES.Video]\nsync=2\n", NOON);
        save("gb", "games/Tetris-" + TETRIS.substring(0, 12) + "/Tetris-" + TETRIS.substring(0, 12) + ".sav", "tetris", NOON);
        end(); made = Robolectric.buildActivity(Games.class).setup(); app = made.get(); settle();
        if (how == UPRIGHT) { openMenu(); draw("saves-1-menu"); app.onBackPressed(); settle(); }
        menu(Shared.say("copy_make")); settle();
        android.content.Intent asked = shadowOf(app).peekNextStartedActivityForResult().intent;
        assertEquals(android.content.Intent.ACTION_CREATE_DOCUMENT, asked.getAction()); assertTrue(asked.getStringExtra(android.content.Intent.EXTRA_TITLE).matches("Retro-Recomp saves \\d{4}-\\d\\d-\\d\\d\\.zip"));
        File place = new File(RuntimeEnvironment.getApplication().getCacheDir(), "copy.zip");
        assertTrue(said(), chosen(place).startsWith(Shared.say("copy_done")));
        assertTrue(place.length() > 0); assertFalse(new File(files(), "saves-coming").exists());
        return place;
    }
    void whole(String of) {
        for (TextView t : all(sheet(), TextView.class)) {
            assertFalse(of + ": " + t.getText(), t.getText().toString().contains("{"));
            for (int i = 0; t.getLayout() != null && i < t.getLineCount(); ++i) assertEquals(of + ": " + t.getText(), 0, t.getLayout().getEllipsisCount(i));
            if (t.isClickable()) { assertEquals(of + ": " + t.getText(), 1, t.getLineCount()); inSight(t); }
        }
    }
    @Test public void theSavesLeaveTheAppAndComeBackToANewOne() throws Exception {
        File copy = copied(UPRIGHT, "en");
        draw("saves-2-written"); assertTrue(said(), said().contains("3 games")); button("OK"); assertNull(sheet());
        end(); clear(new File(files(), "Games")); clear(new File(files(), "Cards")); new File(files(), "player.json").delete();                   // the app was removed, and is here again
        start(UPRIGHT, "en", "gb");
        menu("Bring my saves back");
        String asks = chosen(copy);
        assertTrue(asks, asks.startsWith("Bring these saves back?") && asks.contains("Will come back: 3 games") && asks.contains("Waiting for your PC to send the game: 3 games"));
        draw("saves-3-come-back");
        assertNull(read("Games/" + folder("nes") + "/datas/Retro-Recomp.ini"));
        button("Cancel"); settle(); assertNull(sheet()); assertFalse(new File(files(), "saves-coming").exists());
        menu("Bring my saves back"); chosen(copy); tapYes("Bring back");
        assertTrue(said(), said().startsWith("Your saves are back")); draw("saves-4-back");
        assertEquals("sonic", read("Games/" + folder("sms") + "/datas/games/Sonic_the_Hedgehog-" + SONIC.substring(0, 12) + "/Sonic_the_Hedgehog-quicksave.state"));
        assertEquals("tetris", read("Games/" + folder("gb") + "/datas/games/Tetris-" + TETRIS.substring(0, 12) + "/Tetris-" + TETRIS.substring(0, 12) + ".sav"));
        button("OK"); menu("Bring my saves back"); assertEquals("Bring my saves back\nThese saves are all on this phone already.\nOK\n", chosen(copy));
    }
    void tapYes(String word) throws Exception { button(word); for (int i = 0; i < 300 && (sheet() == null || said().startsWith(Shared.say("copy_wait"))); ++i) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idle(); } settle(); }
    @Test public void aSaveThatIsHereIsReplacedOnlyWhenItIsTicked() throws Exception {
        for (String how : new String[] {UPRIGHT, LYING}) {
            File copy = copied(how, "en"); button("OK");
            String mario = "games/Super_Mario_Bros._3-" + MARIO.substring(0, 12) + ".sav", sonic = "games/Sonic_the_Hedgehog-" + SONIC.substring(0, 12) + "/Sonic_the_Hedgehog-quicksave.state";
            save("nes", mario, "mine", NOON - DAY); save("sms", sonic, "mine", NOON); save("nes", "Retro-Recomp.ini", "[NES.Video]\nsync=1\n", NOON);
            menu("Bring my saves back"); chosen(copy);
            assertTrue(said(), said().contains("Another save is on this phone") && said().contains("Super Mario Bros. 3\nNES\nHere: ") && !said().contains("Tetris"));
            tick("Super Mario Bros. 3");
            draw(how == UPRIGHT ? "saves-5-already-here" : "saves-6-already-here-sideways");
            RuntimeEnvironment.setQualifiers(how == UPRIGHT ? LYING : UPRIGHT); made.configurationChange(new Configuration(RuntimeEnvironment.getApplication().getResources().getConfiguration())); settle();
            assertEquals("a phone that is turned keeps the tick", 1, rows().stream().filter(View::isSelected).count());
            tapYes("Bring back");
            assertTrue(said(), said().startsWith("Your saves are back\n1 game\nKept as they were on this phone: 1 game"));
            assertEquals("mario", read("Games/" + folder("nes") + "/datas/" + mario)); assertEquals("mine", read("Games/" + folder("sms") + "/datas/" + sonic)); assertEquals("[NES.Video]\nsync=1\n", read("Games/" + folder("nes") + "/datas/Retro-Recomp.ini"));
            end(); made = null; clear(files());
        }
    }
    void tick(String title) throws Exception { for (View v : rows()) if (all(v, TextView.class).get(0).getText().toString().startsWith(title + "\n")) { tap(v); assertTrue(v.isSelected()); return; } throw new AssertionError(title); }
    @Test public void whatIsNoCopyChangesNothing() throws Exception {
        copied(UPRIGHT, "en"); button("OK");
        File other = new File(RuntimeEnvironment.getApplication().getCacheDir(), "other.zip"); write(other, "not a copy");
        String tetris = "Games/" + folder("gb") + "/datas/games/Tetris-" + TETRIS.substring(0, 12) + "/Tetris-" + TETRIS.substring(0, 12) + ".sav";
        menu("Bring my saves back"); assertTrue(said(), chosen(other).contains("This file is damaged, or is not a copy of saves. Nothing was changed.")); draw("saves-7-another-file"); button("OK");
        menu("Bring my saves back"); assertTrue(said(), chosen(new File(other.getPath() + "x")).contains("This file could not be read.")); button("OK");
        menu("Save a copy of my saves"); assertTrue(said(), chosen(new File(other, "no-such-place/copy.zip")).contains("The copy was not written.")); button("OK");
        assertEquals("tetris", read(tetris));
        save("gb", "games/Tetris-" + TETRIS.substring(0, 12) + "/huge.x", "", NOON);
        try (RandomAccessFile huge = new RandomAccessFile(new File(files(), tetris.replaceAll("[^/]*$", "huge.x")), "rw")) { huge.setLength((64L << 20) + 1); }
        menu("Save a copy of my saves"); assertTrue(said(), chosen(other).contains("The copy was not written.")); button("OK");
        try (InputStream in = new FileInputStream(other)) { assertEquals("the file he had is as it was", "not a copy", Shared.text(in)); }
        clear(new File(files(), "Games")); game("sms", "Sonic the Hedgehog", SONIC, true);
        menu("Save a copy of my saves"); settle();
        assertNull("no place is asked for nothing", shadowOf(app).getNextStartedActivityForResult()); assertTrue(said(), said().contains("No save on this phone yet.")); button("OK");
        save("cpc", "games/cpc-" + SONIC.substring(0, 12) + "/disk-1.dsk", "the disk ".repeat(20000), NOON);
        menu("Save a copy of my saves"); settle(); assertTrue(said(), chosen(other).contains("Holds the disks your Amstrad CPC games saved on: keep this file for yourself.")); draw("saves-8-amstrad"); button("OK");
        for (File one : RuntimeEnvironment.getApplication().getCacheDir().listFiles()) assertFalse(one.getName(), one.getName().startsWith("saves-"));
    }
    @Test public void aPlaceThatDoesNotAnswerIsLeft() throws Exception {
        File copy = copied(UPRIGHT, "en"); button("OK");
        java.util.concurrent.CountDownLatch closed = new java.util.concurrent.CountDownLatch(1);
        android.net.Uri cloud = android.net.Uri.parse("content://a.cloud/copy");
        shadowOf(app.getContentResolver()).registerInputStream(cloud, new InputStream() {
            @Override public int read() throws IOException { try { closed.await(); } catch (InterruptedException e) { } throw new IOException("closed"); }
            @Override public int read(byte[] to, int at, int n) throws IOException { return read(); }
            @Override public void close() { closed.countDown(); }
        });
        menu("Bring my saves back");
        shadowOf(app).receiveResult(shadowOf(app).getNextStartedActivityForResult().intent, android.app.Activity.RESULT_OK, new android.content.Intent().setData(cloud));
        settle(); assertTrue(said(), said().startsWith("One moment")); draw("saves-9-wait");
        RuntimeEnvironment.setQualifiers(LYING); made.configurationChange(new Configuration(RuntimeEnvironment.getApplication().getResources().getConfiguration())); settle();
        assertTrue("a phone that is turned still says it", said().startsWith("One moment"));
        button("Cancel"); assertNull(sheet());
        assertTrue("the place is let go", closed.await(5, java.util.concurrent.TimeUnit.SECONDS)); settle(); assertNull("and says nothing more", sheet());
        menu("Bring my saves back"); assertTrue(said(), chosen(copy).startsWith("Bring my saves back\nThese saves are all")); button("OK");
        press(KeyEvent.KEYCODE_BUTTON_X); assertNotNull("the app goes on", sheet());
    }
    /** A place that is slow to open, or that does not give back what it was given. */
    public static class Place extends android.content.ContentProvider {
        static File file, other; static java.util.concurrent.CountDownLatch go; static int asked;
        @Override public ParcelFileDescriptor openFile(android.net.Uri uri, String mode) throws FileNotFoundException {
            boolean reads = mode.equals("r");
            if (reads && go != null) try { go.await(); } catch (InterruptedException e) { }
            return ParcelFileDescriptor.open(reads && ++asked > 1 && other != null ? other : file, ParcelFileDescriptor.parseMode(mode));
        }
        @Override public boolean onCreate() { return true; }
        @Override public android.database.Cursor query(android.net.Uri u, String[] a, String b, String[] c, String d) { return null; }
        @Override public String getType(android.net.Uri u) { return null; }
        @Override public android.net.Uri insert(android.net.Uri u, android.content.ContentValues v) { return null; }
        @Override public int delete(android.net.Uri u, String a, String[] b) { return 0; }
        @Override public int update(android.net.Uri u, android.content.ContentValues v, String a, String[] b) { return 0; }
    }
    @Test public void aCopyHeHadIsNotTouchedByOneHeLeavesAndHeIsToldWhenItIsLost() throws Exception {
        copied(UPRIGHT, "en"); button("OK");
        Robolectric.setupContentProvider(Place.class, "a.place");
        android.net.Uri uri = android.net.Uri.parse("content://a.place/copy.zip");
        Place.file = new File(RuntimeEnvironment.getApplication().getCacheDir(), "had.zip"); write(Place.file, "the copy he had"); Place.asked = 0; Place.other = null; Place.go = new java.util.concurrent.CountDownLatch(1);
        menu("Save a copy of my saves"); settle();
        shadowOf(app).receiveResult(shadowOf(app).getNextStartedActivityForResult().intent, android.app.Activity.RESULT_OK, new android.content.Intent().setData(uri));
        for (int i = 0; i < 20 && !said().contains("Cancel"); ++i) settle();
        button("Cancel"); assertNull(sheet()); Place.go.countDown(); for (int i = 0; i < 5; ++i) settle();
        try (InputStream in = new FileInputStream(Place.file)) { assertEquals("the copy he had", Shared.text(in)); }
        assertNull(sheet());
        Place.go = null; Place.asked = 0; Place.other = new File(Place.file.getPath() + ".other"); write(Place.other, "something else");
        menu("Save a copy of my saves"); settle();
        shadowOf(app).receiveResult(shadowOf(app).getNextStartedActivityForResult().intent, android.app.Activity.RESULT_OK, new android.content.Intent().setData(uri));
        for (int i = 0; i < 40 && (sheet() == null || said().startsWith("One moment")); ++i) settle();
        assertTrue(said(), said().contains("If a copy was there before, it is no longer good"));
    }
    @Test public void nothingTickedIsSaidAsItIs() throws Exception {
        File copy = copied(UPRIGHT, "en"); button("OK");
        save("nes", "games/Super_Mario_Bros._3-" + MARIO.substring(0, 12) + ".sav", "mine", NOON - DAY); save("nes", "Retro-Recomp.ini", "[NES.Video]\nsync=1\n", NOON);
        menu("Bring my saves back"); chosen(copy); tapYes("Bring back");
        assertEquals("Nothing was replaced\nKept as they were on this phone: 1 game\nOK\n", said()); button("OK");
        save("nes", "games/Super_Mario_Bros._3-" + MARIO.substring(0, 12) + ".sav", "mario", NOON - 2 * DAY);
        menu("Bring my saves back"); assertTrue(said(), chosen(copy).contains("Other settings are on this phone.")); assertFalse(said().contains("Another save")); app.onBackPressed(); settle();
        save("nes", "games/Super_Mario_Bros._3-" + MARIO.substring(0, 12) + ".sav", "mine", NOON - DAY);
        menu("Bring my saves back"); chosen(copy); tick("NES"); tapYes("Bring back");
        assertEquals("The settings are back\nSettings: NES\nKept as they were on this phone: 1 game\nOK\n", said());
        assertEquals("[NES.Video]\nsync=2\n", read("Games/" + folder("nes") + "/datas/Retro-Recomp.ini"));
    }
    @Test public void theSavesInEveryLanguage() throws Exception {
        for (String language : new String[] {"en", "fr", "it", "es", "de", "zh", "ja", "ru"}) {
            File copy = copied(SMALL, language); whole(language); button(Shared.say("ok"));
            save("nes", "games/Super_Mario_Bros._3-" + MARIO.substring(0, 12) + ".sav", "mine", NOON - DAY); save("nes", "Retro-Recomp.ini", "[NES.Video]\nsync=1\n", NOON);
            clear(new File(files(), "Games/" + folder("gb") + "/datas"));
            menu(Shared.say("copy_back")); chosen(copy); whole(language); if (language.equals("fr") || language.equals("de")) draw("saves-small-" + language);
            java.lang.reflect.Method tell = Games.class.getDeclaredMethod("tell", String.class, String.class); tell.setAccessible(true);
            for (String word : new String[] {"copy_none", "copy_failed", "copy_wrong", "copy_newer", "copy_room", "copy_unread", "copy_lost", "back_same", "back_failed"}) for (String title : new String[] {"copy_make", "copy_back"}) { tell.invoke(app, title, Shared.say(word)); settle(); whole(language); }
            for (String title : new String[] {"back_done", "back_done_settings", "back_none", "copy_done"}) { tell.invoke(app, title, Shared.say("back_kept", "games", "3") + "\n" + Shared.say("back_settings_of", "machines", "NES, Game Boy") + "\n" + Shared.say("copy_done_text") + "\n\n" + Shared.say("copy_done_disk")); settle(); whole(language); }
            end(); made = null; clear(files());
        }
    }
    @Test public void aSmallLibraryAndNone() throws Exception {
        start(UPRIGHT, "en", "gg", "gg 2");
        tap(shown()); assertEquals(Arrays.asList("Favorites", "All machines", "Game Gear"), names(rows()));
        for (TextView t : all(sheet().rows, TextView.class)) assertNotEquals("one family: no heading", "Handhelds", t.getText().toString());
        draw("upright-one-machine"); tap(row("All machines")); assertEquals("All machines", name(shown()));
        end(); made = null;
    }
    @Test public void nothingYet() throws Exception {
        start(UPRIGHT, "en", "favorites");
        if (shown() != null) { tap(shown()); assertNotNull(sheet()); app.onBackPressed(); settle(); }
        assertNull(sheet());
    }
    // ---- an LCD handheld on the home screen

    /** What the widget says it is, drawn as the home screen does. */
    String onHome(int widget) { View v = shadowOf(app.getSystemService(android.appwidget.AppWidgetManager.class)).getViewFor(widget); return String.valueOf(v.findViewById(R.id.console).getContentDescription()); }
    void until(java.util.concurrent.Callable<Boolean> done) throws Exception { for (int i = 0; i < 250 && !done.call(); ++i) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idle(); } assertTrue(done.call()); }
    void panel(String title) throws Exception { Rect wall = place(all(screen(), Wall.class).get(0)); touch(wall.left + 180, wall.top + 180, 900); assertTrue(said(), said().startsWith(title)); }
    @Test public void aHandheldStandsOnTheHomeScreen() throws Exception {
        android.appwidget.AppWidgetManager home = RuntimeEnvironment.getApplication().getSystemService(android.appwidget.AppWidgetManager.class);
        for (boolean can : new boolean[] {true, false}) {
            shadowOf(home).setRequestPinAppWidgetSupported(can);
            start(UPRIGHT, "en", "gnw", "gnw 1", "nes 1");
            panel("Game 1");
            assertEquals(1, rowsSaying(Shared.say("over_home")).size()); assertEquals(can ? 1 : 0, rowsSaying(Shared.say("to_home")).size());
            app.onBackPressed(); settle(); end(); made = null;
        }
        start(UPRIGHT, "en", "nes", "gnw 1", "nes 1");
        panel("Game 1");
        assertEquals(1, rowsSaying(Shared.say("play")).size()); assertEquals(0, rowsSaying(Shared.say("over_home")).size() + rowsSaying(Shared.say("to_home")).size());
        int id = shadowOf(home).createWidget(Consoles.class, R.layout.console);
        until(() -> onHome(id).equals("Retro-Recomp"));                                     // the home screen has not said yet which game it is
        // the phone starts the app for the widget alone: nothing was read before
        Shared.machines.clear(); for (String name : new String[] {"byFolder", "own"}) { java.lang.reflect.Field f = Shared.class.getDeclaredField(name); f.setAccessible(true); if (name.equals("own")) f.set(null, null); else ((java.util.Map<?, ?>)f.get(null)).clear(); }
        android.content.Intent put = new android.content.Intent("com.retrorecomp.app.PUT").putExtra("key", "gnw:gnw1").putExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_ID, id);
        new Consoles().onReceive(app, put);
        until(() -> onHome(id).equals("Game 1"));
        assertEquals("gnw:gnw1", Consoles.game(app, id).key); assertNull(Consoles.game(app, id + 1));
        // its touch: the widget's number and no more
        shadowOf(home).getViewFor(id).findViewById(R.id.console).performClick();
        android.content.Intent open = shadowOf(RuntimeEnvironment.getApplication()).getNextStartedActivity();
        assertEquals(Open.class.getName(), open.getComponent().getClassName()); assertEquals(id, open.getIntExtra("widget", 0)); assertNull(open.getStringExtra("game"));
        // a word that is not ours names no file
        for (boolean here : new boolean[] {true, false}) {
            if (!here) { assertTrue(new File(files(), "Games/" + Play.HANDHELDS + "/Game 1").delete()); Consoles.again(app); until(() -> onHome(id).equals("Retro-Recomp")); }
            Open page = Robolectric.buildActivity(Open.class, new android.content.Intent(open).putExtra("game", files() + "/Games/Nintendo NES/Game 1")).create().get();
            until(page::isFinishing);
            android.content.Intent next = shadowOf(page).getNextStartedActivity();
            assertEquals(here ? Clear.class.getName() : Games.class.getName(), next.getComponent().getClassName());
            if (here) assertEquals(new File(files(), "Games/" + Play.HANDHELDS + "/Game 1"), new File(next.getStringExtra("game")));
        }
        // while the saves come back nothing is opened; then it is
        Games.moving = true;
        write(new File(files(), "Games/" + Play.HANDHELDS + "/Game 1"), "\u007fELF");
        Open waits = Robolectric.buildActivity(Open.class, new android.content.Intent(open)).create().get();
        for (int i = 0; i < 20; ++i) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idleFor(java.time.Duration.ofMillis(100)); }
        assertFalse(waits.isFinishing()); assertNull(shadowOf(waits).getNextStartedActivity());
        Games.moving = false;
        for (int i = 0; i < 50 && !waits.isFinishing(); ++i) { Thread.sleep(20); shadowOf(Looper.getMainLooper()).idleFor(java.time.Duration.ofMillis(100)); }
        assertEquals(Clear.class.getName(), shadowOf(waits).getNextStartedActivity().getComponent().getClassName());
        new Consoles().onDeleted(app, new int[] {id}); assertNull(Consoles.game(app, id));
    }
    @Test public void everyLanguageHasItsWordsWhole() throws Exception {
        for (String language : new String[] {"en", "fr", "it", "es", "de", "zh", "ja", "ru"}) for (String how : new String[] {SMALL, LYING}) {
            start(how, language, "gb", ALL);
            assertTrue(String.valueOf(shown().getContentDescription()).endsWith(Shared.say("systems")));
            tap(shown());
            for (TextView t : all(sheet(), TextView.class)) {
                assertFalse(language, t.getText().toString().trim().isEmpty());
                for (int i = 0; t.getLayout() != null && i < t.getLineCount(); ++i) assertEquals(language + ": " + t.getText(), 0, t.getLayout().getEllipsisCount(i));
            }
            if (how == LYING) { app.onBackPressed(); settle(); press(KeyEvent.KEYCODE_DPAD_DOWN); for (String word : new String[] {"play", "back", "systems", "actions"}) { TextView found = null; for (TextView t : all(screen(), TextView.class)) if (t.getText().toString().equals(Shared.say(word)) && t.isShown()) found = t; assertNotNull(language + " " + word, found); assertEquals(language + " " + word + " on one line", 1, found.getLineCount()); Rect at = place(found); assertTrue(language + " " + word, at.right <= screen().getWidth() && at.width() > 0); } draw("words-" + language); }
            end(); made = null;
        }
    }
}
'''
SDKS = {29: '10-', 35: '15-'}


def main(pictures, only=()):
    """`only`: the names of some tests, instead of all."""
    tools = Path(os.environ['RR_ROBOLECTRIC']).resolve()
    there = [level for level, name in SDKS.items() if list((tools / 'dl').glob(f'android-all-instrumented-{name}*.jar'))]
    if not there or not (BUILT / 'base.apk').is_file():
        raise SystemExit('RR_ROBOLECTRIC has no Android, or build_app.sh was not run.')
    if pictures:
        Path(pictures).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='rr-screens-', ignore_cleanup_errors=True) as made:
        made = Path(made)
        (made / 'com/android/tools').mkdir(parents=True)
        (made / 'Screens.java').write_text(re.sub(r'@Test (?=public void (\w+))', lambda one: one[0] if not only or one[1] in only else '', TEST).replace('@SDKS@', ', '.join(map(str, there))).replace('@DRAWN@', str(there[-1])), encoding='utf-8')
        # aapt2 left the manifest inside the application in its own form: Robolectric reads the text beside it, whose permissions and activities are enough
        shutil.copyfile(BUILT / 'AndroidManifest.xml', made / 'AndroidManifest.xml')
        shown = {'android_merged_manifest': made / 'AndroidManifest.xml', 'android_merged_assets': BUILT / 'assets', 'android_resource_apk': BUILT / 'base.apk', 'android_custom_package': 'com.retrorecomp.app'}
        (made / 'com/android/tools/test_config.properties').write_text(''.join(f'{name}={value.as_posix() if isinstance(value, Path) else value}\n' for name, value in shown.items()), encoding='utf-8')
        path = os.pathsep.join(map(str, [made, BUILT / 'classes', *sorted((tools / 'lib').glob('*.jar')), Path(os.environ['RR_ANDROID_CLASSES']).resolve()]))
        subprocess.run(['javac', '-nowarn', '-encoding', 'UTF-8', '-cp', path, '-d', str(made), str(made / 'Screens.java')], check=True)
        run = subprocess.run(['java', '-Xmx3g', '--enable-native-access=ALL-UNNAMED', *(f'--add-opens=java.base/{name}=ALL-UNNAMED' for name in ('java.io', 'java.lang', 'java.lang.reflect', 'java.net', 'java.nio', 'java.util')),
                              '-Drobolectric.offline=true', f'-Drobolectric.dependency.dir={tools / "dl"}', f'-Dpictures={Path(pictures).resolve() if pictures else ""}',
                              '-cp', path, 'org.junit.runner.JUnitCore', 'com.retrorecomp.app.Screens'], cwd=made, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
        said = '\n'.join(line for line in run.stdout.splitlines() if not re.match(r'\s+at (?!com\.retrorecomp)|WARNING:|\[Robolectric\]', line))
        print(said if len(said) < 12000 else said[:6000] + "\n...\n" + said[-6000:])
        return run.returncode


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else '', sys.argv[2:]))
