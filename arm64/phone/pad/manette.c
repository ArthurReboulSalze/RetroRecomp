/* manette: a pad on the touch screen, beside the game (Retro-Recomp on a phone; Arthur's mock-up of 23 December 2026).
 * It shows while a game is in front and no real pad is there: in the black bands beside the picture when the phone lies, under the picture when it
 * stands. The buttons are the console's, read from the folder the game is in. What the fingers press goes to the game through a pad made
 * by the kernel (uinput), so no game knows anything of this program and none is built again. */
#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/extensions/XInput2.h>
#include <X11/extensions/shape.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/uinput.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include "labels.h"

#define NAME "Retro-Recomp touch pad"
#define GOLD 0xD4A737
#define FINGERS 10
#define PARTS 16

/* ---- the pad the games see ---- */
enum { A = 1, B = 2, X = 4, Y = 8, L1 = 16, R1 = 32, BACK = 64, START = 128, HOME = 256, L2 = 512, R2 = 1024, UP = 2048, DOWN = 4096, LEFT = 8192, RIGHT = 16384 };
static const struct { int bit, code; } buttons[] = {{A, BTN_SOUTH}, {B, BTN_EAST}, {X, BTN_NORTH}, {Y, BTN_WEST}, {L1, BTN_TL}, {R1, BTN_TR},
    {BACK, BTN_SELECT}, {START, BTN_START}, {HOME, BTN_MODE}};
static int pad = -1, held, stick_x, stick_y, lit;      /* lit: what is drawn pressed */

static void send_event(int type, int code, int value) {
    struct input_event e; memset(&e, 0, sizeof e); e.type = type; e.code = code; e.value = value;
    if (write(pad, &e, sizeof e) != sizeof e) perror("pad");
}
static void axis(int code, int low, int high) {
    struct uinput_abs_setup a; memset(&a, 0, sizeof a); a.code = code; a.absinfo.minimum = low; a.absinfo.maximum = high;
    ioctl(pad, UI_SET_ABSBIT, code); ioctl(pad, UI_ABS_SETUP, &a);
}
static int plug(void) {
    struct uinput_setup s; static int told;
    if (pad >= 0) return 1;
    pad = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (pad < 0) { if (!told++) perror("/dev/uinput"); return 0; }
    ioctl(pad, UI_SET_EVBIT, EV_KEY); ioctl(pad, UI_SET_EVBIT, EV_ABS);
    for (size_t i = 0; i < sizeof buttons / sizeof *buttons; ++i) ioctl(pad, UI_SET_KEYBIT, buttons[i].code);
    ioctl(pad, UI_SET_KEYBIT, BTN_THUMBL); ioctl(pad, UI_SET_KEYBIT, BTN_THUMBR);
    axis(ABS_X, -32767, 32767); axis(ABS_Y, -32767, 32767); axis(ABS_RX, -32767, 32767); axis(ABS_RY, -32767, 32767);
    axis(ABS_Z, 0, 255); axis(ABS_RZ, 0, 255); axis(ABS_HAT0X, -1, 1); axis(ABS_HAT0Y, -1, 1);
    memset(&s, 0, sizeof s); s.id.bustype = BUS_VIRTUAL; snprintf(s.name, sizeof s.name, "%s", NAME);
    if (ioctl(pad, UI_DEV_SETUP, &s) || ioctl(pad, UI_DEV_CREATE)) { perror("uinput"); close(pad); pad = -1; return 0; }
    held = stick_x = stick_y = 0; return 1;
}
static void unplug(void) { if (pad >= 0) { ioctl(pad, UI_DEV_DESTROY); close(pad); } pad = -1; held = 0; }
static void press(int now, int x, int y) {
    int turned = now ^ held, any = 0;
    if (pad < 0) return;
    for (size_t i = 0; i < sizeof buttons / sizeof *buttons; ++i) if (turned & buttons[i].bit) { send_event(EV_KEY, buttons[i].code, !!(now & buttons[i].bit)); any = 1; }
    if (turned & L2) { send_event(EV_ABS, ABS_Z, now & L2 ? 255 : 0); any = 1; }
    if (turned & R2) { send_event(EV_ABS, ABS_RZ, now & R2 ? 255 : 0); any = 1; }
    if (turned & (LEFT | RIGHT)) { send_event(EV_ABS, ABS_HAT0X, !!(now & RIGHT) - !!(now & LEFT)); any = 1; }
    if (turned & (UP | DOWN)) { send_event(EV_ABS, ABS_HAT0Y, !!(now & DOWN) - !!(now & UP)); any = 1; }
    if (x != stick_x) { send_event(EV_ABS, ABS_X, x); any = 1; }
    if (y != stick_y) { send_event(EV_ABS, ABS_Y, y); any = 1; }
    held = now; stick_x = x; stick_y = y;
    if (any) send_event(EV_SYN, SYN_REPORT, 0);
}
/* a pad that is not ours (BTN_GAMEPAD, 304): this phone's kernel lists no « js » handler */
static int real_pad(void) {
    char line[1024]; int found = 0, ours = 0; FILE *f = fopen("/proc/bus/input/devices", "r");
    if (!f) return 0;
    while (fgets(line, sizeof line, f)) {
        if (!strncmp(line, "N: Name=", 8)) ours = strstr(line, NAME) != 0;
        if (!strncmp(line, "B: KEY=", 7) && !ours) {        /* 64-bit words, the highest first */
            unsigned long long word[16]; int n = 0;
            for (char *w = strtok(line + 7, " \n"); w && n < 16; w = strtok(0, " \n")) word[n++] = strtoull(w, 0, 16);
            if (n > 304 / 64 && word[n - 1 - 304 / 64] >> (304 % 64) & 1) found = 1;
        }
    }
    fclose(f); return found;
}

/* ---- the consoles: the buttons as each game takes them from a pad (native/hostkit/adapters) ---- */
enum { TWO, SIX, DIAMOND, FOUR };
static const struct console { const char *folder; float ratio; int face; struct { const char *text; int out; } key[6], side[2]; int shoulders, stick; } consoles[] = {
    {"Nintendo NES", 4 / 3.f, TWO, {{"B", B}, {"A", A}}, {{"SELECT", BACK}, {"START", START}}, 0, 0},
    {"Master System", 4 / 3.f, TWO, {{"1", A}, {"2", B}}, {{0, 0}, {"PAUSE", START}}, 0, 0},
    {"Game Gear", 4 / 3.f, TWO, {{"1", A}, {"2", B}}, {{0, 0}, {"START", START}}, 0, 0},
    {"SG-1000", 4 / 3.f, TWO, {{"1", A}, {"2", B}}, {{0, 0}, {"PAUSE", START}}, 0, 0},
    {"ColecoVision", 4 / 3.f, TWO, {{"1", A}, {"2", B}}, {{0, 0}, {"KEYPAD", Y}}, 0, 0},
    {"Game Boy", 10 / 9.f, TWO, {{"B", A}, {"A", B}}, {{"SELECT", BACK}, {"START", START}}, 0, 0},
    {"Game Boy Color", 10 / 9.f, TWO, {{"B", A}, {"A", B}}, {{"SELECT", BACK}, {"START", START}}, 0, 0},
    {"Game Boy Advance", 3 / 2.f, TWO, {{"B", A}, {"A", B}}, {{"SELECT", BACK}, {"START", START}}, 1, 0},
    {"PC Engine", 4 / 3.f, TWO, {{"II", A}, {"I", B}}, {{"SELECT", BACK}, {"RUN", START}}, 0, 0},
    {"PC Engine CD", 4 / 3.f, TWO, {{"II", A}, {"I", B}}, {{"SELECT", BACK}, {"RUN", START}}, 0, 0},
    {"MSX", 4 / 3.f, TWO, {{"A", A}, {"B", B}}, {{"F1", BACK}, {"SPACE", START}}, 0, 0},
    {"MSX2", 4 / 3.f, TWO, {{"A", A}, {"B", B}}, {{"F1", BACK}, {"SPACE", START}}, 0, 0},
    {"MSX2+", 4 / 3.f, TWO, {{"A", A}, {"B", B}}, {{"F1", BACK}, {"SPACE", START}}, 0, 0},
    {"ZX Spectrum", 4 / 3.f, TWO, {{"1", A}, {"2", B}}, {{"SPACE", BACK}, {"ENTER", START}}, 0, 0},
    {"Amstrad CPC", 4 / 3.f, TWO, {{"1", A}, {"2", B}}, {{"RETURN", BACK}, {"SPACE", START}}, 0, 0},
    {"Mega Drive", 4 / 3.f, SIX, {{"A", A}, {"B", B}, {"C", X}, {"X", Y}, {"Y", L1}, {"Z", R1}}, {{"MODE", BACK}, {"START", START}}, 0, 0},
    {"Super Nintendo", 4 / 3.f, DIAMOND, {{"Y", Y}, {"X", X}, {"B", B}, {"A", A}}, {{"SELECT", BACK}, {"START", START}}, 1, 0},
    {"PlayStation", 4 / 3.f, DIAMOND, {{"[]", X}, {"/\\", Y}, {"><", A}, {"()", B}}, {{"SELECT", BACK}, {"START", START}}, 2, 0},
    {"Neo Geo", 4 / 3.f, FOUR, {{"A", A}, {"B", B}, {"C", X}, {"D", Y}}, {{"COIN", BACK}, {"START", START}}, 0, 0},
    {"CPS-1", 4 / 3.f, SIX, {{"4", Y}, {"5", L1}, {"6", R1}, {"1", A}, {"2", B}, {"3", X}}, {{"COIN", BACK}, {"START", START}}, 0, 0},
    /* any other game of ours: a plain pad, by the buttons' places */
    {"Games", 4 / 3.f, DIAMOND, {{"X", X}, {"Y", Y}, {"A", A}, {"B", B}}, {{"SELECT", BACK}, {"START", START}}, 2, 1}};
#define CONSOLES (int)(sizeof consoles / sizeof *consoles)

/* ---- the parts of the pad, in the screen's pixels ---- */
enum { CROSS, ROUND, PILL, MENU };
static struct part { int kind, out; float x, y, w, h; const char *text; int size; } parts[PARTS];
static int count; static float unit; static XRectangle hole, room;      /* where the game shows through; where its window is */

static void add(int kind, float x, float y, float w, float h, const char *text, int out, int size) {
    if (count < PARTS) parts[count++] = (struct part){kind, out, x * unit, y * unit, w * unit, h * unit, text, size};
}
static void faces(const struct console *c, float x, float y, float k) {
    static const float two[][2] = {{-72, 20}, {72, -20}}, six[][2] = {{-100, 75}, {0, 45}, {100, 15}, {-100, -55}, {0, -85}, {100, -115}},
        diamond[][2] = {{-94, 0}, {0, -94}, {0, 94}, {94, 0}}, four[][2] = {{-66, 66}, {66, 40}, {-66, -66}, {66, -92}};
    const float (*at)[2] = c->face == TWO ? two : c->face == SIX ? six : c->face == FOUR ? four : diamond; float r = c->face == SIX ? 47 : 54;
    for (int i = 0; i < 6 && c->key[i].text; ++i) add(ROUND, x + at[i][0] * k, y + at[i][1] * k, r * k, r * k, c->key[i].text, c->key[i].out, 40);
}
static void lay_out(const struct console *c, int width, int height) {
    count = 0;
    if (width > height) {                     /* lying: the two bands beside the picture */
        unit = height / 720.f; float W = width / unit, w = fminf(720 * c->ratio, W - 420), m = (W - w) / 2, cx = fminf(160, m / 2 + 12), rx = W - cx - 4, k = fminf(1, (m - 16) / 308);
        float a = fminf(136, m / 2 - 10);
        add(CROSS, c->ratio > 1.4f ? m / 2 : cx + 4, 400, a, a, 0, 0, 0); faces(c, rx, 400, k);
        if (c->shoulders == 1) { add(PILL, cx - 44 * k, 58, 90 * k, 35, "L", L1, 27); add(PILL, rx - 38 * k, 58, 75 * k, 35, "R", R1, 27); }
        if (c->shoulders == 2) { add(PILL, cx - 74 * k, 58, 62 * k, 35, "L2", L2, 27); add(PILL, cx + 74 * k, 58, 62 * k, 35, "L1", L1, 27);
            add(PILL, rx - 70 * k, 58, 62 * k, 35, "R2", R2, 27); add(PILL, rx - 70 * k, 150, 62 * k, 35, "R1", R1, 27); }
        add(MENU, W - 52, 58, 38, 38, 0, HOME, 0);
        if (c->side[0].text) add(PILL, cx, 652, 85 * k, 30, c->side[0].text, c->side[0].out, 27);
        add(PILL, rx, 652, 85 * k, 30, c->side[1].text, c->side[1].out, 27);
        hole = (XRectangle){(short)lroundf(m * unit), 0, (unsigned short)lroundf(w * unit), (unsigned short)height}; room = hole;
    } else {                                  /* standing: the picture on top, the pad under it */
        /* a dock cannot take more than half the screen (openbox): the game's window has the upper half, its picture in the middle of it, and the pad
         * covers what is left of that window under the picture */
        unit = width / 720.f; float H = height / unit, h = 720 / c->ratio, base = 400 + h / 2, from = fminf(H / 4 + h / 2, H / 2), k = fminf(1, (H - from) / (1600 - base));
#define DOWN_AT(v) (from + ((v) - base) * k)      /* the mock-up's places, in the room under the picture */
        add(CROSS, 172, DOWN_AT(1010), 146 * fminf(1, k + .1f), 146 * fminf(1, k + .1f), 0, 0, 0); faces(c, 544, DOWN_AT(1010), 1.06f * k);
        if (c->shoulders == 1) { add(PILL, 120, DOWN_AT(745), 95, 38 * k, "L", L1, 27); add(PILL, 600, DOWN_AT(745), 95, 38 * k, "R", R1, 27); }
        if (c->shoulders == 2) { add(PILL, 90, DOWN_AT(745), 65, 38 * k, "L2", L2, 27); add(PILL, 235, DOWN_AT(745), 65, 38 * k, "L1", L1, 27);
            add(PILL, 485, DOWN_AT(745), 65, 38 * k, "R1", R1, 27); add(PILL, 630, DOWN_AT(745), 65, 38 * k, "R2", R2, 27); }
        if (c->side[0].text) add(PILL, 172, DOWN_AT(1330), 95, 32 * k, c->side[0].text, c->side[0].out, 27);
        add(PILL, 544, DOWN_AT(1330), 95, 32 * k, c->side[1].text, c->side[1].out, 27); add(MENU, 360, DOWN_AT(1330), 38 * k, 38 * k, 0, HOME, 0);
        hole = (XRectangle){0, 0, (unsigned short)width, (unsigned short)lroundf(from * unit)}; room = (XRectangle){0, 0, (unsigned short)width, (unsigned short)(height - height / 2)};
    }
}

/* ---- drawing: distances to the shapes, so every edge is smooth at every size ---- */
static unsigned *canvas; static int canvas_w, canvas_h;
static float box(float x, float y, float w, float h, float r) {
    float dx = fabsf(x) - w + r, dy = fabsf(y) - h + r, ox = fmaxf(dx, 0), oy = fmaxf(dy, 0); return sqrtf(ox * ox + oy * oy) + fminf(fmaxf(dx, dy), 0) - r;
}
static float line(float x, float y, float x0, float y0, float x1, float y1) {
    float dx = x1 - x0, dy = y1 - y0, t = ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy); t = fminf(1, fmaxf(0, t)); return hypotf(x - x0 - t * dx, y - y0 - t * dy);
}
static void mix(unsigned *p, unsigned colour, float a) {
    if (a <= 0) return;
    if (a > 1) a = 1;
    unsigned out = 0; for (int s = 0; s < 24; s += 8) { float under = *p >> s & 255, over = colour >> s & 255; out |= (unsigned)(under + (over - under) * a + .5f) << s; } *p = out;
}
static float word_at(const struct word *w, float x, float y, float scale) {     /* the mean of the mask under one pixel */
    float x0 = x / scale, y0 = y / scale, step = 1 / scale, sum = 0; int n = (int)ceilf(step), all = 0;
    if (x0 < -step || y0 < -step || x0 > w->w || y0 > w->h) return 0;
    for (int j = 0; j < n + 1; ++j) for (int i = 0; i < n + 1; ++i, ++all) {
        int u = (int)floorf(x0 + step * i / (n + 1)), v = (int)floorf(y0 + step * j / (n + 1)); if (u >= 0 && v >= 0 && u < w->w && v < w->h) sum += w->grey[v * w->w + u];
    }
    return sum / (255 * all);
}
static float sign(const char *t, float x, float y) {      /* the PlayStation's four, in the mock-up's units */
    switch (*t) {
    case '[': return fabsf(box(x, y, 20, 20, 0));
    case '(': return fabsf(hypotf(x, y) - 23);
    case '>': return fminf(line(x, y, -20, -20, 20, 20), line(x, y, 20, -20, -20, 20));
    default: return fminf(line(x, y, 0, -24, 24, 18), fminf(line(x, y, 24, 18, -24, 18), line(x, y, -24, 18, 0, -24)));
    }
}
static void draw(const struct part *p, int now) {
    int edge = (int)(3 * unit) + 2, x0 = (int)(p->x - p->w) - edge, y0 = (int)(p->y - p->h) - edge, x1 = (int)(p->x + p->w) + edge, y1 = (int)(p->y + p->h) + edge;
    const struct word *w = 0; float scale = 0, half = 2 * unit, thick = fmaxf(half, 1);
    for (size_t i = 0; p->text && i < sizeof words / sizeof *words; ++i) if (!strcmp(words[i].text, p->text)) w = words + i;
    if (w) { scale = p->size * unit / 64 * (p->kind == ROUND ? p->w / (54 * unit) : 1); float most = 1.7f * p->w / w->w; if (scale > most && p->kind == PILL) scale = most; }
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > canvas_w) x1 = canvas_w;
    if (y1 > canvas_h) y1 = canvas_h;
    for (int py = y0; py < y1; ++py) for (int px = x0; px < x1; ++px) {
        unsigned *at = canvas + py * canvas_w + px; float x = px + .5f - p->x, y = py + .5f - p->y, d;
        if (p->kind == CROSS) {
            float b = p->w / 3; d = fminf(box(x, y, b, p->w, 0), box(x, y, p->w, b, 0)); *at = 0;
            static const struct { int out; float x, y; } arm[] = {{UP, 0, -1}, {DOWN, 0, 1}, {LEFT, -1, 0}, {RIGHT, 1, 0}};
            for (int i = 0; i < 4; ++i) {
                float along = x * arm[i].x + y * arm[i].y, across = fabsf(x * arm[i].y - y * arm[i].x);
                if (now & arm[i].out) mix(at, GOLD, fminf(.8f, fminf(along - b + .5f, .5f - d)));
                /* the arrow: a triangle, its point outward */
                float tip = p->w * .84f - along; mix(at, 0xffffff, fminf(fminf(b * .8f - tip, (tip * .5625f - across) * .87f) + .5f, tip));
            }
            mix(at, GOLD, thick - fabsf(d) + .5f); continue;
        }
        d = box(x, y, p->w, p->h, fminf(p->w, p->h));
        if (d > thick + 1) continue;      /* a neighbour's edge may be there */
        *at = 0; if (now & p->out) mix(at, GOLD, fminf(.8f, .5f - d));
        mix(at, GOLD, thick - fabsf(d) + .5f);
        float u = p->w / (54 * 1.f);
        if (p->kind == MENU) { float s = p->w / 38; for (int i = -1; i < 2; ++i) mix(at, 0xffffff, .5f - box(x, y - 12 * i * s, 17 * s, 2.5f * s, 0)); }
        else if (w) mix(at, 0xffffff, word_at(w, x + w->w * scale / 2, y + w->h * scale / 2, scale));
        else if (p->text) mix(at, 0xffffff, (3 - sign(p->text, x / u, y / u)) * u + .5f);
    }
}

/* ---- the display ---- */
static Display *d; static Window root, win, dock; static GC gc; static XImage *image; static int shown, screen_w, screen_h;
static Atom active_a, state_a, horz_a, vert_a, full_a, strut_a, pid_a;
static struct { int on, down; long id; float x, y; } finger[FINGERS];      /* down: it started on the cross, and stays the cross's */
static volatile sig_atomic_t stop; static void on_signal(int s) { (void)s; stop = 1; }
static int ignore(Display *q, XErrorEvent *e) { (void)q; (void)e; return 0; }

static void put(int x, int y, int w, int h) {
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > screen_w) w = screen_w - x;
    if (y + h > screen_h) h = screen_h - y;
    if (w > 0 && h > 0) XPutImage(d, win, gc, image, x, y, x, y, (unsigned)w, (unsigned)h);
}
static int outputs(const struct part *p) { return p->kind == CROSS ? UP | DOWN | LEFT | RIGHT : p->out; }
static void repaint(int was, int now) {
    for (int i = 0; i < count; ++i) if ((was ^ now) & outputs(parts + i)) {
        const struct part *p = parts + i; draw(p, now); int e = (int)(3 * unit) + 3; put((int)(p->x - p->w) - e, (int)(p->y - p->h) - e, (int)(2 * p->w) + 2 * e, (int)(2 * p->h) + 2 * e);
    }
    XFlush(d);
}
static void fingers_moved(const struct console *c) {
    int now = 0, sx = 0, sy = 0, was = lit;
    for (int i = 0; i < FINGERS; ++i) if (finger[i].on) for (int j = 0; j < count; ++j) {
        const struct part *p = parts + j; float x = finger[i].x - p->x, y = finger[i].y - p->y;
        if (p->kind == CROSS) {
            float far = hypotf(x, y); if (!finger[i].down || far < p->w * .18f) continue;
            float turn = atan2f(y, x) * 4 / 3.14159265f;                    /* eight directions, each as wide */
            static const int way[8] = {RIGHT, RIGHT | DOWN, DOWN, DOWN | LEFT, LEFT, LEFT | UP, UP, UP | RIGHT};
            now |= way[((int)lroundf(turn) + 8) & 7];
            if (c->stick) { float reach = fminf(1, far / (p->w * .8f)); sx = (int)(32767 * reach * x / far); sy = (int)(32767 * reach * y / far); }
        } else if (!finger[i].down && box(x, y, p->w, p->h, fminf(p->w, p->h)) < 14 * unit) now |= p->out;      /* a little around: between two buttons, both */
    }
    press(c->stick ? now & ~(UP | DOWN | LEFT | RIGHT) : now, sx, sy); lit = now;
    if (was != now) repaint(was, now);
}
static void touch(const struct console *c, int what, long id, float x, float y) {      /* 1 down, 0 moved, -1 up */
    int at = -1;
    for (int i = 0; i < FINGERS; ++i) if (finger[i].on && finger[i].id == id) at = i;
    if (what > 0 && at < 0) for (int i = 0; i < FINGERS && at < 0; ++i) if (!finger[i].on) at = i;
    if (at < 0) return;
    if (what > 0) { finger[at].on = 1; finger[at].id = id; finger[at].down = 0; for (int j = 0; j < count; ++j) if (parts[j].kind == CROSS && hypotf(x - parts[j].x, y - parts[j].y) < parts[j].w * 1.3f) finger[at].down = 1; }
    finger[at].x = x; finger[at].y = y; if (what < 0) finger[at].on = 0;
    fingers_moved(c);
}

static long property(Window w, Atom name, Atom type) {
    Atom t; int format; unsigned long n, left; unsigned char *v = 0; long out = 0;
    if (XGetWindowProperty(d, w, name, 0, 1, False, type, &t, &format, &n, &left, &v) == Success && v) { if (n == 1 && format == 32) out = *(long *)v; XFree(v); }
    return out;
}
/* the console of the window in front, from the folder its program is in; none for the converter's own window */
static const struct console *console_of(Window w) {
    char path[64], text[4096] = ""; XClassHint name = {0, 0}; int ours = 0; long pid = property(w, pid_a, XA_CARDINAL);
    if (XGetClassHint(d, w, &name)) { ours = name.res_class && !strcasecmp(name.res_class, "Retro-Recomp"); if (name.res_name) XFree(name.res_name); if (name.res_class) XFree(name.res_class); }
    if (ours || pid <= 0) return 0;
    snprintf(path, sizeof path, "/proc/%ld/exe", pid); ssize_t n = readlink(path, text, sizeof text - 1);
    if (n <= 0) return 0;
    text[n] = 0;
    for (int i = 0; i < CONSOLES; ++i) { char part[64]; snprintf(part, sizeof part, "/%s/", consoles[i].folder); if (strstr(text, part)) return consoles + i; }
    return 0;
}
static void ask(Window w, Atom what, long a, long b, long c, long e, long f) {
    XEvent m; memset(&m, 0, sizeof m); m.xclient.type = ClientMessage; m.xclient.window = w; m.xclient.message_type = what; m.xclient.format = 32;
    long v[5] = {a, b, c, e, f}; for (int i = 0; i < 5; ++i) m.xclient.data.l[i] = v[i];
    XSendEvent(d, root, False, SubstructureNotifyMask | SubstructureRedirectMask, &m);
}
static int placed(Window w) {
    int x, y; Window child; XWindowAttributes a;
    if (!XGetWindowAttributes(d, w, &a) || !XTranslateCoordinates(d, w, root, 0, 0, &x, &y, &child)) return 1;
    return x == room.x && y == room.y && a.width == room.width && a.height == room.height;
}
/* The game's window stays maximised (it would choose its own size otherwise): the pad's room is taken off the screen by a dock's margins, which the
 * window manager gives back by itself when that dock goes, even if this program is killed. */
static void place(Window w) { ask(w, state_a, 0, (long)full_a, 0, 2, 0); ask(w, state_a, 1, (long)horz_a, (long)vert_a, 2, 0); XFlush(d); }
static void reserve(void) {
    long right = screen_w - room.x - room.width, bottom = screen_h - room.y - room.height;
    long edges[12] = {room.x, right, room.y, bottom, 0, screen_h - 1, 0, screen_h - 1, 0, screen_w - 1, 0, screen_w - 1};
    XChangeProperty(d, dock, strut_a, XA_CARDINAL, 32, PropModeReplace, (unsigned char *)edges, 12); XMapWindow(d, dock);
}
static void hide(void) {
    if (!shown) return;
    memset(finger, 0, sizeof finger); press(0, 0, 0); lit = 0; XUnmapWindow(d, win); XWithdrawWindow(d, dock, DefaultScreen(d)); XSync(d, False); shown = 0;
}
static void show(const struct console *c) {
    XWindowAttributes a; XGetWindowAttributes(d, root, &a); screen_w = a.width; screen_h = a.height;
    if (image) XDestroyImage(image);                 /* the canvas goes with it */
    canvas = calloc((size_t)screen_w * (size_t)screen_h, 4); canvas_w = screen_w; canvas_h = screen_h;
    image = XCreateImage(d, a.visual, (unsigned)a.depth, ZPixmap, 0, (char *)canvas, (unsigned)screen_w, (unsigned)screen_h, 32, 0);
    lay_out(c, screen_w, screen_h); memset(finger, 0, sizeof finger); press(0, 0, 0); lit = 0;
    XMoveResizeWindow(d, win, 0, 0, (unsigned)screen_w, (unsigned)screen_h);
    XRectangle all = {0, 0, (unsigned short)screen_w, (unsigned short)screen_h};
    XShapeCombineRectangles(d, win, ShapeBounding, 0, 0, &all, 1, ShapeSet, Unsorted); XShapeCombineRectangles(d, win, ShapeBounding, 0, 0, &hole, 1, ShapeSubtract, Unsorted);
    for (int i = 0; i < count; ++i) draw(parts + i, 0);
    reserve(); XMapRaised(d, win); put(0, 0, screen_w, screen_h); XSync(d, False); shown = 1;
    printf("pad of %s, %dx%d, picture %d,%d %dx%d\n", c->folder, screen_w, screen_h, room.x, room.y, room.width, room.height); fflush(stdout);
}

int main(int argc, char **argv) {
    const struct console *now = 0; Window game = 0; int opcode = 0, event, error, major = 2, minor = 2, moved = 0; time_t looked = 0, asked = 0;
    if (argc == 5 && !strcmp(argv[1], "picture")) {      /* manette picture <console's folder> <width> <height> > file.ppm: for a look at a pad without a display */
        for (int i = 0; i < CONSOLES; ++i) if (!strcmp(consoles[i].folder, argv[2])) now = consoles + i;
        if (!now) return 2;
        canvas_w = atoi(argv[3]); canvas_h = atoi(argv[4]); canvas = calloc((size_t)canvas_w * (size_t)canvas_h, 4); lay_out(now, canvas_w, canvas_h);
        for (int i = 0; i < count; ++i) draw(parts + i, 0);
        for (int y = 0; y < hole.height; ++y) for (int x = 0; x < hole.width; ++x) canvas[(y + hole.y) * canvas_w + x + hole.x] = 0x303848;
        printf("P6 %d %d 255\n", canvas_w, canvas_h); for (int i = 0; i < canvas_w * canvas_h; ++i) { putchar(canvas[i] >> 16 & 255); putchar(canvas[i] >> 8 & 255); putchar(canvas[i] & 255); }
        return 0;
    }
    for (int i = 0; i < 20 && !(d = XOpenDisplay(0)); ++i) sleep(1);
    if (!d) return 1;
    signal(SIGTERM, on_signal); signal(SIGINT, on_signal); XSetErrorHandler(ignore); root = DefaultRootWindow(d);
    active_a = XInternAtom(d, "_NET_ACTIVE_WINDOW", False); state_a = XInternAtom(d, "_NET_WM_STATE", False); pid_a = XInternAtom(d, "_NET_WM_PID", False); strut_a = XInternAtom(d, "_NET_WM_STRUT_PARTIAL", False);
    horz_a = XInternAtom(d, "_NET_WM_STATE_MAXIMIZED_HORZ", False); vert_a = XInternAtom(d, "_NET_WM_STATE_MAXIMIZED_VERT", False); full_a = XInternAtom(d, "_NET_WM_STATE_FULLSCREEN", False);
    XSetWindowAttributes at; memset(&at, 0, sizeof at); at.override_redirect = True; at.background_pixel = 0; at.event_mask = ExposureMask | ButtonPressMask | ButtonReleaseMask | Button1MotionMask;
    win = XCreateWindow(d, root, 0, 0, 16, 16, 0, CopyFromParent, InputOutput, CopyFromParent, CWOverrideRedirect | CWBackPixel | CWEventMask, &at); gc = XCreateGC(d, win, 0, 0); XStoreName(d, win, NAME);
    Atom kind = XInternAtom(d, "_NET_WM_WINDOW_TYPE_DOCK", False); dock = XCreateSimpleWindow(d, root, 0, 0, 1, 1, 0, 0, 0); XStoreName(d, dock, NAME);
    XChangeProperty(d, dock, XInternAtom(d, "_NET_WM_WINDOW_TYPE", False), XA_ATOM, 32, PropModeReplace, (unsigned char *)&kind, 1); XWMHints quiet = {.flags = InputHint, .input = False}; XSetWMHints(d, dock, &quiet);
    XSelectInput(d, root, PropertyChangeMask | StructureNotifyMask);
    if (XQueryExtension(d, "XInputExtension", &opcode, &event, &error) && XIQueryVersion(d, &major, &minor) == Success && (major > 2 || minor >= 2)) {
        unsigned char bits[XIMaskLen(XI_LASTEVENT)] = {0}; XIEventMask mask = {XIAllMasterDevices, sizeof bits, bits};
        XISetMask(bits, XI_TouchBegin); XISetMask(bits, XI_TouchUpdate); XISetMask(bits, XI_TouchEnd); XISelectEvents(d, win, &mask, 1);
    } else opcode = 0;
    while (!stop) {
        int look = 0;
        while (XPending(d)) {
            XEvent e; XNextEvent(d, &e);
            if (e.type == GenericEvent && e.xcookie.extension == opcode && XGetEventData(d, &e.xcookie)) {
                XIDeviceEvent *t = e.xcookie.data; int k = e.xcookie.evtype;
                if (shown && (k == XI_TouchBegin || k == XI_TouchUpdate || k == XI_TouchEnd)) touch(now, k == XI_TouchBegin ? 1 : k == XI_TouchEnd ? -1 : 0, t->detail, (float)t->event_x, (float)t->event_y);
                XFreeEventData(d, &e.xcookie);
            } else if (shown && e.type == ButtonPress && e.xbutton.button == 1) touch(now, 1, -1, e.xbutton.x, e.xbutton.y);      /* a display that turns a finger into a mouse */
            else if (shown && e.type == ButtonRelease && e.xbutton.button == 1) touch(now, -1, -1, e.xbutton.x, e.xbutton.y);
            else if (shown && e.type == MotionNotify) touch(now, 0, -1, e.xmotion.x, e.xmotion.y);
            else if (shown && e.type == Expose) put(e.xexpose.x, e.xexpose.y, e.xexpose.width, e.xexpose.height);
            else if ((e.type == PropertyNotify && e.xproperty.atom == active_a) || (e.type == ConfigureNotify && e.xconfigure.window == root)) look = 1;
        }
        struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
        if (look || t.tv_sec != looked) {
            looked = t.tv_sec; Window front = (Window)property(root, active_a, XA_WINDOW); const struct console *c = front ? console_of(front) : 0;
            if (c && real_pad()) c = 0;
            XWindowAttributes a; XGetWindowAttributes(d, root, &a);
            if (c != now || front != game) {
                hide(); now = c; game = front; moved = 0;
                if (c && plug()) show(c); else { unplug(); now = 0; if (!c) game = 0; }
            } else if (shown && (a.width != screen_w || a.height != screen_h)) { show(now); moved = 0; }      /* the phone turned */
            if (shown) { if (!placed(game)) { if (!moved || t.tv_sec != asked) place(game); moved = 1; asked = t.tv_sec; } XRaiseWindow(d, win); XFlush(d); }
        }
        struct pollfd wait = {ConnectionNumber(d), POLLIN, 0}; if (!XPending(d) && poll(&wait, 1, shown && moved ? 300 : 1000) < 0 && errno != EINTR) break;
    }
    hide(); unplug(); XCloseDisplay(d); return 0;
}
