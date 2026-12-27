package com.retrorecomp.app;

import android.content.Context;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import java.io.BufferedInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The phone's side of the transfer (retrorecomp/phone_link.py has the requests): it listens while its page or a transfer is on the screen, the computer calls. A game is written beside
 *  its place, read back by its digest, then takes it: the one before stays whole until then, and the saves are in no request. */
final class Link {
    static final int PORT = 24613;
    static final String ASK = "RETRO-RECOMP PHONE 1?";
    /** What the computer has that this phone can take: `state` new, update or same. */
    static final class Offer { String system, identity, console, file, title, made, state; boolean ready; String key() { return console + "/" + file; } }
    interface Heard { void changed(); }

    private final Library library;
    private final File root;
    private final Heard heard;
    private final Handler screen = new Handler(Looper.getMainLooper());
    private final WifiManager.MulticastLock lock;
    private ServerSocket calls;
    private DatagramSocket asks;

    // What the page shows. Changed by the calls' thread under `this`, read by the screen's the same way.
    final String code = String.format(Locale.ROOT, "%06d", new SecureRandom().nextInt(1000000));
    private int tries;
    private String computer = "", now = "", state = "";                     // who called, the game that comes, « making » or « sending »
    private long last, done, size;
    private final List<Offer> offers = new ArrayList<>();
    private final Map<String, Offer> wanted = new LinkedHashMap<>();
    private final List<String> failed = new ArrayList<>();
    private int count, received, pairs, arrived;
    private String owner = "";                                          // the computer this page is about: the first that called, or the one just paired
    private boolean listed;                                             // its games came

    Link(Context c, Library library, File root, Heard heard) {
        this.library = library; this.root = root; this.heard = heard;
        lock = ((WifiManager)c.getApplicationContext().getSystemService(Context.WIFI_SERVICE)).createMulticastLock("retro-recomp");      // some phones hear no broadcast without it
        lock.setReferenceCounted(false);
    }

    boolean open() {
        if (calls != null) return true;
        try {
            ServerSocket s = new ServerSocket(); s.setReuseAddress(true); s.bind(new InetSocketAddress(PORT), 4);
            calls = s;
            sweep();
            DatagramSocket d = new DatagramSocket(null); d.setReuseAddress(true); d.bind(new InetSocketAddress(PORT));
            asks = d;
            lock.acquire();
            new Thread(() -> listen(s), "computer").start();
            new Thread(() -> answer(d), "computer-asks").start();
            return true;
        } catch (IOException e) { Log.w("Retro-Recomp", "the transfer cannot listen", e); close(); return false; }
    }
    /** What an app closed in the middle of a transfer left. */
    private void sweep() {
        File[] consoles = new File(root, "Games").listFiles(File::isDirectory);
        if (consoles != null) for (File one : consoles) { File[] parts = one.listFiles((d, n) -> n.startsWith(".arriving")); if (parts != null) for (File p : parts) p.delete(); }
    }
    void close() {
        try { if (calls != null) calls.close(); } catch (IOException e) { /* it is closed */ }
        if (asks != null) asks.close();
        if (lock.isHeld()) lock.release();
        calls = null; asks = null;
    }
    private void tell() { screen.post(heard::changed); }

    // ---- what the page reads and does

    boolean known() { return library.knowsOne(); }
    synchronized String computer() { return computer; }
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
    synchronized boolean making() { return state.equals("making"); }
    synchronized float share() { return size > 0 ? (float)done / size : 0; }
    synchronized void want(List<Offer> chosen) { wanted.clear(); failed.clear(); for (Offer o : chosen) wanted.put(o.key(), o); count = wanted.size(); received = 0; now = state = ""; done = size = 0; }
    synchronized void stop() { wanted.clear(); now = state = ""; }

    static String name(Context c) {
        String own = Settings.Global.getString(c.getContentResolver(), Settings.Global.DEVICE_NAME);
        return own == null || own.isEmpty() ? Build.MODEL : own;
    }
    /** This phone's address on its Wi-Fi, for a computer that does not find it by itself; null without a network. */
    static String address() {
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback() || !n.getName().startsWith("wlan") && !n.getName().startsWith("eth") && !n.getName().startsWith("ap")) continue;
                for (InetAddress a : Collections.list(n.getInetAddresses())) if (a instanceof Inet4Address) return a.getHostAddress();
            }
        } catch (IOException e) { /* no network */ }
        return null;
    }

    // ---- the computer's calls

    private void answer(DatagramSocket d) {
        byte[] room = new byte[256];
        while (!d.isClosed()) try {
            DatagramPacket p = new DatagramPacket(room, room.length);
            d.receive(p);
            if (!new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8).equals(ASK)) continue;
            byte[] own = new JSONObject().put("rr", 1).put("id", library.phone()).put("name", library.phoneName).toString().getBytes(StandardCharsets.UTF_8);
            d.send(new DatagramPacket(own, own.length, p.getSocketAddress()));
        } catch (IOException | JSONException e) { if (!d.isClosed()) Log.w("Retro-Recomp", "a computer's question", e); }
    }
    private void listen(ServerSocket s) {
        while (!s.isClosed()) try {
            Socket one = s.accept();
            new Thread(() -> { try (Socket c = one) { c.setSoTimeout(20000); call(c); } catch (IOException | JSONException | RuntimeException e) { Log.w("Retro-Recomp", "a computer's call: " + e); } }, "computer-call").start();
        } catch (IOException e) { if (!s.isClosed()) Log.w("Retro-Recomp", "the transfer", e); }
    }
    private static String line(InputStream in) throws IOException {
        StringBuilder s = new StringBuilder();
        for (int c; (c = in.read()) != '\n'; ) { if (c < 0 || s.length() > 8000) throw new IOException("cut"); if (c != '\r') s.append((char)c); }
        return s.toString();
    }
    private static void say(OutputStream out, int status, JSONObject what) throws IOException {
        byte[] data = what.toString().getBytes(StandardCharsets.UTF_8);
        out.write(("HTTP/1.1 " + status + " OK\r\nContent-Type: application/json\r\nContent-Length: " + data.length + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
        out.write(data); out.flush();
    }
    private void call(Socket c) throws IOException, JSONException {
        InputStream in = new BufferedInputStream(c.getInputStream(), 1 << 16);
        OutputStream out = c.getOutputStream();
        String[] asked = line(in).split(" ");
        Map<String, String> heads = new LinkedHashMap<>();
        for (String l; !(l = line(in)).isEmpty(); ) { int at = l.indexOf(':'); if (at > 0) heads.put(l.substring(0, at).trim().toLowerCase(Locale.ROOT), l.substring(at + 1).trim()); }
        if (asked.length < 2) return;
        long length = Long.parseLong(heads.getOrDefault("content-length", "0"));
        String path = asked[1], digest = heads.getOrDefault("x-sha256", "");
        if (asked[0].equals("PUT")) {
            if (!library.knows(heads.get("x-token"))) { say(out, 401, new JSONObject()); return; }
            String[] p = path.split("/");                               // "", file, console, file, part
            if (p.length != 5) { say(out, 404, new JSONObject()); return; }
            put(in, out, URLDecoder.decode(p[2], "UTF-8"), URLDecoder.decode(p[3], "UTF-8"), p[4], length, digest);
            return;
        }
        if (length > 8 << 20) { say(out, 413, new JSONObject()); return; }
        byte[] body = new byte[(int)length];
        for (int at = 0, n; at < body.length; at += n) if ((n = in.read(body, at, body.length - at)) < 0) throw new IOException("cut");
        JSONObject told = body.length == 0 ? new JSONObject() : new JSONObject(new String(body, StandardCharsets.UTF_8));
        if (path.equals("/pair")) { pair(out, told); return; }
        if (!library.knows(heads.get("x-token"))) { say(out, 401, new JSONObject()); return; }
        String token = heads.get("x-token");
        JSONArray list = new JSONArray();
        synchronized (this) { if (owner.isEmpty()) owner = token; if (!owner.equals(token)) { say(out, 200, new JSONObject().put("wanted", list).put("listed", true)); return; } }      // another computer: this page is not about it
        if (path.equals("/games")) games(told);
        if (path.equals("/told")) told(told);
        boolean has;
        synchronized (this) {
            last = System.currentTimeMillis(); has = listed;
            for (Offer o : wanted.values()) list.put(new JSONObject().put("console", o.console).put("file", o.file));
        }
        say(out, 200, new JSONObject().put("wanted", list).put("listed", has));
        tell();
    }
    private void pair(OutputStream out, JSONObject told) throws IOException, JSONException {
        boolean good;
        synchronized (this) { good = tries < 10 && code.equals(told.optString("code")); if (!good) ++tries; }
        if (!good) { say(out, 403, new JSONObject()); return; }
        byte[] word = new byte[16];
        new SecureRandom().nextBytes(word);
        StringBuilder token = new StringBuilder();
        for (byte b : word) token.append(String.format(Locale.ROOT, "%02x", b));
        library.know(token.toString(), told.optString("pc", "PC"));
        synchronized (this) { ++pairs; owner = token.toString(); computer = ""; offers.clear(); listed = false; }
        say(out, 200, new JSONObject().put("id", library.phone()).put("name", library.phoneName).put("token", token.toString()));
        tell();
    }
    private void games(JSONObject told) {
        List<Offer> found = new ArrayList<>();
        JSONArray all = told.optJSONArray("games");
        for (int i = 0; all != null && i < all.length(); ++i) {
            JSONObject one = all.optJSONObject(i);
            if (one == null) continue;
            Offer o = new Offer();
            o.system = one.optString("system"); o.identity = one.optString("identity"); o.console = one.optString("console"); o.file = one.optString("file"); o.title = one.optString("title", o.file);
            o.made = one.optString("made"); o.ready = one.optBoolean("ready");
            if (!plain(o.console) || !plain(o.file)) continue;
            String here = library.made(o.console, o.file);
            o.state = here == null ? "new" : here.equals(o.made) ? "same" : "update";
            found.add(o);
        }
        synchronized (this) { computer = told.optString("pc", "PC"); offers.clear(); offers.addAll(found); listed = true; }
    }
    private synchronized void told(JSONObject told) {
        String key = told.optString("console") + "/" + told.optString("file");
        Offer o = wanted.get(key);
        if (o == null) return;
        now = o.title; state = told.optString("state"); done = size = 0;
        if (state.equals("failed")) { Log.w("Retro-Recomp", o.title + ": " + told.optString("why")); wanted.remove(key); failed.add(o.title); }
    }
    /** A name of one folder or file: never a way out of it. */
    private static boolean plain(String name) { return !name.isEmpty() && name.length() < 200 && !name.startsWith(".") && name.indexOf('/') < 0 && name.indexOf('\0') < 0 && !name.equals("datas") && !name.endsWith(".part"); }

    static final String OWN_COVER = "own-cover";                         // beside a cover the player chose: no update replaces it
    /** No room: the rest is read and left, or the computer would never hear the answer; the game is not asked for again. */
    private void full(InputStream in, OutputStream out, long left, String console, String file) throws IOException {
        synchronized (this) { Offer o = wanted.remove(console + "/" + file); if (o != null) failed.add(o.title); }
        byte[] some = new byte[1 << 16];
        for (int n; left > 0 && (n = in.read(some, 0, (int)Math.min(some.length, left))) > 0; ) left -= n;
        say(out, 507, new JSONObject());
        tell();
    }
    private void put(InputStream in, OutputStream out, String console, String file, String part, long length, String digest) throws IOException, JSONException {
        File games = new File(root, "Games/" + console), card = new File(root, "Cards/" + console + "/" + file);
        boolean game = part.equals("game");
        if (!plain(console) || !plain(file) || !game && !part.equals("card") && !part.equals("cover")) { say(out, 404, new JSONObject()); return; }
        games.mkdirs(); card.mkdirs();
        if (root.getUsableSpace() < length + (32L << 20)) { full(in, out, length, console, file); return; }
        File made = game ? new File(games, ".arriving" + System.nanoTime() + ".part") : new File(card, part + "." + System.nanoTime() + ".part");
        Offer o;
        synchronized (this) { o = wanted.get(console + "/" + file); if (game && o != null) { now = o.title; state = "sending"; size = length; done = 0; } }
        String got;
        long left = length;
        boolean writing = false;
        try (FileOutputStream to = new FileOutputStream(made)) {
            MessageDigest sum = MessageDigest.getInstance("SHA-256");
            byte[] some = new byte[1 << 16];
            long shown = 0;
            while (left > 0) {
                int n = in.read(some, 0, (int)Math.min(some.length, left));
                if (n < 0) throw new IOException("cut");
                left -= n;
                if (game && o != null) synchronized (this) { if (!wanted.containsKey(o.key())) throw new IOException("stopped here"); }
                sum.update(some, 0, n); writing = true; to.write(some, 0, n); writing = false;
                if (game) synchronized (this) { done = length - left; last = System.currentTimeMillis(); }
                if (game && length - left - shown > length / 50) { shown = length - left; tell(); }
            }
            writing = true; to.getFD().sync(); writing = false;
            StringBuilder hex = new StringBuilder();
            for (byte b : sum.digest()) hex.append(String.format(Locale.ROOT, "%02x", b));
            got = hex.toString();
        } catch (NoSuchAlgorithmException e) { throw new IOException(e); } catch (IOException e) { made.delete(); if (!writing) throw e; full(in, out, left, console, file); return; }
        if (!got.equals(digest)) { made.delete(); say(out, 422, new JSONObject()); return; }
        if (game) {                                                     // whole: it takes its place, then its cover, then its card, which says which one it is
            if (!made.renameTo(new File(games, file))) { made.delete(); say(out, 500, new JSONObject()); return; }
            for (String one : new String[] {"cover", "card"}) {
                File p = new File(card, one + ".new");
                if (one.equals("cover") && new File(card, OWN_COVER).exists()) p.delete();                // the player chose another
                else if (p.isFile()) p.renameTo(new File(card, one.equals("cover") ? "cover.png" : "card.json"));
            }
            synchronized (this) { ++arrived; if (wanted.remove(console + "/" + file) != null) ++received; state = ""; last = System.currentTimeMillis(); }
        }
        else if (!made.renameTo(new File(card, part + ".new"))) { made.delete(); say(out, 500, new JSONObject()); return; }
        say(out, 201, new JSONObject().put("sha256", got));
        tell();
    }
}
