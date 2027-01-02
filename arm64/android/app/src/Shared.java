package com.retrorecomp.app;

import android.content.Context;
import android.content.res.AssetManager;
import android.graphics.Typeface;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** What the converter and the app share (shared.py): the machines in their order, the words in eight languages, the themes, the font. */
final class Shared {
    static final class Machine { String id, folder, family; boolean icon; Object label; int order; }

    static final List<Machine> machines = new ArrayList<>();
    static final List<String> languages = new ArrayList<>(), themes = new ArrayList<>();
    static Typeface font;
    private static Typeface own;                             // the PC's font holds the words of the PC only: Chinese and Japanese read better in the phone's
    static String language = "en", theme = "pc";
    /** The theme's colours, by the names of the PC's window. */
    static int background, header, panel, button, border, line, text, muted, disabled, gold, onGold, selected;

    /** The theme of the computer: that of a player who chose none here. Until a computer said its colours, the first of the list. */
    static final String PC = "pc";
    /** The gold of a word on a chosen row, or the words' own colour in a theme where that gold would not be read there. */
    static int marked;

    private static JSONObject words, languageNames, pc;
    private static final Map<String, JSONObject> looks = new HashMap<>();
    private static final Map<String, Machine> byFolder = new HashMap<>();

    private Shared() { }

    static synchronized void load(Context app) {
        if (own != null) return;
        try {
            AssetManager from = app.getAssets();
            JSONArray all = new JSONArray(read(from, "machines.json"));
            for (int i = 0; i < all.length(); ++i) {
                JSONObject one = all.getJSONObject(i);
                Machine m = new Machine();
                m.id = one.getString("id"); m.folder = one.getString("folder"); m.family = one.getString("family"); m.icon = one.getBoolean("icon"); m.label = one.get("label"); m.order = i;
                machines.add(m); byFolder.put(m.folder, m);
            }
            JSONArray colours = new JSONArray(read(from, "themes.json"));
            for (int i = 0; i < colours.length(); ++i) { JSONObject one = colours.getJSONObject(i); themes.add(one.getString("name")); looks.put(one.getString("name"), one); }
            JSONObject said = new JSONObject(read(from, "words.json"));
            words = said.getJSONObject("words"); languageNames = said.getJSONObject("languages");
            for (java.util.Iterator<String> k = languageNames.keys(); k.hasNext(); ) languages.add(k.next());
            own = Typeface.createFromAsset(from, "ui.otf");
        } catch (IOException | JSONException e) { throw new IllegalStateException("the app is not whole", e); }
    }
    private static String read(AssetManager from, String name) throws IOException { try (InputStream in = from.open(name)) { return text(in); } }
    /** InputStream.readAllBytes() is there from Android 13 on. */
    static String text(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] some = new byte[8192];
        for (int n; (n = in.read(some)) > 0; ) out.write(some, 0, n);
        return new String(out.toByteArray(), StandardCharsets.UTF_8);
    }

    /** `wanted`: the player's choice, or empty for the phone's own language when the app speaks it. `look`: his theme, or empty for the computer's, whose
     *  colours are `kept` as Calls.look gave them. */
    static void choose(String wanted, String look, String kept) {
        pc = null;
        try { String good = kept.isEmpty() ? null : Calls.look(new JSONObject(kept)); if (good != null) pc = new JSONObject(good).getJSONObject("colours"); } catch (JSONException e) { /* the first of the list */ }
        String phone = Locale.getDefault().getLanguage();
        language = languages.contains(wanted) ? wanted : languages.contains(phone) ? phone : "en";
        font = language.equals("zh") || language.equals("ja") ? Typeface.DEFAULT : own;
        theme = looks.containsKey(look) ? look : PC;
        JSONObject c = colours(theme);
        background = colour(c, "background"); header = colour(c, "header"); panel = colour(c, "panel"); button = colour(c, "button"); border = colour(c, "border"); line = colour(c, "subtle_border");
        text = colour(c, "text"); muted = colour(c, "muted"); disabled = colour(c, "disabled"); gold = colour(c, "gold"); onGold = colour(c, "gold_text"); selected = colour(c, "selected");
        marked = contrast(gold, selected) >= 3 ? gold : text;
    }
    private static JSONObject colours(String look) { return !look.equals(PC) ? looks.get(look) : pc != null ? pc : looks.get(themes.get(0)); }
    private static int colour(JSONObject from, String name) { return 0xFF000000 | from.optInt(name); }
    static int colourOf(String look, String name) { return colour(colours(look), name); }
    /** Whether what the phone writes over the bar at the top is to be dark. */
    static boolean light() { return contrast(0xFF000000, header) > contrast(0xFFFFFFFF, header); }
    /** How well one colour is read on the other, 1 to 21 (WCAG 2), as the window reckons it. */
    static double contrast(int one, int other) { double a = luminance(one), b = luminance(other); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); }
    private static double luminance(int c) { return 0.2126 * part(c >> 16) + 0.7152 * part(c >> 8) + 0.0722 * part(c); }
    private static double part(int c) { double v = (c & 255) / 255.0; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }

    /** A word in the player's language; `values`: name, value, name, value... for its {places}. */
    static String say(String name, Object... values) {
        JSONObject mine = words.optJSONObject(language);
        String out = mine == null ? "" : mine.optString(name);
        for (int i = 0; i + 1 < values.length; i += 2) out = out.replace("{" + values[i] + "}", String.valueOf(values[i + 1]));
        return out;
    }
    static String languageName(String code) { return languageNames.optString(code, code); }
    static Machine machine(String folder) { return byFolder.get(folder); }
    static String label(Machine m) { return m.label instanceof JSONObject ? ((JSONObject)m.label).optString(language) : String.valueOf(m.label); }
}
