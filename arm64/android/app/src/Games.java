package com.retrorecomp.app;

import android.app.Activity;
import android.app.ActivityManager;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.File;
import java.util.Arrays;

/** The games of the app's folder, by console, as on a computer: files/Games/<Console>/<game>, its `datas` beside it. A finger, a pad's cross or a keyboard chooses. */
public class Games extends Activity {
    private static final int GOLD = 0xFFD4A737;
    private LinearLayout list;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        int side = dp(24);
        list.setPadding(side, dp(16), side, dp(32));
        ScrollView all = new ScrollView(this);
        all.setFitsSystemWindows(true);
        all.setBackgroundColor(0xFF101014);
        all.addView(list, new ViewGroup.LayoutParams(-1, -2));
        setContentView(all);
    }
    @Override protected void onResume() { super.onResume(); launched = false; fill(); }

    /** Every game runs in the one process `:game`, which ends with it: the one before may still be closing, and would take this one with it. */
    private void play(String game, String[] args, int tries) {
        starting = true;
        if (tries > 0 && closing()) { list.postDelayed(() -> play(game, args, tries - 1), 50); return; }
        starting = false;
        if (closing()) return;                               // still there after three seconds: it is no game that closes, and two cannot share it
        launched = true;
        startActivityForResult(new Intent(this, Play.class).putExtra("game", game).putExtra("args", args), 1);
    }
    private boolean starting, launched;                      // a second tap before the game covers the list starts nothing
    private boolean closing() {
        java.util.List<ActivityManager.RunningAppProcessInfo> all = getSystemService(ActivityManager.class).getRunningAppProcesses();
        if (all != null) for (ActivityManager.RunningAppProcessInfo one : all) if (one.processName.endsWith(":game")) return true;
        return false;
    }
    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (result == RESULT_OK && data != null && data.getStringExtra("game") != null) play(data.getStringExtra("game"), data.getStringArrayExtra("args"), 60);
    }

    private void fill() {
        list.removeAllViews();
        File games = new File(getFilesDir(), "Games");
        games.mkdirs();
        File[] consoles = games.listFiles(File::isDirectory);
        int shown = 0;
        if (consoles != null) {
            Arrays.sort(consoles);
            for (File console : consoles) {
                File[] found = console.listFiles(f -> f.isFile() && !f.getName().contains("."));
                if (found == null || found.length == 0) continue;
                Arrays.sort(found);
                TextView head = line(console.getName(), 15, GOLD);
                head.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
                head.setPadding(dp(4), dp(18), 0, dp(6));
                list.addView(head);
                for (File game : found) { list.addView(row(game)); ++shown; }
            }
        }
        if (shown == 0) { TextView none = line(getString(R.string.none), 18, 0xFFB8B8C0); none.setGravity(Gravity.CENTER); none.setPadding(0, dp(120), 0, 0); list.addView(none); }
    }
    private View row(File game) {
        TextView row = line(game.getName(), 19, 0xFFFFFFFF);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinHeight(dp(56));
        row.setPadding(dp(16), dp(8), dp(16), dp(8));
        row.setFocusable(true);
        StateListDrawable back = new StateListDrawable();
        back.addState(new int[] {android.R.attr.state_pressed}, plate(0xFF3A3322, GOLD));
        back.addState(new int[] {android.R.attr.state_focused}, plate(0xFF26262E, GOLD));
        back.addState(new int[] {}, plate(0xFF1B1B21, 0));
        row.setBackground(back);
        LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(-1, -2);
        at.bottomMargin = dp(8);
        row.setLayoutParams(at);
        row.setOnClickListener(v -> { if (!starting && !launched) play(game.getPath(), null, 60); });
        return row;
    }
    private GradientDrawable plate(int colour, int edge) { GradientDrawable d = new GradientDrawable(); d.setColor(colour); d.setCornerRadius(dp(10)); if (edge != 0) d.setStroke(dp(2), edge); return d; }
    private TextView line(String text, float size, int colour) { TextView t = new TextView(this); t.setText(text); t.setTextSize(size); t.setTextColor(colour); return t; }
    private int dp(float v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
