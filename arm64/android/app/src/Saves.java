package com.retrorecomp.app;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.function.IntConsumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.zip.ZipOutputStream;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The player's saves in one file, out of the phone and back: what the games wrote in their `datas` (saves, quick states, last sessions, settings), the favourites and the names.
 *  Never a game, a BIOS, a picture, nor anything of a computer.
 *
 *  The file is a zip: manifest.json, manifest.sha256 (its digest), then f/1, f/2... The names of the files are in the manifest alone, and nobody's word is taken for them.
 *  A game is known by its machine and the start of its dump's digest, which every file it writes has in its name: a deleted game's saves are found without its card, and a save goes to
 *  its game whatever the title it was converted under.
 *
 *  Coming back: the file is copied beside, read whole and checked against its manifest before anything is changed (`open`); the player says what replaces what (`Plan`); then every
 *  file goes to its place by a rename, the one it replaces kept aside until the last (`bring`). The list of the renames is written first: an app killed in the middle undoes them at its
 *  next start (`mend`).
 *  Nothing of Android in this file: check_link.py and check_saves.py run it on a computer. */
final class Saves {
    static final Object LOCK = new Object();                            // the saves are moved by one at a time: here, and by a game that comes under another title (Calls)
    static final int VERSION = 1, MOST_FILES = 20000;
    static final long MOST = 1L << 30, MOST_OF_ONE = 64L << 20, MOST_TEXT = 8L << 20, SPARE = 32L << 20;          // bytes: of a copy, one save, its manifest; what stays free on the phone
    private static final String FORMAT = "retro-recomp-saves", STAGE = "saves-coming", JOURNAL = "journal.json", INI = "Retro-Recomp.ini", MANIFEST = "manifest.json", DIGEST = "manifest.sha256";
    private static final List<String> KINDS = List.of("games", "saves", "states", "profiles"), PLAYER = List.of("favorites", "names", "played");
    private static final Pattern OWNED = Pattern.compile("^(.+?)-([0-9a-f]{12})(?=\\.|$)"), DUMP = Pattern.compile("[0-9a-f]{12}"), IDENTITY = Pattern.compile("[0-9a-f]{12,128}"), SHA = Pattern.compile("[0-9a-f]{64}");
    private static final Pattern GAME_LINE = Pattern.compile("g[0-9a-f]{16}"), SECTION = Pattern.compile("(?i)resume|[^\\[\\]\\r\\n]{1,60}\\.frame");
    /** What a game leaves for a moment only: a file being written, a lock, the steps of its menu's Undo. */
    private static final Pattern PASSING = Pattern.compile(".*(\\.tmp.*|\\.part|\\.lock|\\.new|\\.swap|\\.undo\\d+(\\..*)?)");

    /** A copy that is not taken or not made, by the app's word for it (shared.py): nothing was changed. */
    static final class Refused extends IOException { final String word; Refused(String word, Object why) { super(String.valueOf(why)); this.word = word; } }
    private static Refused wrong(Object why) { return new Refused("copy_wrong", why); }

    /** One file of a game: where it is under `datas`; `at`: here, or its number in a copy. */
    private static final class One { String path, sha256; long size, time; File at; }
    /** What one game left, on this phone or in a copy. */
    static final class Kept {
        static final int NEW = 0, SAME = 1, OTHER = 2;                  // a copy's, against what the phone has
        String console, system = "", dump, identity = "", title = "", file = "";
        private final List<String> names = new ArrayList<>();           // what the names of its saves begin with (android_build.save_names); empty when nothing says it
        private final List<One> files = new ArrayList<>();
        boolean present;                                                // the game itself is here
        int state;
        long here, there;                                               // when each side was last written
        String id() { return console + "/" + dump; }
        private boolean has(String path) { for (One f : files) if (f.path.equals(path)) return true; return false; }
        private long last() { long t = 0; for (One f : files) t = Math.max(t, f.time); return t; }
    }
    /** A copy that was read whole, against what is on this phone. */
    static final class Plan {
        long made;
        final List<Kept> games = new ArrayList<>();
        final Set<String> newSettings = new TreeSet<>(), otherSettings = new TreeSet<>();          // by console: the phone has none, or has others
        private final Map<String, String> settings = new TreeMap<>();
        JSONObject player = new JSONObject();
        private String root = "";                                       // where its files were: a last session is named by it
        int count(int state) { int n = 0; for (Kept k : games) if (k.state == state) ++n; return n; }
        /** The saves that will wait for their game. */
        int waiting() { int n = 0; for (Kept k : games) if (k.state == Kept.NEW && !k.present) ++n; return n; }
    }
    /** What went into a copy. */
    static final class Made { int games; long bytes; }

    private final File root, stage;
    private final Function<String, String> system;                      // a console's folder -> its machine's name, null for one the converter does not know
    static volatile IntConsumer step = n -> { };                        // the check's own: called before each rename

    Saves(File root, Function<String, String> system) { this.root = root; this.system = system; stage = new File(root, STAGE); }

    // ---- small things

    private static List<File> list(File in) { File[] all = in.listFiles(); if (all == null) return new ArrayList<>(); Arrays.sort(all); return Arrays.asList(all); }
    private File datas(String console) { return new File(root, "Games/" + console + "/datas"); }
    private static String last(String path) { return path.substring(path.lastIndexOf('/') + 1); }
    private static MessageDigest sha() { try { return MessageDigest.getInstance("SHA-256"); } catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); } }
    private static String hex(byte[] of) { StringBuilder s = new StringBuilder(); for (byte b : of) s.append(String.format(Locale.ROOT, "%02x", b)); return s.toString(); }
    /** All of `in` into `out` (or nowhere), `most` bytes at most; its digest. */
    private static String pour(InputStream in, OutputStream out, long most) throws IOException {
        MessageDigest sum = sha();
        byte[] some = new byte[1 << 16];
        long all = 0;
        for (int n; (n = in.read(some)) >= 0; ) { if ((all += n) > most) throw wrong("larger than it may be"); sum.update(some, 0, n); if (out != null) out.write(some, 0, n); }
        return hex(sum.digest());
    }
    private static String digest(File of) throws IOException { try (InputStream in = new FileInputStream(of)) { return pour(in, null, Long.MAX_VALUE); } }
    private static byte[] bytes(InputStream in) throws IOException { ByteArrayOutputStream b = new ByteArrayOutputStream(); pour(in, b, MOST_TEXT); return b.toByteArray(); }
    private static String text(File of) throws IOException { if (!of.isFile()) return null; try (InputStream in = new FileInputStream(of)) { return new String(bytes(in), StandardCharsets.UTF_8); } }
    private static void write(File to, byte[] what) throws IOException { try (FileOutputStream out = new FileOutputStream(to)) { out.write(what); out.getFD().sync(); } }
    private static void write(File to, String what) throws IOException { write(to, what.getBytes(StandardCharsets.UTF_8)); }
    private static void clear(File what) { if (what.isDirectory()) for (File in : list(what)) clear(in); what.delete(); }
    private static List<String> strings(JSONArray from) { List<String> out = new ArrayList<>(); for (int i = 0; from != null && i < from.length(); ++i) out.add(from.optString(i)); return out; }

    // ---- what is on this phone

    /** Every game of a machine that is here or left something, and what the app knows of it. */
    private Map<String, Kept> known(String console) throws IOException {
        Map<String, Kept> found = new LinkedHashMap<>(), byFile = new HashMap<>();
        String machine = system.apply(console);
        for (boolean present : new boolean[] {true, false}) for (File card : list(new File(root, "Cards/" + console))) {
            if (present != new File(root, "Games/" + console + "/" + card.getName()).isFile()) continue;
            JSONObject said;
            try { String text = text(new File(card, present ? "card.json" : Calls.FORMER)); if (text == null) continue; said = new JSONObject(text); } catch (JSONException broken) { continue; }
            String identity = said.optString("identity");
            if (!IDENTITY.matcher(identity).matches() || found.containsKey(identity.substring(0, 12))) continue;
            Kept k = new Kept();
            k.dump = identity.substring(0, 12); k.identity = identity; k.file = card.getName(); k.title = said.optString("title", card.getName()); k.present = present;
            k.names.addAll(strings(said.optJSONArray("saves")));
            found.put(k.dump, k); byFile.put(k.file, k);
        }
        File datas = datas(console);
        for (String kind : KINDS) for (File one : list(new File(datas, kind))) {
            Kept k;
            if (kind.equals("profiles")) {                              // a game's own settings have its file's name, not its dump's
                if (!one.getName().endsWith(".ini") || (k = byFile.get(one.getName().substring(0, one.getName().length() - 4))) == null) continue;
            } else {
                Matcher m = OWNED.matcher(one.getName());
                if (!m.find()) continue;
                if ((k = found.get(m.group(2))) == null) { found.put(m.group(2), k = new Kept()); k.dump = m.group(2); k.title = m.group(1).replace('_', ' '); }
            }
            gather(k, one, kind + "/" + one.getName());
        }
        for (Kept k : found.values()) { k.console = console; k.system = machine == null ? "" : machine; k.here = k.last(); }
        return found;
    }
    private static void gather(Kept k, File one, String path) {
        if (one.isDirectory()) { if (path.split("/").length < 4) for (File in : list(one)) gather(k, in, path + "/" + in.getName()); return; }
        if (PASSING.matcher(one.getName()).matches() || !good(path)) return;
        One f = new One(); f.at = one; f.path = path; f.size = one.length(); f.time = one.lastModified();
        k.files.add(f);
    }
    /** A place under `datas` that a game may have: never a way out of it. */
    private static boolean good(String path) {
        String[] parts = path.split("/", -1);
        if (parts.length < 2 || parts.length > 4 || !KINDS.contains(parts[0])) return false;
        for (int i = 1; i < parts.length; ++i) if (!Calls.plain(parts[i])) return false;
        return parts[0].equals("profiles") ? parts.length == 2 && path.endsWith(".ini") : OWNED.matcher(parts[1]).find();
    }
    private static String dump(String path) { Matcher m = OWNED.matcher(path.split("/")[1]); return m.find() ? m.group(2) : ""; }

    // ---- a machine's settings: one file for all its games, in which some lines belong to one game alone

    /** « Resume last session » (rrhk_resume.inc) is named by the hash of the state's whole path, the picture's framing (rrhk_profile_switch.inc) by that of the game's file. What those of `k`,
     *  left under `there`, are called here for a game whose saves begin with `to` and whose file is `file`. */
    private Map<String, String> keys(Kept k, String there, List<String> to, String file) {
        Map<String, String> out = new HashMap<>();
        for (One f : k.files) for (String p = f.path; ; p = p.substring(0, p.lastIndexOf('.'))) { out.put(resume(there, k.console, p), resume(root.getPath(), k.console, under(p, k.system, k.names, to, file))); if (last(p).lastIndexOf('.') <= 0) break; }
        if (!k.file.isEmpty()) out.put(frame(k.file), frame(file));
        return out;
    }
    private static String resume(String root, String console, String path) {
        String whole = (root + "/Games/" + console + "/datas/" + path).replace('\\', '/');
        long hash = 0xcbf29ce484222325L;
        for (int i = 0, c; i < whole.length(); i += Character.charCount(c)) { c = whole.codePointAt(i); hash = (hash ^ Character.toLowerCase(c)) * 0x100000001b3L; }
        return String.format(Locale.ROOT, "g%016x", hash);
    }
    private static String frame(String file) {
        long hash = 1469598103934665603L;
        for (byte b : file.getBytes(StandardCharsets.UTF_8)) hash = (hash ^ (b & 255)) * 0x100000001b3L;
        return String.format(Locale.ROOT, "g%016x", hash);
    }
    private static String section(String line, String now) { String s = line.trim(); if (!s.startsWith("[")) return now; int end = s.indexOf(']'); return end < 0 ? "" : s.substring(1, end).trim(); }
    /** The line's key and value, or null for one that sets nothing. */
    private static String[] pair(String line) { String s = line.trim(); int at = s.indexOf('='); return at <= 0 || s.startsWith(";") || s.startsWith("#") || s.startsWith("[") ? null : new String[] {s.substring(0, at).trim(), s.substring(at + 1).trim()}; }
    /** {section, key, value} of each line that sets something. */
    private static List<String[]> lines(String ini) {
        List<String[]> out = new ArrayList<>();
        String in = "";
        for (String line : ini.split("\n")) { in = section(line, in); String[] p = pair(line); if (p != null) out.add(new String[] {in, p[0], p[1]}); }
        return out;
    }
    private static boolean ofOneGame(String section, String key) { return SECTION.matcher(section).matches() && GAME_LINE.matcher(key).matches(); }
    /** The settings without the lines of single games. */
    private static String common(String ini) {
        StringBuilder out = new StringBuilder();
        String in = "";
        for (String line : ini.split("\n")) { in = section(line, in); String[] p = pair(line); if (p == null || !ofOneGame(in, p[0])) out.append(line).append('\n'); }
        return out.toString();
    }
    private static Set<String> meaning(String ini) { Set<String> out = new HashSet<>(); for (String[] l : lines(common(ini))) out.add((l[0] + "\n" + l[1]).toLowerCase(Locale.ROOT) + "\n" + l[2]); return out; }
    private static String with(String ini, String section, String key, String value) {
        StringBuilder out = new StringBuilder();
        String in = "", said = key + "=" + value + "\n";
        boolean done = false;
        for (String line : ini.isEmpty() ? new String[0] : ini.split("\n")) {
            in = section(line, in);
            String[] p = pair(line);
            boolean mine = in.equalsIgnoreCase(section);
            if (mine && p != null && p[0].equalsIgnoreCase(key)) continue;
            out.append(line).append('\n');
            if (mine && p == null && !done && line.trim().startsWith("[")) { out.append(said); done = true; }
        }
        return done ? out.toString() : out.append("\n[").append(section).append("]\n").append(said).toString();
    }

    // ---- one game under two titles

    /** Where a file goes for a game whose saves begin with `to`, when they began with `from`; `file`: the game's own file, which names its settings. */
    private static String under(String path, String system, List<String> from, List<String> to, String file) {
        String[] parts = path.split("/");
        if (parts[0].equals("profiles")) return file.isEmpty() ? path : "profiles/" + file + ".ini";
        Matcher m = OWNED.matcher(parts[1]);
        if (!m.find()) return path;
        String was = m.group(1), now = was;
        int at = from.indexOf(was);
        if (at >= 0 && at < to.size()) now = to.get(at);
        else if (from.isEmpty() && !to.isEmpty() && !to.contains(was) && !was.equals(system)) now = to.get(0);        // nothing says how it was named: as this game names its own
        if (now.equals(was) || !Calls.plain(now)) return path;
        parts[1] = now + parts[1].substring(was.length());
        if (parts.length == 3 && parts[2].startsWith(was)) parts[2] = now + parts[2].substring(was.length());
        return String.join("/", parts);
    }
    private static String renamed(String ini, Map<String, String> keys) { for (Map.Entry<String, String> k : keys.entrySet()) ini = ini.replace(k.getKey() + "=", k.getValue() + "="); return ini; }

    /** A game that comes back from the computer under another title (Calls): what the former one left takes the names it looks for. None is ever written over. */
    void follow(String console, String identity, String file, List<String> to) throws IOException {
        if (!IDENTITY.matcher(identity).matches()) return;
        synchronized (LOCK) {
            Kept k = known(console).get(identity.substring(0, 12));
            if (k == null || !k.identity.equals(identity)) return;
            if (!k.present) new File(root, "Cards/" + console + "/" + k.file + "/" + Calls.FORMER).delete();
            if (k.names.isEmpty() || to.isEmpty()) return;
            File datas = datas(console), ini = new File(datas, INI);
            Map<String, String> keys = keys(k, root.getPath(), to, file);
            Map<String, Boolean> taken = new HashMap<>();
            boolean moved = false;
            for (One f : k.files) {
                String path = under(f.path, k.system, k.names, to, file), first = String.join("/", Arrays.copyOf(path.split("/"), 2));
                File there = new File(datas, path);
                if (path.equals(f.path) || taken.computeIfAbsent(first, one -> new File(datas, one).exists())) continue;          // a folder that is there is the other one's, whole
                there.getParentFile().mkdirs();
                boolean own = f.path.startsWith("profiles/");
                if (!f.at.renameTo(there)) continue;
                moved = true;
                if (own) replace(there, renamed(text(there), keys));
                f.at.getParentFile().delete();                          // when it was the last one there
            }
            String was = text(ini), now = was;
            if (moved && was != null) for (String[] l : lines(was)) if (ofOneGame(l[0], l[1]) && !keys.getOrDefault(l[1], l[1]).equals(l[1])) now = with(now, l[0], keys.get(l[1]), l[2]);
            if (now != null && !now.equals(was)) replace(ini, now);
        }
    }
    private static void replace(File what, String by) throws IOException {
        File made = new File(what.getPath() + ".part");
        write(made, by);
        if (!made.renameTo(what)) made.delete();
    }

    // ---- out of the phone

    /** Writes the copy: null when no game left anything. `player`: Library.mine(). */
    Made copy(OutputStream to, JSONObject player, String app) throws IOException {
        synchronized (LOCK) {
            Made made = new Made();
            List<File> files = new ArrayList<>();
            List<String> sums = new ArrayList<>();
            List<String> consoles = new ArrayList<>();
            JSONArray games = new JSONArray(), settings = new JSONArray();
            byte[] manifest;
            try {
                for (File folder : list(new File(root, "Games"))) {
                    String console = folder.getName();
                    if (!folder.isDirectory() || !Calls.plain(console)) continue;
                    for (Kept k : known(console).values()) {
                        if (k.files.isEmpty()) continue;
                        JSONArray all = new JSONArray();
                        for (One f : k.files) {
                            if (f.size > MOST_OF_ONE) throw new Refused("copy_failed", f.path + " is too large");
                            all.put(entry(f.at, files, sums, made).put("path", f.path));
                        }
                        games.put(new JSONObject().put("console", console).put("system", k.system).put("dump", k.dump).put("identity", k.identity).put("title", k.title).put("file", k.file)
                            .put("saves", new JSONArray(k.names)).put("files", all));
                        ++made.games;
                    }
                    if (new File(datas(console), INI).isFile()) consoles.add(console);
                }
                for (String console : consoles) settings.put(entry(new File(datas(console), INI), files, sums, made).put("console", console));          // after the games', as they are read
                if (made.games == 0) return null;
                JSONObject mine = new JSONObject();
                for (String part : PLAYER) if (player.optJSONObject(part) != null) mine.put(part, player.getJSONObject(part));
                manifest = new JSONObject().put("format", FORMAT).put("version", VERSION).put("app", app).put("made", System.currentTimeMillis()).put("root", root.getPath()).put("games", games).put("settings", settings).put("player", mine)
                    .toString().getBytes(StandardCharsets.UTF_8);
            } catch (JSONException e) { throw new IllegalStateException(e); }
            if (files.size() > MOST_FILES || made.bytes > MOST - SPARE || manifest.length > MOST_TEXT) throw new Refused("copy_failed", "more than a copy holds");
            ZipOutputStream zip = new ZipOutputStream(to);
            put(zip, MANIFEST, manifest); put(zip, DIGEST, hex(sha().digest(manifest)).getBytes(StandardCharsets.US_ASCII));
            for (int i = 0; i < files.size(); ++i) {
                zip.putNextEntry(new ZipEntry("f/" + (i + 1)));
                try (InputStream in = new FileInputStream(files.get(i))) { if (!pour(in, zip, MOST_OF_ONE).equals(sums.get(i))) throw new Refused("copy_failed", files.get(i) + " changed meanwhile"); }
                zip.closeEntry();
            }
            zip.finish(); zip.flush();
            return made;
        }
    }
    private static JSONObject entry(File one, List<File> files, List<String> sums, Made made) throws IOException, JSONException {
        String sum = digest(one);
        files.add(one); sums.add(sum); made.bytes += one.length();
        return new JSONObject().put("size", one.length()).put("time", one.lastModified()).put("sha256", sum);
    }
    private static void put(ZipOutputStream zip, String name, byte[] what) throws IOException { zip.putNextEntry(new ZipEntry(name)); zip.write(what); zip.closeEntry(); }

    // ---- back

    /** Reads a copy whole, beside what is here, and changes nothing. What it says is refused as soon as one byte is not what its manifest says. */
    Plan open(InputStream from) throws IOException {
        synchronized (LOCK) {
            mend();
            if (!stage.mkdirs() && !stage.isDirectory()) throw new Refused("copy_room", stage);
            boolean good = false;
            try { Plan p = read(from); good = true; return p; }
            catch (Refused e) { throw e; }
            catch (IOException e) { throw root.getUsableSpace() < SPARE / 2 ? new Refused("copy_room", e) : wrong(e); }
            catch (Exception | StackOverflowError e) { throw wrong(e); }
            finally { if (!good) clear(stage); }
        }
    }
    /** Whether a file is a copy this app would take: read whole, nothing kept. The one just written, before anybody relies on it. */
    void check(InputStream from) throws IOException { open(from); drop(); }
    /** The player brings nothing back. */
    void drop() { synchronized (LOCK) { if (!new File(stage, JOURNAL).exists()) clear(stage); } }

    private Plan read(InputStream from) throws IOException, JSONException {
        File whole = new File(stage, "copy.zip");
        try (FileOutputStream out = new FileOutputStream(whole)) {
            byte[] some = new byte[1 << 16];
            long all = 0, room = root.getUsableSpace() - SPARE;
            for (int n; (n = from.read(some)) >= 0; ) {
                if ((all += n) > MOST) throw wrong("larger than a copy");
                if (all > room) throw new Refused("copy_room", room);
                out.write(some, 0, n);
            }
        }
        Plan p = new Plan();
        List<One> files = new ArrayList<>();
        try (ZipFile zip = new ZipFile(whole)) {
            byte[] manifest = bytes(entry(zip, MANIFEST));
            if (!hex(sha().digest(manifest)).equals(new String(bytes(entry(zip, DIGEST)), StandardCharsets.US_ASCII))) throw wrong("its manifest is damaged");
            JSONObject told = new JSONObject(new String(manifest, StandardCharsets.UTF_8));
            if (!told.optString("format").equals(FORMAT)) throw wrong("another format");
            if (told.getInt("version") > VERSION) throw new Refused("copy_newer", told.getInt("version"));
            p.made = told.getLong("made"); p.root = told.getString("root");
            if (p.root.length() > 1000) throw wrong("its root");
            JSONArray games = told.getJSONArray("games"), settings = told.getJSONArray("settings");
            Set<String> seen = new HashSet<>();
            for (int i = 0; i < games.length(); ++i) { Kept k = game(games.getJSONObject(i), files); if (!seen.add(k.id())) throw wrong(k.id() + " twice"); p.games.add(k); }
            int own = files.size();
            List<String> consoles = new ArrayList<>();
            for (int i = 0; i < settings.length(); ++i) {
                String console = settings.getJSONObject(i).getString("console");
                if (!Calls.plain(console) || consoles.contains(console)) throw wrong("settings of " + console);
                consoles.add(console); file(settings.getJSONObject(i), files);
            }
            p.player = player(told.getJSONObject("player"));
            long all = 0;
            for (One f : files) all += f.size;
            if (files.size() > MOST_FILES || all > MOST || zip.size() != files.size() + 2) throw wrong(zip.size() + " files, " + files.size() + " told");
            if (all > root.getUsableSpace() - SPARE) throw new Refused("copy_room", all);
            File fresh = new File(stage, "new");
            fresh.mkdirs();
            for (int i = 0; i < files.size(); ++i) {
                One f = files.get(i);
                f.at = new File(fresh, String.valueOf(i + 1));
                String sum;
                try (InputStream in = entry(zip, "f/" + (i + 1)); FileOutputStream out = new FileOutputStream(f.at)) { sum = pour(in, out, f.size); out.getFD().sync(); }
                if (!sum.equals(f.sha256) || f.at.length() != f.size) throw wrong("file " + (i + 1) + " is damaged");
            }
            for (int i = 0; i < consoles.size(); ++i) p.settings.put(consoles.get(i), text(files.get(own + i).at));
        }
        whole.delete();
        weigh(p);
        return p;
    }
    private static InputStream entry(ZipFile zip, String name) throws IOException { ZipEntry e = zip.getEntry(name); if (e == null || e.isDirectory()) throw wrong("no " + name); return zip.getInputStream(e); }
    private static One file(JSONObject told, List<One> files) throws IOException, JSONException {
        One f = new One();
        f.size = told.getLong("size"); f.sha256 = told.getString("sha256"); f.time = Math.max(0, Math.min(told.getLong("time"), System.currentTimeMillis()));
        if (f.size < 0 || f.size > MOST_OF_ONE || !SHA.matcher(f.sha256).matches()) throw wrong("a file of " + f.size);
        files.add(f);
        return f;
    }
    private static Kept game(JSONObject told, List<One> files) throws IOException, JSONException {
        Kept k = new Kept();
        k.console = told.getString("console"); k.system = told.getString("system"); k.dump = told.getString("dump"); k.identity = told.getString("identity"); k.file = told.getString("file");
        String title = told.getString("title"); k.title = title.substring(0, Math.min(200, title.length()));
        k.names.addAll(strings(told.getJSONArray("saves")));
        if (!Calls.plain(k.console) || !DUMP.matcher(k.dump).matches() || !k.identity.isEmpty() && !(IDENTITY.matcher(k.identity).matches() && k.identity.startsWith(k.dump)) || !k.file.isEmpty() && !Calls.plain(k.file)) throw wrong("a game of " + k.console);
        for (String name : k.names) if (!Calls.plain(name)) throw wrong("a save's name");
        JSONArray all = told.getJSONArray("files");
        Set<String> seen = new HashSet<>();
        for (int i = 0; i < all.length(); ++i) {
            One f = file(all.getJSONObject(i), files);
            f.path = all.getJSONObject(i).getString("path");
            boolean own = f.path.startsWith("profiles/");
            if (!good(f.path) || !seen.add(f.path) || !(own ? f.path.equals("profiles/" + k.file + ".ini") : dump(f.path).equals(k.dump))) throw wrong("the place of a file");
            k.files.add(f);
        }
        if (k.files.isEmpty()) throw wrong("a game without a save");
        k.there = k.last();
        return k;
    }
    /** The favourites, the names and the days played, and nothing else that a file says of the player. */
    private static JSONObject player(JSONObject told) throws IOException, JSONException {
        JSONObject out = new JSONObject();
        for (String part : PLAYER) {
            JSONObject from = told.optJSONObject(part), to = new JSONObject();
            if (from == null) continue;
            if (from.length() > MOST_FILES) throw wrong("too many " + part);
            for (java.util.Iterator<String> all = from.keys(); all.hasNext(); ) {
                String key = all.next();
                Object value = from.get(key);
                if (key.length() > 400 || !(part.equals("favorites") ? value instanceof Boolean : part.equals("names") ? value instanceof String && ((String)value).length() <= 400 : value instanceof Number)) throw wrong(part);
                to.put(key, value);
            }
            out.put(part, to);
        }
        return out;
    }

    /** Where the files of a copy's game go on this phone. */
    private static final class Way { Kept mine; List<String> to; String file; final Map<One, String> places = new LinkedHashMap<>(); }
    private Way way(Kept k, Map<String, Kept> known) throws IOException {
        Way w = new Way();
        w.mine = known.get(k.dump);
        if (w.mine != null && w.mine.present) { w.to = w.mine.names; w.file = w.mine.file; }
        else {                                                          // it waits for its game under the names it has: the game that comes gives it its own (follow)
            w.to = List.of(); w.file = w.mine != null && !w.mine.file.isEmpty() ? w.mine.file : k.file;
            if (w.mine == null || w.mine.file.isEmpty()) for (int n = 2; !w.file.isEmpty() && new File(root, "Cards/" + k.console + "/" + w.file).exists(); ++n) w.file = k.file + " (" + n + ")";
        }
        for (One f : k.files) w.places.put(f, under(f.path, k.system, k.names, w.to, w.file));
        if (new HashSet<>(w.places.values()).size() != w.places.size()) throw wrong("two saves of " + k.title + " have one name here");
        return w;
    }
    private void weigh(Plan p) throws IOException {
        Map<String, Map<String, Kept>> all = new HashMap<>();
        for (Kept k : p.games) {
            if (!all.containsKey(k.console)) all.put(k.console, known(k.console));
            Way w = way(k, all.get(k.console));
            k.present = w.mine != null && w.mine.present;
            k.here = w.mine == null ? 0 : w.mine.here;
            k.state = weigh(w);
        }
        for (Map.Entry<String, String> s : p.settings.entrySet()) {
            String mine = text(new File(datas(s.getKey()), INI));
            if (mine == null) p.newSettings.add(s.getKey()); else if (!meaning(mine).equals(meaning(s.getValue()))) p.otherSettings.add(s.getKey());
        }
    }
    private static int weigh(Way w) throws IOException {
        if (w.mine == null || w.mine.files.isEmpty()) return Kept.NEW;
        Map<String, One> here = new HashMap<>();
        for (One f : w.mine.files) here.put(f.path, f);
        for (Map.Entry<One, String> e : w.places.entrySet()) { One f = here.get(e.getValue()); if (f == null || f.size != e.getKey().size || !(f.path.startsWith("profiles/") || digest(f.at).equals(e.getKey().sha256))) return Kept.OTHER; }
        return Kept.SAME;
    }

    /** The renames, in the order they are done: what is replaced goes aside, then what is new takes its place. */
    private final class Moves {
        final JSONArray aside = new JSONArray(), in = new JSONArray();
        private int made;
        void aside(String place) { if (new File(root, place).exists()) aside.put(new JSONArray(List.of(place, STAGE + "/old/" + (aside.length() + 1)))); }
        void in(File from, String place) { in.put(new JSONArray(List.of(STAGE + "/new/" + from.getName(), place))); }
        void in(String text, String place) throws IOException { File f = new File(stage, "new/own" + ++made); write(f, text); in(f, place); }
    }
    /** Brings back what is new, and what the player chose (`games` by Kept.id, `settings` by console) in the place of what is here. All of it, or nothing. `player`: takes the favourites and the names. */
    void bring(Plan p, Set<String> games, Set<String> settings, Consumer<JSONObject> player) throws IOException {
        synchronized (LOCK) {
            try {
                Moves m = new Moves();
                Map<String, Map<String, Kept>> all = new HashMap<>();
                Map<String, Map<String, String>> keys = new TreeMap<>();
                for (Kept k : p.games) {
                    if (!all.containsKey(k.console)) all.put(k.console, known(k.console));
                    Way w = way(k, all.get(k.console));
                    int state = weigh(w);                               // as it is now: a save written since the question is not replaced without one
                    if (state == Kept.SAME || state == Kept.OTHER && !(k.state == Kept.OTHER && games.contains(k.id()))) continue;
                    String datas = "Games/" + k.console + "/datas/";
                    if (w.mine != null) for (One f : w.mine.files) m.aside(datas + f.path);
                    Map<String, String> own = keys(k, p.root, w.to, w.file);
                    for (Map.Entry<One, String> e : w.places.entrySet()) {
                        One f = e.getKey();
                        if (!f.path.startsWith("profiles/")) { f.at.setLastModified(f.time); m.in(f.at, datas + e.getValue()); }
                        else if (w.mine != null && w.mine.has(e.getValue()) || !new File(root, datas + e.getValue()).exists()) m.in(renamed(text(f.at), own), datas + e.getValue());
                    }
                    keys.computeIfAbsent(k.console, c -> new HashMap<>()).putAll(own);
                    if (!k.present && !k.identity.isEmpty() && !w.file.isEmpty()) {
                        String card = "Cards/" + k.console + "/" + w.file + "/" + Calls.FORMER;
                        m.aside(card);
                        m.in(new JSONObject().put("system", k.system).put("identity", k.identity).put("title", k.title).put("saves", new JSONArray(k.names)).toString(), card);
                    }
                }
                Set<String> consoles = new TreeSet<>(keys.keySet());
                consoles.addAll(p.settings.keySet());
                for (String console : consoles) {
                    String place = "Games/" + console + "/datas/" + INI, mine = text(new File(root, place)), theirs = p.settings.get(console), now = mine == null ? "" : mine;
                    if (theirs != null && (mine == null || p.otherSettings.contains(console) && settings.contains(console))) {
                        now = common(theirs);
                        if (mine != null) for (String[] l : lines(mine)) if (ofOneGame(l[0], l[1])) now = with(now, l[0], l[1], l[2]);
                    }
                    Map<String, String> own = keys.getOrDefault(console, Map.of());
                    if (theirs != null) for (String[] l : lines(theirs)) if (ofOneGame(l[0], l[1]) && own.containsKey(l[1])) now = with(now, l[0], own.get(l[1]), l[2]);
                    if (now.equals(mine == null ? "" : mine)) continue;
                    m.aside(place); m.in(now, place);
                }
                move(m, () -> player.accept(p.player));
            } catch (Exception e) {
                mend();
                throw e instanceof Refused ? (Refused)e : new Refused("back_failed", e);
            }
        }
    }
    private void move(Moves m, Runnable last) throws IOException, JSONException {
        File written = new File(stage, JOURNAL + ".part");
        new File(stage, "old").mkdirs();
        write(written, new JSONObject().put("aside", m.aside).put("in", m.in).toString());
        if (!written.renameTo(new File(stage, JOURNAL))) throw new IOException("the list is not written");
        int n = 0;
        for (JSONArray all : new JSONArray[] {m.aside, m.in}) for (int i = 0; i < all.length(); ++i) {
            step.accept(++n);
            File from = new File(root, all.getJSONArray(i).getString(0)), to = new File(root, all.getJSONArray(i).getString(1));
            to.getParentFile().mkdirs();
            if (to.exists() || !from.renameTo(to)) throw new IOException(to + " cannot be written");
        }
        step.accept(++n);
        last.run();
        if (!new File(stage, JOURNAL).delete()) throw new IOException("the list stays");
        clear(stage);
    }
    /** What an app killed in the middle of a return left: every rename that was done is undone, the last one first, so the phone has what it had. Asked again, it goes on. */
    void mend() throws IOException {
        synchronized (LOCK) {
            File journal = new File(stage, JOURNAL);
            String text = text(journal);
            if (text != null) try {
                JSONObject told = new JSONObject(text);
                for (String part : new String[] {"in", "aside"}) {
                    JSONArray all = told.getJSONArray(part);
                    for (int i = all.length() - 1; i >= 0; --i) {
                        File from = new File(root, all.getJSONArray(i).getString(0)), to = new File(root, all.getJSONArray(i).getString(1));
                        if (from.exists() || !to.exists()) continue;    // this one was not done, or is undone
                        from.getParentFile().mkdirs();
                        if (!to.renameTo(from)) throw new IOException(from + " is not put back");
                        for (File in = to.getParentFile(); part.equals("in") && !in.equals(root) && in.delete(); ) in = in.getParentFile();          // the folders made for it, while they are empty
                    }
                }
                if (!journal.delete()) throw new IOException("the list stays");
            } catch (JSONException e) { throw new IOException(e); }
            clear(stage);
        }
    }
}
