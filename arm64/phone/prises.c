/* prises: Android sends every pad button a second time as a key (unknown key 8, the directions as arrow keys). Our programs read the
   pad itself, so while a pad is there these doubles must act nowhere:
   - in a game, they are grabbed here and dropped (SDL takes no notice of the short loss of focus a grab brings);
   - in Retro-Recomp's window nothing is grabbed: for the length of a grab that window believes it is no longer in front and drops the
     pad's press (23 December 2026: only R2, which has no double, still acted). There the arrow keys lose their meaning instead.
   Without a pad the arrow keys are the keyboard's again. */
#include <X11/Xatom.h>
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define KEYS 5
static const int keys[KEYS] = {8, 111, 113, 114, 116};     /* the first has no meaning to take away */
static KeySym *kept[KEYS]; static int width[KEYS];
static int ignore(Display *d, XErrorEvent *e) { (void)d; (void)e; return 0; }
static int pad(void) {                  /* a device with the button BTN_GAMEPAD (304); some phones' kernels list no « js » handler */
    char line[1024]; int found = 0; FILE *f = fopen("/proc/bus/input/devices", "r");
    if (!f) return 1;
    while (fgets(line, sizeof line, f)) if (!strncmp(line, "B: KEY=", 7)) {     /* 64-bit words, the highest first */
        unsigned long long word[16]; int n = 0;
        for (char *w = strtok(line + 7, " \n"); w && n < 16; w = strtok(0, " \n")) word[n++] = strtoull(w, 0, 16);
        if (n > 304 / 64 && word[n - 1 - 304 / 64] >> (304 % 64) & 1) found = 1;
    }
    fclose(f); return found;
}
static void arrows(Display *d, int silent) {    /* read each time: Termux:X11 may set its keyboard again */
    for (int i = 1; i < KEYS; ++i) {
        int n = 0, some = 0; KeySym *now = XGetKeyboardMapping(d, (KeyCode)keys[i], 1, &n);
        if (!now) continue;
        for (int j = 0; j < n; ++j) some |= now[j] != NoSymbol;
        if (silent && some) {
            free(kept[i]); kept[i] = malloc(n * sizeof *now); if (!kept[i]) { XFree(now); continue; }
            memcpy(kept[i], now, n * sizeof *now); width[i] = n;
            memset(now, 0, n * sizeof *now); XChangeKeyboardMapping(d, keys[i], n, now, 1);
        } else if (!silent && !some && kept[i]) XChangeKeyboardMapping(d, keys[i], width[i], kept[i], 1);
        XFree(now);
    }
}
static int window_in_front(Display *d, Atom active) {     /* is it the converter's window, not a game's? */
    Atom type; int format, ours = 0; unsigned long count, left; unsigned char *value = 0; XClassHint name = {0, 0};
    if (XGetWindowProperty(d, DefaultRootWindow(d), active, 0, 1, False, XA_WINDOW, &type, &format, &count, &left, &value) != Success) return 0;
    if (value && count == 1 && *(Window *)value && XGetClassHint(d, *(Window *)value, &name)) {
        ours = name.res_class && !strcasecmp(name.res_class, "Retro-Recomp");
        if (name.res_name) XFree(name.res_name);
        if (name.res_class) XFree(name.res_class);
    }
    if (value) XFree(value);
    return ours;
}
int main(void) {
    int held = 0, was = -1; Display *d = 0;
    for (int i = 0; i < 20 && !(d = XOpenDisplay(0)); ++i) sleep(1);
    if (!d) return 1;
    XSetErrorHandler(ignore); XSelectInput(d, DefaultRootWindow(d), PropertyChangeMask);     /* a window comes in front: at once */
    Atom active = XInternAtom(d, "_NET_ACTIVE_WINDOW", False);
    for (;;) {
        XEvent e; while (XPending(d)) XNextEvent(d, &e);
        int there = pad(), ours = window_in_front(d, active), grab = there && !ours;
        arrows(d, there);
        for (int i = 0; grab != held && i < KEYS; ++i)
            if (grab) XGrabKey(d, keys[i], AnyModifier, DefaultRootWindow(d), False, GrabModeAsync, GrabModeAsync);
            else XUngrabKey(d, keys[i], AnyModifier, DefaultRootWindow(d));
        if (was != there * 2 + ours) { printf("pad %d, window %d\n", there, ours); fflush(stdout); }
        held = grab; was = there * 2 + ours; XSync(d, False);
        struct pollfd wait = {ConnectionNumber(d), POLLIN, 0}; if (!XPending(d)) poll(&wait, 1, 2000);
    }
}
