package com.retrorecomp.app;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import android.util.Log;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;

/** The way to an LCD handheld over the home screen (Clear), from its sign there (Consoles) or from its panel in the app. Nothing is seen of this page: it looks at what runs already, since one
 *  process holds one game, and a game open twice would lose the scores of one. */
public final class Open extends Activity {
    static final String WIDGET = "widget", GAME = "game";
    private final Handler later = new Handler(Looper.getMainLooper());

    /** From the app: the home screen comes first, so that it is what is seen behind. */
    static void home(Activity from, Library.Game g) {
        from.startActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        from.startActivity(new Intent(from, Open.class).putExtra(GAME, g.file.getPath()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
    }

    @Override protected void onCreate(Bundle state) { super.onCreate(state); overridePendingTransition(0, 0); look(getIntent()); }
    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); setIntent(i); look(i); }
    private void look(Intent i) {
        later.removeCallbacksAndMessages(null);
        // A sign says its number alone: the home screen may add words of its own to what it sends (the place of the sign is one), and no word of its can name a file.
        int widget = i.getIntExtra(WIDGET, 0);
        if (widget == 0) { open(i, new File(String.valueOf(i.getStringExtra(GAME)))); return; }
        new Thread(() -> { Library.Game g = Consoles.game(this, widget); later.post(() -> { if (!isDestroyed()) open(i, g == null || g.contract > Games.CONTRACT ? null : g.file); }); }, "open").start();
    }
    private void open(Intent i, File game) {
        if (game == null || !game.isFile()) { startActivity(new Intent(this, Games.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); finish(); return; }      // it was deleted, or asks for a newer app, which says so
        if (Games.moving) { later.postDelayed(() -> open(i, game), 100); return; }          // the saves come back: a game would read what is being replaced
        int here = process(this, ":clear");
        boolean same = here != 0 && game.getPath().equals(playing(this, ":clear"));
        // Neither is on the screen: this page is, and before it the home screen or the app. Out of sight, a handheld has written its scores (gw_main.c).
        if (here != 0 && !same) Process.killProcess(here);
        alone(this, game.getPath(), false);
        go(i, game, same, 60);
    }
    private void go(Intent i, File game, boolean same, int tries) {
        if (!same && process(this, ":clear") != 0 && tries > 0) { later.postDelayed(() -> go(i, game, false, tries - 1), 50); return; }
        Intent clear = new Intent(this, Clear.class).putExtra(GAME, game.getPath()).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_NO_ANIMATION | (same ? 0 : Intent.FLAG_ACTIVITY_CLEAR_TASK));
        clear.setSourceBounds(i.getSourceBounds());
        startActivity(clear);
        finish();
        overridePendingTransition(0, 0);
    }
    @Override protected void onDestroy() { later.removeCallbacksAndMessages(null); super.onDestroy(); }

    /** `game` is about to be read by one of the two processes: the other one, out of sight, leaves when it holds the same. It read the scores at its start and would write its own over newer ones.
     *  `clear`: the other is the one over the home screen. Its page goes with it: Android opens again a page whose process alone was ended, when its player comes back to it. */
    static void alone(Context c, String game, boolean clear) {
        String name = clear ? ":clear" : ":game";
        int there = process(c, name);
        boolean same = there != 0 && game.equals(playing(c, name));
        if (clear) away(c, same ? null : game);
        if (same) Process.killProcess(there);
    }
    /** What stands over the home screen leaves, whatever it is: its file or its scores are replaced. */
    static void leave(Context c) { away(c, null); int there = process(c, ":clear"); if (there != 0) Process.killProcess(there); }
    /** The page of `game` over the home screen, or of any (null), is taken off the phone's list of the last ones used. */
    private static void away(Context c, String game) {
        for (ActivityManager.AppTask one : c.getSystemService(ActivityManager.class).getAppTasks()) try {
            Intent of = one.getTaskInfo().baseIntent;
            if (of.getComponent() != null && of.getComponent().getClassName().equals(Clear.class.getName()) && (game == null || game.equals(of.getStringExtra(GAME)))) one.finishAndRemoveTask();
        } catch (RuntimeException gone) { /* it has just left */ }
    }
    private static int process(Context c, String name) {
        List<ActivityManager.RunningAppProcessInfo> all = c.getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (all != null) for (ActivityManager.RunningAppProcessInfo one : all) if (one.processName.endsWith(name)) return one.pid;
        return 0;
    }
    /** What each of the two processes plays, when that is a handheld: said by it at its start (Play), for the others. */
    static void plays(Activity page, String game) {
        try (FileOutputStream to = new FileOutputStream(note(page, page instanceof Clear ? ":clear" : ":game"))) { to.write((Process.myPid() + "\n" + game).getBytes(StandardCharsets.UTF_8)); }
        catch (IOException e) { Log.w("Retro-Recomp", "what is played", e); }
    }
    private static String playing(Context c, String name) {
        try (InputStream in = new FileInputStream(note(c, name))) {
            ByteArrayOutputStream all = new ByteArrayOutputStream();
            byte[] some = new byte[4096];
            for (int n; (n = in.read(some)) > 0; ) all.write(some, 0, n);
            String[] said = new String(all.toByteArray(), StandardCharsets.UTF_8).split("\n", 2);
            return said.length == 2 && said[0].equals(String.valueOf(process(c, name))) ? said[1] : "";          // another game's process says nothing, and the note is the one before's
        } catch (IOException none) { return ""; }
    }
    private static File note(Context c, String name) { return new File(c.getCacheDir(), "playing-" + name.substring(1)); }
}
