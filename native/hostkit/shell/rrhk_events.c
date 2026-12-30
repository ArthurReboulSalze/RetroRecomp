/* The event handler of the windowed loop: function keys, F2 pages, binding
 * capture, controller hot-plug. One handler for every machine. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdio.h>
#include <string.h>
#include "platform_io.h"
#include "retro_menu.h"
#include "runtime_i18n.h"
#include "display_settings.h"
#include "runtime_feedback.h"
#include "hostkit/hostkit_internal.h"

void rrhk_toggle_autofire(void) {
    rrhk.autofire = !rrhk.autofire;
    rrhk_autofire_reset();
    /* Divergence 11 (decided 28 October 2026): one short notice from the shared catalogue, on every console. */
    rrhk_notice(rr_tr(rrhk.autofire ? "Autofire ON" : "Autofire OFF"), 1800);
    if (rrhk_write_ready())
        rr_ini_set(rrhk_autofire_section(), L"autofire", rrhk.autofire ? L"1" : L"0", rrhk.ini_file);
}

/* R26 (Arthur, 6 December 2026): on a computer (machine_fkeys: the function keys the guest has) F1-F10 are the machine's, unless the options
 * row gives them back; with full typing they are the guest's whatever the row says. */
bool rrhk_fkeys_guest(void) {
    const RrhkMachine *m = rrhk.machine;
    return m && m->machine_fkeys > 0 && (!rrhk_options_host_fkey(SDL_SCANCODE_F1, KMOD_NONE, false) || (m->keyboard_pad && !m->keyboard_pad()));
}

/* 1.15.0 (Arthur, 13 December 2026): a direction held in a menu moves once, then again after REPEAT_DELAY_MS, at the pace of the converter's
 * front-end, which he finds right (28 December 2026; retrorecomp/front_end.py, GamepadReader): every REPEAT_MS, then, after REPEAT_SLOW of
 * them, every REPEAT_FAST_MS. Left and Right on a value (graphics, wheel, fit) keep the first pace: it has to stop on the one wanted. A
 * held arrow key, D-pad button or left stick: the stick, which moved nothing in the menus before, presses the D-pad's button here.
 * What repeats is the press itself, given to the loop like a real one, so no menu changes. Never in play (no menu), never A, B or
 * Start, never while a key or button is being captured, a wheel is set up or the chat is open. Left and Right repeat only where they
 * move within a page (graphics, wheel, the F2 tiles, the saves, Give): elsewhere they turn the F2 pages. A press of ours is the menus'
 * alone: the machine, the combinations and what keeps the held buttons never see it (a stick's has no release to give them), and it
 * answers no question. A window that loses the focus stops it; what is still held then does nothing until it is let go.
 * The repeats are counted from the moment each was due, so their pace is the same on every screen (28 December 2026). */
#define REPEAT_DELAY_MS 350
#define REPEAT_MS 100
#define REPEAT_SLOW 8
#define REPEAT_FAST_MS 50
#define STICK_ENGAGE 16000          /* about half way: a stick at rest, or drifting, presses nothing */
#define STICK_RELEASE 10000
static struct {
    int kind;                       /* 0: nothing held, 1: an arrow key, 2: a D-pad button, 3: a left stick */
    int code;                       /* the scancode, or the D-pad button (the stick's too) */
    SDL_JoystickID which;
    int menu;                       /* the page the press was on: a new page forgets it */
    Uint64 at;                      /* the next repeat */
    int repeats;                    /* those given */
    Uint64 up;                      /* a keyboard that repeats by pairs has just let it go; 0: it is down */
    bool pairs;                     /* it did so in this hold */
} held;
static struct { bool seen; SDL_JoystickID which; Sint16 x, y; int button; } sticks[RRHK_MAX_PLAYERS];
static struct { int code, repeats; Uint64 at; } let_go;      /* the key just let go, and where its repeats were: the same hold when it comes back at once (keys_watch) */
static int stick_press = -1;        /* a stick's press to give to the loop: its slot */
static bool repeat_mine;            /* the event in hand is one of ours */
static bool repeat_away;            /* another window has the focus (the pads' events still come: player_gamepad.c) */
Uint64 rrhk_test_clock;
static Uint64 repeat_clock(void) { return rrhk_test_clock ? rrhk_test_clock : SDL_GetTicks64(); }

/* Some keyboards send a held key as a release and a press again, for as long as it is held: 300 times a second on a Cooler Master
 * MasterKeys L (28 December 2026). The system sees new presses and does not mark them as its repeats, so a held arrow raced through the
 * menus, Enter changed a setting hundreds of times, and F2 or Escape opened and closed a menu until it was let go. Such a press gets the
 * mark it lacks (key_judged), whatever the key: every reader drops it as any repeat, and our own repeat of a direction goes on
 * (repeat_observe). In a menu or a pause. In play the machine is given every press as it came; only the kit's own keys leave out those of a
 * key pressed in a menu and not let go since: the menu that Escape closes is not opened again by the same finger.
 *
 * What tells such a hold from a hand is how long the key can have been up. SDL says in what order things happened, not when: only that they
 * are after the reading before (`reading_before`) and before they were found (`seen`). UP_MS is our choice of the shortest time a finger lets a key go between
 * two presses; nobody measured it. A press whose key cannot have been up that long is the same hold. With a slow picture between two
 * readings the time alone no longer says so, but the presses found together do: each took its share of that time, PAIR_US at least (also
 * our choice: a keyboard of more than 333 pairs a second would need a finger's pause a little longer there), and what is left has to hold
 * the finger's pause. So a hand's press always goes through; a keyboard of few pairs a second is recognised only with readings half of
 * UP_MS apart. */
#define UP_MS 24
#define PAIR_US 3000
#define JUDGED 0x4a                         /* SDL_KeyboardEvent.padding2, as TOUCH_MARK: a press counted by keys_watch */
static Uint64 reading, reading_before;      /* when SDL was last asked for what happened, and the time before */
static struct {
    Uint64 up_from;                         /* the earliest moment of its last release; 0: none seen */
    Uint64 gap_from;                        /* the same, for the first press of this reading */
    Uint64 seen;                            /* when its last press was found: it was made before */
    int found, before;                      /* the presses of this reading; those of the reading of that release, before it */
    int carried;                            /* `before`, for the first press of this reading */
    bool same;                              /* that release was in this reading */
    int real;                               /* presses of a hand, still to be read by the loop */
    bool menus;                             /* its last press of a hand was in a menu or a pause */
} keys[SDL_NUM_SCANCODES];
static SDL_Scancode found_keys[32];         /* the keys pressed in this reading */
static int found_count;
static SDL_SpinLock keys_lock;              /* on Android the keys come on the system's own thread */
static int SDLCALL keys_watch(void *unused, SDL_Event *event) {
    (void)unused;
    if ((event->type != SDL_KEYDOWN && event->type != SDL_KEYUP) || event->key.keysym.scancode >= SDL_NUM_SCANCODES) return 1;
    if (event->key.padding2 == TOUCH_MARK) return 1;        /* the kit's own */
    event->key.padding2 = 0;                                /* SDL leaves in it what was there */
    const SDL_Scancode code = event->key.keysym.scancode;
    SDL_AtomicLock(&keys_lock);
    if (event->type == SDL_KEYUP) { keys[code].up_from = reading_before; keys[code].before = keys[code].found; keys[code].same = true; }
    /* a press another program makes up (SDL_PushEvent) is not in SDL's own state of the keys: not judged */
    else if (!event->key.repeat && SDL_GetKeyboardState(NULL)[code] && (keys[code].found || found_count < (int)SDL_arraysize(found_keys))) {
        if (!keys[code].found) {
            found_keys[found_count++] = code;
            keys[code].gap_from = keys[code].up_from; keys[code].carried = keys[code].same ? 0 : keys[code].before;
        }
        ++keys[code].found; keys[code].seen = repeat_clock();
        event->key.padding2 = JUDGED;
    }
    SDL_AtomicUnlock(&keys_lock);
    return 1;
}
/* The most pauses of a finger that `ms` can hold beside `pairs` of the keyboard's own. */
static int pauses(Sint64 ms, int pairs) {
    const Sint64 left = ms - (Sint64)pairs * PAIR_US / 1000;
    return left <= UP_MS ? 0 : (int)((left - 1) / UP_MS);
}
/* Around each time SDL asks the system for what happened: before, the moment; after, for each key pressed since, how many of its presses
 * can be a hand's. */
static void reading_starts(void) {
    SDL_AtomicLock(&keys_lock);
    reading_before = reading; reading = repeat_clock();
    SDL_AtomicUnlock(&keys_lock);
}
static void reading_ends(void) {
    SDL_AtomicLock(&keys_lock);
    for (int i = 0; i < found_count; ++i) {
        const SDL_Scancode code = found_keys[i];
        const int found = keys[code].found;
        const Sint64 here = (Sint64)(keys[code].seen - reading_before);
        /* the first press: after a release of an earlier reading, or none; then those whose release is in this one */
        const bool first_here = keys[code].gap_from && keys[code].carried == 0 && keys[code].gap_from >= reading_before;
        int real;
        if (first_here) real = pauses(here, found - 1);
        else {
            const bool first = !keys[code].gap_from || pauses((Sint64)(keys[code].seen - keys[code].gap_from), keys[code].carried + found - 1) > 0;
            real = (first ? 1 : 0) + (found > 1 ? pauses(here, found - 2) : 0);
        }
        keys[code].real += SDL_min(real, found);
        keys[code].found = 0;
    }
    found_count = 0;
    for (int i = 0; i < SDL_NUM_SCANCODES; ++i) keys[i].same = false;
    reading_before = reading;       /* what comes from now on is after this reading: a machine that looks at the keys in the middle of a frame */
    SDL_AtomicUnlock(&keys_lock);
}
/* A press as the loop reads it: the one of a held key gets the mark of a repeat. True for one in play of a key held since a menu: the
 * mark waits until the machine has had it. */
static bool key_judged(SDL_Event *event) {
    if (event->type != SDL_KEYDOWN || event->key.repeat || event->key.padding2 != JUDGED) return false;
    const SDL_Scancode code = event->key.keysym.scancode;
    const bool quiet = rrhk.menu || rrhk_waits();
    event->key.padding2 = 0;
    if (keys[code].real > 0) { --keys[code].real; keys[code].menus = quiet; }
    else if (quiet) event->key.repeat = 1;
    else return keys[code].menus;
    return false;
}
void rrhk_events_watch(bool on) {
    SDL_DelEventWatch(keys_watch, NULL);
    SDL_memset(keys, 0, sizeof keys); found_count = 0;
    if (on) SDL_AddEventWatch(keys_watch, NULL);
}
/* D68: the key of « Frame on this screen »: Ctrl+F4; on a computer whose F1 to F10 are its own, Ctrl+F4 is already F4 (R26), so Ctrl+
 * Shift+F4 there; on a machine whose keyboard uses Ctrl itself (`kit_keys_alt`: the Spectrum's SYMBOL SHIFT, its Fire on Right Ctrl), Ctrl+
 * Alt+C, as its other kit chords (Ctrl+Alt+F4 would close the window). Never with Alt otherwise (Alt+F4 closes the window). A computer's
 * adapter keeps that press and its modifiers from the guest. */
static bool row_acts(int row, SDL_Scancode key);
bool rrhk_frame_key(SDL_Scancode key, Uint16 mod) {
    const RrhkMachine *m = rrhk.machine;
    /* keys the player gave it (16 December 2026): those, never Alt+F4 (the window's close) */
    if (rrhk_hotkey_moved(RRHK_COMBO_FRAME))      /* with the same checks as the other rows (review M3) */
        return rrhk_hotkey_row(key, mod) == RRHK_COMBO_FRAME && !(key == SDL_SCANCODE_F4 && (mod & KMOD_ALT)) && row_acts(RRHK_COMBO_FRAME, key);
    if (!(mod & KMOD_CTRL)) return false;
    if (m && m->kit_keys_alt) return key == SDL_SCANCODE_C && (mod & KMOD_ALT) && !(mod & KMOD_SHIFT);
    if (key != SDL_SCANCODE_F4 || (mod & KMOD_ALT)) return false;
    return rrhk_fkeys_guest() ? (mod & KMOD_SHIFT) != 0 : !(mod & KMOD_SHIFT);
}
bool rrhk_swap_key(SDL_Scancode key, Uint16 mod) {
    return rrhk.machine->swap && rrhk_hotkey_row(key, mod) == RRHK_COMBO_SWAP && row_acts(RRHK_COMBO_SWAP, key);
}
/* Its name, as the F1 page and the F2 pages write it. */
const char *rrhk_frame_key_name(void) {
    const RrhkMachine *m = rrhk.machine;
    static char moved[64];
    if (rrhk_hotkey_name(RRHK_COMBO_FRAME, moved, sizeof moved)) return moved;      /* the player's keys, "" when cleared */
    return m && m->kit_keys_alt ? "Ctrl+Alt+C" : rrhk_fkeys_guest() ? "Ctrl+Shift+F4" : "Ctrl+F4";
}
bool rrhk_fit_held(void) { return (held.kind || rrhk_fit_analog()) && rrhk.menu == RRHK_MENU_FIT; }
static int event_player(SDL_JoystickID which);

static bool repeat_allowed(void) {
    return rrhk.menu && !repeat_away && !rrhk_refresh_asking() && !rrhk.capturing && !rrhk_combo_busy() && !rrhk_chat_open() && !rrhk_wheel_learning() && rrhk.menu != RRHK_MENU_QUIT;
}
static bool repeat_direction(int code, bool key) {
    const bool vertical = key ? code == SDL_SCANCODE_UP || code == SDL_SCANCODE_DOWN
                              : code == SDL_CONTROLLER_BUTTON_DPAD_UP || code == SDL_CONTROLLER_BUTTON_DPAD_DOWN;
    const bool sideways = key ? code == SDL_SCANCODE_LEFT || code == SDL_SCANCODE_RIGHT
                              : code == SDL_CONTROLLER_BUTTON_DPAD_LEFT || code == SDL_CONTROLLER_BUTTON_DPAD_RIGHT;
    if (vertical) return true;
    return sideways && !rrhk.on_title && (rrhk.menu == RRHK_MENU_GRAPHICS || rrhk.menu == RRHK_MENU_WHEEL ||
                                          rrhk.menu == RRHK_MENU_HUB || rrhk.menu == RRHK_MENU_SAVES || rrhk.menu == RRHK_MENU_GIVE || rrhk.menu == RRHK_MENU_FIT ||
                                          rrhk.menu == RRHK_MENU_BUNDLE);
}
/* A direction that changes a value rather than moving to another line. */
static bool repeat_value(int code, bool key) {
    const bool sideways = key ? code == SDL_SCANCODE_LEFT || code == SDL_SCANCODE_RIGHT : code == SDL_CONTROLLER_BUTTON_DPAD_LEFT || code == SDL_CONTROLLER_BUTTON_DPAD_RIGHT;
    return sideways && (rrhk.menu == RRHK_MENU_GRAPHICS || rrhk.menu == RRHK_MENU_WHEEL || rrhk.menu == RRHK_MENU_FIT);
}
static void repeat_hold(int kind, int code, SDL_JoystickID which) {
    held.kind = kind; held.code = code; held.which = which; held.menu = rrhk.menu; held.at = repeat_clock() + REPEAT_DELAY_MS;
    held.repeats = 0; held.up = 0; held.pairs = false;
}
/* The left stick's direction from its two axes, a D-pad button, or -1. The direction in hand keeps its axis while it is pushed past
 * STICK_RELEASE and the other axis is not half as much again: a diagonal that shakes around 45 degrees is one direction. */
static int stick_button(int x, int y, int now) {
    const int ax = SDL_abs(x), ay = SDL_abs(y);
    bool sideways = ax > ay;
    const bool was = now == SDL_CONTROLLER_BUTTON_DPAD_LEFT || now == SDL_CONTROLLER_BUTTON_DPAD_RIGHT;
    const int own = was ? ax : ay, other = was ? ay : ax;
    if (now >= 0 && own >= STICK_RELEASE && other <= own + own / 2) sideways = was;
    else if (ax < STICK_ENGAGE && ay < STICK_ENGAGE) return -1;
    if (sideways) return x < 0 ? SDL_CONTROLLER_BUTTON_DPAD_LEFT : SDL_CONTROLLER_BUTTON_DPAD_RIGHT;
    return y < 0 ? SDL_CONTROLLER_BUTTON_DPAD_UP : SDL_CONTROLLER_BUTTON_DPAD_DOWN;
}
/* Every real event, before the menus read it: what is held now. */
static void repeat_observe(const SDL_Event *event) {
    if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_FOCUS_LOST) {
        repeat_away = true; held.kind = 0; stick_press = -1;       /* the sticks' positions are still followed below: one held through it presses nothing */
    } else if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_FOCUS_GAINED) {
        repeat_away = false;
    } else if (event->type == SDL_KEYDOWN && event->key.repeat) {
        /* let go and back at once: the hold goes on, its next repeat when it was due */
        if (held.kind == 1 && held.code == (int)event->key.keysym.scancode) held.up = 0;
        if (!held.kind && let_go.code == (int)event->key.keysym.scancode && let_go.code && repeat_allowed() && repeat_direction(let_go.code, true)) {
            repeat_hold(1, let_go.code, 0);
            held.at = let_go.at; held.repeats = let_go.repeats; held.pairs = true;
        }
        let_go.code = 0;
    } else if (event->type == SDL_KEYDOWN) {
        const int code = event->key.keysym.scancode;
        let_go.code = 0;
        if (repeat_allowed() && repeat_direction(code, true)) repeat_hold(1, code, 0);
    } else if (event->type == SDL_KEYUP) {
        if (held.kind == 1 && event->key.keysym.scancode == held.code) {
            /* such a keyboard, known in this hold: up is how it is found half of the time, so the hold lasts until it stays up (repeat_next) */
            if (held.pairs) held.up = repeat_clock();
            else { let_go.code = held.code; let_go.at = held.at; let_go.repeats = held.repeats; held.kind = 0; }
        }
    } else if (event->type == SDL_CONTROLLERBUTTONDOWN) {
        if (repeat_allowed() && repeat_direction(event->cbutton.button, false)) repeat_hold(2, event->cbutton.button, event->cbutton.which);
    } else if (event->type == SDL_CONTROLLERBUTTONUP) {
        if (held.kind == 2 && event->cbutton.button == held.code && event->cbutton.which == held.which) held.kind = 0;
    } else if (event->type == SDL_CONTROLLERDEVICEREMOVED) {
        if (held.kind >= 2 && held.which == event->cdevice.which) held.kind = 0;
        for (int i = 0; i < RRHK_MAX_PLAYERS; ++i)
            if (sticks[i].which == event->cdevice.which) sticks[i].seen = false;
    } else if (event->type == SDL_CONTROLLERAXISMOTION &&
               (event->caxis.axis == SDL_CONTROLLER_AXIS_LEFTX || event->caxis.axis == SDL_CONTROLLER_AXIS_LEFTY)) {
        const int p = event_player(event->caxis.which);
        if (p < 0 || p >= RRHK_MAX_PLAYERS) return;
        if (!sticks[p].seen || sticks[p].which != event->caxis.which) {
            sticks[p].seen = true; sticks[p].which = event->caxis.which; sticks[p].x = sticks[p].y = 0; sticks[p].button = -1;
        }
        *(event->caxis.axis == SDL_CONTROLLER_AXIS_LEFTX ? &sticks[p].x : &sticks[p].y) = event->caxis.value;
        const int now = stick_button(sticks[p].x, sticks[p].y, sticks[p].button);
        if (now == sticks[p].button) return;
        /* the position is followed even where nothing may repeat: a stick held through a capture presses nothing after it */
        sticks[p].button = now;
        if (held.kind == 3 && held.which == sticks[p].which) held.kind = 0;
        if (now >= 0 && repeat_allowed()) stick_press = p;
    }
}
/* A left stick pushed, let go or turned since the menus last read it, by the same rule: its noise is not. */
static bool stick_moved(void) {
    for (int p = 0; p < rrhk.machine->table_players; ++p) {
        SDL_GameController *pad = rrhk.pads[p];
        if (!pad) continue;
        const bool known = sticks[p].seen && sticks[p].which == SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad));
        const int was = known ? sticks[p].button : -1;
        if (stick_button(SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTX), SDL_GameControllerGetAxis(pad, SDL_CONTROLLER_AXIS_LEFTY), was) != was) return true;
    }
    return false;
}
static bool key_pressed(void) {
    SDL_Event found[64];
    const int count = SDL_PeepEvents(found, SDL_arraysize(found), SDL_PEEKEVENT, SDL_KEYDOWN, SDL_KEYDOWN);
    for (int i = 0; i < count; ++i)
        if (!found[i].key.repeat && (found[i].key.padding2 != JUDGED || keys[found[i].key.keysym.scancode].real > 0)) return true;
    return false;
}
/* Between two pictures of a menu: `ms`, or until the player does something, which the loop then reads at once. The press used to wait for
 * the end of the sleep it fell into, 8 ms on average and 16 at worst, a key and a pad alike (28 December 2026). It looks every
 * millisecond. What ends it is taken by the next reading, so that a key held down, a pad's sensors or a stick that shakes never shorten the
 * wait again and again: a stick counts only with its event still to be read. The next repeat of a held direction ends it too: its pace is
 * then even, whatever a picture lasts. */
void rrhk_menu_wait(unsigned ms) {
    static const Uint32 hands[] = {SDL_CONTROLLERBUTTONDOWN, SDL_CONTROLLERBUTTONUP, SDL_MOUSEBUTTONDOWN, SDL_MOUSEBUTTONUP, SDL_FINGERDOWN, SDL_FINGERUP, SDL_QUIT};
    const Uint64 until = SDL_GetTicks64() + ms;
    for (;;) {
        reading_starts();
        SDL_PumpEvents();
        reading_ends();
        for (unsigned i = 0; i < SDL_arraysize(hands); ++i) if (SDL_HasEvent(hands[i])) return;
        if (key_pressed() || (SDL_HasEvent(SDL_CONTROLLERAXISMOTION) && stick_moved())) return;
        if (SDL_GetTicks64() >= until || (held.kind && repeat_clock() >= held.at)) return;
        SDL_Delay(1);
    }
}
/* The next press of ours, as an event: the stick's first press at once, then the held direction's repeats. */
static bool repeat_next(SDL_Event *event) {
    int kind = held.kind, code = held.code;
    SDL_JoystickID which = held.which;
    if (stick_press >= 0) {
        const int p = stick_press;
        stick_press = -1;
        if (!repeat_allowed() || sticks[p].button < 0) return false;
        repeat_hold(3, sticks[p].button, sticks[p].which);
        kind = 3; code = sticks[p].button; which = sticks[p].which;
    } else {
        if (kind && held.up && repeat_clock() - held.up > UP_MS) held.kind = kind = 0;
        if (!kind || repeat_clock() < held.at) return false;
        if (!repeat_allowed() || held.menu != rrhk.menu || !repeat_direction(code, kind == 1)) { held.kind = 0; return false; }
        const Uint64 pace = ++held.repeats < REPEAT_SLOW || repeat_value(code, kind == 1) ? REPEAT_MS : REPEAT_FAST_MS;
        held.at += pace;            /* from when it was due, not from the picture that saw it */
        if (held.at <= repeat_clock()) held.at = repeat_clock() + pace;      /* after a stall: no burst to catch up */
    }
    SDL_zerop(event);
    if (kind == 1) {
        event->type = SDL_KEYDOWN; event->key.state = SDL_PRESSED;
        event->key.keysym.scancode = (SDL_Scancode)code; event->key.keysym.sym = SDL_GetKeyFromScancode((SDL_Scancode)code);
    } else {
        event->type = SDL_CONTROLLERBUTTONDOWN; event->cbutton.which = which;
        event->cbutton.button = (Uint8)code; event->cbutton.state = SDL_PRESSED;
    }
    repeat_mine = true;
    return true;
}

/* The player whose gamepad this event came from, -1 for a gamepad no player holds. */
static int event_player(SDL_JoystickID which) {
    for (int p = 0; p < rrhk.machine->table_players; ++p)
        if (rrhk.pads[p] && which == SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[p]))) return p;
    return -1;
}

/* D44: a host-side action (Pause/Menu, Change disc, a keypad, the PlayStation's Analog...) on a combination of buttons, or on a button that is
 * inside a longer combination of the same pad. The longest combination held whole wins and blocks the shorter ones until they are let go.
 * Inside a longer one, the action comes when its buttons are let go, and Pause after PAUSE_COMBO_WAIT_MS at the latest (1.8.2: a Pause on
 * Start against the restart combination Start+Select). On one button that nothing contains, the button's event itself is the press, as ever.
 * What fires is given to the loop as an event of the kit's own, in order with the others: user.code the action, user.windowID the player. */
#define HOST_ACTION_EVENT SDL_LASTEVENT
#define PAUSE_COMBO_WAIT_MS 200
enum { PRESS_UP, PRESS_WAIT, PRESS_DONE };
static struct { int state; Uint64 since; } press[RRHK_MAX_PLAYERS][RRHK_MAX_ACTIONS];
static unsigned fired[RRHK_MAX_PLAYERS];        /* one bit per action, until the loop took it */

static bool by_event(int p, int action) {
    const unsigned pad = rrhk_action_pad(p, action);
    return !rrhk_action_combines(action) || (!RRHK_PAD_IS_COMBO(rrhk.buttons[p][action]) && !rrhk_pad_longer(p, pad, 0, false) && !rrhk_pad_taken(p, pad));
}
/* The player whose button of this action the event presses, -1: none, or the action is watched below. */
static int button_pressed(const SDL_Event *event, int action) {
    const int p = event_player(event->cbutton.which);
    return p >= 0 && p < rrhk.machine->players() && rrhk.buttons[p][action] == (SDL_GameControllerButton)event->cbutton.button &&
        by_event(p, action) ? p : -1;
}
/* The F2 tiles, « Quit? », Give and the wheel's page: their buttons are theirs, no host-side action comes from there, at the press or later. */
static bool tiles_open(void) {
    return rrhk.menu == RRHK_MENU_HUB || rrhk.menu == RRHK_MENU_QUIT || rrhk.menu == RRHK_MENU_GIVE || rrhk.menu == RRHK_MENU_WHEEL ||
           rrhk.menu == RRHK_MENU_SAVES || rrhk.menu == RRHK_MENU_FIT || rrhk.menu == RRHK_MENU_BUNDLE;
}
static void host_press_step(void) {
    const RrhkMachine *m = rrhk.machine;
    const bool closed = rrhk.capturing || rrhk_combo_busy() || rrhk_chat_open() || tiles_open();
    for (int p = 0; p < m->players() && p < RRHK_MAX_PLAYERS; ++p) {
        unsigned held;
        const bool known = rrhk_pad_mask(p, &held);
        for (int a = 0; a < m->action_count; ++a) {
            const unsigned pad = rrhk_action_pad(p, a);
            int *state = &press[p][a].state;
            if (!pad || !known || (held & pad) != pad) {
                if (*state == PRESS_WAIT && pad && known && !closed) fired[p] |= 1u << a;       /* let go: a tap */
                *state = PRESS_UP;
            } else if (closed || rrhk_pad_taken(p, pad) || rrhk_pad_longer(p, pad, held, true)) *state = PRESS_DONE;
            else if (*state == PRESS_UP) {
                const bool wait = rrhk_pad_longer(p, pad, 0, false);
                *state = wait ? PRESS_WAIT : PRESS_DONE;
                press[p][a].since = SDL_GetTicks64();
                if (!wait && !by_event(p, a)) fired[p] |= 1u << a;
            } else if (*state == PRESS_WAIT && a == m->host_pause - 1 && SDL_GetTicks64() - press[p][a].since >= PAUSE_COMBO_WAIT_MS) {
                *state = PRESS_DONE;
                fired[p] |= 1u << a;
            }
        }
    }
}
/* The next host-side action that fired, as an event: the loop takes them when SDL has no more. */
static bool host_press_next(SDL_Event *event) {
    host_press_step();
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) for (int a = 0; fired[p] && a < RRHK_MAX_ACTIONS; ++a) if (fired[p] & (1u << a)) {
        fired[p] &= ~(1u << a);
        SDL_zerop(event);
        event->type = HOST_ACTION_EVENT; event->user.code = a; event->user.windowID = (Uint32)p;
        if (press[p][a].state != PRESS_UP) rrhk_pad_hide(p, rrhk_action_pad(p, a));      /* held still: no longer the game's */
        return true;
    }
    return false;
}

/* A host-side action of the machine (`bit` 0): the key or the button bound to it, of any player. `host` is 1 + its index, 0: none.
 * The Pause/Menu action (Master System, Game Gear) and the Change disc action (machines with discs) are such actions. */
static bool host_action_pressed(const SDL_Event *event, SDL_Scancode key, int host) {
    const RrhkMachine *m = rrhk.machine;
    if (!host) return false;
    const int action = host - 1;
    if (event->type == HOST_ACTION_EVENT) return event->user.code == action;
    if (event->type == SDL_CONTROLLERBUTTONDOWN) return button_pressed(event, action) >= 0;
    if (key == SDL_SCANCODE_UNKNOWN) return false;
    /* Enter binds rows on an F2 page and changes a row of the graphics page: it does not act there. */
    if ((rrhk_pages_open(rrhk.menu) || rrhk.menu == RRHK_MENU_GRAPHICS || rrhk.menu == RRHK_MENU_HUB || rrhk.menu == RRHK_MENU_QUIT ||
         rrhk.menu == RRHK_MENU_GIVE || rrhk.menu == RRHK_MENU_SAVES || rrhk.menu == RRHK_MENU_FIT || rrhk.menu == RRHK_MENU_BUNDLE) &&
        (key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER))
        return false;
    for (int p = 0; p < m->players(); ++p) if (rrhk.keys[p][action] == key) return true;
    return false;
}

unsigned rrhk_action_pressed(const SDL_Event *event, int action) {
    const RrhkMachine *m = rrhk.machine;
    unsigned players = 0;
    if (rrhk.menu || rrhk.capturing) return 0;
    if (event->type == SDL_KEYDOWN && !event->key.repeat) {
        for (int p = 0; p < m->players(); ++p)
            if (rrhk.keys[p][action] != SDL_SCANCODE_UNKNOWN && rrhk.keys[p][action] == event->key.keysym.scancode) players |= 1u << p;
    } else if (event->type == SDL_CONTROLLERBUTTONDOWN) {
        const int p = button_pressed(event, action);
        if (p >= 0) players |= 1u << p;
    } else if (event->type == HOST_ACTION_EVENT && event->user.code == action) players |= 1u << event->user.windowID;
    return players;
}

bool rrhk_action_held(int player, int action) {
    const SDL_Scancode key = rrhk.keys[player][action];
    const SDL_GameControllerButton button = rrhk.buttons[player][action];
    if (key != SDL_SCANCODE_UNKNOWN && SDL_GetKeyboardFocus() == rrhk_window() && rrhk_keyboard_state()[key]) return true;
    /* D54: a button kept back (it answered the screen-mode question, or the Options combination) is not held, as in the pad word */
    return rrhk.pads[player] && button >= 0 && button < SDL_CONTROLLER_BUTTON_MAX && !rrhk_options_hidden(player, button) &&
           SDL_GameControllerGetButton(rrhk.pads[player], button);
}

static void toggle_pause(void) {
    rrhk.menu = rrhk.menu == RRHK_MENU_PAUSE ? 0 : RRHK_MENU_PAUSE; rrhk.parent_menu = 0; rrhk.capturing = 0;
}
static bool pause_pressed(const SDL_Event *event, SDL_Scancode key) { return host_action_pressed(event, key, rrhk.machine->host_pause); }

/* The Change disc action, in play only: the next disc (after the last, the first), and a notice "Disc 2/3". The machine does the
 * swap itself (open the lid, change the disc, close it) over the frames that follow. */
static bool media_pressed(const SDL_Event *event, SDL_Scancode key) {
    return !rrhk.menu && !rrhk.capturing && host_action_pressed(event, key, rrhk.machine->host_media);
}
static void change_disc(void) {
    const RrhkMachine *m = rrhk.machine;
    const int count = m->media_count ? m->media_count() : 0;
    if (count < 1 || !m->media_current || !m->media_select) { rrhk_notice(rr_tr("Not with this game"), 1800); return; }
    int current = m->media_current();
    if (count > 1 && m->media_select((current + 1) % count)) current = (current + 1) % count;
    char text[48];
    snprintf(text, sizeof text, rr_tr("Disc %d/%d"), current + 1, count);
    rrhk_notice(text, 1800);
}

/* The filter of the picture: a texture for it (Scale2x doubles it). false: none could be made. */
static bool filter_texture(RrhkRun *run, int filter) {
    rrhk.filter = filter;
    SDL_DestroyTexture(run->tex);
    run->tex = rrhk_texture_create(run);
    if (!run->tex) return false;
    SDL_SetTextureScaleMode(run->tex, SDL_ScaleModeNearest);
    return true;
}
static void save_filter(void) {
    rrhk_crt_curved_set(rrhk_crt_curved());
    if (!rrhk_write_ready() || !rr_display_save(rrhk.ini_file, rrhk.data_dir, rrhk.video_section, L"filter", rrhk.filter))
        snprintf(rrhk.status, sizeof(rrhk.status), "%s", rrhk_tr("Config unavailable", "Config inaccessible"));
}
/* D36, 3 December 2026: « Settings: Shared / This game ». The switch makes, enables or disables the game's profile, then every
 * setting is read again from the file now in use, as a start on it would read it, and what the picture shows follows at once (the
 * filter, the display mode, the graphics options, the sync mode). What is not a setting stays: the pace, the menu where it was, a
 * computer's typing mode. A value the game reads at power-on (DIP switches) takes effect at the next restart, as when changed by
 * hand. Never in a session (the row is not offered there). */
static void settings_switch(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    const bool on = !rrhk_profile_switch_on();
    if (!rrhk_fit_save() || !rrhk_profile_switch(on)) {        /* D65: a size just set belongs to the settings left */
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
        rrhk.status_until = SDL_GetTicks64() + 2200;
        return;
    }
    const int filter = rrhk.filter, fullscreen = rrhk.fullscreen, max_speed = rrhk.max_speed, fast_hold = rrhk.fast_hold, gfx_row = rrhk.gfx_row;
    int gfx[RRHK_MAX_GFX_OPTIONS];
    memcpy(gfx, rrhk.gfx, sizeof gfx);
    rrhk.settings_reload = true;
    rrhk_bind(m);
    rrhk.autofire = 0;                /* as a start: a key the file lacks is the default, never the value of the file left */
    rrhk_load_bindings();
    rrhk_widescreen_load(run->title);
    rrhk_options_reload(m->ini_section);
    rrhk_key_rows_settle();
    rrhk_main_settings_reload();
    rrhk.settings_reload = false;
    rrhk.max_speed = max_speed; rrhk.fast_hold = fast_hold; rrhk.gfx_row = gfx_row;
    rrhk_sync_reload();
    const int wanted_filter = rrhk.filter, wanted_mode = rrhk.fullscreen;
    rrhk.filter = filter; rrhk.fullscreen = fullscreen;
    if (wanted_filter != filter && !filter_texture(run, wanted_filter)) { run->running = false; return; }
    rrhk_display_set(wanted_mode);
    rrhk_window_shape_changed();        /* D74: the other file's shape, at once too */
    for (int i = 0; i < m->gfx_option_count && i < RRHK_MAX_GFX_OPTIONS; ++i)
        if (m->gfx_apply && rrhk.gfx[i] != gfx[i]) m->gfx_apply(i, rrhk.gfx[i]);
    rrhk_notice(rr_tr(on ? "This game now keeps its own settings" : "Shared settings again"), 2600);
}

/* F3 and its pad combination: the next look this machine offers (Shift+F3 and its own combination: the previous one, 16 December
 * 2026), named in the five game languages, a CRT or LCD look with its style (D35). False when the picture's texture fails. */
static bool named_look(RrhkRun *run, int step) {
    if (!rrhk_step_look(run, step)) return false;
    char named[96];
    const bool crt = rrhk_crt_shown();
    if (crt || rrhk.filter == RR_FILTER_LCD)
        snprintf(named, sizeof named, "%s - %s", rrhk_filter_name(rrhk.filter),
                 crt ? rrhk_crt_style_name(rrhk.crt_style) : rrhk_lcd_style_name(rrhk.lcd_style));
    else snprintf(named, sizeof named, "%s", rrhk_filter_name(rrhk.filter));
    rrhk_notice(named, 1800);
    return true;
}
bool rrhk_next_look(RrhkRun *run) { return named_look(run, 1); }
bool rrhk_previous_look(RrhkRun *run) { return named_look(run, -1); }

bool rrhk_set_filter(RrhkRun *run, int filter) {
    rrhk.crt_curved = rrhk_crt_curved();      /* a CRT look left keeps its form for the next one */
    if (!filter_texture(run, filter)) return false;
    save_filter();
    return true;
}
/* G9 (Arthur, 6 December 2026): F3, and the filter row of a 3D machine's graphics page, walk F3's looks (retro_menu.h): the
 * next (step 1) or previous (-1) one this machine offers, a CRT look with its style, flat or curved as « Curved screen » says and
 * never changing it. False when the picture's texture fails. */
bool rrhk_step_look(RrhkRun *run, int step) {
    const RrhkMachine *m = run->machine;
    const bool curved = rrhk_crt_curved();
    int look = rr_menu_look_at(rrhk.filter, rrhk.crt_style, rrhk.lcd_style);
    for (int turn = 0; turn < RR_MENU_LOOKS; ++turn) {
        look = rr_menu_look_step(look, step, m->lcd_screen, curved);
        if (rrhk_filter_offered(rr_menu_look_filter(look))) break;
    }
    if (rr_menu_look_filter(look) == RR_FILTER_LCD) rrhk_lcd_style_set(rr_menu_look_style(look));
    else rrhk_crt_style_set(rr_menu_look_style(look));
    return rrhk_set_filter(run, rr_menu_look_filter(look));
}
bool rrhk_curve_toggle(RrhkRun *run) {
    if (!rrhk_crt_shown()) return true;
    const bool on = !rrhk_crt_curved();
    char named[80];
    snprintf(named, sizeof named, rr_tr("Curved screen: %s"), rr_tr(on ? "ON" : "OFF"));
    rrhk_notice(named, 1800);       /* first: « Config unavailable » takes its place when the choice cannot be kept */
    return rrhk_set_filter(run, on ? RR_FILTER_CRT_CURVED : RR_FILTER_CRT_FLAT);
}

/* The options list on its first row, the first graphics row (D57), or closed (rrhk_open_graphics: a machine's own way in). Opened from
 * the Pause menu or the F2 tiles, it returns there. Until 15 December 2026 F3 did this on a machine with graphics options (D14); it
 * walks the looks there too now (Arthur: « like the others »), the graphics options stay in F2, Options. */
static void toggle_graphics(void) {
    rrhk.capturing = 0;
    if (rrhk.menu == RRHK_MENU_OPTIONS) { rrhk_close_menu(); return; }
    rrhk.parent_menu = rrhk.menu == RRHK_MENU_PAUSE || rrhk.menu == RRHK_MENU_HUB ? rrhk.menu : 0;
    rrhk.menu = RRHK_MENU_OPTIONS;
    rrhk_option_select(0);
    rrhk.status[0] = 0;
}

/* A key on the graphics page: Up/Down choose the row, Left/Right (or -, Enter, +) change its value at once (the machine applies
 * it between two frames: the loop is in its menu), Enter on the last row restores the defaults. Each change is kept. */
static void graphics_key(RrhkRun *run, SDL_Scancode key) {
    const RrhkMachine *m = run->machine;
    const int rows = rrhk_graphics_rows(), options = rows - 4;
    int *row = &rrhk.gfx_row;
    if (*row < 0 || *row >= rows) *row = 0;
    if (key == SDL_SCANCODE_UP) { *row = (*row + rows - 1) % rows; return; }
    if (key == SDL_SCANCODE_DOWN) { *row = (*row + 1) % rows; return; }
    const bool enter = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER;
    const bool back = key == SDL_SCANCODE_LEFT || key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS;
    const bool next = enter || key == SDL_SCANCODE_RIGHT || key == SDL_SCANCODE_EQUALS || key == SDL_SCANCODE_KP_PLUS;
    if (!back && !next) return;
    rrhk.status[0] = 0;
    if (*row < options) {
        const RrhkGfxOption *option = &m->gfx_options[*row];
        if (option->count > 0) rrhk_gfx_set(*row, (rrhk.gfx[*row] + (back ? option->count - 1 : 1)) % option->count);
    } else if (*row == options) {
        /* F3's looks this machine offers (rrhk_filter_offered: no xBR nor Scale2x on a 3D machine), a CRT look with its style */
        if (!rrhk_step_look(run, back ? -1 : 1)) run->running = false;
    } else if (*row == options + 1) {
        rrhk_look_style_next(false, back ? -1 : 1);       /* D35: the CRT style */
    } else if (*row == options + 2) {
        rrhk_crt_picture_next(back ? -1 : 1);             /* D35, the 3D machines: the CRT picture */
    } else if (enter) {
        rrhk_gfx_defaults();
        if (rrhk.filter != 0 && !rrhk_set_filter(run, 0)) run->running = false;
        rrhk_crt_curved_set(false);
        const int style = m->crt_style >= 0 && m->crt_style < RR_CRT_STYLES ? m->crt_style : RR_CRT_SOFT;
        if (rrhk.crt_style != style) { rrhk_crt_style_set(style); rrhk_notice(rrhk_crt_style_name(style), 1800); }
        if (rrhk.crt_picture != RRHK_CRT_PICTURE_INTERNAL) rrhk_crt_picture_next(-rrhk.crt_picture);
        if (rrhk.crt_mask != RRHK_CRT_MASK_FIRST) rrhk_crt_mask_next(RRHK_CRT_MASK_FIRST - rrhk.crt_mask);
    }
}

/* The sound and speed keys of every console (decision D12), the Game Boy host's former keys: Tab held is the fast-forward,
 * the backquote key toggles the maximum speed, M mutes. A key a player has bound to a control stays that control; the
 * keys are not offered to a machine that has the keyboard (the X68000's full guest typing), and a menu with text entry
 * never gets them. The same holds for the triggers of player 1's pad: the right one held is the fast-forward, the left one
 * toggles the maximum speed (a trigger is no button of any control). Another player's triggers change nothing, as the Quit and
 * Restart combinations are watched on player 1's pad only: the speed is the whole game's. */
enum { HOLD_KEY = 1, HOLD_PAD = 2 };

static bool key_bound(SDL_Scancode key) {
    const RrhkMachine *m = rrhk.machine;
    for (int p = 0; p < m->table_players; ++p) for (int a = 0; a < m->action_count; ++a) if (rrhk.keys[p][a] == key) return true;
    return false;
}

/* A kit key no control has and no Quit or Restart combination uses: what the F1 page names (D66). A computer's chord is its own. */
bool rrhk_kit_key_free(SDL_Scancode key) { return (rrhk.machine->keyboard_pad || !key_bound(key)) && !rrhk_options_component(key, -1); }

/* Whether a computer's whole keyboard is the machine's now (full typing). Its adapter also answers so while Ctrl and Alt are held (its own
 * Ctrl+Alt shortcuts), which made every Ctrl+Alt chord of the kit see « full typing » on the press itself: the Spectrum's Ctrl+Alt+S, `, T,
 * R and the keys a player moved there never acted (review of 16 December 2026, B2; the first part predates D69). The last answer before
 * Ctrl and Alt are held is kept, as the F1 page does. */
static Uint16 event_mod;            /* the modifiers of the key event in hand */
static bool typing_whole(void) {
    static bool typing;
    const RrhkMachine *m = rrhk.machine;
    if (!m->keyboard_pad) return false;
    const Uint16 mod = event_mod | (Uint16)SDL_GetModState();
    if (!((mod & KMOD_CTRL) && (mod & KMOD_ALT))) typing = !m->keyboard_pad();
    return typing;
}
static bool sound_keys_open(void) {
    if (rrhk.capturing || typing_whole()) return false;
    return !rrhk.menu || rrhk.menu == RRHK_MENU_HELP || rrhk.menu == RRHK_MENU_PAUSE || rrhk.menu == RRHK_MENU_OPTIONS;
}

/* D55 (R26; the lead's decision of 7 December 2026, after Arthur's X68000 Pinball, where M muted the sound): in play on a computer,
 * every key no control takes reaches the guest (rrc_guest_key), so the kit's own keys move under Ctrl there, as its function keys
 * did: Ctrl+M Mute, Ctrl+` Max speed, Ctrl+Tab held Fast-forward, Ctrl+Backspace held Rewind; on a machine whose keyboard uses Ctrl
 * itself (`kit_keys_alt`: the Spectrum), Ctrl+Alt+S, Ctrl+Alt+`, Ctrl+Alt+T and Ctrl+Alt+R (rrhk_kit_chord, hostkit.h). The computer's
 * adapter keeps the key and that Ctrl from the guest (rrhk_computer.inc). The bare key stays the guest's in play and the pause, in a
 * session too; in a menu, where the guest reads no key, the bare key works as well. The consoles and the arcade boards keep the bare
 * keys. Which of the kit's four this press is (RRHK_KIT_*), 0: none. */
int rrhk_kit_press(SDL_Scancode key, Uint16 mod) {
    const RrhkMachine *m = rrhk.machine;
    const int bare = key == SDL_SCANCODE_M ? RRHK_KIT_MUTE : key == SDL_SCANCODE_GRAVE ? RRHK_KIT_MAX :
                     key == SDL_SCANCODE_TAB ? RRHK_KIT_FAST : key == SDL_SCANCODE_BACKSPACE ? RRHK_KIT_REWIND : RRHK_KIT_NONE;
    if (!m->keyboard_pad) return bare && !key_bound(key) ? bare : RRHK_KIT_NONE;
    const int chord = rrhk_kit_chord(m, key, mod);
    if (chord) return chord;
    return rrhk.menu && bare && !key_bound(key) ? bare : RRHK_KIT_NONE;
}
/* 16 December 2026: the keys the player gave a row of the table (a console's or a handheld's: a computer's and an arcade board's stay
 * fixed, rr_options.keys_fixed). A real press is that row's when it completes them (the longest; F3 and Shift+F3 are two rows); its key is
 * then the one the kit's handling below knows the row by. Keys left at their default change nothing here (the kit's rules above stay
 * whole). A key a row was moved from is that row's no more. */
static bool row_acts(int row, SDL_Scancode key) {
    if (!rrhk_hotkey_moved(row)) return true;
    return rrhk_hotkey_chord(row) || !key_bound(key);      /* a control the game was given since keeps its key */
}
/* The kit key (RRHK_KIT_*) a press is, the player's keys first. */
static int kit_of(SDL_Scancode key, Uint16 mod) {
    if (rrhk_hotkey_taken(key, mod)) return RRHK_KIT_NONE;      /* Screenshot on Ctrl+Tab: no fast-forward hold too */
    const int row = rrhk_hotkey_row(key, mod);
    if (row >= 0 && rrhk_hotkey_moved(row)) {
        if (!row_acts(row, key)) return RRHK_KIT_NONE;
        return row == RRHK_COMBO_FAST ? RRHK_KIT_FAST : row == RRHK_COMBO_MAX ? RRHK_KIT_MAX :
               row == RRHK_COMBO_REWIND && rrhk.machine->rewind ? RRHK_KIT_REWIND : RRHK_KIT_NONE;
    }
    const int kit = rrhk_kit_press(key, mod);
    if ((kit == RRHK_KIT_FAST && rrhk_hotkey_moved(RRHK_COMBO_FAST)) || (kit == RRHK_KIT_MAX && rrhk_hotkey_moved(RRHK_COMBO_MAX)) ||
        (kit == RRHK_KIT_REWIND && rrhk_hotkey_moved(RRHK_COMBO_REWIND))) return RRHK_KIT_NONE;      /* moved away from this key */
    return kit;
}
/* The machine's own swap (RrhkMachine.swap), by its keys or its buttons: in play only. */
void rrhk_swap_press(void) { if (rrhk.machine->swap && !rrhk.menu && !rrhk_refresh_asking()) rrhk.machine->swap->press(); }
static SDL_Scancode fast_key = SDL_SCANCODE_UNKNOWN, rewind_key = SDL_SCANCODE_UNKNOWN;    /* the key each hold was begun with */

static void toggle_max_speed(void) {
    rrhk.max_speed = !rrhk.max_speed;
    rrhk_notice(rr_tr(rrhk.max_speed ? "Maximum speed ON" : "Maximum speed OFF"), 1800);
}

static void toggle_mute(void) {
    const bool muted = rrhk_sound_toggle_mute();
    rrhk_notice(rr_tr(muted ? "Sound muted" : "Sound on"), 1800);
}

/* 1.7.6: the pad's speed controls are two combinations of player 1's pad (the options' table: Fast forward, R2 by default, held;
 * Max speed, L2 by default, a press toggles it), read each frame; F2 moves or clears them. A combination that uses a trigger the
 * game has (a control bound to it, the PlayStation's and the Nintendo 64's L2/R2) does nothing: the game wins, as before. */
bool rrhk_speed_free(int index) {
    const unsigned triggers = rrhk_combo_triggers(index);
    return !((triggers & 1u) && rrhk_trigger_bound(0)) && !((triggers & 2u) && rrhk_trigger_bound(1));
}
void rrhk_open_graphics(void) { if (rrhk.menu != RRHK_MENU_OPTIONS) toggle_graphics(); }
void rrhk_graphics_row(RrhkRun *run, int row, bool back) {      /* D57: a graphics row of the options list */
    rrhk.gfx_row = row;
    graphics_key(run, back ? SDL_SCANCODE_MINUS : SDL_SCANCODE_RETURN);
}
void rrhk_speed_combos(void) {
    const bool fast = rrhk_options_fast_forward(rrhk.menu), max = rrhk_options_max_speed(rrhk.menu), back = rrhk_options_rewind(rrhk.menu);      /* back: D53 */
    /* the press itself, for what is said once (a hold begun in a menu is no press in play) */
    static bool fast_held, back_held;
    const bool fast_press = fast && !fast_held, back_press = back && !back_held;
    fast_held = fast; back_held = back;
    /* D54: the question is a menu here too; a trigger still pulled from « Fit the picture » is no speed control until let go */
    const bool open = !rrhk.menu && !rrhk_refresh_asking() && sound_keys_open() && !rrhk_fit_kept(0);
    if (rrhk_session_on) {      /* a match has one pace, the host's: said, never acted on, and the buttons stay the game's */
        if (!open || rrhk_chat_open()) return;
        if (max && rrhk_speed_free(RRHK_COMBO_MAX) && rrhk_combo_may_speak(RRHK_COMBO_MAX)) rrhk_notice(rr_tr("Set by the host in multiplayer"), 1800);
        else if ((fast_press && rrhk_speed_free(RRHK_COMBO_FAST) && rrhk_combo_may_speak(RRHK_COMBO_FAST)) ||
                 (back_press && rrhk_speed_free(RRHK_COMBO_REWIND) && rrhk_combo_may_speak(RRHK_COMBO_REWIND)))
            rrhk_notice(rr_tr("Not during a multiplayer game"), 1800);
        return;
    }
    if (fast && open && rrhk_speed_free(RRHK_COMBO_FAST)) { rrhk.fast_hold |= HOLD_PAD; rrhk_combo_hide(RRHK_COMBO_FAST); } else rrhk.fast_hold &= ~HOLD_PAD;
    if (max && open && rrhk_speed_free(RRHK_COMBO_MAX)) { toggle_max_speed(); rrhk_combo_hide(RRHK_COMBO_MAX); }
    const bool rewinds = back && !rrhk.menu && !rrhk_refresh_asking() && !rrhk_fit_kept(0) && rrhk_speed_free(RRHK_COMBO_REWIND);
    if (rewinds && rrhk_rewind_on()) { rrhk.rewind_hold |= HOLD_PAD; rrhk_combo_hide(RRHK_COMBO_REWIND); }
    else rrhk.rewind_hold &= ~HOLD_PAD;
    if (rewinds && back_press && rrhk_combo_may_speak(RRHK_COMBO_REWIND)) rrhk_rewind_refused();       /* off: said once a press (issue 48) */
}

/* The speed events that come before everything else, so that a key released in a menu or a lost window never stays held. */
static void speed_event(const SDL_Event *event) {
    if (event->type == SDL_KEYDOWN || event->type == SDL_KEYUP) event_mod = event->key.keysym.mod;
    /* D63: another display, another usable area: the window snaps again (whatever Sync to display does below) */
    if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_DISPLAY_CHANGED) rrhk_window_display_changed();
    const SDL_Scancode pressed = event->type == SDL_KEYDOWN || event->type == SDL_KEYUP ? event->key.keysym.scancode : SDL_SCANCODE_UNKNOWN;
    if (event->type == SDL_KEYUP && pressed == fast_key) { rrhk.fast_hold &= ~HOLD_KEY; fast_key = SDL_SCANCODE_UNKNOWN; }
    else if (event->type == SDL_KEYDOWN && !event->key.repeat && kit_of(pressed, event->key.keysym.mod) == RRHK_KIT_FAST &&
             !rrhk.menu && sound_keys_open() && !rrhk_options_component(pressed, -1)) {
        if (!rrhk_session_on) { rrhk.fast_hold |= HOLD_KEY; fast_key = pressed; }
        else if (!rrhk_chat_open()) rrhk_notice(rr_tr("Not during a multiplayer game"), 1800);
    }
    else if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_FOCUS_LOST) rrhk.fast_hold = rrhk.rewind_hold = 0;
    /* D54: back from Alt+Tab, the changed mode is set again by SDL; Sync to display measures it */
    else if (event->type == SDL_WINDOWEVENT && (event->window.event == SDL_WINDOWEVENT_FOCUS_GAINED ||
                                                event->window.event == SDL_WINDOWEVENT_RESTORED)) rrhk_refresh_focus();
    /* D53: Backspace held rewinds, where it is on and the key is no game control */
    if (event->type == SDL_KEYUP && pressed == rewind_key) { rrhk.rewind_hold &= ~HOLD_KEY; rewind_key = SDL_SCANCODE_UNKNOWN; }
    else if (event->type == SDL_KEYDOWN && !event->key.repeat && kit_of(pressed, event->key.keysym.mod) == RRHK_KIT_REWIND &&
             !rrhk.menu && sound_keys_open() && !rrhk_options_component(pressed, -1)) {
        if (rrhk_rewind_on()) { rrhk.rewind_hold |= HOLD_KEY; rewind_key = pressed; }
        else if (!rrhk_chat_open() && !rrhk_bundle_start_open() && !rrhk_refresh_asking()) rrhk_rewind_refused();     /* issue 48 */
    }
    /* D63: the window resized by the player takes the picture's shape (no band); RESIZED is the player's or the system's */
    else if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_RESIZED)
        rrhk_window_resized(SDL_GetWindowFromID(event->window.windowID));
    /* 1.7.7 (D30): another display, another refresh: measured again, the decision said again */
    else if (event->type == SDL_WINDOWEVENT && event->window.event == SDL_WINDOWEVENT_DISPLAY_CHANGED && rrhk_sync.active) {
        rrhk_sync.remeasure = true; rrhk_sync.announce = true;
    }
}

/* Help (F1) and Pause: open it, or go back to the menu it was opened from. Opening one while the Pause menu is up remembers it. */
void rrhk_toggle_menu(int kind) {
    rrhk.capturing = 0;
    if (rrhk.menu == kind) rrhk_close_menu();
    else { if (rrhk.menu == RRHK_MENU_PAUSE) rrhk.parent_menu = RRHK_MENU_PAUSE; rrhk.menu = kind; }
}

#define TOUCH_PAD (-0x5252)          /* no pad's number: a pad's button a hint stands for */
bool rrhk_touched = RRHK_NO_WINDOW, rrhk_drawn_pad = RRHK_NO_WINDOW;
#include "rrhk_touch.inc"

/* SDL_PollEvent asks the system at the first call after one that gave nothing, whatever waits in its queue (SDL's end mark of a poll,
 * SDL_events.c). Only then is a reading noted: one noted although nobody looked would make a key seem up for less time than it was, and a
 * hand's press be lost after a press that took long to handle; one missed only lets more presses through. */
static bool next_event(SDL_Event *event) {
    static bool poll_over;
    if (poll_over) reading_starts();
    const bool got = SDL_PollEvent(event) != 0;
    poll_over = !got;
    reading_ends();
    return got;
}
void rrhk_poll_events(RrhkRun *run) {
    const RrhkMachine *m = run->machine;
    SDL_Event event;
    rrhk_restart_event(NULL, -1);
    for (host_press_step(); next_event(&event) || host_press_next(&event) || repeat_next(&event); host_press_step()) {
        const bool ours = repeat_mine;
        repeat_mine = false;
        const bool held_since_menu = !ours && key_judged(&event);
        if (!ours && rrhk_touch_event(&event)) continue;
        if (!ours && rrhk_restart_event(&event, event_player(event.cbutton.which))) continue;     /* D71: still held since the window before this one (`which`: a trigger's too) */
        if (!ours) repeat_observe(&event);             /* a direction held in a menu repeats */
        if (rrhk_refresh_event(&event)) continue;      /* D54: the screen-mode question's own presses (dropped or its answer) */
        speed_event(&event);
        rrhk_pointer_event(&event);                    /* D49: the mouse's wheel, a gun's shot off the screen; the event goes on */
        if (rrhk_motion_event(&event)) continue;        /* D47: a pad's gyro and touchpad, read by the guns and the mice only */
        /* The output device the sound plays on went away: the loop opens the one asked for again (or the default). */
        if (event.type == SDL_AUDIODEVICEREMOVED && !event.adevice.iscapture && event.adevice.which &&
            event.adevice.which == rrhk_audio_device_id(run)) run->device_lost = true;
        if (rrhk_alt_enter(&event)) continue;       /* D45: before everything that reads Enter */
        /* D70: a bundle's screen of covers takes its keys and buttons first; at the start nothing else of the kit acts (review B1) */
        if (rrhk_bundle_event(&event, ours, &run->running)) continue;
        /* Multiplayer: the chat's entry, while open, takes every key and button; closed, the keys that open it. */
        if (rrhk_chat_event(&event)) continue;
        /* D40: the « Wheel and pedals » page, while it learns, takes the buttons and keys. */
        if (rrhk_wheel_event(&event)) continue;
        /* D48: the chooser of a machine's key, while it is open, takes the keys and the buttons. */
        if (rrhk_pad_key_event(&event, ours)) continue;
        /* A computer's own shortcuts and the guest keyboard come first (X68000). A repeat or a stick's press is the menus' alone. */
        if (!ours && m->event && m->event(&event, &run->running)) {
            /* a pad's button the machine took (the keypad's D-pad) is still seen held, or let go, by the combinations */
            if (event.type == SDL_CONTROLLERBUTTONDOWN || event.type == SDL_CONTROLLERBUTTONUP) rrhk_options_observe(&event);
            continue;
        }
        if (held_since_menu) event.key.repeat = 1;
        if (!ours && rrhk_options_event(&event, &rrhk.menu, rrhk.capturing != 0)) continue;
        if (event.type == SDL_QUIT) run->running = false;
        if (event.type == SDL_CONTROLLERDEVICEADDED || event.type == SDL_CONTROLLERDEVICEREMOVED ||
            (event.type == SDL_JOYDEVICEADDED && rrhk_wheel_plugged(event.jdevice.which))) rrhk_open_pads();
        if (event.type == SDL_CONTROLLERBUTTONDOWN && rrhk.menu == RRHK_MENU_CONTROLS && rrhk.capturing && rrhk.gamepad_page == 1) {
            /* Which pad may bind (divergence 3, decided 28 October 2026): the selected player's pad only, on every console. */
            if (rrhk.pads[rrhk.player] &&
                event.cbutton.which == SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[rrhk.player]))) {
                rrhk_assign(rrhk.player, rrhk_action_row(), true, event.cbutton.button);
                rrhk.capturing = 0; rrhk.status[0] = 0;
            }
            continue;
        }
        /* A trigger pulled on the selected player's pad binds it like a button, on every machine (1.7.5). */
        if (event.type == SDL_CONTROLLERAXISMOTION && rrhk.menu == RRHK_MENU_CONTROLS && rrhk.capturing &&
            rrhk.gamepad_page == 1 && rrhk_trigger_step(false, event.caxis.value) &&
            (event.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT || event.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERRIGHT)) {
            if (rrhk.pads[rrhk.player] &&
                event.caxis.which == SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[rrhk.player]))) {
                /* A host-side action outside D44's (`bit` 0: the Nintendo 64's keyboard stick) acts on a button, never on a trigger:
                 * refused, the row still waits for a button. */
                if (rrhk_action_row() < m->action_count && !m->actions[rrhk_action_row()].bit) {
                    snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Reserved button or config unavailable"));
                    continue;
                }
                rrhk_assign(rrhk.player, rrhk_action_row(), true,
                            event.caxis.axis == SDL_CONTROLLER_AXIS_TRIGGERLEFT ? RRHK_PAD_LEFT_TRIGGER : RRHK_PAD_RIGHT_TRIGGER);
                rrhk.capturing = 0; rrhk.status[0] = 0;
            }
            continue;
        }
        /* 1.7.6: a stick pushed on the selected player's pad binds that direction like a button, on every machine; a host-side
         * action (bit 0: the Nintendo 64's keyboard stick, Pause/Menu) refuses it, as it refuses a trigger. */
        if (event.type == SDL_CONTROLLERAXISMOTION && rrhk.menu == RRHK_MENU_CONTROLS && rrhk.capturing && rrhk.gamepad_page == 1 &&
            rrhk_stick_direction(event.caxis.axis, event.caxis.value) >= 0) {
            if (rrhk.pads[rrhk.player] &&
                event.caxis.which == SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(rrhk.pads[rrhk.player]))) {
                if (rrhk_action_row() < m->action_count && !m->actions[rrhk_action_row()].bit) {
                    snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Reserved button or config unavailable"));
                    continue;
                }
                rrhk_assign(rrhk.player, rrhk_action_row(), true, rrhk_stick_direction(event.caxis.axis, event.caxis.value));
                rrhk.capturing = 0; rrhk.status[0] = 0;
            }
            continue;
        }
        SDL_Scancode key = event.type == SDL_KEYDOWN && !event.key.repeat ? event.key.keysym.scancode : SDL_SCANCODE_UNKNOWN;
        bool from_row = false;
        /* An option row behaves as its function key. */
        if (rrhk.menu == RRHK_MENU_OPTIONS) {
            int chosen = rrhk_option_page_event(run, &event);
            if (chosen < 0) continue;
            if (chosen > 0) { key = (SDL_Scancode)chosen; from_row = true; }
        }
        /* Left/Right, Tab, LB/RB or the D-pad turn the F2 pages and B
         * closes them; on a page the D-pad and A choose rows. */
        if (rrhk.menu == RRHK_MENU_HELP && event.type == SDL_MOUSEWHEEL && event.wheel.y) { rrhk_help_scroll(event.wheel.y > 0 ? -3 : 3); continue; }
        if (rrhk_pages_ring(rrhk.menu) && !rrhk.capturing) {
            /* the F1 page too (Arthur, 15 December 2026: Left and Right no longer jump to its sections, they turn the ring) */
            const int step = rrhk_pages_step(&event);
            if (step) { rrhk_turn_page(step); continue; }
            if (event.type == SDL_CONTROLLERBUTTONDOWN && key == SDL_SCANCODE_UNKNOWN) {
                int b = event.cbutton.button;
                if (b == SDL_CONTROLLER_BUTTON_B) { rrhk_close_menu(); continue; }
                key = b == SDL_CONTROLLER_BUTTON_DPAD_UP ? SDL_SCANCODE_UP : b == SDL_CONTROLLER_BUTTON_DPAD_DOWN ? SDL_SCANCODE_DOWN :
                    b == SDL_CONTROLLER_BUTTON_DPAD_LEFT ? SDL_SCANCODE_LEFT : b == SDL_CONTROLLER_BUTTON_DPAD_RIGHT ? SDL_SCANCODE_RIGHT :
                    b == SDL_CONTROLLER_BUTTON_A ? SDL_SCANCODE_RETURN : b == SDL_CONTROLLER_BUTTON_X ? SDL_SCANCODE_DELETE :
                    b == SDL_CONTROLLER_BUTTON_Y && rrhk_combo_row_selected() ? SDL_SCANCODE_HOME :       /* a combination's row: its defaults */
                    b == SDL_CONTROLLER_BUTTON_Y && m->guest_keys ? SDL_SCANCODE_K : SDL_SCANCODE_UNKNOWN;
            }
        }
        /* The F2 tiles and "Quit?" with a gamepad: the D-pad chooses, A opens or answers, B goes back. The save menu: X saves, Y deletes. */
        if ((rrhk.menu == RRHK_MENU_HUB || rrhk.menu == RRHK_MENU_QUIT || rrhk.menu == RRHK_MENU_GIVE || rrhk.menu == RRHK_MENU_SAVES ||
             rrhk.menu == RRHK_MENU_FIT) && event.type == SDL_CONTROLLERBUTTONDOWN && key == SDL_SCANCODE_UNKNOWN) {
            int b = event.cbutton.button;
            if (b == SDL_CONTROLLER_BUTTON_B) { rrhk_close_menu(); continue; }
            key = b == SDL_CONTROLLER_BUTTON_DPAD_UP ? SDL_SCANCODE_UP : b == SDL_CONTROLLER_BUTTON_DPAD_DOWN ? SDL_SCANCODE_DOWN :
                b == SDL_CONTROLLER_BUTTON_DPAD_LEFT ? SDL_SCANCODE_LEFT : b == SDL_CONTROLLER_BUTTON_DPAD_RIGHT ? SDL_SCANCODE_RIGHT :
                b == SDL_CONTROLLER_BUTTON_A ? SDL_SCANCODE_RETURN :
                b == SDL_CONTROLLER_BUTTON_X && rrhk.menu == RRHK_MENU_HUB ? SDL_SCANCODE_SPACE :      /* the Display tile: Fit the picture */
                b == SDL_CONTROLLER_BUTTON_Y && rrhk.menu == RRHK_MENU_HUB ? SDL_SCANCODE_F13 :        /* the Display tile: Frame (D68) */
                b == SDL_CONTROLLER_BUTTON_X && rrhk.menu == RRHK_MENU_SAVES ? SDL_SCANCODE_S :
                b == SDL_CONTROLLER_BUTTON_Y && rrhk.menu == RRHK_MENU_SAVES ? SDL_SCANCODE_DELETE : SDL_SCANCODE_UNKNOWN;
            if (key == SDL_SCANCODE_UNKNOWN) continue;
            if (rrhk.menu == RRHK_MENU_HUB) rrhk_hub_key(key);
            else if (rrhk.menu == RRHK_MENU_SAVES) rrhk_saves_key(key);
            else if (rrhk.menu == RRHK_MENU_GIVE) rrhk_give_key(key);
            else if (rrhk.menu == RRHK_MENU_FIT) { if (rrhk_fit_key(key) && !ours) settings_switch(run); }     /* held: once */
            else if (rrhk_quit_key(key)) run->running = false;
            continue;
        }
        /* One rule for the pages whose Left and Right change a value (graphics, wheel): reached by turning the ring, the page opens
         * on its title, no row (Arthur, 4 December 2026: the next Left/Right changed the first row's value, and a player turning
         * the ring with Left/Right was stuck there). On the title, Left/Right (and Tab, LB/RB, the D-pad) keep turning the ring;
         * Down, Enter or A go to the first row, where Left/Right change values and Tab, LB/RB turn, as the page's hints say;
         * Up keeps wrapping to the last row. Esc and B close as on a row. */
        if (rrhk.on_title && !rrhk.capturing && (rrhk.menu == RRHK_MENU_GRAPHICS ||
                                                 (rrhk.menu == RRHK_MENU_WHEEL && rrhk_wheel_offered() && !rrhk_wheel_learning()))) {
            const int step = rrhk_pages_step(&event);
            if (step) { rrhk_turn_page(step); continue; }
            const int button = event.type == SDL_CONTROLLERBUTTONDOWN ? event.cbutton.button : -1;
            if (key == SDL_SCANCODE_DOWN || key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER ||
                button == SDL_CONTROLLER_BUTTON_DPAD_DOWN || button == SDL_CONTROLLER_BUTTON_A) { rrhk.on_title = false; continue; }
            if (key == SDL_SCANCODE_UP || button == SDL_CONTROLLER_BUTTON_DPAD_UP) continue;
        }
        /* The graphics and the wheel pages are pages of the ring too (Arthur, 3 December 2026), but their Left and Right change a
         * value: Tab / Shift+Tab and LB / RB turn them. */
        if ((rrhk.menu == RRHK_MENU_GRAPHICS || (rrhk.menu == RRHK_MENU_WHEEL && rrhk_wheel_offered() && !rrhk_wheel_learning())) &&
            !rrhk.capturing) {
            const int step = rrhk_pages_step_shoulders(&event);
            if (step) { rrhk_turn_page(step); continue; }
        }
        /* The graphics page with a gamepad: the D-pad chooses and changes, A changes or restores, B closes. */
        if (rrhk.menu == RRHK_MENU_GRAPHICS && event.type == SDL_CONTROLLERBUTTONDOWN && key == SDL_SCANCODE_UNKNOWN) {
            int b = event.cbutton.button;
            if (b == SDL_CONTROLLER_BUTTON_B) { rrhk_close_menu(); continue; }
            key = b == SDL_CONTROLLER_BUTTON_DPAD_UP ? SDL_SCANCODE_UP : b == SDL_CONTROLLER_BUTTON_DPAD_DOWN ? SDL_SCANCODE_DOWN :
                b == SDL_CONTROLLER_BUTTON_DPAD_LEFT ? SDL_SCANCODE_LEFT : b == SDL_CONTROLLER_BUTTON_DPAD_RIGHT ? SDL_SCANCODE_RIGHT :
                b == SDL_CONTROLLER_BUTTON_A ? SDL_SCANCODE_RETURN : SDL_SCANCODE_UNKNOWN;
            if (key != SDL_SCANCODE_UNKNOWN) { graphics_key(run, key); continue; }
        }
        /* The « Wheel and pedals » page with a gamepad (or the wheel's own hat and buttons). */
        if (rrhk.menu == RRHK_MENU_WHEEL && event.type == SDL_CONTROLLERBUTTONDOWN && key == SDL_SCANCODE_UNKNOWN) {
            int b = event.cbutton.button;
            if (b == SDL_CONTROLLER_BUTTON_B) { rrhk_close_menu(); continue; }
            key = b == SDL_CONTROLLER_BUTTON_DPAD_UP ? SDL_SCANCODE_UP : b == SDL_CONTROLLER_BUTTON_DPAD_DOWN ? SDL_SCANCODE_DOWN :
                b == SDL_CONTROLLER_BUTTON_DPAD_LEFT ? SDL_SCANCODE_LEFT : b == SDL_CONTROLLER_BUTTON_DPAD_RIGHT ? SDL_SCANCODE_RIGHT :
                b == SDL_CONTROLLER_BUTTON_A ? SDL_SCANCODE_RETURN : SDL_SCANCODE_UNKNOWN;
            if (key != SDL_SCANCODE_UNKNOWN) { rrhk_wheel_key(key); continue; }
        }
        /* A gamepad button or combination bound to Change disc, in play (not in a multiplayer session: the disc is everyone's). */
        const bool pad_press = !ours && key == SDL_SCANCODE_UNKNOWN && (event.type == SDL_CONTROLLERBUTTONDOWN || event.type == HOST_ACTION_EVENT);
        if (pad_press && media_pressed(&event, key)) {
            if (rrhk_session_on) rrhk_notice(rr_tr("Set by the host in multiplayer"), 1800); else change_disc();
            continue;
        }
        /* A gamepad button or combination bound to Pause/Menu opens or closes the Pause menu (a key does after the binding capture below). */
        if (pad_press && !tiles_open() && pause_pressed(&event, key)) { toggle_pause(); continue; }
        if (key == SDL_SCANCODE_UNKNOWN) continue;
        /* Space on the F2 tiles is theirs (the Display tile opens Fit the picture), never a control's or a machine's key */
        if (rrhk.menu == RRHK_MENU_HUB && key == SDL_SCANCODE_SPACE) { rrhk_hub_key(key); continue; }
        if (rrhk.menu == RRHK_MENU_CONTROLS && rrhk.capturing) {
            if (key == SDL_SCANCODE_ESCAPE) rrhk.capturing = 0;
            else if (!rrhk.gamepad_page && key > SDL_SCANCODE_UNKNOWN && key < SDL_NUM_SCANCODES &&
                     !(key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12)) {
                rrhk_assign(rrhk.player, rrhk_action_row(), false, key); rrhk.capturing = 0;
                rrhk_hotkey_give(key);          /* review M11: a key the player gave a hotkey alone becomes the control's, said */
            }
            continue;
        }
        /* Multiplayer: a key that would change the run on this PC alone is refused with one notice, before every other branch
         * (the kit's and the machine's key_event): F8/F9, the Max speed key, Change disc, the shortcut of an option
         * row the host sets, a key of a machine page that changes the run (DIP switches). Menus, bindings, filters, sound,
         * language and Quit stay this player's own. */
        const RrhkPage *page = rrhk.menu == RRHK_MENU_PAGE ? rrhk_machine_page(rrhk_page_at) : NULL;
        /* 16 December 2026: a row of the table on keys the player chose acts as its own key below (F8 Quick save...); the key it was
         * moved from is no longer its. In play; Options' keys in the menus too, which they close. Frame keeps its own test. */
        const Uint16 key_mod = event.type == SDL_KEYDOWN ? event.key.keysym.mod : 0;
        if (event.type == SDL_KEYDOWN) event_mod = key_mod;
        int hot = from_row || event.type != SDL_KEYDOWN ? -1 : rrhk_hotkey_row(key, key_mod);
        /* a press Quit, Restart or Screenshot took from a row (Screenshot on Shift+F8): theirs alone, the raw key nowhere below */
        if (!from_row && event.type == SDL_KEYDOWN && rrhk_hotkey_taken(key, key_mod)) continue;
        if (hot >= 0 && !row_acts(hot, key)) hot = -1;
        /* in a menu (review M2): keys that are no menu's (a chord, a function key) act there too, and the old ones give way the same;
         * Options as well, never on a key a menu reads alone (third review M2: S saves in the Saves menu) */
        const bool menu_ok = !rrhk.menu || (hot >= 0 && (rrhk_hotkey_chord(hot) || (key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12)));
        /* the default keys of a row moved away, which the press completes more fully than any row's keys: nobody's now (review M5: Shift+F3,
         * Ctrl+F4 too) */
        int old_count = 0;
        const int old = from_row || event.type != SDL_KEYDOWN || (rrhk.menu && !(key >= SDL_SCANCODE_F1 && key <= SDL_SCANCODE_F12)) ? -1 :
                        rrhk_hotkey_old_row(key, key_mod, &old_count);
        if (old >= 0 && old_count > (hot >= 0 ? rrhk_hotkey_count(hot, key, key_mod) : 0)) {
            if (m->key_event) m->key_event(&rrhk, key, &run->running);      /* a machine key, or nothing */
            continue;
        }
        if (hot == RRHK_COMBO_SWAP) { rrhk_swap_press(); continue; }      /* the machine's own, at its default keys too: no key of the kit's below stands for it */
        if (hot >= 0 && menu_ok && rrhk_hotkey_moved(hot) && hot != RRHK_COMBO_FRAME &&
            hot != RRHK_COMBO_FAST && hot != RRHK_COMBO_REWIND && hot != RRHK_COMBO_MAX)
            key = (SDL_Scancode)rrhk_hotkey_key(hot);        /* the speed rows go through kit_of */
        if (rrhk_session_on) {
            /* F8 / F9 go on to the request below: in a session the host's are for everyone (rrhk_session_state). */
            const bool refused =
                ((from_row ? key == SDL_SCANCODE_GRAVE : kit_of(key, event.key.keysym.mod) == RRHK_KIT_MAX) &&
                 (from_row || (sound_keys_open() && !rrhk_options_component(key, -1)))) ||
                (media_pressed(&event, key) && !rrhk_options_component(key, -1)) ||
                (rrhk_option_key_run(key) && (rrhk_session_guest() || key == SDL_SCANCODE_GRAVE)) ||
                (rrhk_session_guest() && rrhk.menu == RRHK_MENU_PAGE && page && page->run_changing && key != SDL_SCANCODE_ESCAPE &&
                 key != SDL_SCANCODE_F2 && key != SDL_SCANCODE_F1 && key != SDL_SCANCODE_UP && key != SDL_SCANCODE_DOWN &&
                 key != SDL_SCANCODE_PAGEUP && key != SDL_SCANCODE_PAGEDOWN);
            if (refused) {
                rrhk_notice(rr_tr("Set by the host in multiplayer"), 1800);
                continue;
            }
            /* The host: a key that changes the run relaunches the match for everyone (ABI 9), so it asks first (No drops the
             * key, Yes gives it back once); a machine page that changes the run asks once while it is open. The pace (` Max
             * speed) stays refused above. */
            const bool relaunches =
                (rrhk_option_key_run(key) && key != SDL_SCANCODE_GRAVE) ||
                (rrhk.menu == RRHK_MENU_PAGE && page && page->run_changing && key != SDL_SCANCODE_ESCAPE &&
                 key != SDL_SCANCODE_F2 && key != SDL_SCANCODE_F1 && key != SDL_SCANCODE_UP && key != SDL_SCANCODE_DOWN &&
                 key != SDL_SCANCODE_PAGEUP && key != SDL_SCANCODE_PAGEDOWN);
            if (relaunches && !rrhk_session_guest() && rrhk_relaunch_ask(key)) continue;
        }
        /* third review B1: a moved Fast forward, Rewind, Max speed or Frame is its row alone, never its raw key in the branches below too
         * (Fast forward on Shift+F8 saved as well; Max speed on F9 or Ctrl+M never toggled; Frame on Ctrl+F3 walked the looks). The two held
         * ones were begun by speed_event. */
        if (hot >= 0 && menu_ok && rrhk_hotkey_moved(hot) &&
            (hot == RRHK_COMBO_FAST || hot == RRHK_COMBO_REWIND || hot == RRHK_COMBO_MAX || hot == RRHK_COMBO_FRAME)) {
            if (hot == RRHK_COMBO_MAX && sound_keys_open() && !rrhk_options_component(key, -1)) toggle_max_speed();
            else if (hot == RRHK_COMBO_FRAME) rrhk_fit_frame_press();
            continue;
        }
        if (key == SDL_SCANCODE_F1 && (event.key.keysym.mod & KMOD_SHIFT)) {
            /* Shift+F1 restarts at once, without a confirmation; in multiplayer the host restarts everyone at the same frame. */
            if (rrhk_session_on) rrhk_session_restart();
            else { m->reset(); rrhk_audio_pause_output(run); rrhk_rewind_forget(); }
        } else if (!ours && pause_pressed(&event, key) && !rrhk_options_component(key, -1)) {
            rrhk.menu = rrhk.menu == RRHK_MENU_PAUSE ? 0 : RRHK_MENU_PAUSE; rrhk.parent_menu = 0; rrhk.capturing = 0;
        } else if (media_pressed(&event, key) && !rrhk_options_component(key, -1)) {
            change_disc();
        } else if (key == SDL_SCANCODE_ESCAPE) {
            /* 1.7.4: Esc in play asks "Quit?" in the kit's own menu; Esc closes a menu, the question included. A hidden-window
             * test run has nobody to answer: it stops as before. */
            if (rrhk.menu) rrhk_close_menu();
            else if (run->test_frames) run->running = false;
            else rrhk_quit_ask();
        }
        /* F1 opens help. */
        else if (key == SDL_SCANCODE_F1) rrhk_toggle_menu(RRHK_MENU_HELP);
        else if (key == SDL_SCANCODE_F2) rrhk_toggle_settings();
        else if (key == SDL_SCANCODE_F12 && !from_row && event.type == SDL_KEYDOWN && !(event.key.keysym.mod & KMOD_CTRL) && rrhk_fkeys_guest()) rrhk_toggle_settings();    /* R26: F12 also opens the menu */
        else if (key == SDL_SCANCODE_F12 && rrhk_hints_kept()) {
            char named[96];
            rr_feedback_toggle(); rrhk_notice(rrhk_ctrl_keys(rr_feedback_label(), named, sizeof named), 1800);
        }
        else if (key == SDL_SCANCODE_F3) {
            const bool back = hot == RRHK_COMBO_BACK;       /* Shift+F3, or the keys the player gave Previous look */
            if (!(back ? rrhk_previous_look(run) : rrhk_next_look(run))) { run->running = false; break; }
        } else if (key == RRHK_KEY_RUMBLE && from_row) {
            rrhk_toggle_rumble();
        } else if (key == RRHK_KEY_PAD_LIGHT && from_row) {
            rrhk_pad_light_cycle();
        } else if (key == RRHK_KEY_PROFILE && from_row) {
            settings_switch(run);
        } else if (key == RRHK_KEY_RESUME && from_row) {
            rrhk_toggle_resume();
        } else if (key == RRHK_KEY_WIDESCREEN && from_row) {
            rrhk_widescreen_toggle();
        } else if ((key == RRHK_KEY_CRT_STYLE || key == RRHK_KEY_LCD_STYLE) && from_row) {
            rrhk_look_style_next(key == RRHK_KEY_LCD_STYLE, 1);
        } else if (key == RRHK_KEY_CRT_CURVED && from_row) {
            if (!rrhk_curve_toggle(run)) { run->running = false; break; }
        } else if (key == RRHK_KEY_TV_SHAPE && from_row) {
            rrhk_tv_shape_next();
        } else if (key == RRHK_KEY_CRT_MASK && from_row) {
            rrhk_crt_mask_next(1);
        } else if (key == RRHK_KEY_TOUCH_STICK && from_row) {
            rrhk_touch_ways_next();
        } else if (key == RRHK_KEY_FIT && from_row) {
            rrhk_fit_open();          /* D65: its bar over the game; Esc, B come back to the row */
        } else if (key == RRHK_KEY_SCREEN_RATE && from_row) {
            rrhk_refresh_cycle();     /* D54: applied by the loop (refresh_follow) at the next iteration */
        } else if (key == RRHK_KEY_SYNC && from_row) {
            rrhk_sync_next();         /* 1.7.7 (D30): the outcome is named once the refresh is measured */
        } else if (key == RRHK_KEY_TURN_BADGE && from_row) {
            rrhk_toggle_turn_badge();
        } else if (key == RRHK_KEY_REWIND && from_row) {
            rrhk_rewind_cycle();                 /* D53 */
        } else if (key == RRHK_KEY_START_HELP && from_row) {
            rrhk_toggle_start_help();
        } else if (!from_row && rrhk_frame_key(key, event.key.keysym.mod)) {
            rrhk_fit_frame_press();     /* D68: Ctrl+F4 (Ctrl+Shift+F4 where Ctrl+F4 is a computer's F4), « Frame on this screen » at once */
        } else if (key == SDL_SCANCODE_F4 && (from_row || !(event.key.keysym.mod & KMOD_ALT))) {
            rrhk_cycle_display();       /* never Alt+F4: that closes the window (SDL queues the close first), nothing else */
        } else if (m->key_event && m->key_event(&rrhk, key, &run->running)) {
            /* a machine key (Neo Geo F5, F11) */
        } else if (key == SDL_SCANCODE_F6) {
            rrhk_toggle_autofire();
        }
        else if (key == SDL_SCANCODE_F7) {
            rrhk.language = rr_language_next(rrhk.language); rr_language_set(rrhk.language);
            rrhk_notice(rr_language_name(rrhk.language), 2200);
            if (rrhk_base_write_ready())      /* base-only (D36): the converter keeps every console folder's language */
                rr_ini_set(L"Interface", L"language", rr_language_wide(rrhk.language), rrhk_base_file());
        } else if (key == SDL_SCANCODE_F8 || key == SDL_SCANCODE_F9) {
            run->pending_state = key == SDL_SCANCODE_F9 ? 2 : 1;
        } else if ((from_row ? key == SDL_SCANCODE_M || key == SDL_SCANCODE_GRAVE :
                    (rrhk_kit_press(key, event.key.keysym.mod) == RRHK_KIT_MUTE || kit_of(key, event.key.keysym.mod) == RRHK_KIT_MAX)) &&
                   (from_row || (sound_keys_open() && !rrhk_options_component(key, -1)))) {
            if (from_row ? key == SDL_SCANCODE_M : rrhk_kit_press(key, event.key.keysym.mod) == RRHK_KIT_MUTE) toggle_mute(); else toggle_max_speed();
        } else if (rrhk.menu == RRHK_MENU_HELP) {      /* D66: rows, sections, screens */
            if (key == SDL_SCANCODE_UP || key == SDL_SCANCODE_DOWN) rrhk_help_scroll(key == SDL_SCANCODE_DOWN ? 1 : -1);
            else if (key == SDL_SCANCODE_PAGEUP || key == SDL_SCANCODE_PAGEDOWN) rrhk_help_screen(key == SDL_SCANCODE_PAGEDOWN ? 1 : -1);
            else if (key == SDL_SCANCODE_HOME) rrhk_help_top();
            else if (key == SDL_SCANCODE_END) rrhk_help_scroll(1000);
        } else if (rrhk.menu == RRHK_MENU_GRAPHICS) {
            graphics_key(run, key);
        } else if (rrhk.menu == RRHK_MENU_HUB) {
            rrhk_hub_key(key);
        } else if (rrhk.menu == RRHK_MENU_GIVE) {
            rrhk_give_key(key);
        } else if (rrhk.menu == RRHK_MENU_SAVES) {
            rrhk_saves_key(key);
        } else if (rrhk.menu == RRHK_MENU_FIT) {
            if (rrhk_fit_key(key) && !ours) settings_switch(run);     /* D65: the bar's « Settings » row is F2's */
        } else if (rrhk.menu == RRHK_MENU_WHEEL) {
            rrhk_wheel_key(key);
        } else if (rrhk.menu == RRHK_MENU_QUIT) {
            if (rrhk_quit_key(key)) run->running = false;
        } else if (rrhk.menu == RRHK_MENU_PAGE) {
            if (page && page->key) page->key(&rrhk, key);
        } else if (rrhk.menu == RRHK_MENU_CONTROLS) {
            bool enter = key == SDL_SCANCODE_RETURN || key == SDL_SCANCODE_KP_ENTER;
            if (key == SDL_SCANCODE_UP) rrhk.row = (rrhk.row + rrhk_page_rows() - 1) % rrhk_page_rows();
            else if (key == SDL_SCANCODE_DOWN) rrhk.row = (rrhk.row + 1) % rrhk_page_rows();
            else if (rrhk_restore_row()) {
                if (enter) { rrhk_restore_page(); rrhk_pad_keys_restore(rrhk.player); }
            } else if (rrhk_pad_row_at(rrhk.row)) {
                /* 1.7.5: a machine row (RrhkMachine.pad_rows): Enter the next value, - the previous one */
                const RrhkPadRow *own = rrhk_pad_row_at(rrhk.row);
                const int step = enter ? 1 : (key == SDL_SCANCODE_MINUS || key == SDL_SCANCODE_KP_MINUS) ? -1 : 0;
                if (step && own->get && own->set) own->set(((own->get() + step) % own->count + own->count) % own->count);
            } else if (rrhk_device_row()) {
                /* Divergence 10 (decided 28 October 2026): which pad this player uses. */
                if (enter) rrhk_pad_next(rrhk.player);
                else if (key == SDL_SCANCODE_DELETE || key == SDL_SCANCODE_BACKSPACE) rrhk_pad_automatic(rrhk.player);
            } else if (rrhk_deadzone_row()) {
                /* A machine with analog sticks: this player's dead zone. */
                if (enter) rrhk_deadzone_step(rrhk.player, false);
                else if (key == SDL_SCANCODE_DELETE || key == SDL_SCANCODE_BACKSPACE) rrhk_deadzone_step(rrhk.player, true);
            } else if (rrhk_action_row() >= m->action_count) {
                /* the combinations (a pad's are held in play, a keyboard's act at the press) */
                const int combo = rrhk_combo_at(rrhk_action_row() - m->action_count);
                if (enter) rrhk_combo_start(combo, rrhk.gamepad_page != 0);
                else if (key == SDL_SCANCODE_DELETE || key == SDL_SCANCODE_BACKSPACE) rrhk_combo_clear(combo, rrhk.gamepad_page != 0);
                else if (key == SDL_SCANCODE_HOME) rrhk_combo_default(combo, rrhk.gamepad_page != 0);    /* this row alone (16 December 2026) */
            } else if (key == SDL_SCANCODE_DELETE || key == SDL_SCANCODE_BACKSPACE) rrhk_clear_binding();   /* 1.7.6: every machine */
            else if (key == SDL_SCANCODE_K && m->guest_keys) rrhk_pad_key_open();     /* D48 */
            else if (enter && rrhk.gamepad_page && rrhk_action_combines(rrhk_action_row())) rrhk_action_combo_start(rrhk_action_row());     /* D44 */
            else if (enter) rrhk.capturing = 1;
        }
    }
    rrhk_fit_tick(repeat_clock());       /* the bar's direct controls on the pad (15 December 2026) */
    /* D65: a size set on the bar is written once: the direction let go, the bar left, the game closed */
    if ((!rrhk_fit_held() || !run->running) && !rrhk_fit_save()) {
        snprintf(rrhk.status, sizeof rrhk.status, "%s", rr_tr("Config unavailable"));
        rrhk.status_until = SDL_GetTicks64() + 2200;
    }
    rrhk_window_fit_tick(run->win);      /* D63: the window takes the picture's shape once a resize is over */
}
