package com.retrorecomp.app;

import android.content.Context;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

/** What comes over the wall: a list of rows at the right (at the bottom of a phone upright), or a question in the middle. A tap beside it, or Back, closes it. */
final class Sheet extends FrameLayout {
    final LinearLayout rows;
    private final LinearLayout box;
    private final ScrollView all;
    private final int side, low;
    private final Runnable closed;
    boolean firm;                                                    // it stays until the app takes it away
    private View first, shown;                                       // where a pad begins; the row to have in sight at the opening

    /** `middle`: a question. `cover`: the game it is about, or null. */
    Sheet(Context c, boolean middle, Library.Game game, String title, String about, Runnable closed) {
        super(c);
        this.closed = closed;
        setBackgroundColor(0x99000000);
        setClickable(true); setFocusable(false);                     // a tap beside it closes it; a pad goes to its rows
        setOnClickListener(v -> close());
        boolean upright = getResources().getConfiguration().screenWidthDp < 600;
        box = column(c);
        box.setClickable(true); box.setFocusable(false);
        GradientDrawable back = plate(c, Shared.panel, middle ? Shared.gold : 0, middle ? 8 : 0);
        if (!middle && upright) back.setCornerRadii(new float[] {dp(c, 14), dp(c, 14), dp(c, 14), dp(c, 14), 0, 0, 0, 0});
        box.setBackground(back);
        rows = column(c);
        all = new ScrollView(c);
        all.setClipToPadding(false);
        LinearLayout inside = column(c);
        side = dp(c, middle ? 24 : 12); low = dp(c, middle ? 18 : 12);
        if (game != null && !upright) {                              // lying down: the cover and what is known of the game stand at the left of the rows
            inside.setOrientation(LinearLayout.HORIZONTAL);
            LinearLayout left = column(c);
            ImageView cover = new ImageView(c);
            cover.setScaleType(ImageView.ScaleType.FIT_START);
            cover.setAdjustViewBounds(true);
            cover.setImageBitmap(Pictures.of(c, game, dp(c, 150), () -> true, cover::setImageBitmap));
            cover.setMaxHeight(dp(c, 214));
            left.addView(cover, new LinearLayout.LayoutParams(dp(c, 150), -2));
            TextView known = words(c, about, 13, Shared.muted);
            known.setPadding(0, dp(c, 12), 0, 0); known.setLineSpacing(0, 1.15f);
            left.addView(known, new LinearLayout.LayoutParams(dp(c, 150), -2));
            LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(-2, -2);
            at.setMargins(dp(c, 8), dp(c, 8), dp(c, 12), dp(c, 8));
            inside.addView(left, at);
        }
        LinearLayout right = inside.getOrientation() == LinearLayout.HORIZONTAL ? column(c) : inside;
        if (right != inside) inside.addView(right, new LinearLayout.LayoutParams(0, -2, 1));
        if (title != null) {
            TextView head = words(c, title, middle ? 19 : 18, Shared.gold);
            head.setPadding(dp(c, middle ? 0 : 12), dp(c, 10), dp(c, middle ? 0 : 12), dp(c, about == null || game != null && !upright ? 8 : 2));
            head.setMaxLines(3); head.setEllipsize(TextUtils.TruncateAt.END);
            right.addView(head);
            if (about != null && (game == null || upright)) {
                TextView under = words(c, about.replace("\n", game == null ? "\n" : " · "), middle ? 15 : 13, middle ? Shared.text : Shared.muted);
                under.setPadding(dp(c, middle ? 0 : 12), 0, dp(c, middle ? 0 : 12), dp(c, middle ? 18 : 10)); under.setLineSpacing(0, 1.15f);
                right.addView(under);
            }
        }
        right.addView(rows);
        all.addView(inside);
        all.setPadding(side, dp(c, middle ? 14 : upright ? 0 : 10), side, low);
        LinearLayout.LayoutParams list = new LinearLayout.LayoutParams(-1, -2, middle ? 1 : 0);          // a long question gives way to its buttons
        if (!middle && upright) list.topMargin = dp(c, 10);          // a long list slides under the edge of the panel, not over it
        box.addView(all, list);
        LayoutParams at = middle ? new LayoutParams(Math.min(dp(c, 480), getResources().getDisplayMetrics().widthPixels - dp(c, 32)), -2, Gravity.CENTER)
            : upright ? new LayoutParams(-1, -2, Gravity.BOTTOM) : new LayoutParams(dp(c, game == null ? 360 : 480), -1, Gravity.END);
        if (middle) at.setMargins(0, dp(c, 16), 0, dp(c, 16));
        else if (upright) at.topMargin = dp(c, 48);
        if (!middle) {                                               // the thin gold edge of the PC's panels
            View edge = new View(c); edge.setBackgroundColor(Shared.gold);
            if (!upright) { box.setOrientation(LinearLayout.HORIZONTAL); box.addView(edge, 0, new LinearLayout.LayoutParams(dp(c, 2), -1)); ((LinearLayout.LayoutParams)all.getLayoutParams()).width = 0; ((LinearLayout.LayoutParams)all.getLayoutParams()).weight = 1; }
            else back.setStroke(dp(c, 1), Shared.gold);
        }
        addView(box, at);
    }

    /** One row of the list: its icon, its words, and at the right what it is set to. `main`: the one in gold. */
    TextView row(int icon, String text, String value, boolean main, Runnable act) {
        Context c = getContext();
        LinearLayout row = new LinearLayout(c);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(dp(c, 48));
        row.setPadding(dp(c, 12), dp(c, 4), dp(c, 12), dp(c, 4));
        row.setBackground(states(c, main ? Shared.gold : 0, main));
        row.setFocusable(true);
        int colour = main ? Shared.onGold : Shared.text;
        if (icon != 0) {
            ImageView mark = new ImageView(c);
            mark.setImageResource(icon); mark.setColorFilter(main ? Shared.onGold : Shared.gold);
            LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(dp(c, 22), dp(c, 22)); at.rightMargin = dp(c, 14);
            row.addView(mark, at);
        }
        row.addView(words(c, text, 15, colour), new LinearLayout.LayoutParams(0, -2, 1));
        TextView set = words(c, value == null ? "" : value, 14, main ? Shared.onGold : Shared.muted);
        set.setPadding(dp(c, 12), 0, 0, 0);
        row.addView(set);
        row.setOnClickListener(v -> act.run());
        rows.addView(row, new LinearLayout.LayoutParams(-1, -2));
        if (first == null) first = row;
        return set;
    }
    /** One entry of a list of systems: its picture (or `icon`), its name, how many games it has; `on`: the one on the screen now, where the list opens. */
    void pick(Shared.Machine machine, int icon, String text, int count, boolean on, Runnable act) {
        Context c = getContext();
        LinearLayout row = new LinearLayout(c);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(dp(c, 52));
        row.setPadding(dp(c, 12), dp(c, 4), dp(c, 12), dp(c, 4));
        row.setBackground(states(c, on ? Shared.selected : 0, false));
        row.setFocusable(true); row.setSelected(on);
        ImageView mark = new ImageView(c);
        mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
        if (icon != 0) { mark.setImageResource(icon); mark.setColorFilter(Shared.gold); int in = dp(c, 7); mark.setPadding(in, in, in, in); }
        else mark.setImageBitmap(Pictures.icon(c, machine, mark::setImageBitmap));
        LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(dp(c, 36), dp(c, 36)); at.rightMargin = dp(c, 14);
        row.addView(mark, at);
        TextView name = words(c, text, 16, on ? Shared.marked : Shared.text);
        name.setMaxLines(2); name.setEllipsize(TextUtils.TruncateAt.END);
        row.addView(name, new LinearLayout.LayoutParams(0, -2, 1));
        TextView many = words(c, String.valueOf(count), 14, on ? Shared.marked : Shared.muted);
        many.setPadding(dp(c, 12), 0, 0, 0);
        row.addView(many);
        row.setContentDescription(text + ", " + Shared.say(count == 1 ? "game" : "games", "count", count));
        row.setOnClickListener(v -> act.run());
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, -2); place.bottomMargin = dp(c, 2);
        rows.addView(row, place);
        if (first == null || on) first = row;
        if (on) shown = row;
    }
    /** A row with a box to tick, a second line under its words; `tick` is asked at each tap and says whether it is ticked now. */
    void tick(String text, String under, boolean on, java.util.function.BooleanSupplier tick) {
        View row = (View)row(on ? R.drawable.i_boxed : R.drawable.i_box, text, null, false, () -> { }).getParent();
        ImageView box = (ImageView)((LinearLayout)row).getChildAt(0);
        TextView words = (TextView)((LinearLayout)row).getChildAt(1);
        android.text.SpannableStringBuilder two = new android.text.SpannableStringBuilder(text).append("\n").append(under);
        two.setSpan(new android.text.style.ForegroundColorSpan(Shared.muted), text.length(), two.length(), 0); two.setSpan(new android.text.style.RelativeSizeSpan(0.82f), text.length(), two.length(), 0);
        words.setText(two); words.setLineSpacing(0, 1.15f);
        row.setSelected(on);
        row.setOnClickListener(v -> { boolean now = tick.getAsBoolean(); box.setImageResource(now ? R.drawable.i_boxed : R.drawable.i_box); row.setSelected(now); });
    }
    /** The name of a part of the list. */
    void part(String text) { TextView t = words(getContext(), text, 13, Shared.muted); t.setPadding(dp(getContext(), 12), dp(getContext(), 14), dp(getContext(), 12), dp(getContext(), 6)); rows.addView(t); }
    void rule() { View line = new View(getContext()); line.setBackgroundColor(Shared.line); LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(-1, Math.max(1, dp(getContext(), 1))); at.setMargins(dp(getContext(), 12), dp(getContext(), 6), dp(getContext(), 12), dp(getContext(), 6)); rows.addView(line, at); }
    TextView note(String text) { TextView t = words(getContext(), text, 13, Shared.muted); t.setPadding(dp(getContext(), 12), dp(getContext(), 10), dp(getContext(), 12), dp(getContext(), 4)); rows.addView(t); return t; }
    EditText field(String text) {
        EditText field = new EditText(getContext());
        field.setText(text); field.setSelectAllOnFocus(true); field.setSingleLine(true);
        dress(field);
        field.setBackground(plate(getContext(), Shared.header, Shared.border, 6));
        field.setPadding(dp(getContext(), 12), dp(getContext(), 10), dp(getContext(), 12), dp(getContext(), 10));
        rows.addView(field, new LinearLayout.LayoutParams(-1, -2));
        if (first == null) first = field;
        return field;
    }
    static void dress(EditText field) { field.setTypeface(Shared.font); field.setTextSize(16); field.setTextColor(Shared.text); field.setHintTextColor(Shared.muted); field.setHighlightColor(Shared.selected); }
    /** The buttons under a question (`middle`), the one that does it at the right, in gold; the other one is where a pad begins. */
    void buttons(String no, String yes, Runnable act) {
        Context c = getContext();
        LinearLayout line = new LinearLayout(c);
        line.setGravity(Gravity.END); line.setPadding(side, dp(c, 12), side, low);
        if (no != null) { View leave = button(c, no, false, this::close); line.addView(leave); if (first == null) first = leave; }
        if (yes != null) { View does = button(c, yes, true, act); line.addView(does); if (first == null) first = does; }
        if (first instanceof EditText) { line.setPadding(0, dp(c, 18), 0, 0); rows.addView(line, new LinearLayout.LayoutParams(-1, -2)); return; }          // the keyboard leaves little room: the field has it
        all.setPadding(side, all.getPaddingTop(), side, dp(c, 6));
        box.addView(line, new LinearLayout.LayoutParams(-1, -2));     // under the rows, always in sight
    }
    private static View button(Context c, String text, boolean main, Runnable act) {
        TextView b = words(c, text, 15, main ? Shared.onGold : Shared.text);
        b.setGravity(Gravity.CENTER); b.setMinHeight(dp(c, 48)); b.setMinWidth(dp(c, 88)); b.setPadding(dp(c, 20), 0, dp(c, 20), 0);
        b.setFocusable(true); b.setBackground(states(c, main ? Shared.gold : Shared.button, main)); b.setOnClickListener(v -> act.run());
        LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(-2, -2); at.leftMargin = dp(c, 12); b.setLayoutParams(at);
        return b;
    }

    void open(ViewGroup over) {
        over.addView(this, new LayoutParams(-1, -1));
        if (first != null) first.requestFocus();
        if (shown != null) getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {        // once its place is known, before it is seen
            @Override public boolean onPreDraw() {
                getViewTreeObserver().removeOnPreDrawListener(this);
                android.graphics.Rect at = new android.graphics.Rect(0, 0, shown.getWidth(), shown.getHeight());
                all.offsetDescendantRectToMyCoords(shown, at);
                all.scrollTo(0, at.centerY() - all.getHeight() / 2);                // the view keeps it inside its rows
                return true;
            }
        });
    }
    void close() { ViewGroup over = (ViewGroup)getParent(); if (over == null || firm) return; over.removeView(this); closed.run(); }
    /** The room the phone keeps for its bars: the panel goes under them, its rows do not. */
    void clear(int top, int right, int bottom) {
        if (isMiddle()) setPadding(0, top, 0, bottom);                // a question stands in the middle of what the keyboard leaves
        else all.setPadding(side, all.getPaddingTop(), side + (box.getOrientation() == LinearLayout.HORIZONTAL ? right : 0), low + bottom);
    }
    private boolean isMiddle() { return ((LayoutParams)box.getLayoutParams()).gravity == Gravity.CENTER; }

    static int dp(Context c, float v) { return Math.round(v * c.getResources().getDisplayMetrics().density); }
    static LinearLayout column(Context c) { LinearLayout l = new LinearLayout(c); l.setOrientation(LinearLayout.VERTICAL); return l; }
    static TextView words(Context c, String text, float size, int colour) { TextView t = new TextView(c); t.setText(text); t.setTextSize(size); t.setTextColor(colour); t.setTypeface(Shared.font); t.setIncludeFontPadding(false); return t; }
    static GradientDrawable plate(Context c, int colour, int edge, float round) { GradientDrawable d = new GradientDrawable(); d.setColor(colour); d.setCornerRadius(dp(c, round)); if (edge != 0) d.setStroke(dp(c, 1), edge); return d; }
    static Drawable states(Context c, int colour, boolean main) {
        StateListDrawable s = new StateListDrawable();
        GradientDrawable held = plate(c, main ? Shared.gold : Shared.selected, 0, 8), chosen = plate(c, main ? Shared.gold : Shared.selected, 0, 8);
        chosen.setStroke(dp(c, 2), main ? Shared.text : Shared.gold);
        if (main) held.setAlpha(200);
        s.addState(new int[] {android.R.attr.state_pressed}, held);
        s.addState(new int[] {android.R.attr.state_focused, android.R.attr.state_window_focused}, chosen);
        s.addState(new int[] {}, plate(c, colour, !main && colour != 0 ? Shared.border : 0, 8));
        return s;
    }
}
