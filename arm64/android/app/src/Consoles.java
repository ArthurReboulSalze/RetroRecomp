package com.retrorecomp.app;

import android.app.Activity;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.BroadcastReceiver;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.widget.RemoteViews;
import java.io.File;
import java.util.List;

/** An LCD handheld on the home screen: a widget that is the console's own picture, clear around it (console.png, from the PC). Android lets no widget be played, it has no finger held down: a
 *  touch opens the console where it stands (Open). Each one is known by its game's machine and dump, as in the library, never by a path. */
public class Consoles extends AppWidgetProvider {
    /** The same, for a console that is higher than it is wide: only the place it asks for at first is another. */
    public static final class Tall extends Consoles { }
    private static final String PUT = "com.retrorecomp.app.PUT", KEY = "key";
    private static final int MUTABLE = Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0;          // the home screen adds the widget's number, or its place

    static boolean can(Context c) { AppWidgetManager m = c.getSystemService(AppWidgetManager.class); return m != null && m.isRequestPinAppWidgetSupported(); }
    /** The phone asks its player, shows the picture, and lets him choose the place. */
    static void pin(Activity from, Library.Game g) {
        Bitmap picture = picture(g);
        Class<?> kind = picture != null && picture.getHeight() > picture.getWidth() ? Tall.class : Consoles.class;
        RemoteViews seen = new RemoteViews(from.getPackageName(), R.layout.console);
        show(seen, picture);
        Bundle more = new Bundle();
        more.putParcelable(AppWidgetManager.EXTRA_APPWIDGET_PREVIEW, seen);
        Intent put = new Intent(PUT, Uri.fromParts("game", g.key, null), from, kind).putExtra(KEY, g.key);
        from.getSystemService(AppWidgetManager.class).requestPinAppWidget(new ComponentName(from, kind), more, PendingIntent.getBroadcast(from, 0, put, PendingIntent.FLAG_UPDATE_CURRENT | MUTABLE));
    }

    private static SharedPreferences kept(Context c) { return c.getSharedPreferences("consoles", Context.MODE_PRIVATE); }
    /** The game of this widget, or null: it is not on the phone any more, or the home screen has not said yet which one it is. Reads files. */
    static Library.Game game(Context c, int widget) { return game(games(c), kept(c).getString(String.valueOf(widget), "")); }
    /** The phone may have started the app for its widgets alone: the machines are not known then, and a game's key begins with its machine. */
    private static List<Library.Game> games(Context c) { Shared.load(c.getApplicationContext()); return new Library(c.getFilesDir()).scan(Play.HANDHELDS); }
    private static Library.Game game(List<Library.Game> all, String key) { for (Library.Game g : all) if (g.key.equals(key)) return g; return null; }

    private static Bitmap picture(Library.Game g) {
        for (File one : g == null ? new File[0] : new File[] {new File(g.card, "console.png"), g.cover}) {
            BitmapFactory.Options o = new BitmapFactory.Options();
            o.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(one.getPath(), o);
            if (o.outWidth <= 0) continue;
            o.inJustDecodeBounds = false;
            for (o.inSampleSize = 1; Math.max(o.outWidth, o.outHeight) / o.inSampleSize > 640; ) o.inSampleSize *= 2;          // what is shown goes whole to the home screen, which takes no large one
            try { Bitmap read = BitmapFactory.decodeFile(one.getPath(), o); if (read != null) return read; } catch (OutOfMemoryError e) { Log.w("Retro-Recomp", one.getPath(), e); }
        }
        return null;
    }
    private static void show(RemoteViews v, Bitmap picture) { if (picture != null) v.setImageViewBitmap(R.id.console, picture); else v.setImageViewResource(R.id.console, R.mipmap.icon); }

    private static void draw(Context c, int[] widgets) {
        if (widgets.length == 0) return;
        List<Library.Game> all = games(c);
        SharedPreferences kept = kept(c);
        for (int id : widgets) try {
            Library.Game g = game(all, kept.getString(String.valueOf(id), ""));
            RemoteViews v = new RemoteViews(c.getPackageName(), R.layout.console);
            show(v, picture(g));
            v.setContentDescription(R.id.console, g == null ? "Retro-Recomp" : g.name);
            Intent open = new Intent(c, Open.class).putExtra(Open.WIDGET, id).setData(Uri.fromParts("widget", String.valueOf(id), null)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            v.setOnClickPendingIntent(R.id.console, PendingIntent.getActivity(c, 0, open, PendingIntent.FLAG_UPDATE_CURRENT | MUTABLE));
            c.getSystemService(AppWidgetManager.class).updateAppWidget(id, v);
        } catch (RuntimeException e) { Log.w("Retro-Recomp", "a console on the home screen", e); }
    }
    /** The library has changed: a game came, left, or has another picture. */
    static void again(Context c) {
        Context app = c.getApplicationContext();
        AppWidgetManager m = app.getSystemService(AppWidgetManager.class);
        if (m == null) return;                                       // a phone without widgets
        int[] wide = m.getAppWidgetIds(new ComponentName(app, Consoles.class)), tall = m.getAppWidgetIds(new ComponentName(app, Tall.class));
        if (wide.length + tall.length > 0) new Thread(() -> { draw(app, wide); draw(app, tall); }, "consoles").start();
    }

    @Override public void onReceive(Context c, Intent i) {
        if (!PUT.equals(i.getAction())) { super.onReceive(c, i); return; }
        int id = i.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, 0);
        if (id == 0) return;
        kept(c).edit().putString(String.valueOf(id), i.getStringExtra(KEY)).commit();
        onUpdate(c, null, new int[] {id});
    }
    @Override public void onUpdate(Context c, AppWidgetManager m, int[] widgets) {
        BroadcastReceiver.PendingResult held = goAsync();
        new Thread(() -> { try { draw(c.getApplicationContext(), widgets); } finally { if (held != null) held.finish(); } }, "consoles").start();
    }
    @Override public void onDeleted(Context c, int[] widgets) {
        SharedPreferences.Editor out = kept(c).edit();
        for (int id : widgets) out.remove(String.valueOf(id));
        out.apply();
    }
}
