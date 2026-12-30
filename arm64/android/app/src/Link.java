package com.retrorecomp.app;

import android.content.Context;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import java.io.File;
import java.io.IOException;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** The transfer (Calls) on a real phone: its networks, its library, its screen. */
final class Link extends Calls {
    interface Heard { void changed(); }
    private final Library library;
    private final WifiManager.MulticastLock lock;
    boolean another;                                                    // the player asked for the number of another computer: kept when the screen is turned

    Link(Context c, Library library, File root, Heard heard) {
        super(new Keeper() {
            private final Handler screen = new Handler(Looper.getMainLooper());
            @Override public String phone() { return library.phone(); }
            @Override public String phoneName() { return library.phoneName; }
            @Override public List<String> tokens() { return library.computers(); }
            @Override public void know(String token, String computer) { library.know(token, computer); }
            @Override public String app() { return library.app; }
            @Override public int contract() { return Games.CONTRACT; }
            @Override public org.json.JSONObject card(String console, String file) { return library.card(console, file); }
            @Override public List<String> files(String console) { return library.files(console); }
            @Override public void look(String colours) { if (!colours.equals(library.kept("pc_theme"))) library.keep("pc_theme", colours); }
            @Override public List<String> addresses() { return Link.addresses(); }
            @Override public void changed() { screen.post(heard::changed); }
            @Override public void note(String what, Throwable why) { Log.w("Retro-Recomp", why == null ? what : what + ": " + why); }
        }, root);
        this.library = library;
        lock = ((WifiManager)c.getApplicationContext().getSystemService(Context.WIFI_SERVICE)).createMulticastLock("retro-recomp");      // some phones hear no broadcast without it
        lock.setReferenceCounted(false);
    }
    @Override boolean open() { boolean on = super.open(); if (on) lock.acquire(); return on; }
    @Override void close() { super.close(); if (lock.isHeld()) lock.release(); }
    boolean known() { return !library.computers().isEmpty(); }
    /** Every computer that was paired: each types a number again. */
    void forget() { library.forgetComputers(); nobody(); }

    static String name(Context c) {
        String own = Settings.Global.getString(c.getContentResolver(), Settings.Global.DEVICE_NAME);
        return own == null || own.isEmpty() ? Build.MODEL : own;
    }
    /** This phone's addresses on a Wi-Fi, its own hotspot or a cable; never the mobile network's nor a VPN's. */
    static List<String> addresses() {
        List<String> out = new ArrayList<>();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || !n.getName().matches("(wlan|swlan|eth|ap).*")) continue;
                for (InetAddress a : Collections.list(n.getInetAddresses())) if (a instanceof Inet4Address) out.add(a.getHostAddress());
            }
        } catch (IOException | NullPointerException e) { /* no network */ }
        return out;
    }
    /** For a computer that does not find this phone by itself; null without a network. */
    static String address() { List<String> all = addresses(); return all.isEmpty() ? null : all.get(0); }
}
