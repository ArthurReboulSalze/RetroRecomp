package com.retrorecomp.app;

import java.util.HashMap;

/** The keyboards' rows, written as they are read: "Q W E", a key's second sign right after it ("1!", a whole word in brackets: "A[STOP]"), its width after a colon, two lines joined by a plus,
 *  « _ » for a gap; a row that starts with « ~ » is a low one. Each machine's table gives the key of a PC keyboard that stands for a key there (SDL's scancodes, the `guest_keys` of
 *  native/hostkit/adapters); letters and digits are the same everywhere. */
final class Keys {
    static final float LOW = .72f;
    static final String ZX = "ENTER=40 SPACE=44 CAPS+SHIFT=225 SYMBOL+SHIFT=224";
    static final String CPC = "ESC=41 -=45 ^=46 TAB=43 @=47 [=48 CAPS=57 :=51 ;=52 ]=49 SHIFT=225 ,=54 .=55 /=56 \\=100 RETURN=40 CTRL=224 COPY=226 SPACE=44 ENTER=88 CLR=76 DEL=42 up=82 down=81 left=80 right=79 "
        + "f0=98 f1=89 f2=90 f3=91 f4=92 f5=93 f6=94 f7=95 f8=96 f9=97 f.=99";
    static final String MSX = "F1=58 F2=59 F3=60 F4=61 F5=62 STOP=72 SELECT=77 HOME=74 INS=73 DEL=76 ESC=41 TAB=43 -=45 ==46 [=47 ]=48 ;=51 '=52 `=53 ,=54 .=55 /=56 \\=49 RETURN=40 SHIFT=225 CTRL=224 GRAPH=226 "
        + "CAPS=57 CODE=230 SPACE=44 BS=42 up=82 down=81 left=80 right=79";
    static final String PAD = "*=47 #=48";                       // the ColecoVision's keypad: the keys its controls page starts with

    static Console.Key[][] rows(String table, String... rows) {
        HashMap<String, Integer> scans = new HashMap<>();
        for (int i = 0; i < 26; ++i) scans.put(String.valueOf((char) ('A' + i)), 4 + i);
        for (int i = 0; i < 10; ++i) scans.put(String.valueOf((char) ('0' + i)), i == 0 ? 39 : 29 + i);
        for (String one : table.split(" ")) { int at = one.lastIndexOf('='); scans.put(one.substring(0, at), Integer.parseInt(one.substring(at + 1))); }
        Console.Key[][] out = new Console.Key[rows.length][];
        for (int r = 0; r < rows.length; ++r) {
            boolean low = rows[r].startsWith("~");
            String[] all = (low ? rows[r].substring(1) : rows[r]).split(" ");
            out[r] = new Console.Key[all.length];
            for (int i = 0; i < all.length; ++i) {
                Console.Key k = out[r][i] = new Console.Key();
                String word = all[i];
                k.width = 1; k.height = low ? LOW : 1;
                int colon = word.lastIndexOf(':');
                if (colon > 0 && colon < word.length() - 1 && Character.isDigit(word.charAt(colon + 1))) { k.width = Float.parseFloat(word.substring(colon + 1)); word = word.substring(0, colon); }
                if (word.equals("_")) continue;
                int bracket = word.indexOf('[');
                if (!scans.containsKey(word)) {
                    if (bracket > 0 && word.endsWith("]")) { k.small = word.substring(bracket + 1, word.length() - 1); word = word.substring(0, bracket); }
                    else { k.small = word.substring(1); word = word.substring(0, 1); }
                }
                k.word = word;
                k.scan = scans.get(word);
            }
        }
        return out;
    }
}
