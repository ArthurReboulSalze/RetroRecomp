package com.retrorecomp.app;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import static com.retrorecomp.app.Sheet.dp;
import static com.retrorecomp.app.Sheet.words;

/** « My PC »: the number to type there the first time, then its games to tick. What goes on afterwards is Flow's, under the wall. */
final class FromPc extends LinearLayout {
    private final Link link;
    private final Runnable leave, start;
    private final LinearLayout bar, foot;
    private final FrameLayout body;
    private final TextView computer;
    private final List<Link.Offer> rows = new ArrayList<>();
    private final Set<String> ticked;
    private boolean listed;                                              // its games are shown
    private int pairs, lists;
    private final Set<String> seen = new HashSet<>();                     // the games offered already: a new list ticks none of them again
    private String address, number;                                      // the ones drawn: a Wi-Fi that comes brings the number, and a number serves once
    private TextView get;
    private BaseAdapter list;

    /** `ticked`: kept by the caller, for a screen that is drawn again. null: nothing chosen yet. */
    FromPc(Context c, Link link, Set<String> ticked, Runnable leave, Runnable start) {
        super(c);
        pairs = link.pairs();
        this.link = link; this.leave = leave; this.start = start; this.ticked = ticked == null ? new HashSet<>() : ticked;
        if (ticked != null) for (Link.Offer o : link.offers()) seen.add(o.dump());
        setOrientation(VERTICAL); setBackgroundColor(Shared.background); setClickable(true); setFocusable(false);
        bar = new LinearLayout(c); bar.setGravity(Gravity.CENTER_VERTICAL); bar.setBackgroundColor(Shared.header);
        ImageView back = new ImageView(c); back.setImageResource(R.drawable.i_back); back.setColorFilter(Shared.text); back.setScaleType(ImageView.ScaleType.CENTER);
        back.setContentDescription(Shared.say("back")); back.setFocusable(true); back.setBackground(Sheet.states(c, 0, false)); back.setOnClickListener(v -> leave.run());
        bar.addView(back, new LayoutParams(dp(c, 48), dp(c, 48)));
        bar.addView(words(c, Shared.say("pc"), 18, Shared.gold), new LayoutParams(0, -2, 1));
        computer = words(c, "", 14, Shared.muted); computer.setPadding(0, 0, dp(c, 16), 0); computer.setSingleLine(true);
        bar.addView(computer);
        addView(bar);
        View line = new View(c); line.setBackgroundColor(Shared.line); addView(line, new LayoutParams(-1, Math.max(1, dp(c, 1))));
        body = new FrameLayout(c); addView(body, new LayoutParams(-1, 0, 1));
        foot = new LinearLayout(c); foot.setGravity(Gravity.CENTER_VERTICAL | Gravity.END); foot.setBackgroundColor(Shared.header); foot.setVisibility(GONE); addView(foot);
        changed();
    }
    Set<String> ticked() { return ticked; }
    /** A pad's Start: past a long list, to its button. */
    void end() { if (foot.getVisibility() == VISIBLE) get.requestFocus(); }
    void clear(android.graphics.Insets edges) {
        bar.setPadding(edges.left, edges.top, edges.right, 0); body.setPadding(edges.left, 0, edges.right, foot.getVisibility() == VISIBLE ? 0 : edges.bottom);
        foot.setPadding(dp(getContext(), 16) + edges.left, dp(getContext(), 8), dp(getContext(), 16) + edges.right, dp(getContext(), 8) + edges.bottom);
    }

    /** The computer called, or went. */
    void changed() {
        if (link.pairs() != pairs) { pairs = link.pairs(); link.another = false; }          // the number was typed: its games come
        boolean here = link.here();
        computer.setText(here ? link.computer() : "");
        if (here && !link.another) { if (!listed || lists != link.lists()) games(); } else if (listed || body.getChildCount() == 0 || !java.util.Objects.equals(address, Link.address()) || !java.util.Objects.equals(number, link.number())) waiting();
    }

    private void waiting() {
        Context c = getContext();
        listed = false; foot.setVisibility(GONE); body.removeAllViews();
        LinearLayout all = Sheet.column(c); all.setGravity(Gravity.CENTER); all.setPadding(dp(c, 28), dp(c, 12), dp(c, 28), dp(c, 12));
        address = Link.address();
        number = link.number(address != null && (link.another || !link.known()));
        ImageView mark = new ImageView(c); mark.setImageResource(R.drawable.i_pc); mark.setColorFilter(Shared.gold); all.addView(mark, new LayoutParams(dp(c, 44), dp(c, 44)));
        TextView what = words(c, Shared.say(address == null ? "pc_wifi" : number != null ? "pc_number" : "pc_wait"), 16, Shared.text);
        what.setGravity(Gravity.CENTER); what.setLineSpacing(0, 1.15f); what.setPadding(0, dp(c, 14), 0, dp(c, 12)); all.addView(what, new LayoutParams(Math.min(dp(c, 440), getResources().getDisplayMetrics().widthPixels - dp(c, 56)), -2));
        if (number != null) {
            String end = String.format(java.util.Locale.ROOT, "%03d", Integer.parseInt(address.substring(address.lastIndexOf('.') + 1)));             // the end of this phone's address: the computer says the number there and nowhere else
            TextView code = words(c, number.substring(0, 3) + " " + number.substring(3) + " " + end, 40, Shared.gold); code.setLetterSpacing(.12f); code.setGravity(Gravity.CENTER); all.addView(code);
            TextView where = words(c, Shared.say("pc_address", "address", address), 13, Shared.muted); where.setPadding(0, dp(c, 12), 0, 0); where.setGravity(Gravity.CENTER); all.addView(where);
        } else if (address != null) {
            choice(all, "pc_other", Shared.gold, () -> link.another = true);
            choice(all, "pc_forget", Shared.muted, link::forget);
        }
        body.addView(all, new FrameLayout.LayoutParams(-1, -1));
        requestApplyInsets();
    }

    private void choice(LinearLayout all, String word, int color, Runnable act) {
        TextView t = words(getContext(), Shared.say(word), 15, color); t.setGravity(Gravity.CENTER); t.setMinHeight(dp(getContext(), 48)); t.setPadding(dp(getContext(), 16), 0, dp(getContext(), 16), 0);
        t.setFocusable(true); t.setBackground(Sheet.states(getContext(), 0, false)); t.setOnClickListener(v -> { act.run(); waiting(); }); all.addView(t);
    }

    private void games() {
        Context c = getContext();
        number = link.number(false);
        android.os.Parcelable place = listed && body.getChildAt(0) instanceof ListView ? ((ListView)body.getChildAt(0)).onSaveInstanceState() : null;          // a new list, under the same finger
        listed = true; lists = link.lists(); body.removeAllViews(); rows.clear();
        int same = 0, later = 0;
        for (boolean made : new boolean[] {true, false}) for (String state : new String[] {"update", "new"}) for (Link.Offer o : link.offers()) if (o.ready && o.here == made && o.state.equals(state)) rows.add(o);         // what comes at once is first
        for (Link.Offer o : link.offers()) if (!o.ready) ++later; else if (o.state.equals("same")) ++same;
        for (Link.Offer o : rows) if (seen.add(o.dump()) && o.tick) ticked.add(o.dump());          // what is here already is brought up to date unless told otherwise
        String rest = (same > 0 ? Shared.say("pc_same", "count", same) : "") + (same > 0 && later > 0 ? " · " : "") + (later > 0 ? Shared.say("pc_later", "count", later) : "");
        TextView note = words(c, rest, 13, Shared.muted); note.setPadding(dp(c, 20), dp(c, 14), dp(c, 20), dp(c, 18));
        if (rows.isEmpty()) {
            TextView none = words(c, Shared.say("pc_none") + (rest.isEmpty() ? "" : "\n" + rest), 16, Shared.text); none.setGravity(Gravity.CENTER); none.setLineSpacing(0, 1.3f);
            body.addView(none, new FrameLayout.LayoutParams(-1, -1)); foot.setVisibility(GONE); requestApplyInsets(); return;
        }
        ListView all = new ListView(c);
        all.setDivider(null); all.setSelector(Sheet.states(c, 0, false)); all.setItemsCanFocus(false);
        all.addFooterView(note, null, false);
        list = new BaseAdapter() {
            @Override public int getCount() { return rows.size() + 1; }
            @Override public Object getItem(int at) { return at; }
            @Override public long getItemId(int at) { return at; }
            @Override public View getView(int at, View old, ViewGroup parent) { Row r = old instanceof Row ? (Row)old : new Row(c); r.show(at == 0 ? null : rows.get(at - 1)); return r; }
        };
        all.setAdapter(list);
        if (place != null) all.onRestoreInstanceState(place);
        all.setOnItemClickListener((l, v, at, id) -> {
            if (at == 0) { boolean on = ticked.size() < rows.size(); ticked.clear(); if (on) for (Link.Offer o : rows) ticked.add(o.dump()); }
            else if (at <= rows.size() && !ticked.remove(rows.get(at - 1).dump())) ticked.add(rows.get(at - 1).dump());
            count(); list.notifyDataSetChanged();
        });
        body.addView(all, new FrameLayout.LayoutParams(-1, -1));
        foot.removeAllViews();
        get = words(c, "", 15, Shared.onGold); get.setGravity(Gravity.CENTER); get.setMinHeight(dp(c, 48)); get.setMinWidth(dp(c, 160)); get.setPadding(dp(c, 24), 0, dp(c, 24), 0);
        get.setFocusable(true); get.setBackground(Sheet.states(c, Shared.gold, true)); get.setOnClickListener(v -> go());
        foot.addView(get); foot.setVisibility(VISIBLE);
        count(); requestApplyInsets();
        if (!isInTouchMode()) all.requestFocus();
    }
    private int chosen() { int n = 0; for (Link.Offer o : rows) if (ticked.contains(o.dump())) ++n; return n; }
    private void count() { int n = chosen(); get.setText(Shared.say(n == 1 ? "pc_get_one" : "pc_get", "count", n)); get.setEnabled(n > 0); get.setAlpha(n > 0 ? 1 : .4f); }
    private void go() {
        List<Link.Offer> out = new ArrayList<>();
        for (Link.Offer o : rows) if (ticked.contains(o.dump())) out.add(o);
        if (out.isEmpty()) return;
        link.want(out); ticked.clear(); start.run();
    }

    private final class Row extends LinearLayout {
        private final ImageView box;
        private final TextView title, console, state;
        Row(Context c) {
            super(c);
            setGravity(Gravity.CENTER_VERTICAL); setMinimumHeight(dp(c, 56)); setPadding(dp(c, 20), dp(c, 6), dp(c, 20), dp(c, 6));
            box = new ImageView(c); box.setColorFilter(Shared.gold); LayoutParams at = new LayoutParams(dp(c, 24), dp(c, 24)); at.rightMargin = dp(c, 16); addView(box, at);
            LinearLayout both = Sheet.column(c); title = words(c, "", 15, Shared.text); console = words(c, "", 12, Shared.muted);
            for (TextView t : new TextView[] {title, console}) { t.setSingleLine(true); t.setEllipsize(TextUtils.TruncateAt.END); both.addView(t); }
            console.setPadding(0, dp(c, 3), 0, 0);
            addView(both, new LayoutParams(0, -2, 1));
            state = words(c, "", 13, Shared.muted); state.setPadding(dp(c, 12), 0, 0, 0); addView(state);
        }
        void show(Link.Offer o) {
            boolean on = o == null ? chosen() == rows.size() : ticked.contains(o.dump());
            box.setImageResource(on ? R.drawable.i_boxed : R.drawable.i_box);
            Shared.Machine m = o == null ? null : Shared.machine(o.console);
            title.setText(o == null ? Shared.say("pc_all", "count", rows.size()) : o.title);
            console.setText(m == null ? "" : Shared.label(m)); console.setVisibility(o == null ? GONE : VISIBLE);
            state.setText(o == null ? "" : Shared.say(o.state.equals("update") ? "pc_update" : "pc_new") + (o.here ? " · " + Shared.say("pc_ready") : "")); state.setTextColor(o != null && (o.here || o.state.equals("update")) ? Shared.gold : Shared.muted);
            setSelected(on);
        }
    }
}

/** Under the wall while games come: which one, where it stands and the last thing the computer said of it; a touch shows the lines before. Then what came of it. */
final class Flow extends LinearLayout {
    private final Link link;
    private final Runnable again, over;
    private final TextView title, text, line, log;
    private final LinearLayout buttons, last;
    private final ImageView fold;
    private final Steps steps;
    private boolean open;
    private String shown = "";

    /** The four steps of a game: those done, the one that runs, the ones to come. The computer cannot say how long a step takes: it moves, and has no figure; the sending has one. */
    private static final class Steps extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private int step;
        private float share;
        private boolean runs;
        Steps(Context c) { super(c); }
        void at(int step, float share, boolean runs) { this.step = step; this.share = share; this.runs = runs; invalidate(); }
        @Override protected void onDraw(Canvas c) {
            float gap = dp(getContext(), 5), w = (getWidth() - 3 * gap) / 4, h = getHeight(), r = h / 2;
            boolean moves = runs && step < 3 && android.animation.ValueAnimator.areAnimatorsEnabled();
            for (int i = 0; i < 4; ++i) {
                float x = i * (w + gap), from = 0, to = i < step ? w : 0;
                if (i == step && step == 3) to = w * share;
                else if (i == step) {                                // there and back, slower at both ends
                    float t = moves ? (float)(1 - Math.cos(android.os.SystemClock.uptimeMillis() % 2600 / 2600.0 * 2 * Math.PI)) / 2 : 0;
                    from = t * w * .55f; to = from + w * .45f;
                }
                paint.setColor(Shared.border); c.drawRoundRect(x, 0, x + w, h, r, r, paint);
                if (to > from) { paint.setColor(Shared.gold); c.drawRoundRect(x + from, 0, x + to, h, r, r, paint); }
            }
            if (moves && isShown()) postInvalidateDelayed(33);
        }
    }

    Flow(Context c, Link link, Runnable again, Runnable over) {
        super(c);
        this.link = link; this.again = again; this.over = over;
        setOrientation(VERTICAL); setBackgroundColor(Shared.header); setMinimumHeight(dp(c, 60)); setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout head = new LinearLayout(c), both = Sheet.column(c); head.setGravity(Gravity.CENTER_VERTICAL);
        title = words(c, "", 15, Shared.text); text = words(c, "", 13, Shared.muted); text.setPadding(0, dp(c, 3), 0, 0);
        title.setSingleLine(true); title.setEllipsize(TextUtils.TruncateAt.END); text.setMaxLines(2); both.addView(title); both.addView(text);
        head.addView(both, new LayoutParams(0, -2, 1));
        buttons = new LinearLayout(c); head.addView(buttons);
        addView(head);
        steps = new Steps(c); LayoutParams s = new LayoutParams(-1, dp(c, 5)); s.topMargin = dp(c, 8); s.rightMargin = dp(c, 14); addView(steps, s);
        last = new LinearLayout(c); last.setGravity(Gravity.CENTER_VERTICAL); last.setMinimumHeight(dp(c, 32));
        line = said(c); line.setSingleLine(true); line.setEllipsize(TextUtils.TruncateAt.END); last.addView(line, new LayoutParams(0, -2, 1));
        fold = new ImageView(c); fold.setColorFilter(Shared.muted); LayoutParams f = new LayoutParams(dp(c, 22), dp(c, 22)); f.rightMargin = dp(c, 10); last.addView(fold, f);
        log = said(c); log.setPadding(0, dp(c, 10), dp(c, 14), 0); log.setLineSpacing(0, 1.25f); addView(log); addView(last);         // the last line under the ones before it
        setOnClickListener(v -> { open = !open; changed(); });
        changed();
    }
    private static TextView said(Context c) { TextView t = words(c, "", 11, Shared.muted); t.setTypeface(android.graphics.Typeface.MONOSPACE); return t; }
    void clear(android.graphics.Insets edges) { setPadding(dp(getContext(), 20) + edges.left, dp(getContext(), 8), dp(getContext(), 12) + edges.right, dp(getContext(), 8) + edges.bottom); }
    private void button(String word, Runnable act) {
        TextView b = words(getContext(), Shared.say(word), 15, Shared.gold); b.setGravity(Gravity.CENTER); b.setMinHeight(dp(getContext(), 44)); b.setPadding(dp(getContext(), 14), 0, dp(getContext(), 14), 0);
        b.setFocusable(true); b.setBackground(Sheet.states(getContext(), 0, false)); b.setOnClickListener(v -> act.run()); buttons.addView(b);
    }
    private void buttons(String what) {
        if (what.equals(shown)) return;
        shown = what; buttons.removeAllViews();
        if (what.equals("going")) button("stop", () -> { link.stop(); changed(); });
        else if (what.equals("lost")) { button("pc_not_now", over); button("pc_again", again); }
        else button("close", over);
    }
    /** true while games are still to come. */
    boolean changed() {
        int got = link.received(), all = link.count();
        boolean going = link.going(), works = going && link.here();
        List<String> lines = link.lines();
        if (works) {
            title.setText(link.now().isEmpty() ? link.computer() : link.now());
            text.setText(Shared.say("pc_step", "number", Math.min(all, got + link.failed().size() + 1), "count", all) + (link.now().isEmpty() ? "" : " · " + Shared.say(link.step() == 3 ? "pc_coming" : "pc_step" + link.step())));
            buttons("going");
        } else if (going) { title.setText(Shared.say("pc_lost")); text.setText(Shared.say("pc_lost_text", "count", got)); buttons("lost"); }
        else {
            title.setText(Shared.say(got == 1 ? "pc_done_one" : "pc_done", "count", got)); text.setText(link.failed().isEmpty() ? "" : Shared.say("pc_failed", "titles", TextUtils.join(", ", link.failed())));
            buttons("done");
        }
        text.setVisibility(text.length() == 0 ? GONE : VISIBLE);
        steps.setVisibility(works ? VISIBLE : GONE); steps.at(link.step(), link.share(), works);
        boolean speaks = works && !lines.isEmpty();
        int most = getResources().getConfiguration().screenHeightDp < 480 ? 4 : 8;
        last.setVisibility(speaks ? VISIBLE : GONE); setClickable(speaks); setFocusable(speaks);
        log.setVisibility(speaks && open ? VISIBLE : GONE);
        if (speaks) {
            line.setText(lines.get(lines.size() - 1)); line.setTextColor(open ? Shared.text : Shared.muted); fold.setImageResource(open ? R.drawable.i_down : R.drawable.i_up);
            log.setText(TextUtils.join("\n", lines.subList(Math.max(0, lines.size() - 1 - most), lines.size() - 1)));
        }
        return going;
    }
}
