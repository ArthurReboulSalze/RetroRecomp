/* Shared by the files of native/hostkit/shell only; machine adapters use hostkit.h. */
#ifndef RR_HOSTKIT_INTERNAL_H
#define RR_HOSTKIT_INTERNAL_H
#include "hostkit.h"
#include "audio_cushion.h"
#include "scanline_sdl.h"
#include "xbr_sdl.h"

/* options.c: a button of player p's pad kept from the game: the Options press (1.9.0), or a combination that acted (D44), until it is let go */
bool rrhk_options_hidden(int p, int button);
#define RRHK_COMBO_ROWS 9     /* Quit, Restart, Quick save, Quick load (1.7.5), Fast forward, Max speed (1.7.6), Options (1.9.0), Screenshot (D43), Autofire (D44) */
#define RRHK_COMBO_L2 (1u << 24)      /* a combination's triggers, as the options keep them (rrhk_options.c checks these names too) */
#define RRHK_COMBO_R2 (1u << 25)
#define RRHK_COMBO_SHOT 7
#define RRHK_COMBO_FAST 4
#define RRHK_COMBO_MAX 5
#define RRHK_COMBO_SAVE 2
#define RRHK_COMBO_LOAD 3
#define RRHK_COMBO_OPTIONS 6
#define RRHK_COMBO_FIRE 8
#define RRHK_COMBO_REWIND 9   /* D53: the tenth combination, after the nine every machine shows; only where rewind is offered */
#define RRHK_COMBO_LOOK 10    /* 15 December 2026: what F3 (a press) and F4 (held 0.25 s) do, on the pad, after Rewind; every machine shows them */
#define RRHK_COMBO_MODE 11
#define RRHK_COMBO_FRAME 12   /* D68: « Frame on this screen » on the pad (held 0.25 s), Ctrl+F4 on the keyboard */
#define RRHK_COMBO_BACK 13    /* Arthur, 16 December 2026: the previous look (a press), Shift+F3 on the keyboard */
#define RRHK_COMBO_SWAP 14    /* 30 December 2026: RrhkMachine.swap, only where a machine has it: the last row */
#define RRHK_COMBO_ALL 15     /* the table's rows (game_options.h's RR_COMBO_ROWS) */
int rrhk_combo_rows(void);        /* menu.c: how many combinations player 1's pages show (Rewind only where it is offered) */
int rrhk_combo_at(int shown);     /* the table's row of the shown-th combination of those pages, -1 past them */

extern RrhkUi rrhk;

/* timing.c: explicit diagnostic only; accumulated in memory, written once. */
typedef struct {
    uint64_t frames;
    double total[6], maximum[6], thread_cpu;      /* thread_cpu: in rrhk_thread_cpu()'s unit */
    /* 3 December 2026: each frame's work (engine_and_delivery + audio_queue + drawing), in milliseconds, for the percentiles.
     * Allocated only for a report; the frames past RRHK_TIMING_KEPT are counted, not kept. */
    float *work_ms;
    size_t kept;
    bool list;                     /* a hidden-window test run: the report lists them too */
    uint64_t over;                 /* frames whose work was longer than the machine's frame */
    uint64_t clock_started, counter_started;      /* Windows: the two clocks that turn the thread's cycles into seconds */
} RrhkTiming;
#define RRHK_TIMING_KEPT 216000    /* an hour at 60 Hz */

/* Everything the windowed loop keeps between its steps. One instance, in main.c. */
typedef struct RrhkRun {
    const RrhkMachine *machine;
    const char *title;
    char caption[256];
    SDL_Window *win;
    SDL_Renderer *ren;
    SDL_Texture *tex;
    uint32_t *upscaled;
    unsigned test_frames;
    bool video_clock_test;
    bool unpaced_test;             /* a test run without the frame pacing (RETRORECOMP_HOST_TEST_UNPACED=1) */
    wchar_t state_path[32768];
    int pending_state;             /* 1 save, 2 load; serviced at a safe CPU boundary */
    SDL_AudioDeviceID audio;
    SDL_AudioSpec have;
    Uint32 audio_preroll, audio_target;
    bool audio_playing;
    RrAudioCushion cushion;
    Uint64 frequency, next, test_started;
    uint64_t frame;
    int title_state;
    bool running;
    bool fast;                     /* the machine's fast-forward hook was true at the start of this iteration */
    Uint64 fast_shown;             /* when fast loading last presented a picture */
    int speed;                     /* percent of the machine's speed this iteration runs at: 100, 250 (Tab held) or 500 (max speed) */
    unsigned device_serial;        /* the output device asked for, as the loop last opened it */
    bool device_lost;              /* the device the sound plays on was removed */
    RrScanlineMask scanlines;
    RrXbr xbr;
    RrLook look;                   /* the CRT and LCD looks' overlays and targets (HOST_KIT D35) */
    bool crt_pass_off;             /* a hidden-window test run asked for the stage-1 looks on the graphics card (D35's checks) */
    bool software;                 /* SDL's software renderer (no graphics card, or the dummy driver of the converter's checks): the CRT is drawn light */
    /* D35: the LCD's real screen, its slow response: the last shown picture (ghost_w x ghost_h, rows ghost_pitch apart), made
     * from the machine's picture once per game frame (ghost_frame); the machine's own picture is only read */
    uint32_t *ghost;
    size_t ghost_size;
    int ghost_w, ghost_h, ghost_pitch;
    uint64_t ghost_frame;
    bool ghost_valid;
    uint32_t *lit;             /* the picture with a look's boost in it (lit_picture) */
    size_t lit_size;
    /* One iteration is begin (events, state requests, pads, the machine's frame) then end (sound, picture, pacing); a guest
     * that owns the loop runs between the end of one and the begin of the next. What the two halves share: */
    bool ran;                      /* this iteration ran the machine (no menu, no pause) */
    bool driven;                   /* the guest owns the loop */
    bool timing_enabled;
    RrhkTiming timing;
    Uint64 work_started, ticks[7];
    double cpu_started, cpu_worked;      /* timing: the thread's CPU when the iteration began, and when its picture was presented */
    bool ran_frame;                /* timing: a frame was run in this iteration */
    const char *timing_path;
    /* The picture's store (1.7.0): max_width x max_height at open; a machine with pixel_pitch grows it, up to the renderer's
     * largest texture (limit_w x limit_h, 0: not known). upscaled holds upscaled_pixels pixels (Scale2x). */
    int store_w, store_h, limit_w, limit_h;
    size_t upscaled_pixels;
    int refused_w, refused_h;      /* the last picture size the store could not grow to: not tried again until the size changes */
    bool double_refused;           /* Scale2x's buffer could not be made for this store: the picture is shown without it */
    Uint64 presented;              /* 1.7.7: when the last present returned */
    Sint64 behind;                 /* a locked game: how late it was then on the screen's own rate (late_frame) */
    unsigned gaps;                 /* the sound's silences as last seen there, and the queue's own count of them */
    unsigned queue_gaps;
    bool software_notice;          /* 1.9.0: SDL's software renderer on a real screen: said once, when no other notice shows */
} RrhkRun;
/* G7 (rrhk_shot.inc): the game's area of the frame just drawn, read back when a screenshot was asked for (rrhk_present_picture). */
void rrhk_shot_grab(const RrhkRun *run, SDL_Renderer *ren, const SDL_Rect *dst);
/* G9 (rrhk_events.c): F3's next (step 1) or previous (-1) look this machine offers, a CRT look with its style; false when the
 * picture's texture fails. For F3, the 3D machines' Filter row, and any row that changes the look. */
bool rrhk_step_look(RrhkRun *run, int step);
bool rrhk_next_look(RrhkRun *run);       /* events.c: F3 and its pad combination, the next look and its notice */
bool rrhk_previous_look(RrhkRun *run);   /* events.c: Shift+F3 and its pad combination, the previous look and its notice */
void rrhk_hub_display_note(char *out, size_t size);   /* menu.c: the Display tile's « Space / X: fit the picture » */
void rrhk_hub_frame_note(char *out, size_t size);     /* menu.c: the Display tile's « Ctrl+F4 / Y: frame the picture » (D68) */

/* 1.7.7 (HOST_KIT D30): Sync to display, the row of the options page kept per machine ([<Console>.Video] sync).
 * Auto: locked when the screen's measured refresh is within 1 % of the machine's rate, otherwise as before 1.7.7 (Windows
 * presents without waiting, Linux with the vsync hint). Locked: the same up to 3 %. Free: the machine's own clock, vsync off on
 * both systems. Variable refresh: free, vsync off, and on Windows the Direct3D 12 renderer, whose presents allow tearing so a
 * FreeSync / G-Sync screen follows the game (DXGI cannot tell whether the screen and the driver do: the player's choice).
 * Locked, the present paces the game (the machine runs at the refresh) and every sound path follows by its rate
 * (audio_cushion.h rr_drc_ratio). Never locked: a hidden-window test run, SDL_RENDER_VSYNC set, the menus and pause, fast forward
 * and any speed but 100 % (vsync off meanwhile). A menu and the pause never wait for the screen, locked or not, on every system. */
enum { RRHK_SYNC_AUTO, RRHK_SYNC_LOCKED, RRHK_SYNC_FREE, RRHK_SYNC_VARIABLE, RRHK_SYNC_MODES };
#define RRHK_SYNC_AUTO_GAP 0.01
typedef struct {
    int mode;                      /* the row's value */
    bool active;                   /* not a test run, no SDL_RENDER_VSYNC: the kit drives vsync */
    bool vsync;                    /* the renderer presents on the refresh now */
    bool lock;                     /* the decision: locked while playing */
    bool remeasure, announce;      /* measure the refresh at the next iteration (start, row, other display); then say the outcome */
    bool vrr_renderer;             /* the window was opened with Direct3D 12 for Variable refresh */
    const char *why;               /* the English reason the decision is free, NULL when locked or Free/Variable asked */
    double refresh_hz;             /* measured, 0: unknown */
    double machine_hz;             /* the machine's rate the decision was made for */
    int quick_presents;            /* locked presents in a row that did not wait for a refresh */
    uint64_t held[4];              /* locked frames held 1, 2, 3, 4 or more refreshes (the cadence; not a latency) */
    uint64_t late;                 /* locked frames that were late and did not wait for the screen (late_frame) */
} RrhkSync;
extern RrhkSync rrhk_sync;
bool rrhk_sync_decide(int mode, double refresh_hz, double machine_hz);   /* pure: lock or not */
void rrhk_sync_load(bool test_run);       /* the row's value, before the renderer (Variable refresh: the renderer hint) */
void rrhk_sync_next(void);                /* the row: Auto, Locked, Free, Variable refresh; kept */
void rrhk_sync_reload(void);              /* D36's F2 switch: the mode of the settings now in use */
void rrhk_display_set(int wanted);        /* D36's F2 switch: a display mode, applied as F4 applies it */
void rrhk_main_settings_reload(void);     /* D36's F2 switch: the loop's own settings (reminders, turn badge, resume) */
void rrhk_sync_value(char *out, size_t size);   /* the row's value as shown */
void rrhk_sync_notice(void);              /* the outcome, named by a notice */

/* Pseudo-keys of the kit's own option rows: past every scancode and past the machines' own rows (rrhk_computer.inc uses
 * SDL_NUM_SCANCODES + 1), so that no keyboard sends them. */
#define RRHK_KEY_RUMBLE (SDL_NUM_SCANCODES + 16)
#define RRHK_KEY_START_HELP (SDL_NUM_SCANCODES + 17)   /* the "Start-up reminders" row (1.7.4) */
#define RRHK_KEY_WIDESCREEN (SDL_NUM_SCANCODES + 19)   /* the "Screen format: 4:3 / 16:9" row (1.7.6) */
#define RRHK_KEY_SYNC (SDL_NUM_SCANCODES + 20)         /* the "Sync to display" row (1.7.7, D30) */
#define RRHK_KEY_TURN_BADGE (SDL_NUM_SCANCODES + 21)   /* the "Turn badge" row (1.9.0, in a session) */
#define RRHK_KEY_CRT_STYLE (SDL_NUM_SCANCODES + 22)    /* the "CRT style" row (D35) */
#define RRHK_KEY_LCD_STYLE (SDL_NUM_SCANCODES + 23)    /* the "LCD style" row (D35, a handheld) */
#define RRHK_KEY_RESUME (SDL_NUM_SCANCODES + 24)       /* the "Resume last session" row (D38) */
#define RRHK_KEY_PROFILE (SDL_NUM_SCANCODES + 25)      /* the "Settings: Shared / This game" row (D36, 3 December 2026) */
#define RRHK_KEY_REWIND (SDL_NUM_SCANCODES + 26)       /* the "Rewind: Off / 30 s / 1 min" row (D53, 6 December 2026) */
#define RRHK_KEY_SCREEN_RATE (SDL_NUM_SCANCODES + 27)  /* the "Full screen" row (D54; + 26 is rewind's, D53) */
#define RRHK_KEY_PRECISION (SDL_NUM_SCANCODES + 28)    /* the "Precision mode" row (G10, D57) */
#define RRHK_KEY_PAD_LIGHT (SDL_NUM_SCANCODES + 29)    /* the "Pad light" row (D61, 7 December 2026) */
#define RRHK_KEY_FIT (SDL_NUM_SCANCODES + 30)          /* the "Fit the picture" row (D65, 13 December 2026): opens the bar */
#define RRHK_KEY_CRT_MASK (SDL_NUM_SCANCODES + 31)     /* the "CRT mask" row (D35) */
#define RRHK_KEY_TOUCH_STICK (SDL_NUM_SCANCODES + 32)  /* the "Touch pad" row, where the pad is drawn on the screen (Android) */
#define RRHK_KEY_TV_SHAPE (SDL_NUM_SCANCODES + 33)     /* the "Picture shape" row (D74, 30 December 2026) */
#define RRHK_KEY_CRT_CURVED (SDL_NUM_SCANCODES + 34)   /* the "Curved screen" row (D35, 30 December 2026) */
/* D57: the graphics rows of a machine with graphics options, in the options list: RRHK_KEY_GFX_ROW + the row of rrhk_graphics_rows */
#define RRHK_KEY_GFX_ROW (SDL_NUM_SCANCODES + 64)
/* G1 (Arthur, 6 December 2026, choice B): the kit's menus at 66 % of the window (rr_menu_panel_layout), the game visible around */
#define RRHK_BAR_PERCENT 66            /* the bar of « Fit the picture »: the picture must stay in sight */
/* larger under a finger: a line of 66 % is 2.5 mm tall on a phone */
#define RRHK_PANEL_PERCENT (rrhk_touched ? 94 : RRHK_BAR_PERCENT)
#define TOUCH_MARK 0x52               /* a key the kit sends itself (SDL_KeyboardEvent.padding2): no keyboard is in use */
extern bool rrhk_touched;              /* a finger is what the player uses now (rrhk_touch.inc) */
/* Android has no window: a game fills its screen, whose rate is the phone's. No « Windowed », « Real full screen » nor « Sync to display ». */
#ifdef __ANDROID__
#define RRHK_NO_WINDOW 1
#define RRHK_FIRST_DISPLAY 2           /* Fit to screen */
#else
#define RRHK_NO_WINDOW 0
#define RRHK_FIRST_DISPLAY 0
#endif

/* D54 (rrhk_refresh.inc): « Real full screen: ON / OFF » (OFF: borderless), for every game of this PC. */
#define RRHK_REFRESH_GAP RRHK_SYNC_AUTO_GAP   /* a rate Sync to display's Auto locks to is the game's (SDL 2 lists whole hertz) */
int rrhk_refresh_pick(const SDL_DisplayMode *modes, int count, const SDL_DisplayMode *desk, double game_hz, SDL_DisplayMode *out);
/* D63 (video.c): the window snaps to a whole multiple of the picture. RESIZED notes the player's resize; the frame loop snaps it
 * once over; the kit's own resizes are announced (refit_shape: the opening, the nearest multiple then); the scale, for checks. */
void rrhk_window_resized(SDL_Window *win);
void rrhk_window_display_changed(void);
void rrhk_window_fit_tick(SDL_Window *win);
int rrhk_window_fit_state(int *w, int *h);
bool rrhk_refresh_game(void);             /* the row says « ON » (real full screen, the game's rate) */
const char *rrhk_refresh_value(void);     /* the row's value as shown */
void rrhk_refresh_cycle(void);            /* the row pressed: saved in the base file's [Interface] screen_rate */
void rrhk_refresh_focus(void);            /* back from Alt+Tab: Sync to display measures the changed mode again */
bool rrhk_refresh_event(const SDL_Event *event);   /* a key or a button confirms a new mode (else back after 10 s); true: the question's */
int rrhk_refresh_countdown(Uint64 now, Uint64 until, int *shown);   /* -1 the time is up, the seconds to say when new, else 0 */
void rrhk_refresh_ask(const SDL_DisplayMode *mode, Uint32 ms);      /* keep `mode`? asked now, back to the desktop's after `ms` */
bool rrhk_refresh_answerable(void);       /* it was presented long enough: a fresh press answers it */
int rrhk_refresh_seen_frames(void);        /* the presented frames that showed the question (the kit's checks) */
int rrhk_kit_press(SDL_Scancode key, Uint16 mod);  /* D55: which of the kit's Mute, Max speed, Fast-forward, Rewind a press is */
void rrhk_refresh_draw(SDL_Renderer *renderer);   /* just before a present: the question's plates over everything */
void rrhk_refresh_presented(bool visible);   /* just after it: a frame that showed the question counts, if it could be seen */
void rrhk_hold_input(void);               /* every key, pad and mouse button down now is hidden from the game until let go */
void rrhk_pad_hide_held(int p);           /* the buttons that player's pad holds now, kept from the game, each until let go */
unsigned rrhk_trigger_bit(int axis);      /* a trigger's place in that word; 0: another axis */
unsigned rrhk_pad_down(int p, bool release);   /* what that player's pad holds now, as one word (SDL's buttons, RR_PAD_L2 and RR_PAD_R2), its triggers at their press or release step */
void rrhk_pad_hide_buttons(int p, unsigned pad);   /* those of them that are down: kept from the game, each until let go */
void rrhk_hide_key(SDL_Scancode key);     /* and one key of the keyboard, if it is down */
bool rrhk_restart_event(const SDL_Event *event, int player);   /* D71: a press begun in the window before this one: dropped; NULL: once a frame */
void rrhk_pointer_hide_buttons(void);
bool rrhk_picture_seen(SDL_Renderer *renderer, int x, int y);   /* that output pixel shows the picture: not past it, nor under the gun border */
void rrhk_mouse_hide(Uint32 buttons);       /* those buttons are no one's until released (rrhk_mouse_shown) */

/* D36, 3 December 2026 (rrhk_profile_switch.inc): this game's own settings, switched on F2. */
bool rrhk_profile_switch_offered(void);   /* not in a session, and the game has a profile name */
bool rrhk_profile_switch_on(void);        /* this game's own settings are in use */
bool rrhk_profile_switch(bool on);        /* the files only (made, enabled, disabled); false: nothing changed */
void rrhk_options_reload(const wchar_t *console);   /* rrhk_options.c: game_options.h's settings read again, its run state kept */

/* menu.c: the row icons (1.7.5) */
int rrhk_action_icon(const char *name, char letters[4]);   /* the icon of a control by its English name; a face button's letters */
int rrhk_option_icon(int key);                              /* the icon of an options row by its key */
int rrhk_combo_icon(int index);                             /* Quit, Restart, Quick save, Quick load... by the table's row */
int rrhk_gfx_icon(const char *name);                        /* a graphics option by its English name */
void rrhk_draw_icon(SDL_Renderer *renderer, int ox, int oy, int unit, int x, int y, int icon, const char *letters);

double rrhk_thread_cpu(void);      /* this thread's CPU time: seconds, or cycles on Windows (rrhk_timing.c) */
void rrhk_timing_open(RrhkTiming *timing, bool list);
/* 1.9.0: the picture is drawn by SDL's software renderer on a real screen (not the dummy driver of the diagnostics): no graphics
 * card took it, the CPU scales it. The window says so once (rrhk_main.c). */
bool rrhk_software_fallback(const char *renderer, const char *video_driver);
/* The C numeric locale around a write of numbers (the timing JSON, the [host] lines, the Hz shown in a game): an engine may set the
 * player's locale (the Atari ST core does), and printf's %f would then write a decimal comma, an invalid JSON (20 Nov 2026). */
typedef struct { char name[128]; int changed; } RrhkNumeric;
void rrhk_numeric_begin(RrhkNumeric *saved);
void rrhk_numeric_end(const RrhkNumeric *saved);
void rrhk_timing_write(const RrhkMachine *machine, const char *path, const RrhkTiming *timing,
                       SDL_Renderer *renderer, Uint64 frequency);

void rrhk_timing_frame(RrhkRun *run);      /* one frame's sections; only when the report is on */

/* rrhk_script.inc: the controls of a hidden-window test run from a script; nothing else sets rrhk_script_on. */
extern bool rrhk_script_on;
bool rrhk_script_open(const RrhkMachine *machine);
void rrhk_script_close(void);
uint16_t rrhk_script_word(int player, uint64_t frame);
bool rrhk_script_axes(int player, uint64_t frame, int16_t axes[RRHK_AXES]);
bool rrhk_script_gun(int gun, uint64_t frame, RrhkPointer *out);      /* the aim a test script gives this gun; false: none */

/* input.c */
void rrhk_settings_path(void);
bool rrhk_profile_name_ok(const wchar_t *name);  /* D36: a bare file name (no separator, "..", drive, device name) */
int rrhk_profile_resolve(const wchar_t *datas, const wchar_t *name, bool session, wchar_t *out, size_t cap);   /* RRHK_PROFILE_* */
void rrhk_store_binding(void);
void rrhk_assign(int player, int action, bool pad, int value);   /* F2: bind, swapping with an action that had it; kept */
void rrhk_clear_binding(void);
void rrhk_restore_page(void);
bool rrhk_restore_row(void);
bool rrhk_combo_plain(int index, bool gamepad);
bool rrhk_combo_moving(void);            /* options.c: the question « move it here? » waits for its answer */
int rrhk_shown_width(void);              /* video.c: display_width(), or the width of a television (D74) or of 16:9, for raster_height() rows */
void rrhk_window_shape_changed(void);    /* video.c: the player changed it: the window takes it at once */
void rrhk_tv_shape_next(void);           /* input.c: Square pixels <-> TV, named and kept */
double rrhk_picture_shape(void);         /* video.c: width over height as Fit shows it */
bool rrhk_options_screenshot(int menu);  /* options.c: pressed once, and the key is the player's, not the computer's */
bool rrhk_combo_may_speak(int index);    /* options.c: a refused press of this combination is no press of the game's own button */
void rrhk_options_let_go(bool playing);  /* options.c: a quick combination let go too soon, said once */
void rrhk_combo_restore(bool gamepad);
void rrhk_combo_default(int index, bool gamepad);   /* 16 December 2026: the selected row alone back to its defaults (Home, the pad's Y) */
bool rrhk_combo_row_selected(void);                  /* menu.c: the selected row of a control page is one of player 1's combinations */
bool rrhk_combo_fixed(int index, bool gamepad);      /* options.c: a row whose keys this machine keeps fixed (drawn greyed) */
const wchar_t *rrhk_autofire_section(void);
void rrhk_open_pads(void);
void rrhk_close_pads(void);
/* The Gamepad row of each player's gamepad page (divergence 10): which pad the player uses. */
void rrhk_pad_next(int player);          /* Enter: Automatic, each connected pad, None */
void rrhk_pad_automatic(int player);     /* Delete: back to Automatic */
void rrhk_pad_value(char *out, size_t size, int player);
/* 1.7.0: the stick dead zone row, the graphics options, the Vibration row (their preferences). */
void rrhk_deadzone_step(int player, bool reset);   /* Enter: next step of 5 %, after the largest 0; Delete: 0 */
void rrhk_gfx_start(bool test_run);      /* window opening: the values in force (defaults in a test run, then --gfx), applied */
void rrhk_gfx_set(int option, int value);   /* the page: apply and keep */
void rrhk_gfx_defaults(void);            /* the page's Restore defaults: every option to its default, applied and kept */
void rrhk_toggle_rumble(void);           /* the Vibration row: flip, keep, stop a vibration in progress */
void rrhk_rumble_stop(void);
/* D61 (rrhk_light.inc, rrhk_input.c): a pad's light, this PC's choice ([Manettes] pad_light in the base file), set as a pad opens. */
void rrhk_pad_light_cycle(void);         /* the row: Dim orange, Off, Leave as it is; kept, and given to the pads open now */
const char *rrhk_pad_light_value(void);  /* the row's value as shown */
bool rrhk_pad_light_full(void);          /* the choice asks Sony pads on Bluetooth for their full mode (rrhk_motion_sync keeps the hint) */
int rrhk_pad_rows_here(void);            /* the machine's own rows at the top of the page shown (RrhkMachine.pad_rows) */
const RrhkPadRow *rrhk_pad_row_at(int row);   /* the machine row at this page row, NULL for a row of the kit */
int rrhk_action_row(void);               /* the selected row as an action / combination index (the machine rows come first) */
bool rrhk_trigger_step(bool down, int value);
int rrhk_stick_direction(int axis, int value);    /* input.c: the RRHK_PAD_*STICK_* a stick axis value pushes past the threshold, else -1 */
/* D73 (rrhk_place.inc): how SDL names a pad's face buttons: at the Xbox pad's places, by Nintendo's letters, by the GameCube's, or by the letters
 * of the pad drawn on a phone's screen; and the letter that stands at a place. The gun's button of a role on player p's pad. */
enum { RRHK_LETTERS_XBOX, RRHK_LETTERS_NINTENDO, RRHK_LETTERS_GAMECUBE, RRHK_LETTERS_DRAWN };
int rrhk_pad_letters_of(SDL_JoystickGUID guid, SDL_GameControllerType type, const char *name, const char *mapping, bool labels);
int rrhk_letter_at(int order, int button);
int rrhk_gun_role_button(int p, int role);
void rrhk_pad_signs(int p);
unsigned rrhk_gun_buttons_theirs(void);
const char *rrhk_pad_binding_name(int value);     /* "A", "L2", "L stick up" (English, for rr_tr), NULL for none */   /* L2/R2 as a button: game_options.h's one reading (threshold, hysteresis) */
bool rrhk_options_fast_forward(int menu);   /* 1.7.6: player 1's pad combination held (R2 by default) */
bool rrhk_options_max_speed(int menu);      /* 1.7.6: pressed once (L2 by default) */
bool rrhk_options_rewind(int menu);         /* D53: player 1's Rewind combination held (no default) */
/* main.c (rrhk_rewind.inc, D53): rewind offered on this machine in this run, its ring on, the row's value, the row's next value. */
bool rrhk_rewind_offered(void);
bool rrhk_rewind_on(void);
bool rrhk_rewinding(void);              /* held now: the machine is in its past, its side effects off */
void rrhk_rewind_forget(void);            /* a reset: the copies go (Shift+F1) */
const char *rrhk_rewind_value(void);
void rrhk_rewind_cycle(void);
void rrhk_rewind_refused(void);         /* its key or button pressed while it cannot act: a notice says why (issue 48) */
unsigned rrhk_combo_triggers(int index);    /* the triggers of a combination's buttons: 1 right, 2 left */
void rrhk_speed_combos(void);
void rrhk_open_graphics(void);
/* events.c, D57: a graphics row of the options list (the machine's options, Filter, CRT style, CRT picture, Restore defaults, in
 * rrhk_graphics_rows' order) changed as the graphics page changed it: the next value, or with `back` the one before. */
void rrhk_graphics_row(RrhkRun *run, int row, bool back);
void rrhk_widescreen_load(const char *title);   /* input.c: this game's screen format, at start */
void rrhk_widescreen_toggle(void);              /* input.c: 4:3 <-> 16:9, kept for this game, named by a notice */              /* events.c: the graphics page, back to the menu it was opened from */               /* events.c: the pad's speed combinations, each frame */
bool rrhk_trigger_bound(int side);       /* 0 right, 1 left: player 1 has a control on that trigger */

/* padkeys.inc (menu.c): a machine's key on a control of the pad, D48. rrhk_pad_key_event comes before every other reader while its chooser is open. */
void rrhk_pad_keys_load(void);
void rrhk_pad_keys_restore(int player);       /* with the gamepad page's Restore defaults */
void rrhk_pad_keys_match(void);               /* a session's SETUP: no key, before the options' lines */
size_t rrhk_pad_keys_options(char *out, size_t capacity);       /* the « padkeys » lines of the map in force; above capacity: no room */
int rrhk_pad_keys_option(const char *key, const char *value);   /* 0 not one, 1 taken, -1 refused */
bool rrhk_pad_keys_differ(void);               /* the match's map is not this PC's */
void rrhk_pad_key_open(void);                  /* the chooser, on the selected row */
void rrhk_pad_key_close(void);
bool rrhk_pad_key_choosing(void);              /* the chooser is open */
bool rrhk_pad_key_event(const SDL_Event *event, bool repeated);      /* repeated: a held direction's own press (events.c), no button held */
void rrhk_key_rows_settle(void);               /* input.c: a « Key » row's default button that something else uses is dropped */
unsigned rrhk_combo_buttons(void);             /* options.c: every pad button the player's combinations use */

/* wheel.inc (input.c): wheels and pedals, D40. rrhk_wheel_event comes before every other reader while the page learns. */
bool rrhk_wheel_event(const SDL_Event *event);
bool rrhk_wheel_plugged(int joystick_index);   /* SDL_JOYDEVICEADDED: a wheel set up before */
void rrhk_wheel_open(void);
bool rrhk_wheel_offered(void);                /* D46: the tile of the Controls page */
bool rrhk_wheel_learning(void);               /* a wheel is being set up: every button is the setup's */
const RrhkPage *rrhk_machine_page(int index);  /* options.c: the machine's own pages that are available now, NULL past them */
extern int rrhk_page_at;                       /* which of them RRHK_MENU_PAGE shows */
void rrhk_wheel_key(SDL_Scancode key);
void rrhk_wheel_draw(const RrhkMenuCtx *ctx);

/* main.c: the plates a game shows for a few seconds when it opens (D17), and the options row that turns them off. */
bool rrhk_start_help(void);
void rrhk_toggle_start_help(void);       /* flip, keep in [Interface] start_help (shared by the games of the folder, like the language) */

/* video.c */
void rrhk_scale2x(const uint32_t *source, uint32_t *target);
SDL_Rect rrhk_game_rect(SDL_Renderer *renderer);
SDL_Texture *rrhk_texture_create(RrhkRun *run);
void rrhk_present_picture(RrhkRun *run);

/* pointer.c */
void rrhk_pointer_sample(SDL_Window *window, SDL_Renderer *renderer, uint16_t pad, uint64_t frame);
/* A game without a gun: the system cursor hides after 2 s without a movement, shown again by one, and over a menu or the chat. */
void rrhk_cursor_idle(void);
/* Player p's pad aims a gun of this game: its directions, stick and gun buttons are the gun's, not the pad word's. */
bool rrhk_session_no_gun(void);               /* in a match, one controller per player: this seat's port has no gun, its pad plays */
int rrhk_session_own_port(void);              /* in a session, the port this PC's own controls reach; 0 when they are shared or in turns */
bool rrhk_gun_plugged(void);                  /* a declared gun, and plugged now (RrhkMachine.pointer_active) */
bool rrhk_gun_pad(int p);
bool rrhk_gun_button(int p, int button);
/* Two mice (rrhk_mice.inc): one report of one mouse the platform tells apart (motion in window pixels, buttons pressed and
 * released: 1 left, 2 right, 4 middle, 8 side), and a mouse unplugged. The platform layers call them, and so does the self-test. */
void rrhk_mice_event(uintptr_t device, const char *name, double dx, double dy, unsigned down, unsigned up);
void rrhk_mice_removed(uintptr_t device);
/* 2 December 2026: a device that reports where it points (a light gun as an absolute mouse, a tablet): a position on the desktop, in
 * the desktop's pixels. The two readers below take what a platform gives in plain numbers, so that the self-test covers them. */
void rrhk_mice_position(uintptr_t device, const char *name, double x, double y, unsigned down, unsigned up);
typedef struct {
    unsigned flags, buttons;         /* Windows RAWMOUSE usFlags (1 absolute, 2 over the whole desktop) and usButtonFlags */
    long x, y;                       /* a motion in counts, or 0..65535 over the screen when absolute */
    SDL_Rect primary, desktop;       /* the primary screen and the whole desktop, in pixels */
} RrhkRawMouse;
void rrhk_mice_raw(uintptr_t device, const char *name, const RrhkRawMouse *report);
typedef struct {
    bool absolute, has[2];           /* the first two axes: positions between min and max, or motions; which ones this event carries */
    double value[2], min[2], max[2];
    SDL_Rect desktop;
} RrhkXiMotion;
void rrhk_mice_x11_motion(uintptr_t device, const char *name, const RrhkXiMotion *motion);
unsigned rrhk_mice_raw_buttons(unsigned flags, bool down);   /* Windows Raw Input's usButtonFlags as those bits */
unsigned rrhk_mice_x11_button(int number);                    /* an X11 button number as one of them, 0 for the others */
void rrhk_pointer_draw(SDL_Renderer *renderer, const SDL_Rect *dst);
/* The border a camera gun looks for (D41): pixels the picture leaves free at each edge of the output, 0 for none; and its drawing,
 * over everything else of the frame, menus included. */
void rrhk_border_load(void);
/* D64 (rrhk_flash.inc, in rrhk_video.c): a trigger as the machine is given it; a picture a gun game draws to find its gun (1 white, 2 black, 0 the game's own). */
void rrhk_flash_trigger(int gun, bool fire);
int rrhk_flash_picture(const uint32_t *pixels, int width, int height, int pitch);
int rrhk_border_room(int output_height);
void rrhk_border_draw(SDL_Renderer *renderer);
/* A match's reticles (display only): gun `player` drawn at `pointer` (this seat's own aim) until the next call, NULL: at the
 * gun's pointer again; rrhk_pointer_reticle is where it is drawn. Playing alone, rrhk_pointer_sample shows each gun's own. */
void rrhk_pointer_show(int player, const RrhkPointer *pointer);
RrhkPointer rrhk_pointer_reticle(int player);
bool rrhk_reticle_shown(int player);        /* false: hidden by the player's choice, or a finger is what aims this gun */
/* The reticle on the screen (rrhk_pointer.c): its arms' length and width in screen pixels for a size of the gun page's row and the
 * height the picture is shown at, the same share of it on every machine. */
void rrhk_reticle_size(int size, int picture_height, int *arm, int *width);
/* A test run's capture of the output (RETRORECOMP_HOST_TEST_CAPTURE, rrhk_video.c), just before the present; nothing in play. */
void rrhk_test_capture(RrhkRun *run, SDL_Renderer *ren);
/* D47 (rrhk_motion.inc): a gyro's turn (radians, speed 5) and a touchpad's slide (its widths) as the movement of a pad's crosshair in the
 * machine's pixels (a picture `width` by `height` shown in `shown`): the same distance on the screen across and down. */
void rrhk_motion_to_picture(double turn_x, double turn_y, double slide_x, double slide_y, int width, int height, const SDL_Rect *shown,
                            double *dx, double *dy);
/* D47, rrhk_motion.inc: a pad's gyro and touchpad as a gun's aim or a game's mouse. The loop hands every event to rrhk_motion_event
 * and calls rrhk_motion_sync once a frame (the sensors on or off, the Bluetooth hint); rrhk_motion_load reads the rows' values.
 * A mouse game adds rrhk_motion_mouse's counts (whole, remainders kept) and buttons (1 left, 2 right) to its mouse;
 * rrhk_motion_page is the « Pointer » page of a mouse game. */
bool rrhk_motion_event(const SDL_Event *event);
/* D49, rrhk_pointer.c: a turn of the mouse's wheel is a gun's shot off the screen (the reload); every event passes here and goes on.
 * rrhk_pointer_wheel_shot: the samples of it still to give (for the self-test). */
void rrhk_pointer_event(const SDL_Event *event);
int rrhk_pointer_wheel_shot(void);
void rrhk_motion_sync(void);
/* G11 (Arthur, 6 December 2026): what the F1 page says of the special controls now (D50). rrhk_pointer.c fills the guns, rrhk_wheel.inc
 * (rrhk_wheel_now) the wheel. `gun_aim[g]`: what aimed gun g last; `gun_gyro` / `gun_touchpad`: its pad's gyro or touchpad rows are on and the
 * pad has one. `wheel_game`: a cabinet driven with a wheel or pedals (RrhkMachine.wheel). `wheel_in_use` / `pedals_in_use`: a wheel or pedals
 * set up in F2 > Wheel and pedals drive player 1. Valid with a menu open (the F1 page): it reads the settings and the last aim, not this frame. */
enum { RRHK_AIM_NONE, RRHK_AIM_MOUSE, RRHK_AIM_PAD, RRHK_AIM_DEVICE };
typedef struct {
    int guns;                          /* the guns the game reads now, 0 none (rrhk_gun_plugged) */
    int gun_aim[RRHK_GUNS];
    bool gun_gyro[RRHK_GUNS], gun_touchpad[RRHK_GUNS];
    bool wheel_game, wheel_in_use, pedals_in_use;
} RrhkSpecialNow;
void rrhk_special_now(RrhkSpecialNow *out);
/* The longest key cap an options row draws, in characters (« Ctrl+Umschalt+F1 », a computer's in German, R26): a longer key is drawn as
 * plain text, never cut nor copied past its buffer. */
#define RRHK_HELP_CAP_MAX 16
typedef char RrhkHelpCap[RRHK_HELP_CAP_MAX + 1];
/* The key cap an options row starts with, in `cap` (empty: none): a function key, M or `, after modifiers (« Ctrl+F3 »); returns its
 * text after the key. For the self-test too. */
const char *rrhk_row_key(const char *text, RrhkHelpCap cap);
void rrhk_kit_row_cap(int key, char *out, size_t size);    /* the same for the rows Sound and Max speed, on this keyboard and machine */
/* The F1 page (D66, rrhk_help.inc). A row: the key (`key` and `how`, RRHK_HELP_*; `action` 1 + the index of a control of `player`), its
 * cap as drawn and its text, both in the player's language. */
typedef struct { int section, key, how, action, player; bool accent; char cap[40], text[112]; } RrhkHelpRow;
void rrhk_help_draw(const RrhkMenuCtx *ctx);
void rrhk_help_top(void);                 /* the page opens at its first screen */
void rrhk_help_screen(int way);           /* Page Up, Page Down */
int rrhk_help_section(void);              /* the section lit on the tabs: 0 the keys, then RRHK_HELP_* */
const char *rrhk_key_label(SDL_Scancode key);               /* a key's name in the player's language; the next call overwrites it */
int rrhk_help_list(RrhkHelpRow *out, int max);      /* every key and control the page holds now, for the self-tests */
bool rrhk_kit_key_free(SDL_Scancode key);  /* events.c: no control and no combination has this key of the kit */
bool rrhk_restart_offered(void);          /* menu.c: this player may restart the game now */
bool rrhk_chat_opens(bool gamepad);       /* chat.inc: the key, or R3 + Select, opens the chat now */
bool rrhk_speed_free(int index);          /* events.c: no control of the game uses this pace combination's triggers */
void rrhk_wheel_now(int player, bool *wheel, bool *pedals);
void rrhk_motion_load(void);
extern const RrhkPage rrhk_motion_page;
/* What the kit asks of a pad's gyro and touchpad, in one place so that a self-test can stand in for a pad SDL cannot fake
 * (SDL 2.32's virtual pads have neither, nor a touchpad button): has a gyro, has a touchpad, is a Sony pad still in Bluetooth's
 * simple mode, turns its gyro on or off (0 when done), its touchpad is pressed, and whether the game's window has the focus. */
typedef struct {
    bool (*has_gyro)(SDL_GameController *pad);
    bool (*has_touchpad)(SDL_GameController *pad);
    bool (*simple_mode)(SDL_GameController *pad);
    int (*gyro_enable)(SDL_GameController *pad, bool on);
    bool (*gyro_on)(SDL_GameController *pad);
    bool (*pressed)(SDL_GameController *pad);
    bool (*focused)(void);
} RrhkMotionDevice;
extern RrhkMotionDevice rrhk_motion_device;

/* main.c (rrhk_saves.inc): the save menu, the first F2 tile. A row of slots at the bottom (the quick save first, which this menu
 * only loads, then numbered slots), each with the picture the machine showed when it was saved, pixel for pixel; Undo and Redo
 * above it on the left. Offered out of a session, on a machine that keeps quick states (not no_states). */
bool rrhk_saves_offered(void);
extern int rrhk_pack_refused;
bool rrhk_saves_slot_shown(int slot);  /* saves.inc: the page shows that slot's picture (the self-tests) */
void rrhk_pack_wait(void);
bool rrhk_pack_pending(void);           /* pack.inc: a packing behind the game runs (the self-tests) */
extern int rrhk_pack_test_delay_ms;      /* pack.inc: the worker waits this long first (the self-tests; 0 in a game) */          /* pack.inc: what F8 left to pack behind the game is written (the self-tests) */      /* pack.inc: packed states and pictures refused for a size their file could not give */
extern void (*rrhk_saves_test_stage)(int stage);   /* saves.inc: the self-test's kill points in a slot's save (NULL in a game) */
void rrhk_saves_open(void);              /* from the F2 tile: the slots read again from the disk */
void rrhk_saves_to_slots(void);          /* the slots have the focus again */
void rrhk_saves_key(SDL_Scancode key);   /* Left/Right: a slot or a button; Up/Down: the buttons or the slots; Enter: load or the
                                          * button; S: save in the slot */
void rrhk_saves_draw(SDL_Renderer *renderer);

/* D65, « Fit the picture »: the size (rrhk_input.c), the measure of the black borders (rrhk_video.c), the page (rrhk_fit.inc) */
void rrhk_fit_now(int *width, int *height); /* the window's pair or the full screen's, where the player is */
void rrhk_fit_set(int width, int height);   /* that pair, clamped; rrhk_fit_save writes it */
bool rrhk_fit_save(void);                   /* what changed since the last save; false: the settings could not be written */
bool rrhk_fit_game(void);                   /* D68: this game has its own framing ([<Console>.Frame] of the base file) */
bool rrhk_fit_game_keep(void);              /* the sizes now are this game's framing; false: no name or not written */
bool rrhk_fit_game_clear(void);             /* the framing goes, the sizes of the settings in use come back */
bool rrhk_fit_frame_press(void);            /* fit.inc: « Frame on this screen » at once (Ctrl+F4, the pad's row, the Display tile's Y) */
const char *rrhk_fit_said(void);            /* what the last one-press frame said, for 2.2 s (the tiles show it), NULL: nothing */
bool rrhk_game_key(wchar_t *out, size_t cap);   /* profile_switch.inc: this game's name in [<Console>.Frame] */
const char *rrhk_frame_key_name(void);    /* events.c: its name (« Ctrl+F4 », « Ctrl+Shift+F4 », « Ctrl+Alt+C ») */
extern bool rrhk_drawn_pad;                 /* touch.inc: the app draws a pad on the screen (arm64/android), and offers its « Touch pad » */
enum { RRHK_WAYS_CROSS, RRHK_WAYS_STICK, RRHK_WAYS_NONE };        /* the directions of that pad: its cross, a stick where the thumb lands, nothing (a gun game) */
int rrhk_touch_ways(void);
const char *rrhk_touch_ways_name(void);
void rrhk_touch_ways_next(void);
int rrhk_menu_state(void);                  /* touch.inc: for a pad drawn on the screen (arm64/android) */
void rrhk_screen_key(int scan, bool down);  /* padkeys.inc: a key of a keyboard drawn on the screen, from any thread */
bool rrhk_fit_held(void);                   /* events.c: a direction is held on the bar (the save and the looks' overlays wait) */
extern Uint64 rrhk_test_clock;              /* events.c: the checks' own milliseconds for a held direction; 0 in a game: SDL's */
int rrhk_fit_measure(int out_w, int out_h);  /* the size that drops the black borders, 100 to 150; 0: nothing to frame */
void rrhk_fit_open(void);                    /* from its row of the options */
void rrhk_fit_close(void);                   /* back to that row */
bool rrhk_fit_key(SDL_Scancode key);         /* true: the « Settings » row was pressed */
void rrhk_fit_draw(SDL_Renderer *renderer);
int rrhk_fit_selected(void);                 /* 0 settings, 1 width, 2 height, 3 scale, 4 frame, 5 reset (the self-tests) */
void rrhk_fit_tick(Uint64 now);              /* events.c, once a loop: the pad's right stick and triggers on the bar */
bool rrhk_fit_analog(void);                  /* the stick or a trigger moves a value now (the save waits) */
bool rrhk_fit_kept(int p);                   /* the bar was left with p's right stick or a trigger pushed: kept from the game until let go */

/* menu.c */
int rrhk_page_rows(void);
bool rrhk_device_row(void);          /* the selected row is the Gamepad row of a gamepad page */
bool rrhk_deadzone_row(void);        /* the selected row is the Stick dead zone row (a machine with analog sticks) */
int rrhk_page_scroll(void);          /* the first row an F2 control page shows (0 up to fourteen rows; past them it scrolls) */
int rrhk_graphics_rows(void);        /* the graphics rows: the machine's options, Filter, CRT style, CRT picture, Restore defaults */
/* D35: the looks' styles. The names are translated; next: the following style (step 1) or the one before (-1), kept and named. */
const char *rrhk_crt_style_name(int style);
const char *rrhk_lcd_style_name(int style);
/* D35, the 3D machines (the owner's row of 30 November 2026, « Image CRT »): the CRT looks over the picture as drawn at the
 * internal resolution (the default), or over the picture reduced to the console's resolution. [<Console>.Video] crt_picture. */
enum { RRHK_CRT_PICTURE_INTERNAL, RRHK_CRT_PICTURE_CONSOLE, RRHK_CRT_PICTURES };
const char *rrhk_crt_picture_name(int picture);
void rrhk_crt_picture_next(int step);
/* D35, « CRT mask » (26 December 2026): the size of the mask's stripes. A phone's own pixels are too small to be seen: the game's there. */
enum { RRHK_CRT_MASK_FIRST = RRHK_NO_WINDOW ? RR_CRT_MASK_GAME : RR_CRT_MASK_SCREEN };
const char *rrhk_crt_mask_name(int mask);
void rrhk_crt_mask_next(int step);
/* D35, « Curved screen » (Arthur, 30 December 2026): F3 walks the CRT looks in this form alone, and only this row changes it. The form
 * is the shown CRT look's own (filter 4 flat, 5 curved), else the one kept ([<Console>.Video] crt_curved; flat at first). */
bool rrhk_crt_shown(void);             /* the filter is a CRT look */
bool rrhk_crt_curved(void);
void rrhk_crt_curved_set(bool curved); /* kept for the next CRT look, written when the file says another */
bool rrhk_curve_toggle(RrhkRun *run);  /* the row: the other form of the look shown; false when the picture's texture fails */
void rrhk_look_style_next(bool lcd, int step);
void rrhk_crt_style_set(int style);   /* G9: the CRT style an F3 look sets, kept without a notice of its own */
void rrhk_lcd_style_set(int style);   /* the LCD style an F3 look sets (the soft or the real screen), kept quietly */
int rrhk_look_light(void);           /* video.c: about how much of the picture's light the filter keeps, of 100 (arm64/android raises the screen's) */
int rrhk_look_style(void);           /* the style of the look the filter shows: the CRT style, the LCD panel, or -1 for the LCD grid */
bool rrhk_filter_offered(int filter);   /* whether this machine offers the filter: the LCD on a handheld, xBR and Scale2x without a graphics page */
void rrhk_crt_pass_mask(int mask);       /* the pass's « CRT mask » (RR_CRT_MASK_*) */
void rrhk_crt_pass_detail(int detail);   /* the CRT pass and a 3D machine's picture (D35): 0 2D, 1 internal, -n console (mip n) */
/* An LCD style on the graphics card (scanlines.h rr_lcd_on_card) for the machine's panel; false: not drawn (the real screen then) */
bool rrhk_lcd_pass_draw(SDL_Renderer *ren, const uint32_t *pixels, int width, int height, int pitch, const SDL_Rect *dst,
                        int lcd_style, int panel);
void rrhk_crt_pass_prepare(SDL_Renderer *ren, int lcd_style, int crt_style, bool curved);   /* a run opening on a CRT look or an LCD style on the card compiles the card's pass first */
void rrhk_turn_page(int step);
/* The graphics or wheel page with the focus on its title (rrhk.on_title): a mark each side of the title, the ring's way. */
void rrhk_title_marks(const RrhkMenuCtx *c);
/* G3, G11 (Arthur, 6 December 2026): the head of the F1 page and of the options, RETRO-RECOMP centred in block letters and the
 * page's name (translated, or NULL) under it; their body starts at RRHK_TITLE_BODY. */
#define RRHK_TITLE_BODY 31
void rrhk_menu_title(const RrhkMenuCtx *c, const char *page);
void rrhk_menu_part_title(const RrhkMenuCtx *c, int y, const char *translated);   /* « GRAPHICS ──── », « IN THIS GAME ──── » */
/* The F1 page scrolls by whole rows; its height, the first unit shown and the room it has (units), for the self-test. */
void rrhk_help_scroll(int lines);
void rrhk_help_layout(int *height, int *first, int *room);
void rrhk_toggle_settings(void);
const char *rrhk_ctrl_keys(const char *text, char *out, size_t size);   /* a text naming function keys, with Ctrl+ before them while rrhk_fkeys_guest() */
void rrhk_hub_key(SDL_Scancode key);  /* the F2 tiles: arrows choose, Enter opens the page */
bool rrhk_hub_in_controls(void);       /* 1.9.0: the F2 Controls sub-page (the players' tiles) is open */
int rrhk_menu_place(void);                  /* the menu open now, the Controls tiles apart from the others */
int rrhk_menu_drawn(void);                  /* the one on the last picture */
Uint32 rrhk_quit_asked_at(void);            /* SDL_GetTicks when the question opened */
SDL_Rect rrhk_quit_box(void);               /* « Quit? », in the menu's units */
int rrhk_hub_selected(void);
int rrhk_hub_tile_of(const char *name);      /* the main page's tile of a kind by name ("saves", "options"...), -1: none */
int rrhk_hub_lines(int *counts, int most);   /* the tiles of each line, the first first; the number of lines */           /* the selected F2 tile, on the page shown */
const char *rrhk_hub_title(void);      /* the F2 header: "Menu", "Controls" on the sub-page (translated) */
void rrhk_quit_ask(void);            /* open "Quit?" (No selected) */
bool rrhk_quit_key(SDL_Scancode key);   /* a key on "Quit?"; true: Yes was chosen */
void rrhk_toggle_menu(int kind);     /* Help or Pause: open it, or return to the menu it was opened from */
void rrhk_close_menu(void);          /* Esc, B: back to the menu this one was opened from, or to the game */
void rrhk_menu_draw(SDL_Renderer *renderer);

/* options.c: the only file that includes game_options.h, whose settings are
 * one set of statics per translation unit. */
void rrhk_options_init(const wchar_t *console);
void rrhk_options_keyboard(const char *machine, int count);
bool rrhk_options_event(const SDL_Event *event, int *menu, bool binding_capture);
bool rrhk_options_quit(int menu);
bool rrhk_options_restart(int menu);
void rrhk_options_notice(void);           /* shows why a combination was not taken, once */
bool rrhk_options_quick_save(int menu);     /* 1.7.5: player 1's pad combination, once per hold */
bool rrhk_options_quick_load(int menu);
bool rrhk_options_component(int key, int button);   /* a key or button that belongs to a quit/restart combination being captured or held */
bool rrhk_options_autofire(int menu);       /* D44: player 1's pad combination, pressed once */
bool rrhk_options_look(int menu);           /* 15 December 2026: F3's look (a press) and F4's display mode (held 0.25 s) on player 1's pad */
bool rrhk_options_display(int menu);
bool rrhk_options_frame(int menu);         /* D68: player 1's pad combination, held 0.25 s */
bool rrhk_options_look_back(int menu);     /* 16 December 2026: the previous look on player 1's pad, a press */
bool rrhk_options_swap(int menu);         /* RrhkMachine.swap, on the pad */
void rrhk_swap_press(void);               /* events.c: it acts, in play */
/* 16 December 2026: every row of the table on keys the player chooses (rrhk_options.c). The row a real key press completes (the longest),
 * -1: none (Quit, Restart and Screenshot keep their own paths); whether its keys are no longer the default ones; the key the kit's own
 * handling knows it by (F8 for Quick save...); whether they hold Ctrl or Alt. */
int rrhk_hotkey_row(int key, Uint16 mod);
bool rrhk_hotkey_taken(int key, Uint16 mod);         /* options.c: a row's press that Quit, Restart or Screenshot took (dropped whole) */
int rrhk_hotkey_give(int key);     /* a control captured on a row's key alone takes it from that row (review M11); the row, -1: none */
int rrhk_hotkey_count(int row, int key, Uint16 mod);         /* how many of the row's keys the press completes, 0: none */
int rrhk_hotkey_old_row(int key, Uint16 mod, int *count);    /* a moved row whose default keys the press completes (review M5) */
bool rrhk_hotkey_moved(int row);
int rrhk_hotkey_key(int row);
bool rrhk_hotkey_chord(int row);
bool rrhk_hotkey_name(int row, char *out, size_t size);     /* the player's keys (« Ctrl+J », "" cleared); false: the defaults */
const char *rrhk_key_text(const char *text, const char *key, int row, char *out, size_t size);  /* a text naming a row's default key, as the player has it */
/* The texts that name a hotkey's key, each as the player set it (for the drawing and the self-tests): the Display tile's line, a save
 * slot's name (0: the quick save), the start's « F1: Help | F2: Menu » (its length), the gun's notice. */
void rrhk_hub_display_title(char *out, size_t size);
void rrhk_saves_slot_label(char *out, size_t size, int slot);
int rrhk_start_keys(char *line, size_t size, bool own_f1);
const char *rrhk_gun_hint(char *out, size_t size);
bool rrhk_free_key(int player, int action);   /* input.c: a control's key taken for a hotkey (« move it here? »), kept */
/* D44, the host-side actions' combinations (RrhkMachine.combo_actions). input.c: the action takes one; its buttons now as a mask, 0 none.
 * options.c: the buttons player p's pad holds (false: no event of that pad yet, or the window has no focus); a longer combination of that pad
 * around `pad`, whole in `held` or (whole false) bound at all; a row of the table that has exactly this combination and acts first. */
bool rrhk_action_combines(int action);
unsigned rrhk_action_pad(int player, int action);
bool rrhk_action_set_pad(int player, int action, unsigned pad);
bool rrhk_pad_mask(int player, unsigned *held);
bool rrhk_pad_longer(int player, unsigned pad, unsigned held, bool whole);
bool rrhk_pad_taken(int player, unsigned pad);
bool rrhk_alt_enter(const SDL_Event *event);        /* input.c, D45: the event is an Alt+Enter's; its press toggled the fullscreen */
void rrhk_toggle_fullscreen(void);
void rrhk_pad_unhide(int player);                    /* the player holds another pad now, or none */
void rrhk_keep_held_keys(void);                     /* input.c: a menu closed into the game: the keys and buttons held now are the menu's */
void rrhk_kept_update(void);                        /* input.c: each frame, what was let go since is the game's again */
bool rrhk_unpack_file(const wchar_t *path, size_t skip, void *out, size_t size);   /* pack.inc: a packed file's content (self-tests) */
void rrhk_pad_hide(int player, unsigned pad);       /* a combination of two buttons or more acted: kept from the game until all are up */
void rrhk_combo_hide(int index);                    /* the same for a row of the table held on player 1's pad */
void rrhk_pad_names(char *out, size_t size, unsigned pad);
void rrhk_action_combo_start(int action);           /* Enter on such a row of the gamepad page */
bool rrhk_action_combo_here(int action);            /* this row waits for its buttons */
void rrhk_options_audio(void *pcm, unsigned frames, int channels, int floating, int rate);
void rrhk_options_audio_reset(void);
bool rrhk_sound_toggle_mute(void);   /* M: flip, keep in the preferences, true when muted */
bool rrhk_sound_muted(void);
void rrhk_sound_hold(bool held);     /* the speed is not 100%: the output is silent */
unsigned rrhk_audio_device_serial(void);   /* moves when the output device asked for changes */
int rrhk_pages_count(void);                 /* the ring of every page (Left/Right, Tab, LB/RB), 3 December 2026 */
int rrhk_hub_pages_count(void);             /* the F2 tiles' numbering: players, the machine's pages, the options */
int rrhk_hub_pages_goto(int page, int *control);
int rrhk_pages_step_shoulders(const SDL_Event *event);   /* Tab, LB/RB only: the graphics and wheel pages */
int rrhk_pages_index(void);
int rrhk_pages_goto(int page, int *control);
bool rrhk_pages_open(int menu);
bool rrhk_pages_ring(int menu);      /* G5: a page of the ring, the F1 page included (its Left/Right turn it) */
int rrhk_pages_step(const SDL_Event *event);
int rrhk_option_page_event(RrhkRun *run, const SDL_Event *event);
void rrhk_option_page_draw(SDL_Renderer *renderer);
bool rrhk_hints_kept(void);                 /* this game records fallback hints: F12 does something (rrhk_help.inc) */
int rrhk_option_key(int row);               /* a row's key, 0 for none */
const char *rrhk_option_text(int row);      /* a row's text in the player's language, its key first (for the self-tests); the next call overwrites it */
void rrhk_option_select(int row);           /* the options list's selected row (F3 opens it on its first graphics row) */
int rrhk_option_count(void);                /* the rows of the options list */
int rrhk_option_index(int key);             /* the row of the options list whose key is `key`, -1 for none */
bool rrhk_option_idle(int row);             /* greyed, passed over by Up and Down: it sets a look the filter does not show */
int rrhk_option_part(int row);              /* D57: the part of a row, RRHK_PART_* */
const char *rrhk_option_note(int row);      /* the note under a row (English), NULL: none */
/* The F1 page's texts wider than their room at its last drawing (squeezed), and the first of them; 0: every one fits. */
int rrhk_help_overflow(char *first, size_t size);
enum { RRHK_PART_GRAPHICS, RRHK_PART_MISC, RRHK_PART_OPTIMISATIONS, RRHK_PARTS };
void rrhk_combo_start(int index, bool gamepad);
bool rrhk_combo_capturing_pad(void);     /* a gamepad combination waits for its buttons */
bool rrhk_combo_capturing(int index, bool gamepad);   /* this combination waits for its keys or buttons */
bool rrhk_combo_set(int index, bool gamepad);         /* this combination has keys or buttons */
void rrhk_combo_clear(int index, bool gamepad);
void rrhk_combo_value(char *out, size_t size, int index, bool gamepad);
const char *rrhk_combo_label(int index);
const char *rrhk_combo_hint(int index, bool gamepad);
void rrhk_menu_page_header(const RrhkMenuCtx *ctx, const char *title);
const char *rrhk_filter_name(int filter);
const char *rrhk_display_name(int mode);    /* "Windowed", "Pixel perfect", "Fit to screen", "Stretched" (translated) */   /* the translated name of a picture filter, as the options page shows it */
int rrhk_option_scroll(void);               /* the first line the options list shows (its parts' titles and notes are lines too) */
int rrhk_option_selected_key(void);          /* its key (SDL scancode or RRHK_KEY_*), 0 when none */
const char *rrhk_option_hint_shown(void);    /* the hint line the list drew last (its hint, a status, a row's message) */
bool rrhk_option_footer_one(void);
void rrhk_option_footer_text(bool computer, char *out, size_t size);   /* the footer on one line, in this language */
bool rrhk_option_footer_fits(const char *text);                          /* it fits the last line (228 units, as drawn) */          /* the options list's last drawing: its footer's hints on one line */
int rrhk_option_selected(void);             /* the selected row of the options page */

/* audio.c */
void rrhk_audio_open(RrhkRun *run);
void rrhk_audio_pause_output(RrhkRun *run);
void rrhk_audio_idle(RrhkRun *run);
void rrhk_audio_wait_room(RrhkRun *run);
void rrhk_audio_push(RrhkRun *run, int16_t *pcm, size_t samples);
void rrhk_audio_frame(RrhkRun *run);
unsigned rrhk_audio_queued(const RrhkRun *run);
bool rrhk_audio_reopen(RrhkRun *run);
SDL_AudioDeviceID rrhk_audio_device_id(const RrhkRun *run);
void rrhk_audio_pace(RrhkRun *run, Uint64 now);
void rrhk_audio_close(RrhkRun *run);
void rrhk_audio_set_base(RrhkRun *run, double base);   /* 1.7.7 (D30): machine_hz / refresh_hz while locked, else 1.0 */
double rrhk_audio_base(void);
unsigned rrhk_audio_gaps(const RrhkRun *run);          /* the sound's silences since it opened; always 0 for a machine with its own device */

/* ring.c: the callback-ring output (RRHK_AUDIO_RING). */
bool rrhk_ring_open(unsigned rate, unsigned channels, unsigned margin_ms);
void rrhk_ring_start(void);
bool rrhk_ring_reopen(void);     /* another output device: same ring, same reserve */
void rrhk_ring_submit(const int16_t *pcm, uint32_t count);
void rrhk_ring_clear(void);
void rrhk_ring_close(void);
SDL_AudioDeviceID rrhk_ring_device(void);
unsigned rrhk_ring_gaps(void);
void rrhk_ring_set_base(double base);   /* 1.7.7 (D30) */

/* events.c */
void rrhk_poll_events(RrhkRun *run);
void rrhk_menu_wait(unsigned ms);           /* events.c: between two pictures of a menu, ended by a press */
bool rrhk_waits(void);                      /* main.c: a menu or the pause, the machine waits */
void rrhk_events_watch(bool on);            /* while the loop runs: a keyboard that repeats by letting go and pressing again */
bool rrhk_set_filter(RrhkRun *run, int filter);
void rrhk_crt_pass_release(void);   /* D35 stage 2: the graphics card pass's resources, before the renderer goes */   /* a new texture for the filter, kept in the preferences; false: no texture */

/* main.c, 1.7.6 (HOST_KIT D29): a Linux game's launcher `<game>.desktop`, healed after its folder moved. The text: -1 not ours
 * (no X-RetroRecomp-Identity line), 0 ours and current (or a path too long to write), 1 ours and stale: `healed` (malloc'd) has
 * its Exec, Path and Icon lines for `exe`, every other byte as it was. The file (not on Windows): the same, read and written
 * atomically (mode 0755), then our line taken out of the folder's .hidden; -1 also for any failure. */
int rrhk_launcher_text(const char *text, size_t len, const char *exe, char **healed, size_t *healed_len);
#ifndef _WIN32
int rrhk_heal_launcher(const char *exe);
#endif

/* session.c: multiplayer (hostkit_session.h). rrhk_session_on is false unless the converter started the game in a session:
 * then and only then does any of the functions below do anything. */
extern bool rrhk_session_on;
bool rrhk_session_open(RrhkRun *run);          /* at open; false: the session could not start (the run stops, the reason said) */
/* Before the machine's frame: report the local pad, execute the worker's commands (silent frames included); 1: run the live
 * frame now with the session's port words, 0: nothing to run this iteration (waiting or paused), -1: the session ended. */
int rrhk_session_frame(RrhkRun *run, uint64_t input_frame);
void rrhk_session_frame_done(RrhkRun *run, Uint64 cost_ticks);   /* after the live frame ran */
bool rrhk_session_silent_done(RrhkRun *run);   /* a driven machine's silent frame just ended: not presented, not paced */
uint16_t rrhk_session_port(int port);         /* the word of a port for the frame being run */
Uint64 rrhk_session_period(Uint64 period);    /* the frame period with the worker's time sync applied */
double rrhk_session_audio_base(void);         /* the sound's factor under that time sync (rrhk_audio_set_base) */
bool rrhk_option_key_run(int key);            /* options.c: this key is the shortcut of a row that changes the run */
bool rrhk_session_paused(void);
/* The player asked to restart in a session: the host's request goes to the worker, which restarts every game at the same
 * frame (RRHK_RUN_RESET); a guest is told only the host can. true: the request was taken (the host). */
bool rrhk_session_restart(void);
void rrhk_session_state(bool load);          /* F8 / F9 in a session: the host's for everyone, this match only */
bool rrhk_session_states(void);             /* this seat is the host and its machine keeps the match's state */
void rrhk_session_close(RrhkRun *run, int reason);
/* input.c: the pad word of this PC's player as today's solo game reads it (player `player`'s bindings, autofire applied). */
uint16_t rrhk_local_pad_word(int player, uint64_t frame);
bool rrhk_control_key(const Uint8 *state, int player, int action);      /* the key of a player's control, in a state of rrhk_keyboard_state */
bool rrhk_local_pad_axes(int player, uint64_t frame, int16_t axes[RRHK_AXES]);   /* this PC's sticks, never the session's */
void rrhk_session_axes(int port, int16_t axes[RRHK_AXES]);                         /* a port's sticks of the frame being run */
/* chat.inc (in session.inc): the in-game chat of a session. rrhk_chat_event comes before every other handler; rrhk_chat_draw
 * after the menus and notices; the notices' line moves above the chat while it is open. */
bool rrhk_chat_open(void);
bool rrhk_chat_holds_word(void);               /* open, or closed with a key or button still held from then: neutral word */
void rrhk_give_key(SDL_Scancode key);         /* a key on « Give the controller » (the host, in turns) */
bool rrhk_bundle_offered(void);               /* a bundle's game, not in a match or a test run: « Switch game » (rrhk_bundle.inc) */
bool rrhk_bundle_key(SDL_Scancode key);       /* a key on its screen; true: another game was chosen, this one ends as Quit's Yes */
void rrhk_bundle_open_start(void);            /* the screen of covers at a bundle's start (RETRO_RECOMP_BUNDLE_START), once */
void rrhk_bundle_raise(SDL_Window *window);   /* after a switch, the new game's window to the front once (RETRO_RECOMP_BUNDLE_RAISE) */
bool rrhk_bundle_closing_asks_quit(void);     /* Esc / B on the screen opened at the start: ask « Quit? » */
bool rrhk_bundle_start_open(void);            /* the screen opened at the start is up (or « Quit? » asked from it): nothing else acts */
bool rrhk_bundle_event(const SDL_Event *event, bool ours, bool *running);   /* its keys and buttons first; true: the screen's */
bool rrhk_options_held(void);                 /* a key, button or trigger the combinations see held (rr_options_any_down) */
void rrhk_bundle_close(void);                 /* the run ends: covers' textures, the foreground handed on after a switch */
void rrhk_start_plates_again(void);           /* the opening plates once more (after a bundle's screen at the start) */
bool rrhk_turn_badge(void);                    /* the turn badge shown ([Interface] turn_badge, the options row) */
void rrhk_toggle_turn_badge(void);
bool rrhk_resume_offered(void);                /* D38: this game offers « Resume last session » (rrhk_resume.inc) */
bool rrhk_resume_on(void);
void rrhk_toggle_resume(void);
bool rrhk_relaunch_ask(SDL_Scancode key);     /* the host's « Change this option? » (session): true while asked, the key held */
bool rrhk_relaunch_asking(void);
bool rrhk_hub_take_restart(void);              /* the F2 Restart tile was chosen (once): the loop restarts as the combination does */
bool rrhk_chat_offered(void);                  /* a session is running: the F2 Chat tile and the keys are there */
void rrhk_chat_begin(bool grid);               /* open the entry (grid: with the on-screen keyboard) */
bool rrhk_chat_event(const SDL_Event *event);
void rrhk_chat_draw(SDL_Renderer *renderer);
int rrhk_chat_notice_line(void);
/* audio.c: take the machine's sound of the frame just run and drop it (a silent frame). */
void rrhk_audio_discard(RrhkRun *run);
#endif
