package com.retrorecomp.app;

import android.graphics.BitmapFactory;
import android.util.AtomicFile;
import android.util.Log;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import org.json.JSONException;
import org.json.JSONObject;

/** The games of the app's folder, as on a computer: Games/<Console>/<game>, its `datas` beside it, what the PC says of it in Cards/<Console>/<game>/{card.json,cover.png}. And what
 *  belongs to the player (player.json): favourites, last played, names, the order, the shelf left. A game is known by its machine and its dump's digest, never by a path, as on the PC. */
final class Library {
    static final class Game {
        File file, card, cover;
        Shared.Machine machine;                             // null: a folder no machine of the converter uses
        String console, key, name, title = "", sort = "";
        float shape;                                        // the cover's width by its height, 0 without one
        long size, converted, played;
        int contract;                                       // what it asks of the app (android_build.CONTRACT), 0 when it does not say
        boolean favorite, gun;
        String year = "", developer = "";
    }
    static final String[] ORDERS = {"by_played", "by_title", "by_date"};

    final List<Game> games = new ArrayList<>();
    private final File root;
    private final AtomicFile saved;
    private JSONObject player = new JSONObject();

    Library(File files) {
        root = files;
        saved = new AtomicFile(new File(files, "player.json"));
        try { player = new JSONObject(new String(saved.readFully(), StandardCharsets.UTF_8)); }
        catch (IOException none) { /* the first start */ }
        catch (JSONException broken) { Log.w("Retro-Recomp", "player.json is not read: a new one", broken); }
    }

    /** What the folder holds, read away from the screen's thread; take() then makes it the library. */
    List<Game> scan() { return scan(root, null); }
    /** One machine's games alone, by its folder's name; null: all. Nothing of the player's is read: another thread may be writing it. */
    static List<Game> scan(File root, String only) {
        List<Game> out = new ArrayList<>();
        File[] consoles = new File(root, "Games").listFiles(File::isDirectory);
        if (consoles == null) return out;
        for (File console : consoles) {
            if (only != null && !only.equals(console.getName())) continue;
            File[] found = console.listFiles(Library::isGame);
            if (found != null) for (File file : found) out.add(read(root, console.getName(), file));
        }
        return out;
    }
    void take(List<Game> found) {
        games.clear();
        for (Game g : found) if (g.file.exists()) { g.favorite = part("favorites").optBoolean(g.key); g.played = part("played").optLong(g.key); name(g, part("names").optString(g.key)); games.add(g); }
    }
    /** By what it holds: a title may well have a dot in it (« Dr. Mario »), and a file still arriving is no game. */
    private static boolean isGame(File file) {
        if (!file.isFile() || file.getName().startsWith(".") || file.getName().endsWith(".part")) return false;
        byte[] start = new byte[4];
        try (FileInputStream in = new FileInputStream(file)) { return in.read(start) == 4 && start[0] == 0x7F && start[1] == 'E' && start[2] == 'L' && start[3] == 'F'; }
        catch (IOException e) { return false; }
    }
    private static Game read(File root, String console, File file) {
        Game g = new Game();
        g.file = file; g.console = console; g.machine = Shared.machine(console); g.name = file.getName(); g.size = file.length(); g.converted = file.lastModified();
        g.card = new File(root, "Cards/" + console + "/" + file.getName());
        JSONObject card = new JSONObject();
        try (FileInputStream in = new FileInputStream(new File(g.card, "card.json"))) { card = new JSONObject(Shared.text(in)); }
        catch (IOException | JSONException none) { /* a game put here by hand: its file's name is enough */ }
        String identity = said(card, "identity", "");
        g.key = (g.machine == null ? console : g.machine.id) + ":" + (identity.isEmpty() ? file.getName() : identity);
        g.name = said(card, "title", g.name); g.year = said(card, "year", ""); g.developer = said(card, "developer", "");
        g.gun = card.optBoolean("gun"); g.contract = card.optInt("contract"); g.converted = card.optLong("converted", g.converted);
        g.cover = new File(g.card, "cover.png");
        BitmapFactory.Options size = new BitmapFactory.Options();
        size.inJustDecodeBounds = true;
        BitmapFactory.decodeFile(g.cover.getPath(), size);
        if (size.outWidth > 0 && size.outHeight > 0) g.shape = (float)size.outWidth / size.outHeight;
        return g;
    }
    private static String said(JSONObject card, String name, String without) { String s = card.isNull(name) ? "" : card.optString(name).trim(); return s.isEmpty() ? without : s; }
    /** The game as it is known now: a panel may hold the one of before the folder was read again. */
    Game now(Game g) { for (Game one : games) if (one.file.equals(g.file)) return one; return g; }
    private static void name(Game g, String chosen) { g.title = chosen.isEmpty() ? g.name : chosen; g.sort = plain(g.title); }
    /** For a search and an order: no accent, no capital. */
    static String plain(String text) { return Normalizer.normalize(text, Normalizer.Form.NFKD).replaceAll("\\p{M}+", "").toLowerCase(Locale.ROOT); }

    static final Comparator<Game> TITLE = (a, b) -> { int by = natural(a.sort, b.sort); return by != 0 ? by : a.key.compareTo(b.key); };
    /** Numbers by their value: « Sonic 2 » before « Sonic 10 ». */
    private static int natural(String a, String b) {
        int i = 0, j = 0;
        while (i < a.length() && j < b.length()) {
            char x = a.charAt(i), y = b.charAt(j);
            if (digit(x) && digit(y)) {
                int s = i, t = j;
                while (i < a.length() && digit(a.charAt(i))) ++i;
                while (j < b.length() && digit(b.charAt(j))) ++j;
                String n = a.substring(s, i).replaceFirst("^0+(?=.)", ""), m = b.substring(t, j).replaceFirst("^0+(?=.)", "");
                int by = n.length() != m.length() ? n.length() - m.length() : n.compareTo(m);
                if (by != 0) return by;
            } else { if (x != y) return x - y; ++i; ++j; }
        }
        return (a.length() - i) - (b.length() - j);
    }
    private static boolean digit(char c) { return c >= '0' && c <= '9'; }

    /** `shelf`: favorites, all, shoot, a console's folder, or ?words for a search. */
    List<Game> on(String shelf) {
        List<Game> out = new ArrayList<>();
        String[] asked = shelf.startsWith("?") ? plain(shelf.substring(1)).trim().split("\\s+") : null;
        for (Game g : games) {
            boolean in = asked != null ? !asked[0].isEmpty() : shelf.equals("all") || (shelf.equals("favorites") ? g.favorite : shelf.equals("shoot") ? g.gun : g.console.equals(shelf));
            if (in && asked != null) for (String word : asked) in &= g.sort.contains(word);
            if (in) out.add(g);
        }
        Comparator<Game> by = TITLE;
        if (order().equals("by_played")) by = Comparator.<Game>comparingLong(g -> -g.played).thenComparing(TITLE);
        if (order().equals("by_date")) by = Comparator.<Game>comparingLong(g -> -g.converted).thenComparing(TITLE);
        Collections.sort(out, by);
        return out;
    }

    private synchronized JSONObject part(String name) {
        JSONObject found = player.optJSONObject(name);
        if (found == null) try { player.put(name, found = new JSONObject()); } catch (JSONException e) { throw new IllegalStateException(e); }
        return found;
    }
    float number(String name) { return (float)player.optDouble(name, 0); }
    String kept(String name) { return player.optString(name); }
    synchronized void keep(String name, String value) { try { player.put(name, value); } catch (JSONException e) { throw new IllegalStateException(e); } save(); }
    String order() { String o = kept("order"); for (String one : ORDERS) if (one.equals(o)) return o; return ORDERS[0]; }
    void nextOrder() { for (int i = 0; i < ORDERS.length; ++i) if (ORDERS[i].equals(order())) { keep("order", ORDERS[(i + 1) % ORDERS.length]); return; } }

    void favorite(Game old) { Game g = now(old); g.favorite = !g.favorite; mark("favorites", g.key, g.favorite ? Boolean.TRUE : null); }
    void played(Game old) { Game g = now(old); g.played = System.currentTimeMillis(); mark("played", g.key, g.played); }
    void rename(Game old, String to) { Game g = now(old); String t = to.trim(); boolean own = t.isEmpty() || t.equals(g.name); name(g, own ? "" : t); mark("names", g.key, own ? null : t); }
    private synchronized void mark(String where, String key, Object value) { try { part(where).put(key, value); } catch (JSONException e) { throw new IllegalStateException(e); } save(); }
    private static final String[] MINE = {"favorites", "names", "played"};
    /** What a copy of the saves takes of the player. */
    synchronized JSONObject mine() { try { JSONObject out = new JSONObject(); for (String one : MINE) out.put(one, new JSONObject(part(one).toString())); return out; } catch (JSONException e) { throw new IllegalStateException(e); } }
    /** What a copy brings back: a favourite more, a name where the player gave none here, the later of two days. */
    synchronized void back(JSONObject told) {
        for (String one : MINE) {
            JSONObject from = told.optJSONObject(one), to = part(one);
            if (from != null) for (java.util.Iterator<String> all = from.keys(); all.hasNext(); ) {
                String key = all.next();
                try { if (one.equals("played")) to.put(key, Math.max(to.optLong(key), from.optLong(key))); else if (!to.has(key)) to.put(key, from.get(key)); } catch (JSONException e) { throw new IllegalStateException(e); }
            }
        }
        save();
    }
    private synchronized void save() {
        FileOutputStream out = null;
        try { out = saved.startWrite(); out.write(player.toString().getBytes(StandardCharsets.UTF_8)); saved.finishWrite(out); }
        catch (IOException e) { Log.w("Retro-Recomp", "player.json is not written", e); if (out != null) saved.failWrite(out); }
    }

    // ---- the computers that send games here (Link)

    String phoneName = "Android";
    synchronized String phone() {
        String id = kept("phone");
        if (id.isEmpty()) keep("phone", id = java.util.UUID.randomUUID().toString());
        return id;
    }
    synchronized List<String> computers() { List<String> out = new ArrayList<>(); part("computers").keys().forEachRemaining(out::add); return out; }
    /** The eight last ones: the word of a computer that is gone does not stay for ever. */
    synchronized void know(String token, String name) { List<String> old = computers(); if (old.size() >= 8) part("computers").remove(old.get(0)); mark("computers", token, name); }
    synchronized void forgetComputers() { player.remove("computers"); save(); }
    String app = "";
    /** What a computer said of a game that is here, null when it is not; a game put here by hand says nothing, so it can always be made again. */
    JSONObject card(String console, String file) {
        if (!new File(root, "Games/" + console + "/" + file).isFile()) return null;
        try (FileInputStream in = new FileInputStream(new File(root, "Cards/" + console + "/" + file + "/card.json"))) { return new JSONObject(Shared.text(in)); }
        catch (IOException | JSONException none) { return new JSONObject(); }
    }
    List<String> files(String console) {
        List<String> out = new ArrayList<>();
        File[] found = new File(root, "Games/" + console).listFiles(Library::isGame);
        if (found != null) for (File one : found) out.add(one.getName());
        return out;
    }

    /** The game and what the PC said of it go; its saves (`datas`) stay, and so do its favourite and its name, for the day it comes back. */
    boolean delete(Game g) {
        if (!g.file.delete() && g.file.exists()) return false;
        File[] card = g.card.listFiles();
        if (card != null) for (File one : card) if (!one.getName().equals("card.json")) one.delete();
        new File(g.card, "card.json").renameTo(new File(g.card, Calls.FORMER));
        g.card.delete();                                             // it stays when it holds that
        games.removeIf(one -> one.file.equals(g.file));
        return true;
    }
}
