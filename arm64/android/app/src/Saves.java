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
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.function.BooleanSupplier;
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
 *  Never a game, a BIOS, a picture, nor anything of a computer; but a game that saves on its own disk leaves that disk, which is its save (Made.disk: the player is told).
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
    static final long MOST = 1L << 30, MOST_OF_ONE = 64L << 20, MOST_TEXT = 8L << 20, MOST_INI = 1L << 20, SPARE = 32L << 20;          // bytes: of a copy, one save, its manifest, one file of settings; what stays free on the phone
    private static final String FORMAT = "retro-recomp-saves", STAGE = "saves-coming", TURN = "saves-renamed", JOURNAL = "journal.json", INI = "Retro-Recomp.ini", MANIFEST = "manifest.json", DIGEST = "manifest.sha256";
    private static final List<String> KINDS = List.of("games", "saves", "states", "profiles"), PLAYER = List.of("favorites", "names", "played");
    private static final Pattern OWNED = Pattern.compile("^(.+?)-([0-9a-f]{12})(?=\\.|$)"), DUMP = Pattern.compile("[0-9a-f]{12}"), IDENTITY = Pattern.compile("[0-9a-f]{12,128}"), DISK = Pattern.compile("disk-\\d+\\.dsk.*"), SHA = Pattern.compile("[0-9a-f]{64}");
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
        private File former;                                            // what is said of a game that is not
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
    /** What came back: games, and machines whose settings took the place of others. */
    static final class Back { int games, settings; }
    /** What went into a copy. */
    static final class Made { int games; long bytes; boolean disk; }          // disk: a game that saves on its own disk (Amstrad CPC, native/disk_copies.inc) left that disk. The game makes that file only once it has written on it: a disk as it came is never here

    private final File root, stage, turn;                               // `turn`: of one game that changes its title, while a copy may wait for its answer
    private final Function<String, String> system;                      // a console's folder -> its machine's name, null for one the converter does not know
    static volatile IntConsumer step = n -> { };                        // the check's own: called before each rename

    Saves(File root, Function<String, String> system) { this.root = root; this.system = system; stage = new File(root, STAGE); turn = new File(root, TURN); }

    // ---- small things

    private static List<File> list(File in) { File[] all = in.listFiles(); if (all == null) return new ArrayList<>(); Arrays.sort(all); return Arrays.asList(all); }
    private File datas(String console) { return new File(root, "Games/" + console + "/datas"); }
    private static String last(String path) { return path.substring(path.lastIndexOf('/') + 1); }
    private static MessageDigest sha() { try { return MessageDigest.getInstance("SHA-256"); } catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); } }
    private static String hex(byte[] of) { StringBuilder s = new StringBuilder(); for (byte b : of) s.append(String.format(Locale.ROOT, "%02x", b)); return s.toString(); }
    /** All of `in` into `out` (or nowhere), `most` bytes at most; its digest. */
    static String pour(InputStream in, OutputStream out, long most) throws IOException {
        MessageDigest sum = sha();
        byte[] some = new byte[1 << 16];
        long all = 0;
        for (int n; (n = in.read(some)) >= 0; ) { if ((all += n) > most) throw wrong("larger than it may be"); sum.update(some, 0, n); if (out != null) out.write(some, 0, n); }
        return hex(sum.digest());
    }
    private static String digest(File of) throws IOException { try (InputStream in = new FileInputStream(of)) { return pour(in, null, Long.MAX_VALUE); } }
    private static byte[] bytes(InputStream in) throws IOException { ByteArrayOutputStream b = new ByteArrayOutputStream(); pour(in, b, MOST_TEXT); return b.toByteArray(); }
    private static byte[] bytes(File of, long most) throws IOException { if (!of.isFile()) return null; try (InputStream in = new FileInputStream(of)) { ByteArrayOutputStream b = new ByteArrayOutputStream(); pour(in, b, most); return b.toByteArray(); } }
    /** Settings, one letter for each byte: whatever they hold is written again as it was. Their keys are plain ASCII. */
    private static String ini(File of) throws IOException { byte[] all = bytes(of, 4 * MOST_INI); return all == null ? null : new String(all, StandardCharsets.ISO_8859_1); }
    /** A game's menus speak the app's language until the player chooses there, as those of a game a PC converts do (save_game_language, retrorecomp/paths.py): five languages, and
     *  English, their own, for the others. What is already chosen stays. */
    void speak(String console, String language) throws IOException {
        synchronized (LOCK) {
            File at = new File(datas(console), INI), part = new File(datas(console), INI + ".part");
            String now = at.isFile() ? ini(at) : "";
            if (!SPOKEN.contains(language) || now.startsWith("\u00ff\u00fe")) return;               // two bytes a letter: no game of a phone writes that
            for (String[] l : lines(now)) if (tongue(l)) return;
            datas(console).mkdirs();
            write(part, ini(with(now, "Interface", "language", language)));
            if (!part.renameTo(at)) throw new IOException(at + " was not written");
        }
    }
    private static final List<String> SPOKEN = Arrays.asList("fr", "it", "es", "de");
    private static boolean tongue(String[] line) { return line[0].equalsIgnoreCase("Interface") && line[1].equalsIgnoreCase("language"); }
    /** Nothing in it but the language the app gave: no settings of the player's. */
    private static boolean bare(String ini) { for (String[] l : lines(ini)) if (!tongue(l)) return false; return true; }
    private static void write(File to, byte[] what) throws IOException { try (FileOutputStream out = new FileOutputStream(to)) { out.write(what); out.getFD().sync(); } }
    private static byte[] ini(String what) { return what.getBytes(StandardCharsets.ISO_8859_1); }
    private static void clear(File what) { if (what.isDirectory()) for (File in : list(what)) clear(in); what.delete(); }
    /** Folders that nothing is left in. */
    private void tidy(File folder) { while (!folder.equals(root) && folder.delete()) folder = folder.getParentFile(); }
    private static List<String> strings(JSONArray from) { List<String> out = new ArrayList<>(); for (int i = 0; from != null && i < from.length(); ++i) out.add(from.optString(i)); return out; }

    // ---- what is on this phone

    /** Every game of a machine that is here or left something, and what the app knows of it. */
    private Map<String, Kept> known(String console) throws IOException {
        Map<String, Kept> found = new LinkedHashMap<>(), byFile = new HashMap<>();
        String machine = system.apply(console);
        for (boolean present : new boolean[] {true, false}) for (File card : list(new File(root, "Cards/" + console))) {
            boolean game = new File(root, "Games/" + console + "/" + card.getName()).isFile();
            if (present && !game) continue;
            File from = new File(card, present ? "card.json" : Calls.FORMER);
            JSONObject said;
            try { byte[] text = bytes(from, MOST_INI); if (text == null) continue; said = new JSONObject(new String(text, StandardCharsets.UTF_8)); } catch (IOException | JSONException broken) { continue; }
            String identity = said.optString("identity");
            if (!IDENTITY.matcher(identity).matches() || found.containsKey(identity.substring(0, 12))) continue;
            Kept k = new Kept();
            k.dump = identity.substring(0, 12); k.identity = identity; k.title = said.optString("title", card.getName()); k.present = present; k.system = said.optString("system");
            k.names.addAll(strings(said.optJSONArray("saves")));
            if (!present) k.former = from;
            if (present || !game) byFile.put(k.file = card.getName(), k);          // else another dump has taken its place: the settings of that name are the other's
            found.put(k.dump, k);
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
        for (Kept k : found.values()) { k.console = console; if (machine != null) k.system = machine; k.here = k.last(); }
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
     *  left under `there`, are called here for a game whose saves have these `names` and whose file is `file`. */
    private Map<String, String> keys(Kept k, String there, Map<String, String> names, List<String> to, String file) {
        Map<String, String> out = new HashMap<>();
        Set<String> states = new TreeSet<>();
        for (One f : k.files) { String p = f.path; for (int n = 0; n < 4; ++n) { states.add(p); if (last(p).lastIndexOf('.') <= 0) break; p = p.substring(0, p.lastIndexOf('.')); } }
        Map<String, String> all = new HashMap<>(names);
        int own = named(k.system, "states");
        if (own < k.names.size() && own < to.size()) for (String kind : KINDS) all.putIfAbsent(kind + "/" + k.names.get(own), to.get(own));
        if (own < k.names.size()) for (String p : new String[] {"states/%s-%s.rrstate", "games/%1$s-%2$s/%1$s-%2$s.state1", "games/%1$s-%2$s/%1$s-quicksave.state"}) states.add(String.format(Locale.ROOT, p, k.names.get(own), k.dump));       // it may be on while no session waits
        for (String p : states) out.put(resume(there, k.console, p), resume(root.getPath(), k.console, under(p, all, file)));
        if (!k.file.isEmpty() && !file.isEmpty()) out.put(frame(k.file), frame(file));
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
    /** A language on one side alone is no difference: it is the app's, or a copy made before the app gave one. */
    private static boolean sameSettings(String mine, String theirs) {
        Set<String> here = meaning(mine), there = meaning(theirs);
        if (here.stream().anyMatch(Saves::ofTongue) != there.stream().anyMatch(Saves::ofTongue)) { here.removeIf(Saves::ofTongue); there.removeIf(Saves::ofTongue); }
        return here.equals(there);
    }
    private static boolean ofTongue(String meant) { return meant.startsWith("interface\nlanguage\n"); }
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

    /** Which of a game's two names (android_build.save_names) its saves have: the title's plain form, or its file's name (pce_build.state_config; msx_conversion, for the cartridge's memory). */
    private static int named(String system, String kind) { return system.equals("pce") || (system.equals("msx") || system.equals("msx2")) && kind.equals("saves") ? 1 : 0; }
    /** How the saves of `k` are called for a game whose own begin with `to`: by kind of file and former name (« states/Sonic »). What an earlier title left beside them is a name of its own, whole:
     *  one that would take a name already there gives way. `stay`: nothing that is there moves (follow), so it is the game's own that does. */
    private static Map<String, String> names(Kept k, List<String> to, boolean stay) {
        Map<String, String> out = new LinkedHashMap<>();
        Set<String> there = new TreeSet<>(), taken = new HashSet<>();
        for (One f : k.files) { String[] parts = f.path.split("/"); Matcher m = OWNED.matcher(parts[1]); if (!parts[0].equals("profiles") && m.find()) there.add(parts[0] + "/" + m.group(1)); }
        for (boolean own : new boolean[] {true, false}) for (String one : there) {
            String kind = one.substring(0, one.indexOf('/')), was = one.substring(kind.length() + 1), now = was;
            int at = named(k.system, kind);
            boolean mine = at < k.names.size() ? k.names.get(at).equals(was) : !k.names.contains(was);
            if (mine != own) continue;
            if (!mine) at = k.names.indexOf(was);                       // the other of its two names takes the other one
            if (at >= 0 && at < to.size() && (!k.names.isEmpty() || !to.contains(was) && !was.equals(k.system)) && Calls.plain(to.get(at))) now = to.get(at);          // or nothing says how it was named: as this game names its own
            if (stay && !now.equals(was) && there.contains(kind + "/" + now)) now = was;
            if (!taken.add(kind + "/" + now) && !taken.add(kind + "/" + (now = was))) for (int n = 2; !taken.add(kind + "/" + (now = was + " (" + n + ")")); ) ++n;
            out.put(one, now);
        }
        return out;
    }
    /** Where a file goes, its game's names being those; `file`: the game's own file, which names its settings. */
    private static String under(String path, Map<String, String> names, String file) {
        String[] parts = path.split("/");
        if (parts[0].equals("profiles")) return file.isEmpty() ? path : "profiles/" + file + ".ini";
        Matcher m = OWNED.matcher(parts[1]);
        if (!m.find()) return path;
        String was = m.group(1), now = names.getOrDefault(parts[0] + "/" + was, was);
        if (now.equals(was)) return path;
        parts[1] = now + parts[1].substring(was.length());
        if (parts.length == 3 && parts[2].startsWith(was)) parts[2] = now + parts[2].substring(was.length());
        return String.join("/", parts);
    }
    private static Map<One, String> places(Kept k, Map<String, String> names, String file) { Map<One, String> out = new LinkedHashMap<>(); for (One f : k.files) out.put(f, under(f.path, names, file)); return out; }
    private static String renamed(String ini, Map<String, String> keys) { for (Map.Entry<String, String> k : keys.entrySet()) ini = ini.replace(k.getKey() + "=", k.getValue() + "="); return ini; }

    /** Whether the name `file` belongs to the saves of another dump that wait for their game. */
    boolean waits(String console, String file, String identity) {
        try { byte[] said = bytes(new File(root, "Cards/" + console + "/" + file + "/" + Calls.FORMER), MOST_INI); return said != null && !new JSONObject(new String(said, StandardCharsets.UTF_8)).optString("identity").equals(identity); }
        catch (IOException | JSONException broken) { return false; }
    }
    /** A game that comes from the computer, perhaps under another title (Calls): what the former one left takes the names it looks for, then `place` puts the game itself where it goes.
     *  None is ever written over. When the game does not get its place, they have their names back. */
    boolean follow(String console, String identity, String file, List<String> to, BooleanSupplier place) throws IOException {
        synchronized (LOCK) {
            Kept k = IDENTITY.matcher(identity).matches() ? known(console).get(identity.substring(0, 12)) : null;
            if (k == null || !k.identity.equals(identity)) return place.getAsBoolean();
            mend(turn);
            Moves m = new Moves(turn);
            if (k.former != null) m.aside("Cards/" + console + "/" + k.former.getParentFile().getName() + "/" + Calls.FORMER);
            if (!k.names.isEmpty() && !to.isEmpty()) {
                String datas = "Games/" + console + "/datas/";
                File ini = new File(root, datas + INI);
                Map<String, String> names = names(k, to, true), keys = keys(k, root.getPath(), names, to, file);
                for (Map.Entry<One, String> e : places(k, names, file).entrySet()) {
                    String from = e.getKey().path, there = e.getValue();
                    if (from.startsWith("profiles/") && (there.equals(from) || !new File(root, datas + there).exists())) {
                        String was = ini(e.getKey().at), now = renamed(was, keys);
                        if (!there.equals(from) || !now.equals(was)) { m.aside(datas + from); m.in(ini(now), datas + there); }
                        continue;
                    }
                    if (!there.equals(from) && !from.startsWith("profiles/")) m.add(datas + from, datas + there);
                }
                String was = ini(ini), now = null;
                if (was != null) { keys.values().removeIf(key -> was.contains(key + "=")); now = renamed(was, keys); }          // a line that is there already is the other title's
                if (now != null && !now.equals(was)) { m.aside(datas + INI); m.in(ini(now), datas + INI); }
            }
            if (m.all.length() == 0) return place.getAsBoolean();
            try { return m.done(place); } catch (IOException e) { throw e; } catch (Exception e) { throw new IOException(e); } finally { mend(turn); }
        }
    }

    // ---- out of the phone

    /** Whether a game left anything. */
    boolean any() throws IOException { synchronized (LOCK) { for (File folder : list(new File(root, "Games"))) if (folder.isDirectory()) for (Kept k : known(folder.getName()).values()) if (!k.files.isEmpty()) return true; return false; } }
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
                        boolean disk = false;
                        for (One f : k.files) {
                            if (f.size > (f.path.startsWith("profiles/") ? MOST_INI : MOST_OF_ONE)) throw new Refused("copy_failed", f.path + " is too large");
                            JSONObject told = entry(f.at, files, sums, made).put("path", f.path);
                            if (DISK.matcher(last(f.path)).matches()) { told.put("disk", true); disk = made.disk = true; }
                            all.put(told);
                        }
                        games.put(new JSONObject().put("console", console).put("system", k.system).put("dump", k.dump).put("identity", k.identity).put("title", k.title).put("file", k.file)
                            .put("saves", new JSONArray(k.names)).put("files", all).put("disk", disk));          // its quick states may hold that disk too
                        ++made.games;
                    }
                    String own = ini(new File(datas(console), INI));
                    if (own != null && !bare(own)) consoles.add(console);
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

    /** The place of a copy that is fetched, before `open` reads it: nothing of the phone waits meanwhile, however slow it comes. */
    static void fetch(InputStream from, File to, long room) throws IOException {
        try (FileOutputStream out = new FileOutputStream(to)) {
            byte[] some = new byte[1 << 16];
            long all = 0;
            for (int n; (n = read(from, some)) >= 0; ) {
                if ((all += n) > MOST) throw wrong("larger than a copy");
                if (all > room - SPARE) throw new Refused("copy_room", room);
                out.write(some, 0, n);
            }
        }
    }
    private static int read(InputStream from, byte[] some) throws IOException { try { return from.read(some); } catch (IOException | RuntimeException e) { throw new Refused("copy_unread", e); } }
    /** Reads a copy whole, beside what is here, and changes nothing. What it says is refused as soon as one byte is not what its manifest says. */
    Plan open(File copy) throws IOException {
        synchronized (LOCK) {
            mend();
            if (!stage.mkdirs() && !stage.isDirectory()) throw new Refused("copy_room", stage);
            boolean good = false;
            try { Plan p = read(copy); good = true; return p; }
            catch (Refused e) { throw e; }
            catch (IOException e) { throw root.getUsableSpace() < SPARE / 2 ? new Refused("copy_room", e) : wrong(e); }
            catch (Exception | StackOverflowError | OutOfMemoryError e) { throw wrong(e); }
            finally { if (!good) clear(stage); }
        }
    }
    /** Whether a file is a copy this app would take: read whole, nothing kept. The one just made, before anybody relies on it. */
    void check(File copy) throws IOException { open(copy); drop(); }
    /** The player brings nothing back. */
    void drop() { synchronized (LOCK) { if (!new File(stage, JOURNAL).exists()) clear(stage); } }

    private Plan read(File copy) throws IOException, JSONException {
        Plan p = new Plan();
        List<One> files = new ArrayList<>();
        try (ZipFile zip = new ZipFile(copy)) {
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
                consoles.add(console);
                if (file(settings.getJSONObject(i), files).size > MOST_INI) throw wrong("settings");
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
            for (int i = 0; i < consoles.size(); ++i) p.settings.put(consoles.get(i), ini(files.get(own + i).at));
        }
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
        if (k.names.size() > 8) throw wrong("a game's names");
        for (String name : k.names) if (!Calls.plain(name)) throw wrong("a save's name");
        JSONArray all = told.getJSONArray("files");
        Set<String> seen = new HashSet<>(), folders = new HashSet<>();
        for (int i = 0; i < all.length(); ++i) {
            One f = file(all.getJSONObject(i), files);
            f.path = all.getJSONObject(i).getString("path");
            boolean own = f.path.startsWith("profiles/");
            for (String up = f.path; up.lastIndexOf('/') > 0; ) { up = up.substring(0, up.lastIndexOf('/')); folders.add(up); }
            if (own && f.size > MOST_INI || !good(f.path) || !seen.add(f.path) || !(own ? f.path.equals("profiles/" + k.file + ".ini") : dump(f.path).equals(k.dump))) throw wrong("the place of a file");
            k.files.add(f);
        }
        if (k.files.isEmpty() || !Collections.disjoint(seen, folders)) throw wrong("a game without a save, or a file that is a folder");
        k.there = k.last();
        return k;
    }
    /** The favourites, the names and the days played, and nothing else that a file says of the player. */
    private static JSONObject player(JSONObject told) throws IOException, JSONException {
        JSONObject out = new JSONObject();
        long letters = 0;
        for (String part : PLAYER) {
            JSONObject from = told.optJSONObject(part), to = new JSONObject();
            if (from == null) continue;
            if (from.length() > MOST_FILES) throw wrong("too many " + part);
            for (java.util.Iterator<String> all = from.keys(); all.hasNext(); ) {
                String key = all.next();
                Object value = from.get(key);
                if ((letters += key.length() + String.valueOf(value).length()) > MOST_INI || key.length() > 400 || !(part.equals("favorites") ? value instanceof Boolean : part.equals("names") ? value instanceof String && ((String)value).length() <= 400 : value instanceof Number)) throw wrong(part);
                to.put(key, value);
            }
            out.put(part, to);
        }
        return out;
    }

    /** Where the files of a copy's game go on this phone. */
    private static final class Way { Kept mine; List<String> to; String file; Map<String, String> names; Map<One, String> places; }
    /** `given`: the names of games that are not here, already said for this copy. */
    private Way way(Kept k, Map<String, Kept> known, Set<String> given) {
        Way w = new Way();
        w.mine = known.get(k.dump);
        if (w.mine != null && w.mine.present) { w.to = w.mine.names; w.file = w.mine.file; }
        else {                                                          // it waits for its game under the names it has: the game that comes gives it its own (follow)
            w.to = List.of(); w.file = w.mine != null && !w.mine.file.isEmpty() ? w.mine.file : k.file;
            if (w.mine == null || w.mine.file.isEmpty()) for (int n = 2; !w.file.isEmpty() && (given.contains(k.console + "/" + w.file) || new File(root, "Cards/" + k.console + "/" + w.file).exists()); ++n) w.file = k.file + " (" + n + ")";
            given.add(k.console + "/" + w.file);
        }
        w.names = names(k, w.to, false); w.places = places(k, w.names, w.file);
        return w;
    }
    private void weigh(Plan p) throws IOException {
        Map<String, Map<String, Kept>> all = new HashMap<>();
        Set<String> given = new HashSet<>();
        for (Kept k : p.games) {
            if (!all.containsKey(k.console)) all.put(k.console, known(k.console));
            Way w = way(k, all.get(k.console), given);
            k.present = w.mine != null && w.mine.present;
            k.here = w.mine == null ? 0 : w.mine.here;
            k.state = weigh(k, w, p.root);
        }
        for (Map.Entry<String, String> s : p.settings.entrySet()) {
            String mine = ini(new File(datas(s.getKey()), INI));
            if (mine == null || bare(mine)) p.newSettings.add(s.getKey()); else if (!sameSettings(mine, s.getValue())) p.otherSettings.add(s.getKey());
        }
    }
    private int weigh(Kept k, Way w, String there) throws IOException {
        if (w.mine == null || w.mine.files.isEmpty()) return Kept.NEW;
        Map<String, One> here = new HashMap<>();
        for (One f : w.mine.files) here.put(f.path, f);
        for (Map.Entry<One, String> e : w.places.entrySet()) {
            One f = here.get(e.getValue()), other = e.getKey();
            if (f == null || !(f.path.startsWith("profiles/") ? renamed(ini(other.at), keys(k, there, w.names, w.to, w.file)).equals(ini(f.at)) : f.size == other.size && digest(f.at).equals(other.sha256))) return Kept.OTHER;
        }
        return Kept.SAME;
    }

    /** The renames, in the order they are done, their list written before the first: what is replaced goes aside, then what is new takes its place. */
    private final class Moves {
        final JSONArray all = new JSONArray();
        private final File at;                                          // the folder of what is on its way
        private int made;
        Moves(File at) { this.at = at; new File(at, "old").mkdirs(); new File(at, "new").mkdirs(); }
        void add(String from, String to) { all.put(new JSONArray(List.of(from, to))); }
        void aside(String place) { if (new File(root, place).exists()) add(place, at.getName() + "/old/" + ++made); }
        void in(File from, String place) { add(at.getName() + "/new/" + from.getName(), place); }
        void in(byte[] what, String place) throws IOException { File f = new File(at, "new/own" + ++made); write(f, what); in(f, place); }
        /** All of them, then `last`; false when that one says no: they are then still to be undone (mend). */
        boolean done(BooleanSupplier last) throws IOException, JSONException {
            File written = new File(at, JOURNAL + ".part");
            write(written, new JSONObject().put("all", all).toString().getBytes(StandardCharsets.UTF_8));
            if (!written.renameTo(new File(at, JOURNAL))) throw new IOException("the list is not written");
            int n = 0;
            for (int i = 0; i < all.length(); ++i) {
                step.accept(++n);
                File from = new File(root, all.getJSONArray(i).getString(0)), to = new File(root, all.getJSONArray(i).getString(1));
                to.getParentFile().mkdirs();
                if (to.exists() || !from.renameTo(to)) throw new IOException(to + " cannot be written");
            }
            step.accept(++n);
            if (!last.getAsBoolean()) return false;
            if (!new File(at, JOURNAL).delete()) throw new IOException("the list stays");
            clear(at);
            for (int i = 0; i < all.length(); ++i) tidy(new File(root, all.getJSONArray(i).getString(0)).getParentFile());
            return true;
        }
    }
    /** Brings back what is new, and what the player chose (`games` by Kept.id, `settings` by console) in the place of what is here. All of it, or nothing. `player`: takes the favourites and the names. */
    Back bring(Plan p, Set<String> games, Set<String> settings, Consumer<JSONObject> player) throws IOException {
        synchronized (LOCK) {
            try {
                Back back = new Back();
                Moves m = new Moves(stage);
                Set<String> given = new HashSet<>(), stay = new HashSet<>();          // `stay`: the lines of the games this phone keeps as they are
                Map<String, Map<String, Kept>> all = new HashMap<>();
                Map<String, Map<String, String>> keys = new TreeMap<>();
                for (Kept k : p.games) {
                    if (!all.containsKey(k.console)) all.put(k.console, known(k.console));
                    Way w = way(k, all.get(k.console), given);
                    k.present = w.mine != null && w.mine.present;       // it may have come meanwhile
                    int state = weigh(k, w, p.root);                               // as it is now: a save written since the question is not replaced without one
                    if (state == Kept.SAME || state == Kept.OTHER && !(k.state == Kept.OTHER && games.contains(k.id()))) { stay.addAll(keys(k, p.root, w.names, w.to, w.file).keySet()); continue; }
                    ++back.games;
                    String datas = "Games/" + k.console + "/datas/";
                    if (w.mine != null) for (One f : w.mine.files) m.aside(datas + f.path);
                    Map<String, String> own = keys(k, p.root, w.names, w.to, w.file);
                    for (Map.Entry<One, String> e : w.places.entrySet()) {
                        One f = e.getKey();
                        if (!f.path.startsWith("profiles/")) { f.at.setLastModified(f.time); m.in(f.at, datas + e.getValue()); }
                        else if (w.mine != null && w.mine.has(e.getValue()) || !new File(root, datas + e.getValue()).exists()) m.in(ini(renamed(ini(f.at), own)), datas + e.getValue());
                    }
                    keys.computeIfAbsent(k.console, c -> new HashMap<>()).putAll(own);
                    if (!k.present && !k.identity.isEmpty() && !w.file.isEmpty()) {
                        String card = "Cards/" + k.console + "/" + w.file + "/" + Calls.FORMER;
                        m.aside(card);
                        m.in(new JSONObject().put("system", k.system).put("identity", k.identity).put("title", k.title).put("saves", new JSONArray(k.names)).toString().getBytes(StandardCharsets.UTF_8), card);
                    }
                }
                Set<String> consoles = new TreeSet<>(keys.keySet());
                consoles.addAll(p.settings.keySet());
                for (String console : consoles) {
                    String place = "Games/" + console + "/datas/" + INI, mine = ini(new File(root, place)), theirs = p.settings.get(console), now = mine == null ? "" : mine;
                    if (theirs != null && (mine == null || bare(mine) || p.otherSettings.contains(console) && settings.contains(console))) {
                        ++back.settings;
                        now = common(theirs);
                        if (mine != null) for (String[] l : lines(mine)) if (ofOneGame(l[0], l[1])) now = with(now, l[0], l[1], l[2]);
                    }
                    Map<String, String> own = keys.getOrDefault(console, Map.of());
                    if (theirs != null) for (String[] l : lines(theirs)) if (ofOneGame(l[0], l[1])) {
                        if (own.containsKey(l[1])) now = with(now, l[0], own.get(l[1]), l[2]);
                        else if (!l[0].equalsIgnoreCase("Resume") && !stay.contains(l[1]) && !now.contains(l[1] + "=")) now = with(now, l[0], l[1], l[2]);          // the framing of a game that left no save
                    }
                    if (now.equals(mine == null ? "" : mine)) continue;
                    m.aside(place); m.in(ini(now), place);
                }
                m.done(() -> { player.accept(p.player); return true; });
                return back;
            } catch (Exception | StackOverflowError | OutOfMemoryError e) {
                mend();
                throw e instanceof Refused ? (Refused)e : new Refused("back_failed", e);
            }
        }
    }
    /** What an app killed in the middle of a return left: every rename that was done is undone, the last one first, so the phone has what it had. Asked again, it goes on. */
    void mend() throws IOException { synchronized (LOCK) { mend(turn); mend(stage); } }
    private void mend(File at) throws IOException {
        File journal = new File(at, JOURNAL);
        byte[] text = bytes(journal, Long.MAX_VALUE);                   // it is the app's own
        if (text != null) try {
            JSONArray all = new JSONObject(new String(text, StandardCharsets.UTF_8)).getJSONArray("all");
            for (int i = all.length() - 1; i >= 0; --i) {
                File from = new File(root, all.getJSONArray(i).getString(0)), to = new File(root, all.getJSONArray(i).getString(1));
                if (from.exists() || !to.exists()) continue;            // this one was not done, or is undone
                from.getParentFile().mkdirs();
                if (!to.renameTo(from)) throw new IOException(from + " is not put back");
                if (!to.getPath().startsWith(at.getPath())) tidy(to.getParentFile());          // the folders made for it
            }
            if (!journal.delete()) throw new IOException("the list stays");
        } catch (JSONException e) { throw new IOException(e); }
        clear(at);
    }
}
