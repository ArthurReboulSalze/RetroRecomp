package com.retrorecomp.app;

import java.util.ArrayList;

/** What stands on the touch screen for each console: the shapes, the places and the words of its real pad, and the keyboard of a computer (Arthur's mock-ups of 26 December 2026).
 *  Lengths are those of a screen 1080 high: a face's place from the middle of the right thumb's side, a side button's height from the same middle. Which button of the pad each one is
 *  follows native/hostkit/adapters. */
final class Console {
    static final int A = 1, B = 2, X = 4, Y = 8, L1 = 16, R1 = 32, BACK = 64, START = 128, HOME = 256, L2 = 512, R2 = 1024, UP = 2048, DOWN = 4096, LEFT = 8192, RIGHT = 16384;
    /** The directions: a bare cross, in a square, in a disc, in a dish, a stick, four arrows. */
    static final int BARE = 0, SQUARE = 1, DISC = 2, DISH = 3, STICK = 4, SPLIT = 5;
    /** The buttons: round; round in a square frame; a bar with its word in it; a slot, a bar and an arrow with the word above; a leaning pill with the word below; one of PlayStation's signs. */
    static final int ROUND = 0, FRAMED = 1, BAR = 2, SLOT = 3, THIN = 4, ARROW = 5, LEANING = 6, SIGN = 7;

    static final class Button {
        int kind, out; float x, y, w, h, angle, size; String word, under;
    }
    static final class Key {
        String word, small; int scan; float width, height;       // no word: a gap
    }

    final String folder;
    float ratio = 4 / 3f, arms = 190;
    float tall;                                                   // held upright: the picture's proportions where it may be nearer a square than `ratio`; 0: the same
    float upright() { return tall > 0 ? tall : ratio; }
    private Console upright(float tall) { this.tall = tall; return this; }          // its own pixels, square: what its games show at first
    int cross = BARE;
    boolean analog, bands, rubber;                                // rubber: the Spectrum's keys, their corners round
    boolean typed;                                                // the keys are the PC's own (ColecoVision's keypad, bound in the game's controls), not the machine's
    final ArrayList<Button> faces = new ArrayList<>(), left = new ArrayList<>(), right = new ArrayList<>(), tops = new ArrayList<>();       // tops: x -1 left, 1 right; y the row
    Key[][] keysLeft, keysRight, keysWhole;                       // lying: half a keyboard under each thumb; standing: the whole one
    float[] stepsLeft, stepsRight, stepsWhole;                    // how far each row stands in

    private Console(String folder) { this.folder = folder; }
    private Console cross(int style, float arms) { cross = style; this.arms = arms; return this; }
    private static Button button(int kind, String word, int out, float x, float y, float w, float h, float size, float angle) {
        Button b = new Button(); b.kind = kind; b.word = word; b.out = out; b.x = x; b.y = y; b.w = w; b.h = h; b.size = size; b.angle = angle; return b;
    }
    private Console face(int kind, String word, int out, float x, float y, float r, float size) { faces.add(button(kind, word, out, x, y, r, r, size, 0)); return this; }
    private Console face(String word, int out, float x, float y, float r) { return face(ROUND, word, out, x, y, r, r * .75f); }
    private Console two(String one, int a, String other, int b) { return face(one, a, -104, 45, 90).face(other, b, 102, -35, 90); }
    private Console left(int kind, String word, int out, float y, float w, float h, float size, float angle) { left.add(button(kind, word, out, 0, y, w, h, size, angle)); return this; }
    private Console right(int kind, String word, int out, float y, float w, float h, float size, float angle) { right.add(button(kind, word, out, 0, y, w, h, size, angle)); return this; }
    private Console bars(String one, String other) {              // the two under the thumbs, of a machine that names none itself
        if (one != null) left(BAR, one, BACK, 378, 125, 45, 40, 0);
        return right(BAR, other, START, 378, 125, 45, 40, 0);
    }
    private Console leaning(String one, String other) { return left(LEANING, one, BACK, 350, 88, 24, 36, -24).right(LEANING, other, START, 350, 88, 24, 36, -24); }
    private Console top(String word, int out, int side, int row) { tops.add(button(BAR, word, out, side, row, 105, 42, 42, 0)); return this; }
    private Console keyboard(Key[][] l, float[] stepsL, Key[][] r, float[] stepsR, Key[][] whole, float[] stepsW) {
        keysLeft = l; stepsLeft = stepsL; keysRight = r; stepsRight = stepsR; keysWhole = whole; stepsWhole = stepsW; return this;
    }

    private static Console nes() {
        return new Console("Nintendo NES").face(FRAMED, "B", B, -110, 10, 80, 60).face(FRAMED, "A", A, 108, 10, 80, 60)
            .left(SLOT, "SELECT", BACK, 366, 112, 44, 38, 0).right(SLOT, "START", START, 366, 112, 44, 38, 0).upright(16 / 15f);
    }
    private static Console sega(String folder) {
        Console c = new Console(folder).cross(SQUARE, 180).face("1", A, -110, 0, 92).face("2", B, 108, 0, 92).bars(null, "PAUSE");
        if (folder.equals("Master System")) c.faces.get(0).under = "START";
        return c;
    }
    private static Console gameBoy(String folder, float ratio) {
        Console c = new Console(folder).face("B", A, -104, 50, 88).face("A", B, 102, -45, 88).leaning("SELECT", "START"); c.ratio = ratio; return c;
    }
    private static Console engine(String folder) {
        return new Console(folder).cross(DISH, 176).two("II", A, "I", B).left(THIN, "SELECT", BACK, 378, 104, 30, 36, 0).right(THIN, "RUN", START, 378, 104, 30, 36, 0);
    }
    private static Console msx(String folder) {
        return new Console(folder).cross(STICK, 190).two("1", A, "2", B).bars("F1", "SPACE").keyboard(
            Keys.rows(Keys.MSX, "~F1 F2 F3 F4 F5 STOP", "ESC 1! 2@ 3# 4$ 5%", "TAB:1.3 Q W E R T", "CTRL:1.5 A S D F G", "SHIFT:2 Z X C V B", "CAPS GRAPH SPACE:3.6"), null,
            Keys.rows(Keys.MSX, "~SELECT:1.5 HOME INS DEL", "6^ 7& 8* 9( 0) -_ =+ \\| BS", "Y U I O P [{ ]} RETURN:1.5", "H J K L ;: '\" `~ up", "N M ,< .> /? SHIFT left right", "SPACE:2.4 CODE _:1.6 down"), null,
            Keys.rows(Keys.MSX, "~ESC F1 F2 F3 F4 F5 STOP SELECT HOME INS DEL", "1! 2@ 3# 4$ 5% 6^ 7& 8* 9( 0) BS", "Q W E R T Y U I O P [{", "A S D F G H J K L ;: RETURN",
                "SHIFT Z X C V B N M ,< .> /?", "CTRL CAPS GRAPH SPACE:3 CODE left up down right", "~TAB -_ =+ \\| ]} '\" `~"), null);
    }

    private static Console[] all() {
        Console gear = new Console("Game Gear").cross(DISC, 172).face("1", A, -104, 50, 90).face("2", B, 102, -40, 90).right(BAR, "START", START, -270, 105, 40, 38, 0);
        gear.tall = 10 / 9f;                                       // its own LCD, 160x144, nearly a square; 4:3 is a choice of its menu
        Console advance = gameBoy("Game Boy Advance", 3 / 2f).top("L", L1, -1, 0).top("R", R1, 1, 0);
        Console coleco = new Console("ColecoVision").cross(STICK, 196).face(BAR, "L", A, -94, 0, 58, 60).face(BAR, "R", B, 126, 0, 58, 60).keyboard(null, null,
            Keys.rows(Keys.PAD, "1 2 3", "4 5 6", "7 8 9", "* 0 #"), null, Keys.rows(Keys.PAD, "1 2 3", "4 5 6", "7 8 9", "* 0 #"), null);
        for (Button b : coleco.faces) b.h = 130;
        coleco.typed = true;
        Console spectrum = new Console("ZX Spectrum").cross(STICK, 196).face("FIRE", A, 0, 0, 138).bars("SPACE", "ENTER").keyboard(
            Keys.rows(Keys.ZX, "1! 2@ 3# 4$ 5%", "Q\u2264 W\u2260 E\u2265 R< T>", "A[STOP] S[NOT] D[STEP] F[TO] G[THEN]", "CAPS+SHIFT:1.25 Z: X\u00A3 C? V/"), new float[] {0, .18f, .30f, 0},
            Keys.rows(Keys.ZX, "6& 7' 8( 9) 0_", "Y[AND] U[OR] I[AT] O; P\"", "H\u2191 J\u2212 K+ L= ENTER", "B* N, M. SYMBOL+SHIFT:1.15 SPACE:1.3"), new float[] {.42f, .26f, .13f, 0},
            Keys.rows(Keys.ZX, "1! 2@ 3# 4$ 5% 6& 7' 8( 9) 0_", "Q\u2264 W\u2260 E\u2265 R< T> Y[AND] U[OR] I[AT] O; P\"", "A[STOP] S[NOT] D[STEP] F[TO] G[THEN] H\u2191 J\u2212 K+ L= ENTER",
                "CAPS+SHIFT Z: X\u00A3 C? V/ B* N, M. SYMBOL+SHIFT SPACE"), null);
        spectrum.rubber = true;
        Console amstrad = new Console("Amstrad CPC").cross(STICK, 190).two("1", A, "2", B).bars("RETURN", "SPACE").keyboard(
            Keys.rows(Keys.CPC, "~f1 f2 f3 f4 f5", "ESC 1! 2\" 3# 4$ 5%", "TAB:1.3 Q W E R T", "CAPS:1.5 A S D F G", "SHIFT:2 Z X C V B", "CTRL:1.5 COPY:1.3 SPACE:3.2"), null,
            Keys.rows(Keys.CPC, "~f6 f7 f8 f9 f0 f.", "6& 7' 8( 9) 0_ -= ^\u00A3 CLR DEL", "Y U I O P @| [{ RETURN:1.6", "H J K L :* ;+ ]} up", "N M ,< .> /? \\` left right", "SPACE:3 ENTER:1.4 _:1.6 down"), null,
            Keys.rows(Keys.CPC, "~f1 f2 f3 f4 f5 f6 f7 f8 f9 f0 f.", "ESC 1! 2\" 3# 4$ 5% 6& 7' 8( 9) 0_", "Q W E R T Y U I O P DEL", "A S D F G H J K L RETURN:2",
                "SHIFT Z X C V B N M ,< .> /?", "CTRL COPY SPACE:4 ENTER left up down right", "~TAB CAPS -= ^\u00A3 @| [{ :* ;+ ]} \\` CLR"), null);
        Console drive = new Console("Mega Drive").cross(DISC, 178).face("A", A, -134, 120, 70).face("B", B, 4, 68, 70).face("C", X, 142, 16, 70)
            .face("X", Y, -134, -60, 50).face("Y", L1, -4, -108, 50).face("Z", R1, 126, -156, 50).left(BAR, "MODE", BACK, 378, 100, 36, 36, 0).right(BAR, "START", START, 340, 112, 38, 38, -8);
        Console nintendo = new Console("Super Nintendo").cross(DISH, 184).face("Y", Y, -141, 0, 72).face("X", X, 0, -141, 72).face("B", B, 0, 141, 72).face("A", A, 141, 0, 72)
            .leaning("SELECT", "START").top("L", L1, -1, 0).top("R", R1, 1, 0);
        nintendo.bands = true;
        Console station = new Console("PlayStation").cross(SPLIT, 190).face(SIGN, "\u25A1", X, -134, 0, 74, 30).face(SIGN, "\u25B3", Y, 0, -134, 74, 30).face(SIGN, "\u2715", A, 0, 134, 74, 30)
            .face(SIGN, "\u25CB", B, 134, 0, 74, 30).left(THIN, "SELECT", BACK, 378, 70, 28, 36, 0).right(ARROW, "START", START, 378, 60, 32, 36, 0)
            .top("L2", L2, -1, 0).top("L1", L1, -1, 1).top("R2", R2, 1, 0).top("R1", R1, 1, 1);
        Console neo = new Console("Neo Geo").cross(STICK, 196).face("A", A, -152, 140, 72).face("B", B, -104, -10, 72).face("C", X, 24, -110, 72).face("D", Y, 162, -150, 72).bars("COIN", "START");
        Console capcom = new Console("CPS-1").cross(STICK, 196).face("1", A, -144, 120, 66).face("2", B, 0, 80, 66).face("3", X, 144, 100, 66)
            .face("4", Y, -144, -40, 66).face("5", L1, 0, -80, 66).face("6", R1, 144, -60, 66).bars("COIN", "START");
        return new Console[] {nes(), sega("Master System"), sega("SG-1000"), gear, gameBoy("Game Boy", 10 / 9f), gameBoy("Game Boy Color", 10 / 9f), advance, engine("PC Engine"), engine("PC Engine CD"),
            coleco, spectrum, amstrad, msx("MSX"), msx("MSX2"), msx("MSX2+"), drive, nintendo, station, neo, capcom};
    }
    /** Any other machine: a plain pad, by the buttons' places. */
    static Console of(String folder) {
        for (Console c : all()) if (c.folder.equals(folder)) return c;
        Console other = new Console("").cross(STICK, 190).face("X", X, -141, 0, 72).face("Y", Y, 0, -141, 72).face("A", A, 0, 141, 72).face("B", B, 141, 0, 72).bars("SELECT", "START")
            .top("L2", L2, -1, 0).top("L1", L1, -1, 1).top("R2", R2, 1, 0).top("R1", R1, 1, 1);
        other.analog = true;
        return other;
    }
}
