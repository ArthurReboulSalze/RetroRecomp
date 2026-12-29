/* A direction held in the menus, by a key, a gamepad's D-pad and its left stick, on the kit's real loop and a made-up clock and screen
 * (tools/hostkit_menu_held_selftest.py; the made-up PC is tools/hostkit_made_up_pc.h: no adapter, no ROM).
 *
 *   held    each page, each direction, three seconds: the three move the same number of times, at the pace of the converter's
 *           front-end (350 ms, then 100 ms, then 50 ms after the eighth; 100 ms all along for a value), on a fast screen as on a slow one. The key has the system's own repeats on top, as SDL marks them, or comes as a
 *           keyboard that repeats by letting go and pressing again, 30 times a second or 300 from the first instant (a Cooler Master
 *           MasterKeys L, counted on 28 December 2026): none moves anything more, nor turns the menu's loop more often, and nothing moves
 *           once the key is let go. With a picture that takes 25 or 33 ms to draw, the 300 pairs too; not the 30 (HOST_KIT.md says why).
 *   others  Enter, Tab, Escape and F2 held in a menu, an arrow in a pause: one press, whatever the keyboard. The machine gets, once the
 *           menu is closed, every press as it came, a machine that looks at the keys in the middle of its frame too.
 *   taps    a hand's quick presses stay as many, on both keyboards, on every screen.
 *   hand    a hand's presses at the times they are made, whatever the kit does meanwhile: a press that takes long to handle loses none.
 *   noise   a stick that shakes at rest, or held, by hundreds of reports a second: the menu's loop turns no more often.
 *   play    a key and a pad's button pressed together are in the same frame, the first that starts after them; a keyboard's pairs reach
 *           the game as they come.
 * No visible window, no sound. Original RetroRecomp code: MIT. */
#include "../hostkit_made_up_pc.h"

int SDL_SendKeyboardKey(Uint8 state, SDL_Scancode scancode);      /* SDL's own entry for the system's keys: it marks the repeats, and keeps the keys' state */

enum { KEY, PAIRS, FAST, PAD, STICK, INPUTS };
static const char *const input_name[INPUTS] = {"key", "key in pairs", "key in 300 pairs a second", "D-pad", "stick"};
enum { LEFT, RIGHT, UP, DOWN, DIRS };
static const char *const way_name[DIRS] = {"Left", "Right", "Up", "Down"};
static const SDL_Scancode way_key[DIRS] = {SDL_SCANCODE_LEFT, SDL_SCANCODE_RIGHT, SDL_SCANCODE_UP, SDL_SCANCODE_DOWN};
static const int way_button[DIRS] = {SDL_CONTROLLER_BUTTON_DPAD_LEFT, SDL_CONTROLLER_BUTTON_DPAD_RIGHT, SDL_CONTROLLER_BUTTON_DPAD_UP, SDL_CONTROLLER_BUTTON_DPAD_DOWN};
enum { TILES, CONTROLS, OPTIONS, PICTURE, HELP, FIT, QUIT, PAGES };
static const char *const page_name[PAGES] = {"F2 tiles", "Controls", "Options", "Graphics", "Help", "Fit the picture", "Quit?"};
static const struct { int hz, screen, mode; unsigned drawing_us; } screens[] = {{144, 1, RRHK_SYNC_FREE, 2500}, {50, 0, RRHK_SYNC_LOCKED, 2500},
                                                                                 {60, 1, RRHK_SYNC_LOCKED, 10000},      /* pictures slow to draw, and very slow */
                                                                                 {60, 1, RRHK_SYNC_FREE, 25000}, {60, 1, RRHK_SYNC_LOCKED, 33000}};
#define VERY_SLOW (drawing_us > 12000)
#define SCREENS (int)(sizeof screens / sizeof screens[0])

/* ---- the hands: each acts whenever SDL looks ---- */
#define HOLD_US 3000000u
#define SYSTEM_DELAY_US 500000u         /* Windows' own repeats: 30 a second after half a second */
#define SYSTEM_EVERY_US 33000u
#define PAIR_US 8000u                   /* a keyboard's report later, the key is down again */
static unsigned fast_every_us = 3300;   /* close_scene: 280 to 330 pairs a second */
#define FAST_UP_US 1700u
static SDL_Joystick *stick;
static int input, way;
static SDL_Scancode other;              /* the key held, 0: the direction's */
static SDL_Scancode hand_key(void) { return other ? other : way_key[way]; }
static bool held, system_up, noisy;
static Uint64 began, next_system, noise_at;
static unsigned noise;
static void hold(bool down) {
    held = down; began = clock_us; next_system = began + (input == FAST ? FAST_UP_US : SYSTEM_DELAY_US); system_up = false;
    if (input == PAD) SDL_JoystickSetVirtualButton(stick, way_button[way], down);
    else if (input == STICK) SDL_JoystickSetVirtualAxis(stick, way < UP ? SDL_CONTROLLER_AXIS_LEFTX : SDL_CONTROLLER_AXIS_LEFTY, !down ? 0 : way == LEFT || way == UP ? -30000 : 30000);
    else SDL_SendKeyboardKey(down ? SDL_PRESSED : SDL_RELEASED, hand_key());
}
/* A hand that keeps its own time: what it did while the kit was busy is found, in order, the next time SDL looks. */
static struct { bool on, down, up; int left; unsigned hold, rest; Uint64 next, pair; } finger;     /* hold, rest: 0 at random */
static unsigned seed = 1, handling_us;      /* what the machine's next press takes to handle */
static unsigned dice(unsigned below) { seed = seed * 1103515245u + 12345u; return (seed >> 16) % below; }
static void finger_pairs(Uint64 until) {
    while (input == FAST && finger.down && finger.pair < until) {
        finger.up = !finger.up;
        SDL_SendKeyboardKey(finger.up ? SDL_RELEASED : SDL_PRESSED, hand_key());
        finger.pair += finger.up ? FAST_UP_US : fast_every_us - FAST_UP_US;
    }
}
static void finger_moves(void) {
    while (finger.on && clock_us >= finger.next) {
        const Uint64 at = finger.next;
        finger_pairs(at);
        finger.down = !finger.down;
        SDL_SendKeyboardKey(finger.down ? SDL_PRESSED : SDL_RELEASED, hand_key());
        if (finger.down) { finger.next = at + (finger.hold ? finger.hold : 25000 + dice(60000)); finger.pair = at + FAST_UP_US; finger.up = false; }
        else { finger.next = at + (finger.rest ? finger.rest : 27000 + dice(60000)); if (--finger.left == 0) finger.on = false; }
    }
    if (finger.on) finger_pairs(clock_us);
}
static void hands(void) {
    finger_moves();
    if (held && input == KEY) while (clock_us >= next_system) { SDL_SendKeyboardKey(SDL_PRESSED, hand_key()); next_system += SYSTEM_EVERY_US; }
    if (held && (input == PAIRS || input == FAST)) while (clock_us >= next_system) {
        system_up = !system_up;
        SDL_SendKeyboardKey(system_up ? SDL_RELEASED : SDL_PRESSED, hand_key());
        if (input == FAST) next_system += system_up ? FAST_UP_US : fast_every_us - FAST_UP_US;
        else next_system += system_up ? PAIR_US : SYSTEM_EVERY_US - PAIR_US;
    }
    if (noisy && clock_us >= noise_at) {        /* a report every millisecond, each a little elsewhere */
        noise_at = clock_us + 1000; ++noise;
        SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTX, (Sint16)(300 + noise * 37 % 900));
        SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTY, (Sint16)((held ? 15900 : -200) + noise * 53 % 400));      /* held: around the push that counts */
        SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_RIGHTX, (Sint16)(noise * 31 % 900));
    }
}

/* ---- what the menu shows, in numbers ---- */
typedef struct { int at[10]; } Shown;
static Shown shown_now(void) {
    Shown s; RrhkUi *ui = rrhk_ui();
    int height = 0, first = 0, room = 0;
    memset(&s, 0, sizeof s);
    if (ui->menu == RRHK_MENU_HELP && !other) rrhk_help_layout(&height, &first, &room);
    s.at[0] = ui->menu; s.at[1] = rrhk_hub_selected(); s.at[2] = rrhk_option_selected(); s.at[3] = ui->row; s.at[4] = ui->gamepad_page; s.at[5] = ui->gfx_row;
    s.at[6] = first; s.at[7] = ui->fit_w[0]; s.at[8] = ui->fit_h[0]; s.at[9] = ui->filter * 100 + ui->crt_style;
    return s;
}
static Shown last;
static int moves;
static Uint64 first_repeat, moved_at[128];
static void watch(void) {
    const Shown s = shown_now();
    if (!memcmp(&s, &last, sizeof s)) return;
    last = s;
    if (moves < 128) moved_at[moves] = clock_us;
    if (++moves == 2) first_repeat = clock_us - began;
}
static void open_page(int page) {
    RrhkUi *ui = rrhk_ui();
    ui->menu = 0; ui->parent_menu = 0; ui->capturing = 0; ui->row = 0; ui->gamepad_page = 0; ui->player = 0; ui->on_title = false; ui->gfx_row = 0;
    if (page == HELP) { rrhk_toggle_menu(RRHK_MENU_HELP); return; }
    if (page == QUIT) { rrhk_quit_ask(); return; }
    rrhk_toggle_settings();
    if (page == CONTROLS) ui->menu = RRHK_MENU_CONTROLS;
    else if (page == OPTIONS) { ui->menu = RRHK_MENU_OPTIONS; rrhk_option_select(0); }
    else if (page == PICTURE) ui->menu = RRHK_MENU_GRAPHICS;
    else if (page == FIT) rrhk_fit_open();
}

/* ---- the scenes, one after the other, each started from play ---- */
enum { S_HELD, S_OTHERS, S_TAPS, S_HAND, S_CLOSE, S_NOISE, S_PLAY, S_PLAY_PAIRS, S_END };
static int scene, step, screen_at, page, count[INPUTS], after[INPUTS];
static unsigned turns[INPUTS];
static double wait_ms[INPUTS], worst_gap[INPUTS], late_gap[INPUTS];     /* between two repeats: the longest, and the longest after the ninth */
static Uint64 due, pressed;
static unsigned loops, loops_from, quiet_loops, frames, key_events;
static bool play_key, play_pad, given, with_pad;
static int together, answers;
static void rest(Uint64 us) { due = clock_us + us; }
static void judge(void) {
    char what[160];
    const bool still = count[KEY] <= 1;
    const double slow = VERY_SLOW ? drawing_us / 1000.0 : 0;       /* a repeat waits for the picture being drawn */
    printf("%3d Hz %-16s %-5s:", screens[screen_at].hz, page_name[page], way_name[way]);
    for (int i = 0; i < INPUTS; ++i) printf(" %s %d (first repeat %.0f ms, %u loops)%s", input_name[i], count[i], wait_ms[i], turns[i], i + 1 < INPUTS ? "," : "\n");
    for (int i = 1; i < INPUTS; ++i) {
        if (i == PAIRS && VERY_SLOW) continue;
        snprintf(what, sizeof what, "%s, %s: %s moves as the key does (%d, %d)", page_name[page], way_name[way], input_name[i], count[i], count[KEY]);
        check(SDL_abs(count[i] - count[KEY]) <= 1, what);
        snprintf(what, sizeof what, "%s, %s: %s turns the menu's loop no more often (%u, %u)", page_name[page], way_name[way], input_name[i], turns[i], turns[KEY]);
        check(turns[i] <= turns[KEY] + 3, what);
    }
    for (int i = 0; i < INPUTS; ++i) {
        /* a keyboard that repeats by pairs is let go once it stays up: one step may still come */
        snprintf(what, sizeof what, "%s, %s: nothing moves once the %s is let go (%d)", page_name[page], way_name[way], input_name[i], after[i]);
        check(after[i] <= (i == PAIRS || i == FAST), what);
    }
    /* a page that does not end before the hold does. A line: one move, eight from 350 to 1,050 ms, then 39 to 3,000. A value: one, one, 26. */
    if ((page == OPTIONS && way >= UP) || page == PICTURE || (page == FIT && way < UP)) {
        const int due_moves = way < UP ? 28 : 48;
        snprintf(what, sizeof what, "%s, %s: the front-end's pace on every screen (%d, %d)", page_name[page], way_name[way], count[KEY], due_moves);
        check(SDL_abs(count[KEY] - due_moves) <= 1, what);
        for (int i = 0; i < INPUTS; ++i) if (i != PAIRS || !VERY_SLOW) {
            check(wait_ms[i] >= 349.0 - slow && wait_ms[i] <= 368.0 + 2 * slow, "the first repeat comes after its delay");
            check(worst_gap[i] <= 118.0 + slow && late_gap[i] <= (way < UP ? 118.0 : 68.0) + slow, "and the others one by one, none late");
        }
    }
    if (page == QUIT) check(still, "an answer to « Quit? » never repeats");
}
static void held_scene(void) {
    if (step == 0) { open_page(page); rest(300000 + (Uint64)(page * 911 + way * 3571 + input * 1777) % 16000); step = 1; }
    else if (step == 1) { last = shown_now(); moves = 0; first_repeat = 0; loops_from = loops; hold(true); rest(HOLD_US); step = 2; }
    else if (step == 2) { hold(false); count[input] = moves; turns[input] = loops - loops_from; rest(700000); step = 3; }      /* longer than the delay of a repeat */
    else {
        after[input] = moves - count[input];
        worst_gap[input] = late_gap[input] = 0;
        for (int i = 2; i < count[input] && i < 128; ++i) {
            const double gap = (double)(moved_at[i] - moved_at[i - 1]) / 1000.0;
            if (gap > worst_gap[input]) worst_gap[input] = gap;
            if (i > 9 && gap > late_gap[input]) late_gap[input] = gap;
        } wait_ms[input] = moves > 1 ? (double)first_repeat / 1000.0 : 0;
        RrhkUi *ui = rrhk_ui();
        ui->menu = 0; ui->parent_menu = 0;
        if (ui->fit_w[0] != 100 || ui->fit_h[0] != 100) rrhk_fit_set(100, 100);
        rest(200000); step = 0;
        if (++input < INPUTS) return;
        input = 0; judge();
        if (++way < DIRS) return;
        way = 0;
        if (++page < PAGES) return;
        page = 0; ++scene;
    }
}
/* Keys that are no direction, three seconds each: what they do once, they do once on every keyboard. */
static const struct { int page; SDL_Scancode key; const char *name; bool mid_frame; } others[] = {{PICTURE, SDL_SCANCODE_RETURN, "Enter, Graphics"}, {OPTIONS, SDL_SCANCODE_TAB, "Tab, Options"},
    {OPTIONS, SDL_SCANCODE_ESCAPE, "Escape, Options"}, {TILES, SDL_SCANCODE_F2, "F2, tiles"}, {PAGES, SDL_SCANCODE_DOWN, "Down, a pause"},
    {PAGES + 1, SDL_SCANCODE_F2, "F2, the game"},
    {OPTIONS, SDL_SCANCODE_ESCAPE, "Escape, read mid-frame", true}, {TILES, SDL_SCANCODE_F2, "F2, read mid-frame", true}};      /* the last ones: not on a very slow screen */
#define OTHERS (int)(sizeof others / sizeof others[0])
static unsigned seen[INPUTS];
static bool mid_frame;                  /* the machine looks at the keys itself, each millisecond of its frame (Game Boy, Master System, Game Gear) */
static void others_scene(void) {
    static int at;
    char what[160];
    RrhkUi *ui = rrhk_ui();
    /* 30 pairs a second need readings closer than half a finger's pause: not a very slow picture, nor the game once the menu is closed */
    if (input == PAIRS && (VERY_SLOW || others[at].key == SDL_SCANCODE_ESCAPE || others[at].key == SDL_SCANCODE_F2)) ++input;
    if (step == 0) {
        other = others[at].key; mid_frame = others[at].mid_frame;
        if (others[at].page == PAGES) ui->paused = true; else if (others[at].page < PAGES) open_page(others[at].page);
        rest(300000); step = 1;
    } else if (step == 1) { last = shown_now(); moves = 0; key_events = 0; with_pad = true; loops_from = loops; hold(true); rest(HOLD_US); step = 2; }
    else if (step == 2) { hold(false); count[input] = moves; turns[input] = loops - loops_from; seen[input] = key_events; with_pad = false; rest(700000); step = 3; }
    else {
        printf("%-16s %s: %d moves, %u loops, %u presses given to the machine\n", others[at].name, input_name[input], moves, turns[input], seen[input]);
        snprintf(what, sizeof what, "%s: %s does it once (%d)", others[at].name, input_name[input], moves);
        check(moves == (others[at].page != PAGES), what);
        snprintf(what, sizeof what, "%s: %s turns the loop no more often (%u, %u)", others[at].name, input_name[input], turns[input], turns[KEY]);
        check(turns[input] <= turns[KEY] + 3, what);
        if (other == SDL_SCANCODE_ESCAPE && input != KEY) check(seen[input] >= 880u, "the menu closed, the machine gets every press of the key as it came");
        ui->menu = 0; ui->parent_menu = 0; ui->paused = false;
        step = 0; rest(300000);
        if (++input <= FAST) return;
        input = 0;
        if (++at < OTHERS && !(others[at].mid_frame && VERY_SLOW)) return;
        other = 0; at = 0; mid_frame = false; ++scene;
    }
}
/* A hand's presses, 30 ms up between two: as fast as a finger goes, and each moves. Then the same key let go for good: nothing more moves. */
static void taps_scene(void) {
    static int round;
    if (step == 0) { open_page(OPTIONS); input = round % 2 ? FAST : KEY; way = DOWN; rest(300000 + (Uint64)round * 7919 % 34000); step = 1; }
    else if (step <= 10) {
        if (step == 1) { last = shown_now(); moves = 0; }
        hold(step % 2); rest(step % 2 ? 40000 : 30000);
        ++step;
    } else if (step == 11) { rest(1000000); step = 12; }
    else {
        char what[120];
        snprintf(what, sizeof what, "five quick presses of a hand are five moves (%s: %d)", input_name[input], moves);
        check(moves == 5, what);
        rrhk_ui()->menu = 0; step = 0; rest(200000);
        if (++round == 20) ++scene;
    }
}
/* No press of a hand is ever lost. First the same key let go 50 ms after its press and pressed again 45 ms later, while that press takes
 * 100 ms to handle (a look applied from the Graphics page); then 200 presses at random, 27 ms up at least, some of them slow to handle. */
static void hand_scene(void) {
    static int round;
    const bool fixed = round < 20;
    if (step == 0) {
        open_page(OPTIONS); input = round % 2 ? FAST : KEY; way = DOWN;
        rest(300000 + (Uint64)round * 7919 % 34000); step = 1;
    } else if (step == 1) {
        key_events = 0; with_pad = true; handling_us = fixed ? 100000 : 0; seed = (unsigned)round + 1;
        finger.on = true; finger.down = false; finger.left = fixed ? 2 : 200; finger.hold = fixed ? 50000 : 0; finger.rest = fixed ? 45000 : 0; finger.next = clock_us;
        step = 2;
    } else if (step == 2) { if (!finger.on) { rest(300000); step = 3; } }
    else {
        const unsigned made = fixed ? 2 : 200;
        char what[160];
        snprintf(what, sizeof what, "no press of a hand is lost%s (%s: %u of %u)", fixed ? " after one that took long to handle" : "", input_name[input], key_events, made);
        if (!fixed) printf("a hand's %u presses, %s: %u\n", made, input_name[input], key_events);
        check(input == KEY ? key_events == made : key_events >= made, what);
        with_pad = false; handling_us = 0; rrhk_ui()->menu = 0; step = 0; rest(200000);
        if (++round == 24) ++scene;
    }
}
/* F2 closes the menu and is let go a little later, at any moment of a frame of play, on the keyboard that repeats by pairs: the menu stays closed. */
static void close_scene(void) {
    static int round, again[2];
    if (VERY_SLOW) { ++scene; return; }
    if (step == 0) { open_page(OPTIONS); input = FAST; other = SDL_SCANCODE_F2; mid_frame = round % 2; fast_every_us = 3030 + (unsigned)round % 23 * 24; rest(200000); step = 1; }
    else if (step == 1) {
        finger.on = true; finger.down = false; finger.left = 1; finger.hold = 90000 + (unsigned)round * 1237 % 60000; finger.rest = 1000; finger.next = clock_us;
        rest(400000); step = 2;
    } else {
        if (rrhk_ui()->menu) ++again[mid_frame];
        rrhk_ui()->menu = 0; rrhk_ui()->parent_menu = 0; step = 0; rest(100000);
        if (++round < 400) return;
        char what[120];
        printf("F2 let go after it closed the menu: opened again %d times of %d, %d where the keys are read mid-frame\n", again[0], round / 2, again[1]);
        snprintf(what, sizeof what, "F2 closes the menu and does not open it again, the keys read mid-frame (%d of %d did)", again[1], round / 2);
        check(again[1] == 0, what);
        /* read once a frame, two frames of 50 Hz leave too little (HOST_KIT.md, the limit): counted above, not promised */
        if (screens[screen_at].hz != 50) { snprintf(what, sizeof what, "nor read once a frame (%d of %d did)", again[0], round / 2); check(again[0] == 0, what); }
        other = 0; mid_frame = false; fast_every_us = 3300; ++scene;
    }
}
static void noise_scene(void) {
    if (step == 0) { open_page(OPTIONS); input = STICK; way = DOWN; rest(500000); step = 1; }
    else if (step == 1) { loops_from = loops; rest(2000000); step = 2; }
    else if (step == 2) { quiet_loops = loops - loops_from; noisy = true; loops_from = loops; rest(2000000); step = 3; }
    else if (step == 3) {
        const unsigned rested = loops - loops_from;
        printf("a menu's loops in two seconds: %u at rest, %u with a stick that shakes", quiet_loops, rested);
        check(rested <= quiet_loops + 3, "a stick that shakes at rest never shortens the menu's wait");
        held = true; loops_from = loops; rest(2000000); step = 4;
    } else {
        const unsigned pushed = loops - loops_from;
        printf(", %u with one held around the push that counts\n", pushed);
        check(pushed <= quiet_loops + 14, "nor one that shakes around the push that counts, but for the repeats of a held direction");
        noisy = held = false;
        SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTX, 0); SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_LEFTY, 0);
        SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_RIGHTX, 0);
        rrhk_ui()->menu = 0; step = 0; rest(300000); ++scene;
    }
}
/* In play: Right on the keyboard and A on the pad, at the same instant, at many moments of a frame. run_frame looks. */
static void play_scene(void) {
    if (step >= 40) { check(answers == 40 && together == 40, "a key and a pad's button pressed together are in the same frame, the first that starts after them"); step = 0; rest(200000); ++scene; return; }
    if (!given) {
        given = true; play_key = play_pad = false; pressed = clock_us; frames = 0;
        SDL_SendKeyboardKey(SDL_PRESSED, SDL_SCANCODE_RIGHT); SDL_JoystickSetVirtualButton(stick, SDL_CONTROLLER_BUTTON_A, 1);
        rest(100000);
    } else {
        SDL_SendKeyboardKey(SDL_RELEASED, SDL_SCANCODE_RIGHT); SDL_JoystickSetVirtualButton(stick, SDL_CONTROLLER_BUTTON_A, 0);
        given = false; ++step;
        rest(100000 + (Uint64)step * 7919 % 40000);
    }
}
static void play_pairs_scene(void) {
    if (step == 0) { input = PAIRS; way = LEFT; key_events = 0; with_pad = true; hold(true); rest(HOLD_US); step = 1; }
    else if (step == 1) { hold(false); rest(100000); step = 2; }
    else {
        printf("in play, a keyboard's pairs: %u presses seen by the machine\n", key_events);
        check(key_events >= 70, "in play every press of such a keyboard reaches the machine as it came");
        ++scene; leave();
    }
}
static void player(void) {
    if (scene == S_END) return;
    hands();
    watch();
    if (clock_us < due || !due) return;
    if (scene == S_HELD) held_scene();
    else if (scene == S_OTHERS) others_scene();
    else if (scene == S_TAPS) taps_scene();
    else if (scene == S_HAND) hand_scene();
    else if (scene == S_CLOSE) close_scene();
    else if (scene == S_NOISE) noise_scene();
    else if (scene == S_PLAY) play_scene();
    else if (scene == S_PLAY_PAIRS) play_pairs_scene();
}
int __real_SDL_PollEvent(SDL_Event *event);
/* as SDL (SDL_events.c, SDL_WaitEventTimeout): it asks the system at the first call after one that gave nothing, whatever waits in its queue */
int __wrap_SDL_PollEvent(SDL_Event *event) {
    static bool under_way;
    if (!under_way) player();
    under_way = __real_SDL_PollEvent(event) != 0;
    return under_way;
}
void __real_SDL_PumpEvents(void);
void __wrap_SDL_PumpEvents(void) { player(); __real_SDL_PumpEvents(); }
static void presented(Uint64 shown) { (void)shown; ++loops; }
static void played_period(const int16_t *pcm, unsigned count_, double at) { (void)pcm; (void)count_; (void)at; }
static size_t audio(int16_t *pcm, size_t capacity) { (void)pcm; (void)capacity; return 0; }
static bool machine_event(const SDL_Event *event, bool *running) {
    (void)running;
    if (with_pad && event->type == SDL_KEYDOWN && !event->key.repeat && event->key.keysym.scancode == hand_key()) {
        ++key_events;
        if (scene == S_HAND) { pass(finger.hold ? handling_us : dice(4) ? 0 : dice(120000)); handling_us = 0; }
    }
    return false;
}
static unsigned played;
static bool run_frame(uint16_t p1, uint16_t p2) {
    (void)p2;
    if (++played == 10) {
        screen_hz = screens[screen_at].hz; screen_holds = screens[screen_at].screen;
        rrhk_sync.active = rrhk_sync.remeasure = true; rrhk_sync.mode = screens[screen_at].mode;
        rest(1000000);
    }
    if (given && !play_key && !play_pad) {
        ++frames;
        play_key = (p1 & 8) != 0; play_pad = (p1 & 16) != 0;
        if (play_key || play_pad) { ++answers; if (play_key && play_pad && frames == 1) ++together; }
    }
    /* fewer milliseconds where drawing takes ten: a game at its speed */
    if (mid_frame) for (int i = 0; i < (drawing_us > 5000 ? 5 : 12); ++i) { pass(1000); SDL_PumpEvents(); }
    else pass(3000);
    return true;
}
int main(int argc, char **argv) {
    SDL_SetMainReady();
    screen_at = argc > 1 ? atoi(argv[1]) % SCREENS : 0;
    drawing_us = screens[screen_at].drawing_us;
    machine.event = machine_event;
    if (screens[screen_at].hz == 50) machine.frame_seconds = 1.0 / 50.0;
    for (int i = 0; i < W * H; ++i) picture[i] = 0xff000000u;
    if (SDL_Init(SDL_INIT_GAMECONTROLLER) != 0) { fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 2; }
    stick = SDL_JoystickOpen(SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0));
    check(stick != NULL, "the virtual pad is plugged in");
    SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERLEFT, -32768);
    SDL_JoystickSetVirtualAxis(stick, SDL_CONTROLLER_AXIS_TRIGGERRIGHT, -32768);
    check(rrhk_main(&machine, "Menu held", 1) == 0 && scene == S_END, "the run ends by itself");
    printf("%d checks, %d failures\n", checks, failures);
    return failures ? 1 : 0;
}
