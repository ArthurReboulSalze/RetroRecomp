package com.retrorecomp.app;

import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The phone's side of the transfer (retrorecomp/phone_link.py has the requests): it listens while the app is on the screen, never while a game is played, and the computer calls. A game is
 *  written beside its place, read back by its digest, then takes it: the one before stays whole until then, and the saves are in no request.
 *  Nothing is encrypted, but a computer that was not paired sends nothing here and gets nothing: a number serves once and only while it is on the screen, a file is taken only from the
 *  computer that is served and only when it said that it sends it (it was asked for there) or when it was ticked here, and the phone proves which one it is before a computer says its word (`proofs`).
 *  Nothing of Android in this file: check_link.py runs it on a computer, against the real phone_link.py. */
class Calls {
    static final int PORT = 24613;
    static final int VERSION = 3;                                       // of the requests (phone_link.VERSION)
    static final Pattern ASK = Pattern.compile("RETRO-RECOMP PHONE \\d{1,4}\\? ([0-9a-f]{32})");         // a computer of any version is answered: one of the two can then say which is to be updated
    private static final long MB = 1 << 20;
    /** What the computer has that this phone can take: `state` new, update or same; `send`: it comes by itself; `tick`: ticked until the player says otherwise. */
    static final class Offer { String system, identity, console, file, title, state; boolean ready, send, tick; String key() { return console + "/" + file; } }
    /** What the app keeps, and what it knows of its phone. */
    interface Keeper {
        String phone();
        String phoneName();
        List<String> tokens();
        void know(String token, String computer);
        String app();                                                   // this app's version, for the computer's log
        int contract();                                                 // the games it can start (android_build.CONTRACT)
        JSONArray games() throws JSONException;                         // those that are here, each with system, identity, console, file, made, sha256, converted
        List<String> without();                                         // machine:dump of those deleted here: no computer sends them by itself
        List<String> addresses();                                       // this phone's own, on a local network
        void changed();
        void note(String what, Throwable why);
    }

    private final Keeper keeper;
    private final File root;
    private ServerSocket calls;
    private DatagramSocket asks;
    private boolean swept;
    private volatile int era;                                           // grows when it closes: a call that began before goes no further

    // What the page shows. Changed by the calls' threads under `this`, read by the screen's the same way.
    private String code;                                                // null: no number is on the screen, and none is taken
    private final Map<String, Integer> tries = new HashMap<>(), callers = new HashMap<>();
    private int tried;
    private long wrong;                                                 // when the last wrong number came
    static long pause = 1000;                                           // after it, none is heard for a second: guessing takes years
    private String computer = "", now = "", state = "";                 // who called, the game that comes, « making » or « sending »
    private long last, done, size;
    private final List<Offer> offers = new ArrayList<>();
    private final Map<String, Offer> wanted = new LinkedHashMap<>();
    private final Set<String> later = new HashSet<>();                  // stopped here: they come at the next visit
    private final Set<String> served = new HashSet<>();                 // the computers that had their turn since the app was opened
    private boolean page;                                               // « My PC » is on the screen: its computer does not change under it
    private int lists;
    private final List<String> failed = new ArrayList<>();
    private int count, received, pairs, arrived;
    private String owner = "";                                          // the computer this page is about: the first that called, or the one just paired
    private boolean listed;                                             // its games came
    private int step;                                                   // of the game that is made: 0 converted, 1 checked, 2 built for Android; 3 is the sending
    private final List<String> lines = new ArrayList<>();               // what the computer's log says of it, the last ones
    static final int LINES = 40;

    Calls(Keeper keeper, File root) { this.keeper = keeper; this.root = root; }

    boolean open() {
        if (calls != null) return true;
        try {
            ServerSocket s = new ServerSocket(); s.setReuseAddress(true); s.bind(new InetSocketAddress(PORT), 16);
            calls = s;
            synchronized (this) { later.clear(); served.clear(); listed = false; if (wanted.isEmpty()) owner = ""; }
            if (!swept) { swept = true; sweep(); }                      // once: a page that comes back may be in the middle of a game, whose card is here already
            DatagramSocket d = new DatagramSocket(null); d.setReuseAddress(true); d.bind(new InetSocketAddress(PORT));
            asks = d;
            new Thread(() -> listen(s), "computer").start();
            new Thread(() -> answer(d), "computer-asks").start();
            return true;
        } catch (IOException e) { keeper.note("the transfer cannot listen", e); close(); return false; }
    }
    /** What an app closed in the middle of a transfer left. */
    private void sweep() {
        for (File console : folders(new File(root, "Games"))) for (File one : files(console)) if (one.getName().startsWith(".arriving")) one.delete();
        for (File console : folders(new File(root, "Cards"))) for (File card : folders(console)) for (File one : files(card)) if (one.getName().endsWith(".part") || one.getName().endsWith(".new")) one.delete();
    }
    private static File[] folders(File in) { File[] all = in.listFiles(File::isDirectory); return all == null ? new File[0] : all; }
    private static File[] files(File in) { File[] all = in.listFiles(File::isFile); return all == null ? new File[0] : all; }
    void close() {
        ++era;
        try { if (calls != null) calls.close(); } catch (IOException e) { /* it is closed */ }
        if (asks != null) asks.close();
        calls = null; asks = null;
    }

    // ---- what the page reads and does

    /** The number the page shows, `shown` while it does. It serves once; the next one is another. */
    synchronized String number(boolean shown) {
        if (!shown) code = null; else if (code == null) draw();
        return code;
    }
    synchronized String number() { return code; }
    private void draw() { code = String.format(Locale.ROOT, "%06d", new SecureRandom().nextInt(1000000)); tries.clear(); tried = 0; wrong = 0; }
    synchronized String computer() { return computer; }
    synchronized void page(boolean on) { page = on; }
    /** Grows with each list the computer sent. */
    synchronized int lists() { return lists; }
    synchronized boolean here() { return !computer.isEmpty() && System.currentTimeMillis() - last < 12000; }
    synchronized boolean going() { return !wanted.isEmpty(); }
    synchronized List<Offer> offers() { return new ArrayList<>(offers); }
    synchronized List<String> failed() { return new ArrayList<>(failed); }
    /** Every game put in place, asked for or no more. */
    synchronized int arrived() { return arrived; }
    synchronized int pairs() { return pairs; }
    synchronized int count() { return count; }
    synchronized int received() { return received; }
    synchronized String now() { return now; }
    synchronized int step() { return state.equals("sending") ? 3 : step; }
    synchronized List<String> lines() { return new ArrayList<>(lines); }
    synchronized float share() { return size > 0 ? (float)done / size : 0; }
    /** Ticked here. What comes by itself goes on. */
    synchronized void want(List<Offer> chosen) { code = null; begin(); for (Offer o : chosen) add(o); }
    private void begin() { if (wanted.isEmpty()) { failed.clear(); count = received = 0; now = state = ""; done = size = 0; step = 0; lines.clear(); } }
    private void add(Offer o) { if (wanted.put(o.key(), o) == null) ++count; failed.remove(o.title); }
    synchronized void stop() { later.addAll(wanted.keySet()); wanted.clear(); now = state = ""; }
    /** The computers were forgotten: this page is about none. */
    synchronized void nobody() { wanted.clear(); offers.clear(); owner = computer = now = state = ""; listed = false; }

    // ---- the computer's question: who is there?

    private void answer(DatagramSocket d) {
        byte[] room = new byte[256];
        while (!d.isClosed()) try {
            DatagramPacket p = new DatagramPacket(room, room.length);
            d.receive(p);
            String asked = new String(p.getData(), 0, p.getLength(), StandardCharsets.US_ASCII);
            Matcher m = ASK.matcher(asked);
            if (!m.matches() || !(p.getAddress().isSiteLocalAddress() || p.getAddress().isLinkLocalAddress() || p.getAddress().isLoopbackAddress())) continue;
            byte[] own = new JSONObject().put("rr", VERSION).put("app", keeper.app()).put("id", keeper.phone()).put("name", keeper.phoneName()).put("proofs", new JSONArray(proofs(m.group(1)))).toString().getBytes(StandardCharsets.UTF_8);
            d.send(new DatagramPacket(own, own.length, p.getSocketAddress()));
        } catch (Exception e) { if (!d.isClosed()) keeper.note("a computer's question", e); }
    }
    /** For each computer known and each address of this phone: only a phone that has the word can say it, and only for its own address, so nobody can pass it on as his. */
    private List<String> proofs(String asked) throws GeneralSecurityException {
        List<String> out = new ArrayList<>();
        for (String token : keeper.tokens()) for (String address : keeper.addresses()) {
            Mac mac = Mac.getInstance("HmacSHA256"); mac.init(new SecretKeySpec(token.getBytes(StandardCharsets.US_ASCII), "HmacSHA256"));
            out.add(hex(mac.doFinal((asked + "|" + address).getBytes(StandardCharsets.US_ASCII))));
        }
        return out;
    }
    private static String hex(byte[] of) { StringBuilder s = new StringBuilder(); for (byte b : of) s.append(String.format(Locale.ROOT, "%02x", b)); return s.toString(); }

    // ---- the computer's calls

    private void listen(ServerSocket s) {
        while (!s.isClosed()) try {
            Socket one = s.accept();
            String who = one.getInetAddress().getHostAddress();
            synchronized (callers) {                                    // a stranger's silent calls take neither the memory nor the computer's turn
                int all = 0; for (int n : callers.values()) all += n;
                if (all >= 16 || callers.getOrDefault(who, 0) >= 4 || !keeper.addresses().contains(one.getLocalAddress().getHostAddress())) { one.close(); continue; }
                callers.merge(who, 1, Integer::sum);
            }
            new Thread(() -> {
                try (Socket c = one) { new Call(c, who).run(); } catch (Throwable e) { keeper.note("a computer's call", e); }        // an Error too: no call ends the app
                finally { synchronized (callers) { if (callers.merge(who, -1, Integer::sum) <= 0) callers.remove(who); } }
            }, "computer-call").start();
        } catch (IOException e) { if (!s.isClosed()) keeper.note("the transfer", e); }
    }
    /** A name of one folder or file: never a way out of it, and one that the phone can write. */
    static boolean plain(String name) {
        return !name.isEmpty() && name.getBytes(StandardCharsets.UTF_8).length <= 240 && !name.startsWith(".") && name.indexOf('/') < 0 && name.indexOf('\0') < 0 && !name.equals("datas") && !name.endsWith(".part");
    }
    static final String OWN_COVER = "own-cover";                         // beside a cover the player chose: no update replaces it

    private final class Call {
        private final InputStream in;
        private final OutputStream out;
        private final Socket socket;
        private final String who;
        private final int began = era;
        private long end = System.nanoTime() + 10_000_000_000L;          // a caller nobody knows has ten seconds in all

        Call(Socket c, String who) throws IOException { socket = c; this.who = who; c.setSoTimeout(5000); in = new BufferedInputStream(c.getInputStream(), 1 << 16); out = c.getOutputStream(); }

        private void still() throws IOException { if (began != era) throw new IOException("the page is closed"); if (end != 0 && System.nanoTime() - end > 0) throw new IOException("too slow"); }
        private int read(byte[] to, int at, int n) throws IOException { still(); int got = in.read(to, at, n); if (got < 0) throw new IOException("cut"); still(); return got; }
        private String line() throws IOException {
            StringBuilder s = new StringBuilder();
            for (int c; (c = in.read()) != '\n'; ) { still(); if (c < 0 || s.length() > 8000) throw new IOException("cut"); if (c != '\r') s.append((char)c); }
            return s.toString();
        }
        private void say(int status, JSONObject what) throws IOException {
            byte[] data = what.toString().getBytes(StandardCharsets.UTF_8);
            out.write(("HTTP/1.1 " + status + " OK\r\nContent-Type: application/json\r\nContent-Length: " + data.length + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
            out.write(data); out.flush();
        }
        /** No, once the rest is read and left: an answer given before would not be heard. */
        private void no(int status, long left) throws IOException {
            drain(left);
            say(status, new JSONObject());
        }

        /** The computer that calls, by the word it says; empty for one nobody knows. The only place that knows how it is said (phone_link.Link._word). */
        private String known(Map<String, String> heads) { String token = heads.getOrDefault("x-token", ""); return token.isEmpty() || !keeper.tokens().contains(token) ? "" : token; }

        void run() throws IOException, JSONException {
            String[] asked = line().split(" ");
            Map<String, String> heads = new HashMap<>();
            int lines = 0;
            for (String l; !(l = line()).isEmpty(); ) { if (++lines > 32) throw new IOException("too many lines"); int at = l.indexOf(':'); if (at > 0) heads.put(l.substring(0, at).trim().toLowerCase(Locale.ROOT), l.substring(at + 1).trim()); }
            if (asked.length < 2) return;
            long length = Long.parseLong(heads.getOrDefault("content-length", "0"));
            if (length < 0 || length > 2048 * MB) return;
            String path = asked[1], token = known(heads);
            if (path.equals("/pair")) { if (length > 1024) return; pair(body((int)length)); return; }
            if (token.isEmpty()) { if (length <= 8 * MB) no(401, length); return; }
            end = 0; socket.setSoTimeout(20000);
            if (asked[0].equals("PUT")) {
                String[] p = path.split("/");                           // "", file, console, file, part
                if (p.length != 5) no(404, length); else put(token, URLDecoder.decode(p[2], "UTF-8"), URLDecoder.decode(p[3], "UTF-8"), p[4], length, heads.getOrDefault("x-sha256", ""));
                return;
            }
            if (length > 8 * MB) { no(413, length); return; }
            JSONObject told = body((int)length);
            JSONArray list = new JSONArray();
            boolean mine;
            synchronized (Calls.this) {
                // another computer is served once the one before went away, or has nothing left while this one has something: each has its turn, and none under the page
                boolean gone = System.currentTimeMillis() - last > 12000, waits = heads.containsKey("x-waits");
                if (owner.isEmpty() || !owner.equals(token) && wanted.isEmpty() && (gone || waits && served.contains(owner) && !page)) { owner = token; computer = ""; offers.clear(); listed = false; }
                mine = owner.equals(token);
            }
            if (!mine) { say(200, new JSONObject().put("turn", false)); return; }
            if (path.equals("/have")) {
                synchronized (Calls.this) { last = System.currentTimeMillis(); }
                say(200, new JSONObject().put("games", keeper.games()).put("without", new JSONArray(keeper.without())).put("room", root.getUsableSpace()).put("contract", keeper.contract()).put("app", keeper.app()));
                return;
            }
            if (path.equals("/games")) games(told, token);
            if (path.equals("/told")) told(told);
            boolean has, open;
            synchronized (Calls.this) {
                last = System.currentTimeMillis(); has = listed; open = page;
                for (Offer o : wanted.values()) list.put(new JSONObject().put("console", o.console).put("file", o.file));
            }
            say(200, new JSONObject().put("wanted", list).put("listed", has).put("page", open));
            keeper.changed();
        }
        private JSONObject body(int length) throws IOException, JSONException {
            byte[] body = new byte[length];
            for (int at = 0; at < length; ) at += read(body, at, length - at);
            return length == 0 ? new JSONObject() : new JSONObject(new String(body, StandardCharsets.UTF_8));
        }

        private void pair(JSONObject told) throws IOException, JSONException {
            byte[] word = new byte[16];
            new SecureRandom().nextBytes(word);
            String token = hex(word), name = told.optString("pc", "PC");
            boolean good, another = false;
            synchronized (Calls.this) {
                boolean heard = wrong == 0 || System.nanoTime() - wrong > pause * 1_000_000;
                good = heard && began == era && code != null && wanted.isEmpty() && tries.getOrDefault(who, 0) < 10 && code.equals(told.optString("code"));
                if (good) { keeper.know(token, name.substring(0, Math.min(60, name.length()))); code = null; ++pairs; owner = token; last = System.currentTimeMillis(); computer = ""; offers.clear(); listed = false; }
                else if (heard && code != null) { wrong = System.nanoTime(); tries.merge(who, 1, Integer::sum); if (another = ++tried >= 100) draw(); }                                           // somebody guesses: another number
            }
            if (good) say(200, new JSONObject().put("id", keeper.phone()).put("name", keeper.phoneName()).put("token", token).put("rr", VERSION).put("app", keeper.app())); else say(403, new JSONObject());
            if (good || another) keeper.changed();
        }
        private void games(JSONObject told, String token) {
            List<Offer> found = new ArrayList<>();
            JSONArray all = told.optJSONArray("games");
            for (int i = 0; all != null && i < all.length(); ++i) {
                JSONObject one = all.optJSONObject(i);
                if (one == null) continue;
                Offer o = new Offer();
                o.system = one.optString("system"); o.identity = one.optString("identity"); o.console = one.optString("console"); o.file = one.optString("file"); o.title = one.optString("title", o.file);
                o.ready = one.optBoolean("ready"); o.send = o.ready && one.optBoolean("send"); o.tick = one.optBoolean("tick"); o.state = one.optString("state", "new");
                if (!plain(o.console) || !plain(o.file)) continue;
                found.add(o);
            }
            String name = told.optString("pc", "PC");
            synchronized (Calls.this) { computer = name.substring(0, Math.min(60, name.length())); offers.clear(); offers.addAll(found); listed = true; ++lists; served.add(token);
                Map<String, Offer> sent = new LinkedHashMap<>();
                for (Offer o : found) if (o.send && !later.contains(o.key())) sent.put(o.key(), o);
                if (wanted.values().removeIf(o -> o.send && !sent.containsKey(o.key()))) count = received + failed.size() + wanted.size();     // taken off there meanwhile
                sent.keySet().removeAll(wanted.keySet());
                if (!sent.isEmpty()) begin();
                for (Offer o : sent.values()) add(o);
            }
        }
        private void told(JSONObject told) {
            String key = told.optString("console") + "/" + told.optString("file");
            synchronized (Calls.this) {
                Offer o = wanted.get(key);
                if (o == null) return;
                if (!now.equals(o.title)) { step = 0; lines.clear(); }
                now = o.title; state = told.optString("state"); done = size = 0; step = Math.max(step, Math.min(2, told.optInt("step")));
                JSONArray said = told.optJSONArray("lines");
                for (int i = 0; said != null && i < Math.min(said.length(), LINES); ++i) { String l = said.optString(i); lines.add(l.substring(0, Math.min(200, l.length()))); }
                while (lines.size() > LINES) lines.remove(0);
                if (state.equals("failed")) { keeper.note(o.title + ": " + told.optString("why"), null); wanted.remove(key); failed.add(o.title); }
            }
        }

        /** No room: the game is not asked for again. */
        private void full(long left, String key) throws IOException {
            synchronized (Calls.this) { Offer o = wanted.remove(key); if (o != null) failed.add(o.title); }
            no(507, left);
            keeper.changed();
        }
        private void put(String token, String console, String file, String part, long length, String digest) throws IOException, JSONException {
            String key = console + "/" + file;
            boolean game = part.equals("game"), asked;
            if (!plain(console) || !plain(file) || !game && !part.equals("card") && !part.equals("cover")) { no(404, length); return; }
            Offer o;
            synchronized (Calls.this) { o = wanted.get(key); asked = o != null && owner.equals(token); }
            File games = new File(root, "Games/" + console), card = new File(root, "Cards/" + console + "/" + file);
            if (!asked) {                                               // not ticked here: nothing is written. The game that is here already came whole, and its « yes » was lost on the way
                if (game && digest.length() == 64 && digest.equals(held(card)) && new File(games, file).isFile()) { drain(length); say(201, new JSONObject().put("sha256", digest)); } else no(404, length);
                return;
            }
            if (!game && length > (part.equals("card") ? MB / 4 : 8 * MB)) { no(413, length); return; }
            games.mkdirs(); card.mkdirs();
            if (length > root.getUsableSpace() - 32 * MB) { full(length, key); return; }
            File made = game ? new File(games, ".arriving" + System.nanoTime() + ".part") : new File(card, part + "." + System.nanoTime() + ".part");
            if (game) synchronized (Calls.this) { now = o.title; state = "sending"; size = length; done = 0; }
            FileOutputStream to;
            try { to = new FileOutputStream(made); } catch (IOException e) { keeper.note(key, e); no(500, length); return; }
            String got;
            long left = length;
            boolean writing = false;
            try (FileOutputStream closed = to) {
                MessageDigest sum = MessageDigest.getInstance("SHA-256");
                byte[] some = new byte[1 << 16];
                long shown = 0;
                while (left > 0) {
                    int n = read(some, 0, (int)Math.min(some.length, left));
                    left -= n;
                    synchronized (Calls.this) { if (wanted.get(key) != o) throw new IOException("stopped here"); if (game) { done = length - left; last = System.currentTimeMillis(); } }
                    sum.update(some, 0, n); writing = true; to.write(some, 0, n); writing = false;
                    if (game && length - left - shown > length / 50) { shown = length - left; keeper.changed(); }
                }
                writing = true; to.getFD().sync(); writing = false;
                got = hex(sum.digest());
            } catch (GeneralSecurityException e) { throw new IOException(e); } catch (IOException e) { made.delete(); if (!writing) throw e; full(left, key); return; }
            if (!got.equals(digest)) { made.delete(); no(422, 0); return; }
            if (!game) {
                if (part.equals("card")) new File(card, "cover.new").delete();                                            // of another transfer, cut in the middle
                if (!made.renameTo(new File(card, part + ".new"))) { made.delete(); no(500, 0); return; }
            } else {                                                    // whole: it takes its place, then its cover, then its card, which says which one it is
                try { saves(card, o, new File(games, "datas")); } catch (JSONException | IOException e) { keeper.note("the saves of " + key, e); }
                synchronized (Calls.this) {
                    if (wanted.get(key) != o || !made.renameTo(new File(games, file))) { made.delete(); o = null; }
                    else { ++arrived; ++received; wanted.remove(key); state = ""; last = System.currentTimeMillis(); }
                }
                if (o == null) { no(500, 0); return; }
                for (String one : new String[] {"cover", "card"}) {
                    File p = new File(card, one + ".new");
                    if (one.equals("cover") && new File(card, OWN_COVER).exists()) p.delete();                            // the player chose another
                    else if (p.isFile()) p.renameTo(new File(card, one.equals("cover") ? "cover.png" : "card.json"));
                }
            }
            say(201, new JSONObject().put("sha256", got));
            keeper.changed();
        }
        /** A game names its saves by the title it was converted under, then its dump. The same game under another title: they take the name the new one looks for. None is ever written over. */
        private void saves(File card, Offer o, File datas) throws IOException, JSONException {
            if (o.identity.length() < 12) return;
            JSONArray old = saves(new File(card, "card.json")), now = saves(new File(card, "card.new"));
            if (old == null || now == null) return;
            String dump = "-" + o.identity.substring(0, 12);
            for (int i = 0; i < Math.min(old.length(), now.length()); ++i) {
                String from = old.getString(i), to = now.getString(i);
                if (from.equals(to) || !plain(from) || !plain(to)) continue;
                for (File kind : folders(datas)) for (File one : kind.listFiles()) {
                    if (!one.getName().startsWith(from + dump)) continue;
                    File place = new File(kind, to + one.getName().substring(from.length()));
                    if (place.exists() || !one.renameTo(place)) continue;
                    if (place.isDirectory()) for (File in : files(place)) if (in.getName().startsWith(from)) { File there = new File(place, to + in.getName().substring(from.length())); if (!there.exists()) in.renameTo(there); }
                }
            }
        }
        private JSONArray saves(File card) throws IOException, JSONException { if (!card.isFile()) return null; try (InputStream f = new FileInputStream(card)) { return new JSONObject(new String(all(f), StandardCharsets.UTF_8)).optJSONArray("saves"); } }
        private void drain(long left) throws IOException { byte[] some = new byte[1 << 16]; while (left > 0) left -= read(some, 0, (int)Math.min(some.length, left)); }
        private String held(File card) {
            try (InputStream f = new FileInputStream(new File(card, "card.json"))) { return new JSONObject(new String(all(f), StandardCharsets.UTF_8)).optString("sha256"); } catch (IOException | JSONException none) { return ""; }
        }
        private byte[] all(InputStream f) throws IOException {
            java.io.ByteArrayOutputStream b = new java.io.ByteArrayOutputStream(); byte[] some = new byte[8192];
            for (int n; (n = f.read(some)) > 0; ) b.write(some, 0, n);
            return b.toByteArray();
        }
    }
}
