# Host kit contract (exported games)

Every exported game currently ships with its own player shell. The survey of
27 October 2026 measured five host code bases — about 12,900 host-side lines,
of which only about 2,100 are really shared — and 21 silent behavioural
divergences between them (local surveys `hosts.md`, `host-divergences.md`,
`duplicates-glm.md`; `file:line` references below point into those files and
into the tracked sources). This document is the contract for the common host
kit that replaces them: what the kit owns, the interface each machine core
implements, the one behaviour chosen for every divergence, the preferences
layout and migration, the fingerprint rules, and the migration order with its
verification.

The behaviour decisions were taken on 27 October 2026. Each one applies the
project rule for host divergences: one behaviour for every family, measured A/B
and documented when it lands (`PLAN.md` decision 3; `hosts.md:543-548`). Where
the code does not follow this contract yet, the page says "target", as
[STANDARDS.md](STANDARDS.md) does.

## 1. Purpose and scope

The kit owns everything a generated executable does around the emulated or
recompiled machine: window, video presentation, input, menus, languages, audio
output, quick-state and battery files, preferences, command line and headless
options, window title and fallback notices (`hosts.md:3-6`). The CPU, PPU and
sound cores are out of scope (`hosts.md:6`).

The machine core provides picture, audio samples, a pad word per player (plus
pointers), state blobs, battery blobs and honesty counters (`hosts.md:207-209`).
Everything else is kit.

The kit has two layers, split by what headless runs use; this split decides the
fingerprint role of every file (section 6):

* `native/hostkit/core/` — headless-safe, game role: ini and path access,
  atomic file writes, state container, battery container, input-script parser,
  report/trace writer, command line, frame hashing (`hosts.md:212-214`).
* `native/hostkit/shell/` — SDL, host role, never used by headless runs:
  window, renderer, filters, pacing, audio output, pads/keyboard/pointer,
  bindings, menus, notices, titles (`hosts.md:215-217`).

The kit contains no machine header and no machine licence text; it is MIT like
the existing shells, and the machine adapter is the only file that sees both
sides, so the per-file licence separation stays visible (`hosts.md:218-221`).
During the migration there is no change of user-visible file formats: legacy
ini sections, state magics and paths are kept by a legacy table in each
adapter; only new machines start with the new names (`hosts.md:222-224`).

The contract grows from the existing 16-bit machine contract: `rr16_*`,
28 functions with four implementations (`hosts.md:34-36`,
[retro_console16.h](../native/retro_console16.h)). The pieces that are already
common — menu canvas ([retro_menu.h](../native/retro_menu.h)), fonts, language
catalogue, filters, options framework, autofire, audio cushion/filter — are kit
material and move unchanged (`hosts.md:340`).

## 2. C interface

### 2.1 Machine contract (sketch)

Adapted from the survey sketch (`hosts.md:226-296`). Phase 1 compiles the part
of it that the four 16-bit machines need, with the machine functions still the
`rr16_*` link-time symbols: see [hostkit.h](../native/hostkit/hostkit.h) for the
table the adapters fill (actions, geometry, frame function, state and audio
accessors, and the hooks that stand where the `#if` branches were). The
`RrhkStateId` and `RrhkBattery` fields follow the comments at `hosts.md:278-281`
and arrive with phase 6; the sketch below is the target.

```c
/* native/hostkit/hostkit.h -- target shape; phase 1 implements the 16-bit subset. */
typedef enum { RRHK_DIR, RRHK_FACE, RRHK_SYSTEM } RrhkGroup; /* FACE = autofire-eligible */

typedef struct {
    const char    *name;          /* "Button 1" (English, translated by the catalogue) */
    const wchar_t *ini_key;       /* legacy key kept per machine */
    uint32_t       bit;           /* bit in the pad word given to run_frame */
    RrhkGroup      group;
    /* default bindings per player: layout-aware scancodes, controller buttons */
    SDL_Scancode             key[RRHK_MAX_PLAYERS];
    SDL_GameControllerButton pad[RRHK_MAX_PLAYERS];
} RrhkAction;

typedef struct {
    const uint32_t *argb;         /* last completed picture, 0xAARRGGBB */
    int stride, width, height;    /* visible area inside the buffer */
    int raster_height;            /* aspect / interlace row geometry */
    int display_width;            /* after pixel-aspect correction (CPS-1, X68000) */
    int row_density;              /* 1 progressive, 2 interlace */
    int rotated;                  /* vertical monitor (CPS-1) */
    int crop_left;                /* VDP blanking crop (SMS) */
} RrhkFrame;

typedef struct { int x, y; bool offscreen, primary, secondary, aux, start; } RrhkPointer;

typedef struct { uint64_t native, interpreted_main, interpreted_audio, interpreted_device; } RrhkCoverage;

typedef struct { /* quick-state identity: magic, ABI string, compatible ABIs, ROM sha, PAL flag */
    /* fields per hosts.md:278 */
} RrhkStateId;

typedef struct { /* battery/memory card: size + load + save-if-dirty; kit owns file + atomic write */
    /* fields per hosts.md:280 */
} RrhkBattery;

typedef struct RrhkMachine {
    /* identity and layout */
    const char *ini_section;      /* "MegaDrive", "SNES", ... legacy names kept */
    const char *console_name;     /* "Mega Drive": help text, title */
    unsigned    players, pointers;
    const RrhkAction *actions; size_t action_count;
    int    max_width, max_height; double frame_seconds;
    int    audio_rate, audio_channels;      /* source rate; the kit converts, not the core */

    /* lifecycle */
    bool (*init)(bool headless);
    void (*reset)(void);
    void (*shutdown)(void);
    /* one guest frame; pads[p] holds that player's action bits; false = machine asks to stop */
    bool (*run_frame)(const uint32_t *pads, const RrhkPointer *pointers);
    void (*frame)(RrhkFrame *out);
    size_t (*audio)(int16_t *interleaved, size_t capacity);  /* PCM of the last frame */

    /* quick state: payload only; the kit owns header, ROM/ABI binding, CRC, atomic
       write, rollback, F8/F9 timing and the "state ready" boundary */
    bool     (*state_ready)(void);
    uint8_t *(*state_capture)(size_t *size);
    bool     (*state_restore)(const uint8_t *data, size_t size);
    RrhkStateId state;

    const RrhkBattery *battery;

    /* honesty counters shown in title, help and reports */
    void (*coverage)(RrhkCoverage *out);

    /* optional capabilities (NULL when absent) */
    const void *extra_pages;        /* DIP switches, gun page rows */
    const void *extra_options;      /* F5 enhanced / flicker, F11 AES, GB palette */
    void (*poll_input)(void);       /* guest-driven refresh (SMS/GG) */
    void (*on_discontinuity)(void); /* after reset/load: flush the machine's resampler */
    const void *trace;              /* extra columns for --trace / --report */
    const void *libretro;           /* optional libretro-shaped cores */
} RrhkMachine;

int rrhk_main(const RrhkMachine *machine, int argc, char **argv); /* windowed or headless */
```

### 2.2 From `rr16_*` to the kit

| Today (`retro_console16.h`) | Kit contract | Note |
| --- | --- | --- |
| `rr16_init`, `rr16_reset`, `rr16_shutdown` (lines 52-53, 62) | `init`, `reset`, `shutdown` | same lifecycle |
| `rr16_frame(p1, p2)` (54) | `run_frame(pads, pointers)` | one pad word per player; a false return means the machine asks to stop (`hosts.md:268-269`) |
| `rr16_pixels` (55) with `rr16_visible_width/height`, `rr16_raster_height`, `rr16_display_width` (69-79) | `frame()` filling `RrhkFrame` | visible area and geometry travel together (`hosts.md:242-248`) |
| `rr16_audio` (60) | `audio()` | PCM of the last frame; the source rate is table data (`hosts.md:262`) |
| `rr16_state_file` (63) | `state_ready` / `state_capture` / `state_restore` + `RrhkStateId` | the kit owns the envelope (magic, ABI, ROM binding, CRC, atomic write, rollback); payload code stays in the adapters (`hosts.md:273-278`, 336) |
| `rr16_cartridge_save` (80) | `battery` | the kit owns the file and the atomic write (`hosts.md:280-281`) |
| `rr16_interpreted`, `rr16_native_entries` (56-57), `rr16_audio_interpreted`, `rr16_audio_cpu` (65-66), `rr16_device_interpreted` (50) | `coverage()` | one struct; the device counter drives the cartridge-device title state |
| `rr16_game_mode`, `rr16_player_x` (58-59), `rr16_trace_details`, `rr16_report_details` (74, 77, 82) | `trace` | extra report/trace columns (`hosts.md:291`) |
| `rr16_audio_fingerprint`, `rr16_audio_frame_fingerprint` (67-68) | kit frame/audio hashing | (`hosts.md:320-321`) |
| `rr16_input_frame` (18, 31) | guest-frame counter | autofire counts guest frames (decision D4; `hosts.md:128`) |
| `rr16_host_frame_limit` (19), `rr16_host_test_tick` (20), `rr16_host_discontinuity` (21, 32) | pacing hook, hidden-window test hook, `on_discontinuity` | (`hosts.md:290`) |
| `rr16_pause` (61) | kit pause/menu loop | (`hosts.md:316`) |
| `rr16_sdl_main` (64) | `rrhk_main(machine, argc, argv)` | the loop moves into the kit (`hosts.md:295`) |

### 2.3 Kit services

Shell, one implementation for every family (`hosts.md:307-316`): SDL init and
hints chosen once per OS, window, icon, saved window rect, filters (sharp, xBR,
Scale2x, scanlines, and the CRT and LCD looks of [D35](#d35)), integer and fit modes, one pacing loop with audio-lead
recovery, one audio output (callback ring, device-native format, optional FIR
source conversion, adaptive reserve), pad hotplug and slots, keyboard defaults
that follow the layout, one stick threshold, shift twin, autofire, quit and
restart combos, binding pages, gun/pointer mapping and reticle, F1 help
generated from the action and capability tables, F2 pages, options page,
notices, window title and fallback wording, catalogue lookup, pause/menu loop.

Core (`hosts.md:317-322`): ini access with one section schema plus legacy
readers, atomic writes, state container, battery container, one input-script
format (named actions from the adapter table), report and trace writer,
frame/audio hashing, and the command line (`--headless --frames --report
--trace --capture --input-script --save-state --save-at --load-state
--capture-every`, with machine extras forwarded to the adapter).

Machines that own their loop (the Master System and Game Gear guest, the Game Boy upstream platform, the NES
upstream runner) keep the loop and call the kit's functions instead of `rrhk_main`: the driven mode (`rrhk_open`,
`rrhk_frame_done`, `rrhk_close`, phases 4 and 5); a libretro-shaped
core is wrapped by a small `rrhk_libretro_machine()` helper so future
libretro-shaped machines provide a core and a short action table only
(`hosts.md:298-303`).

### 2.3b The menus by finger and with the mouse (1.20.0)

A page says where a press counts **while it draws**: `rr_menu_hot(ox, oy, unit, x, y, w, h, &row, value, key)` in the menu's units (`native/retro_menu.h`).
A press let go there puts `value` in `row` (NULL: no row), then sends `key` as the keyboard would (`RR_MENU_HOT_PAD(button)`: as a pad would; 0: nothing), so
a page keeps one way of doing things and needs no code for the pointer. `rr_menu_hints` makes each hint whose key it knows a button by itself, and
`rr_menu_scroll_marks` tells which way a list still moves. `native/hostkit/shell/rrhk_touch.inc` reads the finger and the mouse for every menu. An adapter's
own page (`pause_page`, `RrhkPage.draw`) adds one `rr_menu_hot` per row; without it the page only answers to its hints, keys and pads.
`rrhk_touched` is true while the player uses a finger: the panel takes 94 % of the window instead of 66 %, and the hints lose their key names.
Where the app draws a pad on the screen (`rrhk_drawn_pad`: Android), Misc has the row **« Touch pad: D-pad / Floating stick »** (Arthur, 27 December
2026), kept in `[<Console>.Video] touch_stick` (0 the cross, the default). While a gun is plugged the row says **« No D-pad / D-pad »** instead, kept in
`touch_gun` (0 no cross, the default): the finger that aims has the whole screen. `rrhk_touch_ways` tells the app, which reads it from its own thread. The
pad's drawing and its gestures belong to the app ([arm64](../arm64/README.md)).

### 2.4 Sticks, the graphics page, larger pictures, rumble and discs (1.7.0)

What the PlayStation needs (spec of 6 November 2026), written for every machine. Every field below is **off when an
adapter leaves it out** (0, `false`, `NULL`): none of today's adapters declares one, and the eleven machines behave as
before (same F3, same menus, same input, same pictures; measured in
[UPGRADES.md](UPGRADES.md#host-kit-analog-sticks-rumble-the-3d-graphics-page-larger-pictures-and-disc-change-170)). The kit reaches each new path only through its
field, so a machine that declares none of them pays no new per-frame cost (no allocation, no extra loop).

| Capability | `RrhkMachine` fields | Kit service | Player-facing |
| --- | --- | --- | --- |
| More controls | `RRHK_MAX_ACTIONS` 20 (12 before) | | a pad of up to twenty controls (a PlayStation's seventeen: four directions, four face buttons, L1 to R3, Start, Select, and the Analog button as a host-side action); the pad word stays 16 bits. An F2 control page shows fourteen rows at once (fifteen until 1.12.1: its last line then fell under the panel) and scrolls past them around the selected row (`^` and `v` at the right edge). A binding may be a trigger (on every machine since 1.7.5; the field `trigger_buttons`, which nothing read since, is gone) (`RRHK_PAD_LEFT_TRIGGER` 64, `RRHK_PAD_RIGHT_TRIGGER` 65: fixed values outside any range of SDL's buttons, stored as such, so a saved binding survives an SDL update), held past the D1 threshold, captured by F2 when pulled on the selected player's pad, shown by SDL's name (`lefttrigger`); a host-side row (`bit` 0) outside [D44](#d44) (the Nintendo 64's stick rows) refuses a trigger with the kit's notice "Reserved button or config unavailable" and keeps waiting for a button; only a trigger player 1 has **bound** is no longer a speed control (D12), as a bound key is no longer a shortcut; an unbound trigger keeps its speed control |
| Analog sticks | `analog_sticks` (1 or 2), `script_axes` | `rrhk_pad_axes(player, frame, axes[RRHK_AXES])`: LX, LY, RX, RY, -32768..32767, SDL's axes (Y down positive); false and centred without a pad | the left stick no longer drives the four directions on that machine (the d-pad does); a **Stick dead zone** row (0 to 30 %, Enter steps by 5 %, Delete: 0 %) at the end of each player's gamepad page of F2, `[<Console>.Gamepad.PlayerN] deadzone`, default 0 % (the raw values: the machine has its own calibration); a round dead zone, the travel left spread over the whole range, the length not clamped to the circle and each axis clamped to its own range, so a pad whose stick reaches the corners of a square still gives full scale on both axes there |
| Graphics page (D14) | `gfx_options` (`RrhkGfxOption`: name, `ini_key`, values, count, default), `gfx_option_count` (at most 12), `gfx_apply(option, value)` | `rrhk_gfx_override(machine, "key=index")` for `--gfx`, `rrhk_gfx_value(option)` | F2's options show them (F3 opened them until [D67](#d67), it walks the looks now): one row per option (Left/Right, or Enter / A / + and -, change it at once), the kit's **Filter** row (F3's looks without Scale2x and xBR, G9), **Restore defaults** (every option and the filter); Esc or B closes it, and the machine waits while it is open as in every menu; `[<Console>.Video] <ini_key>=<index>`, an unknown or out-of-range value keeps the default (`ini_key` must be plain ASCII: it is also the `--gfx` name and the timing report prints it with `%ls`, which glibc converts by the locale); the F1 line says "F3  Picture" (since D67); the Filter row adds "(not at this size)" when the chosen filter does nothing at the current size (xBR works up to 1024 x 1024 pixels of picture, scanlines need a window at least twice as tall as the picture's rows) |
| Larger pictures | `pixel_pitch` | `rrhk_picture_limit(&w, &h)`: the renderer's largest texture (`SDL_RendererInfo`, 0 when SDL states none) | the texture grows when `visible_width`/`visible_height` pass it (never shrinks during a run); `max_width`/`max_height` are then the opening size only; Scale2x is left out for a picture past half the limit, or when its buffer cannot be made; a store that cannot grow (no texture, no Scale2x buffer) keeps its texture and buffer as they were, shows the part that fits, and is not tried again until the picture's size changes |
| Options page | `option_rows` (as before) | `rrhk_option_row` | the page shows fourteen rows at once (what `game_options.h` draws) and scrolls past them around the selected row, `^` and `v` at the right edge; every page of 1.6.9 has at most fourteen rows and is handed over whole, as before; the kit keeps up to 32 rows, and a row past them is not shown with a line on stderr (never silently) |
| Rumble | `rumble` | `rrhk_rumble(player, low, high, milliseconds)` through `SDL_GameControllerRumble` on the pad of that player | a **Vibration: ON/OFF** row on the options page of F2, shared by every machine that vibrates, `[Manettes] rumble`, default on; off stops a vibration in progress; nothing without a pad or headless; never fed back to the machine |
| Discs | `host_media` (1 + the index of a host-side action, `bit` 0, like `host_pause`), `media_count`, `media_current`, `media_select(index)` | | the action's key or button (the adapter's default, bindable in F2 like any action) selects the next disc in play (after the last, the first) and shows **"Disc 2/3"** for 1.8 s; a refused change names the disc in place; nothing happens in a menu |
| Actions the machine handles itself | a row of `actions` (`bit` 0, or read another way) | `rrhk_action_pressed(event, action)`: the players who pressed it in this event, as bits, in play only, a repeating key not counted. `rrhk_action_held(player, action)`: held on the keyboard while the window has the focus, or on that player's gamepad | the PlayStation's Analog button and the Nintendo 64's Stick actions; bindable in F2 like any action. An adapter reads these calls, not `hostkit_internal.h` |

Rules:

* **When `gfx_apply` runs.** Between two frames, never inside `run_frame`: once per option when the window opens, then at each
  change and at Restore defaults. The values at opening are the saved ones, except in a **hidden-window test run**
  (`RETRORECOMP_HOST_TEST_FRAMES`), which always starts from each option's default; `--gfx` (passed to the kit with
  `rrhk_gfx_override` before `rrhk_main` or `rrhk_open`) wins over both for that run and is not saved. Headless runs never open
  the kit: their adapter applies the defaults itself (and its own `--gfx`, for a capture). The timing report
  (`RETRORECOMP_TIMING_REPORT`) records the set in force: `"gfx":{"<ini_key>":<index>,...}`, written only by a machine that
  declares options. The page is shown over the last picture; a machine that wants the change seen before the page closes
  renders it at its next frame.
* **Pictures.** With `pixel_pitch`, `pixels()` holds `visible_height()` rows of at least `visible_width()` pixels,
  `pixel_pitch()` pixels apart; only that area is uploaded. `pixels()` may return NULL, or the visible size be 0 x 0, while a machine has no
  picture yet (a session reopened under a menu, before its first frame): the kit shows the game's area black under every filter
  and reads nothing (1.7.7; xBR and Scale2x crashed on it before). **Aspect** is the existing pair `display_width()` /
  `raster_height()` (the shape the picture is shown at, as the CPS-1 and the Mega Drive already report it), not a new hook: a
  picture of 368 x 240 shown at 4:3 reports `display_width` 320 and `raster_height` 240, the same picture at a 2x internal
  resolution reports 736 x 480 visible and the same 320 x 240, and the kit's rule (D2) keeps whole multiples of the raster
  where they fit and the aspect in Fit mode. A machine with an aspect of its own places the picture with `game_rect`, as the
  X68000 does.
* **Replays.** `script_axes` lets a machine that replays a script inside the window hand `rrhk_pad_axes` the recorded axes
  (returned as they are, no dead zone); the script format and its writer are the machine's (`random_routes.SCRIPT_WRITERS`).
* **The X68000's drive keys** (Ctrl+Alt+Page Up/Down, Backspace: two drives, both directions, eject) stay in
  `rrhk_computer.inc` and do not go through `host_media`: one "next disc" action cannot express them without changing the
  X68000 and the Amiga, so the two stay apart.
* **Twenty actions.** Every array of the kit sized by `RRHK_MAX_ACTIONS` (the bindings, the autofire states, the kit's default
  keys of players 3 and 4) only gains entries that stay empty for a machine with fewer actions, and every loop runs to the
  machine's `action_count` or treats an empty entry as no key; the preferences keep their names (`<Console>.Keyboard.PlayerN`
  action names, the X68000's `p<player>_key<index>` and its `player.cfg`), so a file of 1.6.9 reads the same. A host-side action
  (`bit` 0, Pause/Menu, Change disc, Analog) is matched by a button press, not by a trigger.
* **Not in this step**: the optional "keyboard drives the left stick" row of the spec (no machine asks for it yet).

ROM-free check: `tools/hostkit_capabilities_selftest.py` (`tests/test_hostkit_capabilities.py`) runs the real loop on a fake
machine of `tools/hostkit_capabilities/checks.c` (eighteen controls: a PlayStation pad and Change disc) with one virtual
controller that records its rumble: the sticks and the dead zone row, the scrolling F2 page, the triggers as L2 and R2 (held,
captured, read back, no speed control) and as speed controls again without `trigger_buttons`, the graphics page (keys, apply, persistence, an out-of-range value, a test run, `--gfx`, the timing report), the
picture at 1x, 2x and 4x with and without Scale2x read back from the renderer, rumble and the Vibration row, the Change disc
key and button, then the same machine with every new field left out (F3 cycles the filters, the left stick is the
directions, no dead zone row, no rumble, no disc).

### 2.4b Timing a game: the report and a played scene

Diagnostics for the timed passes of [PERFORMANCE.md](PERFORMANCE.md). A player's game writes no report and plays no script: both need the
variables below, and the script needs a hidden-window test run besides. Host CPU cost only: never a latency.

* **The report** (`RETRORECOMP_TIMING_REPORT=<path>`, any game, written when it closes). `sections` holds the seconds and the longest frame
  of each part. `main_thread_cpu_seconds` is what the main thread worked from the start of each iteration to its picture's present, without the waits for
  a driver and without the pacing: on Linux the thread's CPU clock; on Windows x64 the thread's cycles, turned into seconds with the rate of
  the time stamp counter over the run (`GetThreadTimes` moves by steps longer than a frame). A core's clock that changes does not change it; a
  spin wait counts as work. `work_ms` is the spread of the **whole frame's work** (`engine_and_delivery` + `audio_queue` + `drawing`, the published figure):
  `median`, `p95`, `p99`, `max`, and `over_the_frame`, the frames whose work was longer than the machine's frame. At most an hour of frames is kept. A hidden-window test
  run also lists them (`work_frames_ms`), so that a tool can leave a boot out.
* **A played scene** (`RETRORECOMP_HOST_TEST_INPUT=<path>`, with `RETRORECOMP_HOST_TEST_FRAMES`): `rrhk_script.inc` plays a script of the controls instead of
  the attract mode. One change a line, `FRAME PLAYER CONTROLS [LX LY RX RY]`: the frame is the machine's input frame, CONTROLS are the
  action table's preference keys joined by `+` (`-`: none) or the machine's pad word (`0x1f`, as a conversion's routes hold), the sticks run from -32767 to 32767. A line holds until the player's next one. While it plays, the kit's pad
  words and sticks come from it alone (no keyboard, pad or autofire). A control the machine does not have, or a wrong line, refuses the run. A preference key that holds a blank (the Amiga's and the Atari ST's « Button A », the MSX's « Trigger A ») cannot be named here:
  give the pad word instead. Not covered: a computer's
  keyboard, a gun, a mouse, and the host-side actions (bit 0).
* **An unpaced test run** (`RETRORECOMP_HOST_TEST_UNPACED=1`, with `RETRORECOMP_HOST_TEST_FRAMES`): the frames run back to back, each
  one still run and presented; only the wait for the next 60 Hz period goes. The host kit's self-tests ask for it, because their
  scripts count frames, not seconds. A check that measures the pacing (the timing report's `work_ms` in the capabilities
  self-test) turns it off for its own run. Never read outside a test run. The session's ending message (3.5 s) can be shortened
  only at build time (`RRHK_SESSION_ENDING_MS`): the session self-test's fake builds with 200 ms.
* **A silent test run** (`RETRORECOMP_HOST_TEST_NO_AUDIO=1`, with `RETRORECOMP_HOST_TEST_FRAMES`): no sound device is opened, on the kit's two
  paths and, since 14 December 2026, in `native/audio_output.inc` (the Z80 machines). Never read by the two outside a test run. The Mega Drive's own device (`md_backend.c`)
  obeys it in play too, for a comparison asked for by hand ([LINUX.md](LINUX.md)). A game exported before that date still sounds: a script that starts one also sets `SDL_AUDIODRIVER=dummy`.

ROM-free check: `tools/hostkit_capabilities_selftest.py` (a scene on the fake machine, thirteen scripts refused, the thread's CPU with and without waits, the percentiles).

### 2.5 Multiplayer sessions (session ABI 11)

A game is in a session only when the converter's worker starts it with its two pipes (`RETRORECOMP_NETPLAY_PIPE`,
`hostkit_session.h`); alone, none of this runs and the only cost is one flag test a frame. In a session the game decides
nothing: once a frame it reports its local pad (LOCAL) and runs what the worker says (RUN, live or silent), saves and loads
snapshots of its own ring, gives digests, pauses and shows notices. The rules a machine's adapter follows, with the fields
of `RrhkMachine` that carry them:

| Field or call | What the machine gives |
|---|---|
| `digest` | its deterministic state as named fields in a fixed byte order, the same on Windows and Linux. Without it the machine is not offered. |
| `snap_bound`, `snap_save`, `snap_load` | the whole state that decides future frames, in memory, no allocation per call, valid after any frame and complete at once on load (the kit may ask a digest or a save right after a load). With them the match can play on the rollback tier and the host's F8 / F9 work for everyone; a machine whose frames are too heavy to run again
says `netplay_rollback = False` in its profile and plays the delay tier with its snapshot (the Mega-CD, the 32X). Without them, the delay tier and no F8 / F9. |
| `run_frame` | every input of the frame, players 3 and 4 included (`rrhk_pad_word(2/3)`), is read here: a silent frame calls `run_frame` only, never `before_frame`. |
| `driven` | a machine whose guest owns its loop takes silent frames too: `rrhk_frame_done` returns as for a live frame, the guest runs one frame, and its next `rrhk_frame_done` ends it without a picture. It must call `rrhk_frame_done` on a complete state. |
| `side_effects` | cartridge-save writes, recordings and rumble only when allowed: never in a silent frame, never on a guest. |
| `session_options`, `session_option` | the run-changing options as `key=value` lines: the host's go to every seat at SETUP; a guest's rows and F-keys of those options are refused, and the host's change starts the match again (session ABI 9, D32). |
| `session_save`, `session_save_put` | the game's own save image (battery, EEPROM, memory card, save files): the host's is handed to every guest before SETUP and played in memory only. `session_save` is also read out of a match, by rewind and by Resume last session (D38): it must change nothing. |
| `session_begin` | the session's clock (1 January 2000 UTC on every seat) for a machine with a real-time clock, at SETUP and after a restart. |
| `stick_actions` | the actions that push the left stick from keys: the kit folds them into the sticks this PC sends (sticks travel as int8, the original pads' precision). |
| `session_no_restart` | a machine whose restart relaunches its process: the kit refuses the restart in a session with a notice. |
| `rrhk_session_ports()` | the ports of the session, for an extra-player adapter plugged only when the session needs it (a multitap). |

A light gun's aim and a computer's mouse are carried since session ABI 10 (each seat's pointer, with its buttons). A computer's keyboard bindings
feed the pad words like a pad's; the computer adapter gives its guest no key of this PC in a session. The public page is
[MULTIPLAYER.md](MULTIPLAYER.md).

Since session ABI 11 a match that runs takes a player or a spectator. The host's game hands over its state (EXPORT: now, or its
ring's snapshot of a confirmed frame, behind the kit's header: magic, ABI, machine, frame, bound, length, token, checksum); a late
player's game gets it before SETUP (STATE_IN), and SETUP_LATE checks every field before `snap_load`, then catches up with silent
RUNs. During that catch-up each silent frame re-arms its LOCAL, so the last one reports the frame it will run live. A spectator
(SETUP_WATCH) plays no port and its LOCALs count for nothing. So a machine needs nothing more than `snap_bound`, `snap_save` and
`snap_load`, valid on another PC's state; whether that holds is the per-machine late-join proof
(`tools/session_late_join_selftest.py`). A machine whose snapshot holds things of its own process (a fiber's stack, host
pointers: the Mega Drive's) gives three optional fields instead, `image_bound`, `image_save` and `image_load`: its portable
state, used for the export and the late load only (rollback keeps `snap_*`). NULL keeps the snapshot as the image, and HELLO the
same bytes as before; set, HELLO ends with the image's bound (what the room's cap reads), `image_save` may answer 0 at a frame end
where its state is not ready (the export is asked again at the next frames, up to 30), and the export of an older ring frame goes
back to that frame's snapshot, saves the image and comes back to the live state exactly, all in the same process. The kit checks
an image's header and checksum before `image_load` sees a byte, as before `snap_load`. The header names the machine, not the
game: the lobby's check (both PCs answered « same »: stamp and ROM) is what makes it the host's game for an honest host, and the
checksum is no secret (a hostile host recomputes it), so a machine's loader must take any body that passes the envelope without
a crash: refused, or loaded and run (the hostile-body cases of the late-join proof). `RRHK_NOTICE_SEAT` (a spectator
promoted in place) is reserved and **unused**: a spectator invited to play is let in again as that seat (a fresh export and
catch-up, shown as a short « joining »), so a peer is always one seat.

### 2.6 The on-screen keypad (adapter side)

A controller with a keypad (the ColecoVision's twelve keys; later the Atari 5200's, the Intellivision's) gives a gamepad
player a small grid over the picture: the open row (gamepad Y by default, never Back, which is in Restart and the chat's
chord) opens it, the D-pad moves, A holds the selected key, B closes it, and the game keeps running. It is
`native/hostkit/adapters/rrhk_keypad.inc`, which an adapter includes and calls from hooks the shell already calls
(`event`, `action_held`, `before_present`, and its own `reset` and quick-state load), so a machine that uses it moves no
other machine's host stamp. What reaches the game is the pad word only: each key is an ordinary action row whose `bit` is the
key's code, and the open row's bit is a flag the keypad holds while open and, after closing, until every button of that pad
is released; the machine's input mapping takes the flag as « this pad's stick and fire buttons are not the game's ». So
rollback, the digest and a session need nothing more. A menu, the Pause, another seat's pause, the chat, a restart or a
quick-state load closes it; in turns, a seat without the controls cannot open it. Its title and hint are the
catalogue's; the help line names the button or combination player 1 has bound. `tools/hostkit_keypad_selftest.py` checks it ROM-free. The ColecoVision's
adapter (`rrhk_coleco.inc`) is its first user: each key's `bit` is the code of the four keypad lines it pulls (bits 6-9 of the word: two keys held
merge, as on the real keypad), the open row's bit is bit 11, and the machine masks the stick and the fire buttons while it is set; the group
`shares:hostkit_keypad` names the file for the machines that include it, and the machine's build stages it beside its adapter.

An adapter's own words are in the catalogue like the kit's: a row in `assets/locales/*.json` (`runtime`), `tools/build_languages.py`, then `rr_tr`. The
rows some adapters kept in their own file, so that a new word moved no other machine's host stamp (`rrhk_text.h`, 22 November 2026, and the
Amiga's own table), joined it in the release after 1.12.1.

**A machine added after 1.15.0 keeps its own words apart** (stamps after 1.15.0, P4; Arthur, 7 December 2026). The shell's catalogue
(`native/runtime_catalog.inc`) is a host input of every machine, so a word added there moves every host stamp. A word only one
machine's adapter uses goes in the locales' section `runtime:<group>` (the group is the adapter's name), which
`tools/build_languages.py` writes to `native/hostkit/words/<group>.inc`; the adapter `rrhk_<group>` includes
`"hostkit/words/<group>.inc"` (`hostkit.stage` copies the table named after the adapter), names it in its `RrhkMachine` (`.words = RR_WORDS_<GROUP>_ROWS, .word_count =
RR_WORDS_<GROUP>_COUNT`), and `rr_tr` searches it after the shell's catalogue: one lookup, two tables (`rr_words_add`,
`native/retro_menu.c`), never a second lookup. The table is a host input of the machines that include it only. A word both the
shell and a group would hold is refused by the generator, and a group's word named by any other file fails
`tests/test_languages.py` (it would stay in English there). The Amiga, ColecoVision, Amstrad CPC and MSX adapters' own words
(3 December) are in their groups since 1.15.0; a word several adapters share (the keypad, the computers' pieces) stays in
the shell's catalogue.

## 3. Behaviour: one rule per divergence

Decisions (project owner, 27 October 2026; D9, D10 and D11 on 28 October 2026), each applied as contract behaviour. A
standing rule of the maintainer (28 October 2026): **every host behaviour rule decided for one machine applies to the
X68000 too, without asking again**.

* **D1 — Stick dead zone 16000** for all families.
* **D2 — Windowed scaling: integer scale, centred**, for all; stretch exists
  only in a declared fullscreen mode.
* **D3 — Windows shell set for all families on Windows**: D3D11 renderer hint,
  joystick thread, per-monitor DPI, remembered window position/size.
* **D4 — One autofire behaviour**: `rr_autofire` semantics (each new press
  starts on, per button, guest-frame based) for all, X68000 included. Settled for the X68000 on 28 October 2026 ("same
  rules on every machine", maintainer): its face buttons follow the common rule exactly, a key or a mouse button bound
  to such a button *is* that button, and no X68000-specific pulse remains (open question 5).
* **D5 — One audio delivery model**: callback ring for all.
* **D6 — F8/F9 always deferred** to a safe frame/CPU boundary.
* **D7 — Preferences in English sections and keys** for all (the layout of
  section 4), reading the old keys (SMS/GG French ones included) when the new
  key is absent, never deleting user settings.
* **D8 — One voice**: window title texts and the "physical latency unmeasured"
  honesty line identical for all families; fallback always shown per CPU and
  per cartridge device.
* **D9 — F2 gamepad capture takes the selected player's pad only** (28 October
  2026, Arthur), for every machine: a press on another connected pad is ignored
  while a row waits for a control.
* **D10 — One autofire notice** (28 October 2026, Arthur), for every machine:
  F6 shows a short pop-up, "Autofire ON" / "Autofire OFF", about 1.8 s like the
  shell's other notices, from the shared eight-language catalogue.
* <a id="d11"></a>**D11 — Pad slot policy: Automatic by default, a Gamepad row per player** (28 October 2026, Arthur), for every
  machine. By default pads go to players in plug order, the first free player. On each player's gamepad page of F2 a
  "Gamepad" row cycles Automatic, each connected controller (by its SDL name, numbered when two share a name) and
  None. Choosing a controller pins it to that player and takes it from the player that holds it, who falls back to
  Automatic among the remaining pads; None leaves that player without a pad (the keyboard still works, so player 1 on
  None and one pad gives keyboard for player 1 and pad for player 2). The choice is kept in the game's preferences
  (section 4): `device` is `auto`, `none` or the SDL joystick GUID, `name` the controller's name for display. A pinned
  controller that is not plugged in is shown as "disconnected", and hot-plug gives it back; two identical pads share a GUID and the first unclaimed one matches (the "#n" of the row is
  the plug order of the moment, not a saved identity: after a restart the first identical pad found goes to the first
  pinned player); every player keeps the pad it holds before a pinned player looks for a missing one, so unplugging one
  of two identical pinned pads never moves the other; an Automatic player never takes a pad pinned to another player
  while that pad's player waits for it. Setting a player back to Automatic deals the automatic players' pads again in
  plug order, as at the next start.
  **Hot-plug (27 November 2026, owner's report on Alex Kidd in Miracle World: a new pad, or the same pad on another USB
  port, reached the menus but never the game).** An unplugged pad frees its player at once. A pad plugged in takes back
  the player it left when that player is still free; any other pad goes to the first free player, so player 1 is filled
  first. A player whose pinned pad is missing is a free player too: another pad stands in for it (before, it waited for
  its own pad, and a game whose player 1 was pinned to a pad that had gone stayed deaf to every other pad), and the pinned
  pad takes its player back when it returns, the stand-in going to the first free player or to nobody; no other pad ever
  moves a player's pad away. A pinned pad is known by its model, the vendor and product of its GUID: the same pad on
  another port, under another Windows name or through another of SDL's drivers (RawInput, XInput) gets another GUID
  (another CRC, driver byte or version) and keeps its pin. A button binding belongs to the player, so a pad that comes
  back to its player plays with the bindings made in F2. In a multiplayer session only player 1's slot plays (the local
  seat): it takes a pad plugged in first, and when its pad is unplugged a pad another player holds moves to it. Checked by
  `tools/hostkit_players/hotplug.c` (SDL virtual pads attached and detached during play). The F2 binding of a player who has no pad shows "No gamepad for player N" instead
  of waiting silently (Esc still leaves). Keyboard and pad keep working together, and the stick, autofire and pointer
  rules are unchanged. This policy replaces the SMS/GG first-player toggle and pad swap, which went away when SMS/GG moved to the kit (phase 4, 1.6.3).

* <a id="d12"></a>**D12 — The Game Boy's former sound and speed controls, on every machine** (29 October 2026, maintainer: "same rules on
  every machine" means harmonising up, never removing a feature; this settles open question 10). Phase 5 had retired five things the
  upstream Game Boy shell offered behind keys no page listed; they are kit features, with their former keys and behaviour, on the nine
  machines:
  * **Fast-forward**: **Tab held** or the **right trigger** (player 1's pad since 1.6.9, any player's pad before, D13; past the stick threshold, D1): 250% of the machine's
    speed. **Maximum speed**: **backquote** (`SDL_SCANCODE_GRAVE`) or the **left trigger** toggles 500% until pressed again. Both ran at
    those ratios upstream (`GB_FAST_FORWARD_SPEED_PERCENT` 250, `GB_MAX_SHORTCUT_SPEED_PERCENT` 500), and the maximum wins over the hold.
    Only the pacing changes: the deadline of each guest frame is divided by the speed, the picture of every frame is still presented,
    the machine runs the same frames in the same order, autofire counts guest frames (D4), a quick state still waits for its safe
    boundary (D6) and the driven machines (Master System, Game Gear, Game Boy) are paced from the same call. A menu or a pause stops the
    machine at any speed. **Sound meanwhile is dropped**, as upstream played it only at 100%: the shell takes what the machine
    produced and throws it away (kit ring and queue), the machine is told to hold its own output through its `pause` hook (Mega Drive
    engine playback, the Master System and Game Gear device, the Neo Geo and CPS-1 resamplers) and the stage below also silences
    whatever still arrives; the output is cleared at each change of speed, so that it starts again clean at 100%.
  * **Mute**: **M** toggles, kept. **Volume**: 0 to 200% (100% is the machine's sound as it is), a row of the options page. **Output
    device**: a row of the options page, the system default or one of the devices SDL lists (the upstream panel's combo); a device
    that cannot be opened falls back to the default with a line on stderr, and a device unplugged while in use (SDL's
    `SDL_AUDIODEVICEREMOVED`) is replaced by the default, **on every machine**: the machines that own their device say which one it is
    (`RrhkMachine.audio_device_id`: the Master System and Game Gear output, the Mega Drive engine's `rr_md_audio_device_id`). A kit
    device that is gone (a queue closed after a failed push, a ring that could not open) is opened again through the opening path
    when another device is chosen. The cycle lists at most 32 devices (the rest of SDL's list is not offered). A choice **applies even
    when the preferences file cannot be written** (a read-only install): the page then says "Config unavailable", as F3 does, and the
    choice lasts until the program ends. All of it acts on what reaches the device, never on the machine, so the guest's own sound state is unchanged.
  * **Keys**: Tab, backquote and M are in no machine's default controls (checked on the nine action tables) and in no kit key; a key a
    player has bound to a control keeps that control (the shortcut is then off), they are not offered while a binding is being
    captured, nor to a machine that has the keyboard (`keyboard_pad` false: the X68000 in full guest typing, where the options rows
    remain), and a Tab pressed in a menu does not start a hold. A key that is part of the Quit or Restart combination (keyboard) is not a sound key
    either, as it is not the Pause key. Plugging or unplugging a pad ends a fast-forward held with a trigger (the slots are dealt again). The computers keep their **F5** fast loading (held: unthrottled, silent, about
    ten pictures a second with a moving « Fast loading » notice, never in a match); in game-shortcut mode the X68000's keyboard is not passed to the guest, so the three
    keys are free there. Documented in the F1 help of every machine (one line) and in [CONTROLS.md](CONTROLS.md#speed-and-sound).
  * **Where**: one sound stage, `rrhk_options_audio` (volume, mute, hold, then the audio filter), which every output already called
    for the audio filter: the kit's ring (NES, Game Boy), the kit's queue (Super Nintendo, Neo Geo, CPS-1, X68000), the Master System
    and Game Gear output (`audio_output.inc`) and, since 1.6.3, the Mega Drive engine's callback (`megadrive_audio.py`; this also makes
    the audio-filter row, offered there and never applied, work on the Mega Drive). The device is asked of the kit by every opener
    (`rrhk_audio_device()`); the machines that own their device reopen it through `RrhkMachine.audio_reopen` (Mega Drive, Master
    System, Game Gear) and attach the stage through `sound_ready`. Preferences: `audio_volume`, `audio_muted` and `audio_device` in
    `[<Console>.Options]`; the Game Boy's flat file of 1.6.2 (`audio.volume_percent`, `audio.muted`, `audio.device_name`) is read
    where they are absent.
  * **Not restored**: the upstream speed slider (10 to 500%, not kept between runs), the audio latency setting and the second binding
    of each button: it needs a second key and button per action in the contract (`RrhkAction`, the binding pages and the preferences),
    which is a contract change and a divergence of its own; it stays retired, and no other machine has it.

* <a id="d13"></a>**D13 — Nothing in the kit blocks a third or fourth player** (1.6.9, lead; the rule of D9 applied to play). The kit
  carries `RRHK_MAX_PLAYERS` 4 players; a machine exposes as many as its adapter's `players()` says (today the CPS-1 boards, up
  to four; the other adapters 1 or 2, as their hardware). Four rules hold for any machine, now or when an adapter raises its count:
  * **Player 1 owns the whole-game controls of a pad**: the gamepad Quit and Restart combinations (L3+R3, Start+Select by default)
    and the trigger speed controls (right trigger fast-forward, left trigger maximum speed) are watched on player 1's pad only
    (`rrhk_options.c` hides the other pads' buttons from the two checks of `game_options.h`, which is left unchanged because the
    Mega Drive and Super Nintendo quick-state keys hash it; `rrhk_events.c` for the triggers). On an arcade board
    Start+Coin is every player's normal play: before 1.6.9 any player's Start+Coin held one second restarted the game for everyone.
    This holds on two-player machines too: player 2's Start+Select no longer restarts. Player 1 without a pad has no gamepad
    combination; the keyboard combinations, Shift+F1, Esc, Tab and backquote remain. A trigger held on the pad player 1 had
    is forgotten when player 1 changes pads (hot-plug, the Gamepad row).
  * **Default pad buttons for every player**: a player whose pad column the adapter leaves empty (every entry 0, SDL's A) gets
    player 1's buttons (`rrhk_bind`), so pads 3 and 4 of a two-column table are laid out like pad 1, never all on A. A column the
    adapter writes (CPS-1's `PADS()`) is kept as it is.
  * **Default keys for players 3 and 4** when the adapter lists none and declares the rows (`table_players` 3 or 4): the kit's
    table in `rrhk_input.c`, physical keys with the same letters on QWERTY and AZERTY, clear of player 1's letters, player 2's
    numeric keypad and the kit's keys. Player 3: T/G/F/H (up, down, left, right), R/Y/B (the first three buttons), 3 (Start),
    7 (Coin); player 4: I/K/J/L, U/O/N, 4, 8 (Start and coin on the digits as in the arcade convention). The fourth to sixth
    buttons have no default key there (the keyboard has no clean room for them): F2 binds them. A key another player already has is
    never given twice, and after the preferences are read a default that a saved binding uses (a key saved before 1.6.9, a letter
    of player 1 on another layout) is dropped. Layout in [CONTROLS.md](CONTROLS.md#players-3-and-4).
  * **No silent duplicate in F2**: binding a key that another action already uses, of any player in play (the keyboard is
    shared), swaps the two actions' keys; binding a pad button another action of the same player uses swaps the two buttons.
    Both entries are written (`rrhk_assign`). An action a swap leaves without a key or button is stored as key 0 / button -1,
    which every machine reads back as "no binding" (only the X68000 did before 1.6.9). Since 1.7.6 every
    machine also clears a binding on purpose ([D28](#d28)).
  A ROM-free check runs the real loop with four virtual pads on a four- and a two-player CPS-1 adapter build
  (`tools/hostkit_players_selftest.py`, `tests/test_hostkit_players.py`).
* <a id="d14"></a>**D14 — On a 3D machine, F3 opens a graphics menu** (owner's decision of 5 November 2026; since [D57](#d57) the
  page's rows are the first part of the one options list, which F3 opens; **implemented in
  1.7.0**, see [section 2.4](#24-sticks-the-graphics-page-larger-pictures-rumble-and-discs-170)). On the 2D machines F3 cycles the
  picture filters (sharp pixels, xBR, Scale2x, scanlines; the CRT and LCD looks since [D35](#d35)) and shows the name for 1.8 s, unchanged. On a machine whose adapter
  declares graphics options (the PlayStation first, the Nintendo 64 later) the same key opens the kit's graphics page
  (`RRHK_MENU_GRAPHICS`), where the player switches the options of that machine's renderer (internal resolution, dithering,
  aspect ratio and the like), then the kit's own Filter row, then Restore defaults. The page is the kit's (one menu for every
  3D machine, declared by the adapter, no `if console ==`); each machine says which options it offers. An option that changes
  the guest's timing (CPU or disc speed, overclock) is never declared; headless runs, routes and gates use each option's
  default. **Since [D67](#d67) (15 December 2026) F3 walks the looks on these machines too**; their graphics rows are reached through F2,
  Options.
  **One exception, the Amiga's CPU speed** (owner's decision of 15 November 2026: asked « On autorise une option de vitesse
  processeur sur l'Amiga pour la 1.7.7 ? », « Oui, pour la 1.7.7 »; then brought into 1.7.6, « On pourrait peut-être fusionner la
  branche Amiga sur la 1.7.6 si elle est déjà prête. »). Some Amiga games are slow because they ask more of
  the CPU than the machine has (Fears, a chunky 3D engine, draws about one picture every 3.4 frames on the A1200 model), and an
  accelerator card was the real machine's answer. The row « CPU speed: Normal / x2 / x4 » is on F2's options page of both Amiga
  models, under the computers' keyboard row (`rrhk_amiga.inc`), Normal by default, kept per game; the conversion's checks, routes
  and state proofs run at Normal, and a quick state loads at the player's current choice ([AMIGA.md](AMIGA.md), section 2). It is
  not on the graphics page. **A second one, the Nintendo 64's CPU speed** (tried on 3 December 2026 on the owner's word, « fournir une
  machine virtuellement plus puissante »): the same row, the same rules
  (`rrhk_n64.inc`, [NINTENDO_64.md](NINTENDO_64.md), section 4). Older than both, the Neo Geo's « Enhanced mode (F5) », 24 MHz
  ([NEOGEO.md](NEOGEO.md)), is an option of the machine's own page. Another machine asking for one is a new decision.

* <a id="d15"></a>**D15 — F2 opens a menu of tiles** (owner's decision of 13 November 2026, 1.7.4), on every machine. One tile
  per page, with an icon: each player's keyboard and gamepad, the machine's own page when it has one (guns, DIP switches), the
  options. The arrows (or the D-pad) choose, Enter (or A) opens the page, Esc (or B) comes back to the tiles, and Esc on the
  tiles goes back to where F2 was pressed (the game, or the Pause menu); F2 closes everything at once. Under the tiles the kit
  names the selected one and, for a gamepad, the controller that player has. The pages themselves are unchanged in what they
  do (rows, bindings, combinations, the Gamepad row); Left/Right, Tab and the shoulder buttons still turn them. A page opened
  another way (a computer's Ctrl+Alt+O) closes as before; since D31 the pad's Options button (Guide) opens the tiles. **The main
  page since 7 December 2026** (Arthur, on a NES: five tiles and one under them): **Controls, Display, Options**, the machine's own
  pages (its DIP switches), **Saves** (D60), a match's tiles (Chat, Pass, Give, Sharing), **Restart, Help** (the F1 page, Arthur, 14 December 2026; Esc and B come back to the tiles)**, Quit**; F2 opens on Controls;
  the lines balanced and centred: one line up to three tiles, else as few lines of at most five as hold them, at least two, the
  first ones as full as the tiles allow (6: 3 + 3, 4: 2 + 2, 5: 3 + 2, 7: 4 + 3, 8: 4 + 4); past two lines the tiles scroll (D31).
  The Controls sub-page keeps four tiles a line (two players a line). The capabilities self-test checks the order and the lines on
  three machines (`hub_order_and_lines`).
* <a id="d16"></a>**D16 — "Quit?" before the game closes** (owner's decision of 13 November 2026, 1.7.4), on every machine.
  **Esc in play** and the **Quit combination** (L3+R3 held one second by default, half a second since [D67](#d67), or the player's own) no longer close the game
  at once: the kit asks **Quit? No / Yes** in its own menu, drawn like every menu (never a window of the system), with **No**
  selected. Left/Right (or the D-pad) choose, Enter (or A) answers, Esc (or B) cancels; the machine waits meanwhile, as in every
  menu. A combination still held after the answer does not ask again until it is released. The window's close button and a
  computer's Ctrl+Alt+Q still close at once, and a hidden-window test run (`RETRORECOMP_HOST_TEST_FRAMES`) has nobody to
  answer: it stops as before.
* <a id="d17"></a>**D17 — Notices are plates, and every game says its keys when it opens** (owner's decision of 13 November
  2026, 1.7.4). A notice (autofire, filter, language, quick state, disc) is a dark plate with a gold line, centred at the bottom
  of the menu grid and as wide as its text, instead of bare gold text over the picture; the keys it names are drawn as key
  caps. For about 4.5 s after a game opens, on **every machine** (two adapters showed a line of their own before), a plate
  gives **F1 Help, F2 Controls, Esc Quit**, and a second one what else a player must know first: on a **computer**, who has the
  keyboard (the game controls, or the computer alone: then only a gamepad plays and the help is at Ctrl+F1), and on a console
  the Quit and Restart combinations of player 1's gamepad when one is plugged in. Shown once per run of the program, never in
  a hidden-window test run, gone as soon as a menu opens; the keyboard's owner is **not** shown all the time. A row of the
  options page, **Start-up reminders: ON/OFF**, turns these opening plates off (`[Interface] start_help`, default on, shared by
  the games of the folder like the language; the other notices are not concerned). All of it is
  drawn on the window after the picture, like the menus: nothing is written in the machine's picture, so captures, hashes and
  routes are unchanged.
* <a id="d18"></a>**D18 — The look of the menus** (1.7.4): the Retro-Recomp mark and block letters at the head of the help,
  of the F2 tiles and of "Quit?", a small icon at the head of the control pages, the options and the graphics page; the keys of
  the help and of the hint lines as key caps (the existing texts are split at their `|` and `:`, no new wording); the control
  pages in two columns, the binding as a key cap; a gamepad button by the name printed on a pad (**L3 + R3**, **Select +
  Start**, **D-pad up**) instead of SDL's identifier ("leftstick"). F8 and F9 share one help line, so that the longest help
  still fits under the taller head. The art is packed rows in `native/retro_menu.c` (nine icons and 43 block letters, about
  1.3 KB of data; no image, no texture, no new file in a game's build). The five game languages are unchanged (no accents in
  games, as before).

* <a id="d19"></a>**D19 — A stretched fullscreen mode on F4** (owner's decision of 13 November 2026, 1.7.4), on every machine.
  F4 cycles window → pixel-perfect → fit → **stretched** → window: the stretched mode fills the whole screen and ignores the
  picture's aspect (a 4:3 picture on a 16:9 screen is widened). It is a choice, never the default. The kit decides it before the
  machine's own placement (`RrhkMachine.game_rect`: the Master System and Game Gear crops, the computers' aspect), so every
  machine has it with no adapter change: what the machine shows of its picture is unchanged, only the rectangle it is drawn
  into is the screen; a light gun's aim follows the same rectangle. `[<Console>.Video] display_mode` keeps its numbers (0 window,
  1 pixel-perfect, 2 fit; 3 is the new mode; anything else is the window, as before), so a value saved by an earlier release
  means the same mode. A machine that reads its former display key in `settings_loaded` and knows three modes (Master System,
  Game Gear, Game Boy) keeps the stretched mode all the same: the kit reads its own key again after that hook. F4 now shows the
  mode's name for 1.8 s (Windowed, Pixel perfect, Fit to screen, Stretched), as F3 names the filter.

* <a id="d20"></a>**D20 — A row icon on every row of the menus** (owner's request of 14 November 2026, 1.7.5), on every machine.
  Each row of the control pages, the options page and the graphics page starts with a 9 x 9 pictogram in the style of the F2
  tiles: the d-pad with an arrow for a direction, a ring with its letters for a face button (A, 1 to 6, L1, I to IV, the
  PlayStation shapes), Start, Select, Coin, Pause, Quit, Restart, Quick save, Quick load, the Gamepad row, the stick, and one
  per option (filter, display, autofire, language, fallback hints, audio filter, volume, sound, output device, function keys,
  start-up reminders, maximum speed, vibration, a computer's keyboard). Which icon is data: a control by its English name, an
  options row by its key, a graphics option by its name (`rrhk_menu.c`, `rrhk_options.c`). A row the kit has no picture for
  gets the generic gem, never nothing: today the machines' own option rows (F5 palette of the Game Boy, F5 sprite reduction of
  the NES and the Master System, F5 enhanced Neo Geo, F11 MVS/AES), the graphics options other than resolution, aspect and
  overscan, and controls such as "DIP switches"; an adapter names its own row's icon with `rrhk_option_row_icon` (the requests to
  the machines' specialists wait for 1.7.6). A page an adapter draws itself (the CPS-1 DIP switches, the computers' disk
  and mouse pages) can put one before its rows with `rrhk_menu_icon`. The icons are 31 packed rows in `native/retro_menu.c`,
  in the tiles' table (`RR_ICON_ROW_*`, about 2.3 KB), drawn after the picture like every menu; a long options row is narrowed
  rather than drawn past its box.
* <a id="d21"></a>**D21 — Quick save and Quick load on the gamepad** (owner's request of 14 November 2026, 1.7.5), on every
  machine with quick states. Player 1's pages get two more combinations after Quit and Restart: on the gamepad page they are
  bound like Quit (one button or several, Delete clears; L2 and R2 count as buttons, alone or in a combination, in every host
  combination: a trigger is pressed past the stick threshold of D1 and released under half of it, the kit's one trigger
  reading, `rr_trigger_step`; a trigger in a host combination is no longer a speed control), **unassigned by default** so that no existing game saves or loads by
  accident; on the keyboard page they show F8 and F9, which stay the keys and cannot be changed there. In play, a quick
  combination held **0.5 s saves** and held **1 s loads** (the owner's durations, one constant each: `RR_COMBO_SAVE_MS`,
  `RR_COMBO_LOAD_MS`; **0.25 s and 0.5 s since [D67](#d67)**), once per hold, through the same request and the same notices as F8 and F9; in a menu it does nothing.
  The guard is the hold: one quick slot means that a stray save destroys as surely as a stray load, so both need one and the
  load the longer. A binding equal to another combination of the same kind (Quit, Restart, the other quick one) was refused
  with "Already used by …" until 1.12.1; it asks to move it now (D42). Player 1's pad only, as Quit and Restart (D13). The four combinations are one table in
  `game_options.h` (`rr_combo_info`). Preferences: `[<Console>.Options] quick_save_pad` and `quick_load_pad` (button masks;
  missing means unassigned, so a file of an earlier release loads unchanged).

* <a id="d22"></a>**D22 — A machine's own row on a player's gamepad page** (owner's decision of 14 November 2026, 1.7.5).
  `RrhkMachine.pad_rows` (`RrhkPadRow`: the player, an English label, a few English values, `get`, `set`, an optional `icon`)
  puts rows of the machine at the top of that player's gamepad page, above its controls: a setting that belongs to that pad.
  Enter (A) chooses the next value, - the previous one, the machine applies and keeps it in `set` and shows its own notice if it
  wants one; Left/Right still turn the page. The row has the icon the machine returns now (`icon`, an `RR_ICON_ROW_*`), else the
  generic one. The first one is the Amiga's **Mouse port** on player 2's page (Auto, the last device used / Mouse / Pad 2),
  whose icon is a DB9 port seen face-on with the device plugged in now (`RR_ICON_ROW_PORT_MOUSE`, `RR_ICON_ROW_PORT_JOYSTICK`);
  the Atari ST can reuse it for its own port. Nothing changes on a machine that declares no row.

* <a id="d23"></a>**D23 — "Quit the game", the last row of the options page** (owner's request of 14 November 2026, 1.7.6; replaced by
  the Quit tile of F2, D31), on
  every machine on the kit. The options page (the one the pad's Start or Options button opens) ends with a row that asks the same
  "Quit? No / Yes" as Esc and the Quit combination (`rrhk_quit_ask`, No selected), for a player who knows neither, or whose
  keyboard belongs to the computer; No and Esc come back to the options page. The fullest pages (the computers: their keyboard
  row and F1-Fn keys; the Neo Geo: F5 and F11) reach fourteen rows with it, the window of the page: no machine scrolls. Its icon
  is a door with an arrow leaving it (`RR_ICON_ROW_EXIT`). Adventure (ScummVM) keeps its own menus.

* <a id="d24"></a>**D24 — The machines' own rows and pages have their icons** (1.7.6, the lead's exception of 15 November 2026
  for one-line calls in the adapters). Seven more row icons: palette, sprite, DIP switch, floppy, mouse, help, sliders. The
  options rows of the machines name theirs with `rrhk_option_row_icon` (Game Boy F5 palette; NES, Master System and Game Gear
  F5 sprite flicker; Neo Geo F5 enhanced, sprite, and F11 MVS/AES, a coin); the CPS-1 DIP page puts the DIP icon before each
  switch; the computers' shortcut page (Ctrl+Alt+H, `rrhk_computer.inc`: X68000, Atari ST, MSX, Amiga) one per line, a floppy
  for each of the machine's disk lines. The generic gem stays for the rows nothing names.

* <a id="d25"></a>**D25 — The pad's speed controls are combinations, and the graphics page has its entries** (owner's
  requests of 15 November 2026, 1.7.6). Fast forward (held) and Max speed (a press toggles it) join the table of the four
  combinations (D21) as two more rows of player 1's gamepad page: R2 and L2 by default, as the speed controls of D12 always were,
  movable and clearable (Delete), so that L2 and R2 can be left to the game; Tab and the backquote stay their keys, shown fixed on
  the keyboard page. A capture equal to another combination is refused (D21), so a trigger is the speed control's or another
  combination's, never both. As before, a speed combination on a trigger the game has (a control bound to it: the PlayStation's
  and the Nintendo 64's L2/R2) does nothing: the game wins. On a machine with a graphics page (D14, `gfx_option_count`), F2 ends
  with a Graphics tile (a 3D shape on a screen) that opens the page and comes back to the tiles, and the options page's F3 row,
  which already opened it there, says so ("F3 Graphics"; the filter is one of the graphics page's rows). No row is added: every
  options page still fits, Quit the game stays last. Replaced by D57: no Graphics tile and no graphics page any more, its rows are the Graphics part of the options.

* <a id="d26"></a>**D26 — Stick directions as inputs; player 1's keyboard defaults on S D F / E R T** (owner's requests of 15
  November 2026, 1.7.6). F2's capture takes a stick pushed on the selected player's pad (left or right, four directions:
  `RRHK_PAD_LSTICK_UP` .. `RRHK_PAD_RSTICK_RIGHT`, 66 to 73, stored as such) for any digital row, on every machine; in play it
  is held past the D1 threshold and released under half of it (`rr_trigger_step`). It only adds a press: a machine's own reading
  of the sticks (`rrhk_pad_axes`) is unchanged, and a host-side row (bit 0) refuses it, as it refuses a trigger.
  `RrhkAction.pad_label` names on the gamepad page what the pad does for a row it does not bind (the Nintendo 64's keyboard
  stick rows: "Left stick"). On the machines with few buttons (Master System, Game Gear, Game Boy, NES, Mega Drive, Super
  Nintendo, Game Boy Advance, Neo Geo, CPS-1/2, PC Engine) and the four computers' joystick buttons, player 1's buttons 1-3 are
  on S D F and 4-6 on E R T, by position (keys at the same place on QWERTY, AZERTY and QWERTZ; each machine keeps its order;
  SNES L/R on F/T, Neo Geo D on E); the PlayStation and the Nintendo 64 keep their tables. A saved key still equal to the row's
  former default on that layout (`RrhkAction.former_letter`) moves by itself; a key the player chose stays, and a default a
  saved key uses is dropped, never shared. The kit's players 3 and 4 move to I K J L + U O N and G B V H + C X 9.

* <a id="d27"></a>**D27 — A 16:9 screen format for the games' own widescreen mode; scanlines per line of the machine** (owner's
  decisions of 15 November 2026, 1.7.6). A machine whose games may draw an anamorphic widescreen picture (squeezed by their own
  16:9 option: the Nintendo 64's GoldenEye or Banjo-Tooie, some PlayStation games) declares `RrhkMachine.widescreen`; its
  options page then has a "Screen format: 4:3 / 16:9" row (default 4:3), kept per game (`[<Console>.Widescreen]`, one key per
  game title), and at 16:9 the kit shows the picture 16 wide for 9 high (`rrhk_game_rect`, from `raster_height`). Only the
  displayed rectangle changes: the machine, its picture, the menus and the notices are untouched, and the filters and scanlines
  follow the rectangle; a letterboxed "16:9" (black bands drawn by the game) needs nothing and gains nothing. The scanlines are
  drawn one per line of the machine (`raster_height`), no longer one per row of a raised internal resolution (`visible_height`):
  a 240-line game shown at 2x or 4x keeps 240 visible dark lines (the PlayStation specialist's finding). Since 1.11.1 (the
  owner's decision of 30 November 2026, D35 « The 3D machines ») a picture of more than 300 lines gets no dark lines, as the
  CRT looks' beams: interlaced and high-resolution modes had bands too fine for the screen, beating against its rows.
* <a id="d28"></a>**D28 — Any binding can be cleared; each control page can be restored** (owner's request of 15 November 2026,
  1.7.6: « pouvoir enlever un binding sans forcément en mettre un », on every machine). On every control page of every machine,
  Delete, Backspace or the pad's X on a binding row or a combination row (the speed controls included) clears it without a
  capture; it is written as cleared (key 0, button -1, a combination's 0) and the next start keeps it empty, never the default.
  The pad's X was already "clear" on the F2 rows that had one (the gamepad choice, the dead zone): it is not used to move or to
  confirm, so browsing with the D-pad, A and B never clears. The footer says it: "Enter: remap | Del/X: clear | Left/Right: page"
  (outside English the page part reads `</>` so the key caps fit); a combination's hold ("Hold quit combo for 1 second") moves to
  the status line. Every control page ends with **Restore defaults**: that player's keys (or buttons) as a first start gives them,
  each through `rrhk_assign` (a default another control holds swaps with it), on player 1's pages that page's combinations, on a
  gamepad page the dead zone; the gamepad choice and a machine's own rows (`pad_rows`) stay. Assigning "no binding" no longer
  takes anything from another row. A row with `pad_label` (a machine drives it from a stick: the Nintendo 64's Stick rows) shows
  "X / Left stick" when a button is bound there too, "Left stick" when not. The page's ^ and v scroll marks, drawn past the text
  width since 1.7.0 and so never seen, are drawn again.
* <a id="d29"></a>**D29 — Sticks are symmetric; a Linux game heals its own launcher** (owner's words of 15 November 2026, 1.7.6:
  « Oui, inclus-la » for the sticks, « qu'on puisse déplacer notre jeu sans que ça casse tous les chemins » for the launchers).
  `rrhk_pad_axes` gives -32767..32767: SDL's -32768 at a stick's left or top edge is given as -32767, before and after the dead
  zone (Beetle's DualShock turned -32768 into the opposite edge; Mupen64Plus-Next's `x*x + y*y` overflowed in the up-left
  corner); a replay's recorded axes are given as recorded. On Linux, at start (`open_run`, once per process), a game reads
  `/proc/self/exe`; when `<its file name>.desktop` beside it carries `X-RetroRecomp-Identity=` with 64 hex digits (only ours) and
  its Exec or Path line no longer names this game, the Exec, Path and Icon lines of its `[Desktop Entry]` group are written
  again for the current folder (Icon `<folder>/datas/launchers/<identity>.png`), escaped as `retrorecomp/linux_desktop.py`
  escapes them, every other byte kept, through a temporary file renamed over it (mode 0755); then our line in the folder's
  `.hidden` (written up to 1.7.5) is taken out, the player's lines kept byte for byte, an emptied `.hidden` removed. Any failure
  is silent: a read-only folder never stops the game. A launcher without our marker is never touched; nothing runs on Windows.
  Launchers keep absolute paths: KDE fills `%k` with the launcher's path but GLib (GNOME, Cinnamon) leaves it empty. Adventure
  (ScummVM) games do not run the kit's loop and are not healed.

* <a id="d30"></a>**D30 — Sync to display** (owner's words of 15 November 2026, 1.7.7: « Oui, lance-le », « Version complète »,
  FreeSync on his 144 Hz screen, « faut que ça soit géré pour Linux aussi »; the study `vsync-study-177`). A row of the options
  page, **Sync to display: Auto / Locked / Free / Variable refresh**, kept per machine (`[<Console>.Video] sync`, 0 to 3,
  default Auto), with its own icon. Before 1.7.7 every game ran on its own clock (the performance counter) and the screen showed
  its frames at its own refresh: on a 60 Hz screen a 59.92 Hz game drifted against it and showed a short burst of doubled and
  skipped frames about every 12 s (the Neo Geo's 59.19 Hz every 1.2 s). On Windows the Direct3D 11 flip-model present without
  the tearing flag never tears; on Linux the vsync hint was asked.
  * **Auto** measures the refresh (26 presents with vsync on, the median of the last 20 intervals; SDL2's display mode gives whole
    hertz) when the window opens, after the row changes and when the window moves to another display, and locks when the
    machine's rate is within 1 % of it; otherwise it behaves as before 1.7.7 (Windows presents without waiting, Linux with
    vsync). **Locked** locks up to 3 %. **Free**: the machine's own clock, vsync off on both systems (Linux drops the hint).
    **Variable refresh**: free, vsync off, and on Windows the window opens with SDL's Direct3D 12 renderer (SDL 2.32 creates
    its swap chain with `DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING` and presents with `DXGI_PRESENT_ALLOW_TEARING` when vsync is off),
    so a FreeSync / G-Sync / HDMI VRR screen refreshes when the game's frame arrives, at the game's own rate, PAL included;
    from the next start when chosen in play. On Linux the same row means vsync off; whether the screen follows is the
    desktop's (X11: the driver's VRR option and an unredirected fullscreen window; Wayland: the compositor, per window). DXGI
    can tell that tearing is allowed, never whether FreeSync is on in the driver and the monitor: Auto never chooses it, it is
    the player's choice. The Direct3D 12 renderer draws the four filters, the menus and `SDL_RenderReadPixels` pixel for pixel
    as Direct3D 11 does (an offscreen gallery, hidden window, the same seven pictures).
  * **Locked**: the present paces the game (vsync on; a present that does not wait is held to 105 % of the machine's speed, and
    thirty in a row end the lock), so the game runs at the refresh, 60.00 Hz instead of 59.92 (+0.13 %), and every sound path
    follows by its rate: base = machine_hz / refresh_hz, with a correction from the path's own fill of at most 0.5 %
    (`audio_cushion.h` `rr_drc_ratio`, one copy; `rr_drc_resample` for the kit's queue and ring; the band-limited converter of
    `audio_output.inc` for the Master System, Game Gear and MSX; the Mega Drive's bridge takes base as a feed-forward on its
    resampling step and keeps its own fill controller, without `rr_drc_ratio` on top; all through `RrhkMachine.audio_ratio`).
    A machine that opens its own sound device without that hook stays free and the row says why. The notice names the
    refresh, the game's rate and the speed difference ("Locked: 60.00 Hz, game 59.92 Hz (+0.13 %)").
  * **A late frame does not wait for the screen** (28 December 2026, `late_frame` in `rrhk_main.c`; the Saturn's adapter had it alone).
    Locked, a frame ready just after its refresh waited for the whole of the next one and nothing won that refresh back, so the game ran
    below its speed and the sound it makes ran out. Its present is now given without waiting: the next frame starts at once and the short
    frames win the time back. Its picture is shown at the next refresh as before, unless the one after is ready by then and takes its
    place. Time is not won back once the sound was silent for it, nor beyond four refreshes, nor over a restart or a loaded state. A
    machine with its own device says so with `RrhkMachine.audio_gaps`; the Mega Drive's bridge does not, since it repeats its last sound
    instead of making its reserve again. Where the screen keeps two or three pictures (OpenGL, a Wayland frame callback), a late frame
    takes one of them and loses nothing: the kit counts that lead, up to three refreshes, and wins nothing back. A machine that is never
    late presents exactly as before. A game whose average frame is longer than a refresh runs at its own speed and its sound still cuts: no reserve can
    help it. `RETRORECOMP_LATE_FRAMES=wait` keeps the plain wait; the timing report and stderr count the late frames.
    `tools/hostkit_late_frames_selftest.py` counts the silences on a made-up clock, screen and sound device (no latency is measured). On
    X11 without a compositor a late picture may tear.
  * **A menu or the pause never waits for the screen**, locked or not, on every system (28 December 2026: until then a locked
    game's did, and every game's on Linux, and a press was answered one and a half to three refreshes later).
    Its own wait between two pictures (`rrhk_menu_wait`, 16 ms) ends on a key, a pad's button, a stick pushed or let go, a mouse button or
    a finger; a key's repeats and a stick's noise do not end it.
    `tools/hostkit_menu_pace_selftest.py` checks it on a made-up clock and screen, key, D-pad and stick alike. The price, accepted:
    on X11 without a compositor a menu may tear. Wayland and Windows' Direct3D 11 never do.
  * Never locked: a hidden-window test run (the conversion's checks), `SDL_RENDER_VSYNC` set (a diagnostic: the kit then leaves
    vsync alone), the menus and pause, fast forward and every speed but 100 % (vsync off
    meanwhile). A locked machine's rate change (PAL/NTSC, a computer's screen mode) is decided again.
  * What this is not: no latency figure. Locked adds no wait over Windows' composed present (it aligns the frame to the refresh
    instead of letting it land anywhere in it); physical latency stays unmeasured, and the five measures stay separate. The
    timing report (`RETRORECOMP_TIMING_REPORT`) and stderr give the mode, the measured refresh, the decision and the cadence of
    the locked frames (how many refreshes each was held), never a latency. The report's `vsync` is the renderer's as the game
    closed: false when it was left from a menu, whatever play used (`sync.locked` says it). A 2:1 lock for 120 Hz screens, frame delay and
    run-ahead are not part of 1.7.7 (`vsync-study-177`, sections 5 to 7).
  * 1.9.0: the kit's ring no longer bypasses at a base of 1.0; it is always regulated ([D33](#d33)).

* <a id="d31"></a>**D31 — The pad's Options button opens the F2 tiles; Quit is their last tile** (owner's words of 17 November
  2026, « Oui, lance »; on the Exit tile: « comme on l'avait déjà fait une fois […] c'était la bonne manière »), on every machine
  on the kit. **Options** joins the combinations of player 1's gamepad page (D21, D25) as a seventh row: the **Guide** button by
  default (`options_pad`, missing in an older preferences file: Guide), movable and clearable like the others, one button or a
  combination of buttons (owner: « faut pouvoir aussi accepter une combinaison de touches »), F2 shown fixed on the keyboard
  page. The press that completes it, on any pad, opens the F2 tiles (D15) and closes them, as F2 does; it replaces the Guide
  button's fixed opening of the options page (1.6.x to 1.8.0). Its buttons never reach the game from that press until all are
  released (`menu_hold`). An Options combination equal to another combination, inside it or around it asks to move that row's
  (D42; refused until 1.12.1), and one that overlaps R3 + Select, the multiplayer chat's chord, is refused ("Kept for the chat"). A page opened from the tiles comes back to them with Esc (or
  B), Left/Right still turning the pages, and a second Esc goes back to the game, or to the Pause menu F2 was opened from. The
  last tile, **Quit the game** (a door and an arrow, `RR_ICON_EXIT`), asks the same "Quit? No / Yes" as Esc in play (D16), No
  selected; No and Esc come back to the tiles. It replaces the options page's last row (D23, 1.7.6 to 1.8.0): one way in. Past
  two lines of tiles (four players, a machine page, a graphics page and Quit make three) the tiles scroll, two lines around the
  selected one, ^ and v at the right edge (a small arrow since D59; the tiles' order is now D15's). The menu canvas (256 x 192) fits every machine's window at the kit's default scale
  (a Game Boy or Game Gear opens at 480 x 432); a window made smaller than the canvas cuts every menu, as before.

* <a id="d32"></a>**D32 — A Restart the game tile in F2** (owner's request of 19 November 2026, after the first multiplayer test), on
  every machine on the kit. The tile before Quit (D31), **Restart the game** (a circle closed by its arrow, `RR_ICON_RESTART`),
  goes back to the game and restarts it through the same path as the pad's Restart combination (`rrhk_hub_take_restart`, read by
  the loop): alone, the machine's `reset`, without a confirmation, like Shift+F1; in a multiplayer session, the host's restart of
  every seat at the same frame (`rrhk_session_restart`, the session's existing restart). A guest has no such tile (only the host
  restarts), nor does a machine that cannot restart inside a session (`session_no_restart`, the Nintendo 64) while a session runs.
  In a session the host also confirms an option that relaunches the match (session ABI 9): a key or an options row that changes
  the run asks **Change this option? The game restarts for everyone.** in the same question box as Quit, No selected; No, Esc
  or B drop the key, Yes gives it back once (`rrhk_relaunch_ask`), and a machine page that changes the run (DIP switches) asks
  once while it is open. The pace (` Max speed) stays refused in a session; a guest's run keys stay refused.

* <a id="d33"></a>**D33 — The kit's sound ring is always regulated** (owner's yes of 19 November 2026, through the lead, after
  Tekken 3 crackled a little alone on his PC, more on the ThinkPad, and a lot together), for the six machines on the ring model
  (D5): **NES, Game Boy / Game Boy Color, PC Engine, Game Boy Advance, Nintendo 64, PlayStation**. Until then, D30's base of
  exactly 1.0 (a game not locked to the display, so nearly always) left the ring's PCM byte for byte the machine's: the PC's clock
  paces the frames and the sound card's clock pulls the sound, the two differ by tens of ppm, and a frame late by a hitch came
  back as a burst of two; the ring's fill drifted or jumped to a trim (sound thrown away, 21 ms of room above its reserve) or a
  gap (silence while the reserve fills again), both heard as a crackle. Now every block goes through `rr_drc_resample` at D30's
  base (1.0, machine_hz / refresh_hz when locked, 1 + ppm in a multiplayer session) with `rr_drc_ratio`'s correction from the
  ring's fill against its target (the start reserve plus 8 ms), at most 0.5 %; the resampler is restarted only by a clear,
  never by a change of base; the trim bound has 80 ms more room and a trim no longer raises the reserve.
  * For a player: the sound's speed (and pitch) moves by at most 0.5 % (about 9 cents), usually about 0.01 % (the two clocks'
    difference), in place of the clicks; no latency is added on average (the fill is held at the target; the 80 ms are a ceiling
    before a trim, not a delay); the linear interpolation softens the highest frequencies slightly. Physical latency stays
    unmeasured. The queue model (D5's other machines) and the machines with their own device keep D30 as it was.
  * Proof: `tools/nes_audio_selftest.py` now pins the regulated ring (160 authored timelines with the sound card's clock at 0,
    +1,000 and -1,000 ppm: in order, nothing lost or inserted, no gap, no trim, the length within 0.5 % of the machine's; the
    resets and the stereo case with the channels apart); the counts of the ring's closing line (gaps, trims, clears) on Tekken 3
    are in UPGRADES.md.
* <a id="d34"></a>**D34 — Turns in the F2 tiles, and the turn badge** (owner's request of 20 November 2026, session ABI 9), in a
  multiplayer match whose controls are shared. Before Restart and Quit the tiles add, when they apply: **Pass the controller**
  (the seat that holds it, `rrhk_session_pass(-1)`), **Give the controller** (the host, in turns: a short list of the seats'
  names, the holder marked, Enter gives, Esc comes back to the tiles; `RRHK_MENU_GIVE`) and **Everyone at once / Take turns**
  (the host, the mode it switches to, `rrhk_session_set_sharing`); the change comes back from the worker on every seat. The
  turn plate at the top right (« Turn: Nadia », gold « Your turn ») is there for every seat as long as the match is in turns,
  from who holds the controls (`rrhk_session_holder`), bright for two seconds after a change; the options row **Turn badge**
  (in a session, `[Interface] turn_badge`) hides it. No pad combination for the pass yet.
* <a id="d35"></a>**D35 — CRT and LCD looks in F3** (owner's go of 27 November 2026: players asked for CRT shaders like
  RetroArch's; study in two stages, both approved; this is stage 1, without a shader). Three filters join F3's list after xBR:
  **CRT flat** (4), **CRT curved** (5) and, on a machine that declares `RrhkMachine.lcd_screen` (Game Boy, Game Boy Color,
  Game Boy Advance, Game Gear), **LCD grid** (6); on the 3D machines they are values of the graphics page's Filter row. They
  are drawn with SDL_Renderer only (`native/scanlines.h` for the overlays' values, `native/scanline_sdl.h` `rr_look_draw` for
  the drawing), on every driver, from the picture the kit already uploads:
  * **CRT**: the picture with sharp lines and a soft horizontal blend, a brightness boost (x1.45, clipped) for what the mask and
    the gaps take, one Gaussian beam per line of the machine (`raster_height`, as the scanlines since D27; no gaps below two output rows
    a line nor above 300 lines a frame: interlaced TV modes, 31 kHz monitors and the ST's mono screen had too fine lines), a glow
    (an eighth-size copy stretched back and added), a vignette and rounded corners, then flat or through crt-lottes' curve (a
    48 x 36 grid of triangles, `SDL_RenderGeometry`, placed by solving the warp backwards), then the phosphor mask in screen
    space (aperture grille for flat, slot mask for curved). The slot mask has no dark row of its own since 23 December 2026: its
    gaps are a shade over every row, the same light on average. A dark row every three cells belonged to the screen and the lines
    to the picture, so wherever the two periods differ, in Fit, in a window or at some whole multiples, the Arcade style (whose
    cells grow with the screen, and which is flat with a slot mask) showed bands: its lines uneven by 15 % at 1080 rows and 9 % at
    1440 and 2160 on a 224-line picture, under 2 % since. Seen by Arthur on the Neo Geo, which starts in Arcade, under Variable
    refresh (Direct3D 12, no card pass); any machine at those settings had it. Soft, Sharp and Light change in their curved looks
    only, which have the slot mask too. `crt_look_checks.c` holds every style's lines within 4 % at ten heights and four line
    counts, and the mask's light. On SDL's software renderer (no graphics card) the CRT keeps the picture, the beams and the mask
    and is drawn flat: the software renderer samples triangles nearest and the curved lines step.
  * **LCD grid**: the picture in whole cells with a dim gap on each cell's right and bottom and three faint colour columns;
    cells of at least three pixels, otherwise the picture is shown plain and the Filter row says « (not at this size) ».
  * Presentation only: the looks read the finished picture and write the back buffer; nothing enters the machine, its state,
    the quick states, the netplay digest or the inputs, and each player keeps their own look in a match. The overlays are made
    once per size (the mask at the output's size), never read back. `[<Console>.Video] filter` takes 4 to 6; the previous
    release reads them as sharp pixels; the LCD grid saved for a machine without an LCD screen reads as sharp pixels.
  * Our own code (MIT): beams, mask, vignette and the warp's formula are common techniques (the warp is crt-lottes', public
    domain). Stage 2 (real shaders on the graphics card, crt-lottes-fast and a public-domain or MIT LCD shader) keeps these looks
    as its fallback. ROM-free checks: `tools/crt_look_selftest.py` (overlays, curve, F3's cycle, whole looks drawn by the
    software renderer the light and the full way), `tools/hostkit_capabilities_selftest.py` (no picture and a 0 x 0 picture
    under every filter of the cycle). Physical latency stays unmeasured; no frame cost was timed.
  * **Stage 2, the graphics card** (owner's go of 27 November 2026; the lead's choice of the same night: Direct3D 11 stays the
    Windows backend). The CRT looks are drawn by a pass of our own inside SDL's renderer, with CRTS (Timothy Lottes'
    crt-lottes-fast, Unlicense) ported into one source for HLSL and GLSL (`native/hostkit/shell/rrhk_crts.inc`):
    * **Backends**: Direct3D 11 on Windows (`SDL_RenderGetD3D11Device`, HLSL compiled at first use by the system's
      `d3dcompiler_47.dll`, loaded from System32 only, feature level 10.0 or more) and OpenGL 2.0 or more elsewhere, or on Windows when the player forces it
      (GLSL 1.20 through `SDL_GL_GetProcAddress`). Code: `native/hostkit/shell/rrhk_crt_shader.inc`, staged beside the shell.
    * **How it draws**: after `SDL_RenderFlush` the pass saves every state it sets and puts it back, so SDL's own cache stays
      true and the menus, notices and chat are drawn after it unchanged. The picture goes into the pass's own texture, once a
      frame, instead of the kit's.
    * **The looks**: flat is CRTS without its warp, with the light aperture grille; curved has the warp (0.031, 0.041) and the
      shadow mask; both use the 8-tap filter and the tone map that keeps the brightness. The beams are thinned to no gaps
      (thin 0.5) above 300 lines a frame or below two output rows a line, as in stage 1.
    * **Where stage 1 is drawn instead**: Direct3D 12 (Variable refresh), SDL's software renderer, OpenGL ES, a CPU
      rasterizer (Microsoft Basic Render Driver, Mesa llvmpipe / softpipe), feature level below 10.0, no
      `d3dcompiler_47.dll`, or a shader the driver refuses. A `[host] CRT look:` line on stderr says which; it is never
      retried in that run. The LCD grid stays stage 1's.
    * **Presentation only**, as stage 1. Notice: `licenses/crt-lottes.md`, which also gives why no GPL shader and why not
      crt-geom-mini.
    * **Checks**: `tools/crt_shader_selftest.py`, hidden test-run windows. It runs the pass on Direct3D 11 and OpenGL, and
      stage 1's three looks on Direct3D 11, Direct3D 12 and OpenGL (`RETRORECOMP_HOST_TEST_CRT_PASS=0` turns the pass off for
      a test run only). It checks the picture is there and stays inside the game's rectangle, the curved corner is black, the
      brightness holds, and the renderers agree with each other.
  * Since stage 2, F3's notice names every filter in the five game languages (before, only « Sharp pixels » was translated,
    and only to French). Open: the mask and frame overlays are made on the CPU at the output's size when it changes (about
    8 million texels at 4K, one hitch per resize); a small tiled mask would avoid it. Since the styles, a run that opens on a CRT
    look compiles the pass's shaders when it opens (`rrhk_crt_pass_prepare`), before its first frame; a run that reaches a CRT
    look by F3 still compiles them at that frame (Direct3D 11: about 0.1 to 0.2 s once a run, `D3DCompile` keeps no cache;
    OpenGL drivers cache them after the first run).
  * **Styles** (27 November 2026, after the players' first shots on Discord: a sharper CRT, an arcade monitor, handheld screens
    closer to the real ones). F3's list keeps its length; each look gets a style, kept per machine in `[<Console>.Video]`:
    * **CRT style** (`crt_style`: 0 soft, 1 sharp, 2 arcade, 3 light), a row of the options page after « F3 Filter » (on the graphics
      page of the 3D machines, after its Filter row; Restore defaults puts back the machine's). One set of numbers per style in
      `native/scanlines.h` `rr_crt_styles`, read by both stages. **Soft** is the look as merged. **Sharp**: CRTS' blur -6
      instead of -2.5 and a lighter mask; stage 1 draws each line at a whole multiple of the picture's width before the
      linear stretch (« sharp bilinear ») with less glow. **Arcade**: thinner beams with deeper gaps, a strong shadow or slot
      mask whose cells grow by one pixel per 1,000 rows on tall screens, CRTS' own saturation option (ratio exponent 1.15),
      a gain of 1.3 after the mask (ours, before the tone map) and in stage 1 a larger boost and glow, and a slighter curve
      (0.018, 0.024). A machine names the style a player starts from (`RrhkMachine.crt_style`): arcade on the CPS-1, CPS-1.5
      and CPS-2 adapter, on the Neo Geo and on the shared arcade player's boards, soft elsewhere. An unknown value is the machine's default.
      **Light** (3 December 2026, a player's request on Reddit, the lightest of three strengths shown to Arthur): CRTS' thin 0.58
      (between two lines, 0.75 of a beam's light, where soft keeps 0.29), a mask level of 0.88, a gain of 1.08, blur -3.5; stage 1: beams
      0.30 wide and 0.30 deep, unlit stripes at 236 of 255, a vignette of 0.12, flat and curved alike (the flat frame takes the style's
      vignette and corner when they are smaller than its own 0.25 and 0.0105, which no other style's are). On Super Mario Bros.
      3, Sonic 2 and Final Fight (one picture each, flat, 1080p and 4K) the mean of the picture stays at 98 to 101 % of the plain one
      on the card and 93 to 100 % in stage 1, against 83 to 89 % and 71 to 84 % for soft. The three first styles do not move: of
      144 pictures compared before and after (three games, flat and curved, 1080p and 4K, the card's pass and stage 1), 143 are
      identical to the pixel, and the last (Final Fight, curved, soft, Direct3D 11) varies by itself from run to run: nine pixels by one
      level, the same two pictures with either build. Number 3 is unknown to a 1.12.1 export, which shows its machine's default.
    * **Light scanlines and F3's looks** (Arthur, 6 December 2026, G8 and G9; 1.15.0). Filter 7, **Light scanlines**: the
      bands of filter 3 (now named **Strong scanlines**) on the same rows, at most `RR_SCANLINES_LIGHT` dark of 255 instead of
      `RR_SCANLINES_STRONG` (85): 28, a third, the lighter of the two Arthur saw (43, half, and 28: three games, 1080p and 4K;
      his pick of 6 December 2026) (`rr_scanline_alpha_at`; the same formula at 85 gives the
      shell's strong scanlines exactly, 6 pictures of three games at 1080p and 4K, 0 pixel apart). F3 walks **looks**
      (`retro_menu.h` `rr_menu_look_*`), each a filter and, for a CRT look, the style it sets, in Arthur's order: sharp,
      Scale2x, xBR, light scanlines, strong scanlines, then the CRT styles (each flat then curved until 30 December 2026, one form since: « Curved screen », below), in the order Arthur set on
      7 December 2026: Light, Soft, Sharp, Arcade (the plain picture's mean brightness kept on the three games: Light 91-96 %,
      Soft 66-75 %, Sharp 68-77 %, Arcade with the strongest mask and gaps), then the LCD screen on a handheld, then sharp again. The 3D
      machines' Filter row walks the same looks without Scale2x and xBR. The CRT style row stays; the look F3 stands on is
      found from the filter and the style (`rr_menu_look_at`), so a style chosen on the row is kept until F3 moves on. Since
      7 December 2026 (Arthur, on Alex Kidd) the row walks the styles in F3's order too, Light, Soft, Sharp, Arcade (it went
      by the stored numbers, Light last): `rr_menu_style_step` reads that order from the same table, no list of its own. The
      self-test's look-order script walks F3, the Filter row and the style row, both ways where they have two, on a 2D machine,
      a handheld and a 3D machine. Filter 7 is unknown to an earlier export, which shows sharp pixels.
    * **LCD style** (`lcd_style`: 0 real screen, 1 grid), a row on the handhelds only. Filter 6 is now named « LCD screen ».
      **Real screen** draws the machine's panel (`RrhkMachine.lcd_panel`, `RRHK_PANEL_*`): a colour TFT (Game Boy Color,
      Game Boy Advance; the default when a machine names none) with a dark matrix and R G B columns in each cell; the Game
      Gear's passive STN, softer; the Game Boy's dot matrix (a Color game on the Game Boy Color profile gets the TFT), whose gaps
      show a pale olive screen behind dark dots, whatever palette F5 chose. Each panel responds slowly: the picture shown
      keeps a share of the last one shown (TFT 1/4, STN 0.45, DMG 1/2), once per game frame (`rrhk_video.c` `lcd_response`,
      a buffer of the kit's; the machine's picture is only read). It is drawn by stage 1 on every renderer (an overlay per
      size and a boost), so the LCD looks need no pass of their own. The grid is unchanged and has no slow response.
    * **Soft screen** (`lcd_style` 2; Arthur, 7 December 2026: the real screen was « vachement hardcore », its tint and its
      clipped boost damaging the colours). Each panel has a soft screen, its own row of `rr_lcd_panels` (a panel key: the
      panel + `RR_PANELS`, `rr_lcd_kind` gives the panel back): about 30 % of the former real screen's matrix, columns and
      slow response, with a small boost giving the light back, the colours almost untouched (Arthur's pick C of three). The
      real screen of the colour panels was calmed the same day, still the strongest: TFT matrix 0.60, columns 0.84, boost 40
      (were 0.50, 0.68, 110), half the tint; STN in the same proportions; DMG unchanged. The light kept depends on the picture,
      because the boost clips the light parts. At three window pixels a cell, the mean of the shell's own drawing against the
      plain picture: on Mario Kart Super Circuit's title screen, the real screen 70 % before and 77 % now,
      the soft screen 93 % (the figures Arthur was shown); on white, 57 %, 70 % and 86 %; on mid grey, 81 %, 80 % and 96 %.
      The review's 73 % and 89 % were the table's own reckoning for white, without the clipped boost. F3 walks the soft screen, then the real one (`retro_menu.h`: an LCD look sets its LCD style
      as a CRT look its CRT style); the « LCD style » row goes soft screen, real screen, grid (`rr_menu_style_step`, from the
      same table). The grid stays a choice of the row; F3 walks the table as it is and sets the soft or the real screen when it
      reaches the LCD look, a saved grid included (Arthur, 7 December 2026: the plain order rather than a special case).
      `lcd_style` 2 is unknown to an earlier export, which shows the real screen.
    * **The CRT style « Hyllian »** (`crt_style` 4; Arthur, 16 December 2026): Hyllian's crt-hyllian-fast (MIT), a cubic
      filter across and a smoothstep scanline, drawn by the card with its own shader in CRTS' pass, flat and curved
      (`rrhk_crt_hyllian.inc`; CRTS' curve). The original's dot mask is not used (its lines match the GNU GPL crt-geom):
      ours is CRTS' `rr_mask`, its grille and slot kinds one column each in turn, the same magenta and green pattern.
      Measured against the original on real frames (Final Fight, Sonic 2, Super Mario World at 1440x1080 and 2880x2160, a
      scratch harness, the mask lines included there only): with the original's row coordinate moved to the row's centre the
      two differ by at most 1 of 255, except at exact integer scales (Sonic 2 at 9x), where the original's own column
      rounding leaves seams and ours alternates everywhere. As the original is written, on an NVIDIA card it reads mostly
      the row above (its coordinate falls between two rows and the card's rounding chooses); ours reads the row it draws.
      In F3 since the same day (Arthur): the CRT looks go by strength, light, soft, sharp, Hyllian, arcade, flat then curved (one form only since 30 December 2026)
      in each, and the « CRT style » row and Previous look (backwards) walk the same order; the stored numbers do not move
      (`crt_style` 4 stays Hyllian). Without the pass (Direct3D 12, software, a refused shader) stage 1 draws its
      stand-in, strong scanlines and a half-dark mask, at the same place in the walk. A 3D machine's picture keeps its internal
      resolution, or with « Console resolution » is averaged, as under CRTS. The Adventure (ScummVM) executables do not offer
      it: their runtime draws CRTS only.
    * **The LCD on the graphics card** (`lcd_style` 3 **SameBoy** and 4 **Authentic GBC**; Arthur, 16 December 2026, after
      a survey of the shaders found elsewhere): the stage-2 LCD shader this decision planned. SameBoy is LIJI32's LCD shader
      (MIT: each pixel in sixths, its R G B columns walking into the neighbours', its top and bottom sixths blending with the
      rows above and below); Authentic GBC is fishku's Game Boy Color subpixels (CC0: each subpixel drawn as its shape, from a
      photo of the panel, the four nearest pixels rasterised in linear light). Both are pixel shaders of CRTS' pass
      (`rrhk_crt_shader.inc`, sources `rrhk_lcd_sameboy.inc` and `rrhk_lcd_gbc.inc`), on its vertex shader, texture and
      states, compiled at the first frame that asks (or at the run's opening on one); they read each pixel exactly and never
      past the picture's edge. Their numbers are the panel's (`scanlines.h` `rr_lcd_cards`). They keep the real screen's slow
      response (the same `lcd_response` first). Where the pass cannot draw (Direct3D 12, software, a CPU rasterizer, a
      refused shader: said once), the real screen is drawn instead, to the byte; a refused LCD shader never touches CRTS. Not
      in F3: the « LCD style » row walks soft screen, real screen, grid, SameBoy, Authentic GBC (`rr_menu_style_step`, the
      styles F3 never sets by their numbers). The Adventure runtime's copy of the pass compiles without them
      (`RRHK_LCD_ON_CARD`). Licences: [licenses/crt-lottes.md](../licenses/crt-lottes.md), which now carries the three
      shaders, so the games' notice list is unchanged. `lcd_style` 3 and 4 are unknown to an earlier export, which shows the
      real screen. Checks: `tools/crt_shader_selftest.py` (each style drawn by the card on Direct3D 11 and OpenGL, its own
      picture, the response kept, both drivers agreeing; with the pass off, the real screen exactly), `crt_look_checks.c`
      (the row's order).
    * **A row that sets a look not shown is greyed, and « Curved screen »** (Arthur, 30 December 2026: « que l'option soit sélectionnable que
      quand on est sur le bon filter », « soit bombé, soit non bombé »). Under Filter, in both lists (with graphics options or without):
      **Curved screen**, **CRT style**, CRT picture (a 3D machine) and **CRT mask** act on a CRT look, **LCD style** on the LCD screen. Elsewhere
      they are idle (`RrhkOptionRows.idle`, `rrhk_option_idle`): drawn as a guest's rows are in a match, passed over by Up and Down, no place for
      a click or a finger, and nothing acts on them. They stay in the list, which never changes its length. A look that leaves the selection on
      an idle row (F3 in the list) sends it to Filter.
      « Curved screen: ON / OFF » shows the other form of the same style at once. The walk of F3, of its reverse and of the Filter row meets the
      CRT looks in the chosen form alone (`rr_menu_look_step`'s last argument) and never changes it: 10 looks on a 2D machine, 12 on a handheld,
      8 on a 3D one. Every CRT style has both forms, Hyllian included, so the row acts on all of them.
      **Kept** as before in `[<Console>.Video] filter`, whose 4 and 5 say the form of the CRT look shown: an older game reads the file as it always
      did, and a file of 1.15.6 opens on its own form. `crt_curved` (0, 1; flat when missing) keeps the form while another look is shown; it is
      written only when it differs from the file, and `filter` wins over it. Restore graphics defaults gives flat, a game's profile (D36) keeps its
      own. The Adventure games have their own page, where the CRT style is already greyed without a CRT effect (patch 0006) and flat and curved are
      two effects of its list: unchanged. Checks: `crt_look_checks.c` (each walk, both forms), `hostkit_capabilities` (F3 and the rows in both
      forms, the idle rows by keys, pad, mouse and finger, and the files of 1.15.6, on a 2D machine, a handheld and a 3D machine).
    * F3's notice names the look with its style (« CRT - Arcade »; « CRT curved - Arcade » before the « Curved screen » row). Presentation only, as before: the session
      self-test now runs its look scenario in the arcade style. `RETRORECOMP_HOST_TEST_CRT_STYLE` and `_LCD_STYLE` set a
      hidden-window test run's styles. Checks: `tools/crt_look_selftest.py` (the soft numbers are the merged ones, each style
      its own picture, the panels' texels, the slow response reaching a still picture exactly) and
      `tools/crt_shader_selftest.py` (every style on both stages and every renderer; the sharp style keeps more of one-pixel
      stripes, the arcade mask is stronger, the real screen leaves the last picture on a black frame, the grid does not).
      No new third-party code: the styles, panels and response are ours (MIT); the saturation option is CRTS'.
    * **Frame cost, a light measure on a busy PC** (27 November 2026, at Arthur's request; other sessions were building):
      the kit's real shell around a stand-in machine, a hidden window of 1920 x 1080, 2560 x 1440 and 3840 x 2160, 300
      frames a look after 40 of warm-up; GPU time of everything the frame draws (Direct3D 11 timestamp queries, OpenGL
      `GL_TIME_ELAPSED`), CPU time from the iteration's start to just before the present. Medians on Direct3D 11: sharp
      pixels 0.04 to 0.06 ms; the CRT pass, any style, 0.13 to 0.46 ms; stage 1's CRT 0.13 to 0.76 ms; the LCD's real
      screen 0.04 to 0.14 ms; OpenGL alike (the pass 0.09 to 0.31 ms). 99th percentiles up to about 5 ms on that busy PC.
      CPU under 0.65 ms a frame in every case (median). First frame: the pass's compile 0.11 to 0.22 s on Direct3D 11 (no
      cache; now at the run's opening when it opens on a CRT look, 0.6 ms for that first frame then), about 2 ms on OpenGL
      once the driver has cached it; stage 1's overlays 20 to 70 ms up to 1440p and up to 0.2 s at 4K (the full-size CPU
      mask and grid, the open item above). No look adds a queued frame: the pass and stage 1 draw inside
      `rrhk_present_picture`, into SDL's back buffer or the kit's own targets, before the frame's single
      `SDL_RenderPresent`; none presents, swaps or flushes the GPU. Frame cost only; physical latency is not measured.
  * **The 3D machines** (owner's decisions of 30 November 2026, after a player's remark that the looks did not suit the
    PlayStation and the Nintendo 64; study `.build/next-version/looks-3d-study.md`, not public). A machine with a graphics
    page (D14) draws its picture at an internal resolution (1x to 8x the machine's rows):
    * **Filters offered** (`rrhk_filter_offered`): sharp pixels, scanlines, CRT flat and CRT curved. Scale2x and xBR smooth
      are pixel-art filters and are not offered there; a saved one reads as sharp pixels, the file untouched until the
      Filter row changes. The LCD screen stays a handheld's. The 2D machines' F3 cycle is unchanged.
    * **Scanlines above 300 lines** (every machine): no dark lines on a picture of more than 300 lines a frame
      (`rr_scanline_alpha`, `RR_CRT_FINE_LINES`, the CRT beams' rule since D35), so 480-line PlayStation and Nintendo 64
      pictures, the X68000's high resolution, Amiga interlace, the Atari ST's mono screen and ScummVM's 640 x 480 games are
      shown plain with that filter; the graphics page's Filter row says « (not at this size) ». Up to 300 lines every row is
      as before (`crt_look_checks.c` keeps the old values).
    * **The CRT pass keeps the internal resolution.** Until 1.11.0 the pass rebuilt every picture on the machine's grid (its
      lines, and the columns each line's share of the rows gave) and read the texture once per grid cell: at 4x it showed one
      drawn pixel in sixteen, at 8x one in sixty-four, so a raised resolution looked worse than 1x under the look, and stage 1
      (which keeps the picture) did not match it. Now, on a machine with a graphics page whose picture has two rows a line or
      more (`rrhk_crt_pass_detail`, set by `rrhk_video.c`), the pass reads the picture at each output pixel's own position
      with the picture's own columns (never more than the output has), and lays CRTS' beam profile (one beam per machine
      line), the mask, the tone map and the curve over it (`rr_more.w`, the detail switch). At 1x, and on every 2D machine
      (their interlaced or high-resolution modes included: the rule is the graphics page's), the pass is unchanged, the same
      picture to the byte. ScummVM's `rr-crt.c` never sets the switch. Check (`crt_shader_selftest`, `CRT_PROBE_SCALE=4`):
      one-pixel stripes of a 4x picture kept a contrast of 0.0000 before and keep 0.07 (soft), 0.23 (sharp) and 0.07 (arcade)
      now, flat; the brightness is the 1x run's within 1 %. CRTS' horizontal blur now acts per column of the picture drawn,
      so the soft and arcade styles still soften one-pixel detail (stage 1 keeps 0.30 of it); the sharp style keeps most.
    * **« CRT mask »** (26 December 2026; Arthur on a phone, where the mask could not be seen: « s'adapter aux pixels du jeu ou aux pixels de
      l'écran … que ça soit au choix »): **Screen pixels** (a cell of `rr_crt_mask_scale`, as before: PC pictures unchanged) or **Game pixels**
      (a red, a green and a blue stripe for a line of the machine), in whole output pixels and never finer than the style's own
      (`rr_crt_mask_cell`), in both stages and in Hyllian's shader. The row acts while a CRT look is shown (greyed otherwise since 1.20.0). Kept in `[<Console>.Video]
      crt_mask` (0 or 1); the default is Game pixels where a game has no window (Android), Screen pixels elsewhere. While the bar of « Fit the
      picture » moves, the mask is drawn again once its size rests. Test switch `RETRORECOMP_HOST_TEST_CRT_MASK`.
    * **« True colours »** (26 December 2026; the same phone: the looks « dénaturent trop les couleurs »): stage 1's boost is one gain for the
      three colours of a pixel (`rr_lit_gains`), put in the picture before it is uploaded, where the added copy clips each colour alone. On by
      itself where a game has no window (Android); a PC keeps the looks its players know (`RETRORECOMP_TRUE_COLOURS=1` tries it).
      `rrhk_look_light` says about how much light a look keeps, and the Android app raises the screen by as much.
    * **« CRT picture »**, a row of the graphics page after « CRT style » (the owner's yes of 30 November 2026, « Oui, avec
      ce nom »; French « Image CRT »): **Internal resolution** (the default, the paragraph above) or **Console resolution**:
      the picture is first reduced to the machine's lines by halvings, each pixel the mean of four (Direct3D 11: a mipmapped
      texture of exactly the picture's size, `GenerateMips`, `SampleLevel` at level n; OpenGL: `GL_GENERATE_MIPMAP`, the LOD
      pinned at n; stage 1: `rr_look_reduce`, render targets halved with linear scaling), then drawn by CRTS on the machine's
      grid as a 2D machine's picture: a television picture, the internal resolution acting as anti-aliasing. Kept in
      `[<Console>.Video] crt_picture` (0, 1; an unknown value is 0); Restore defaults puts 0; a game's profile keeps its own
      (D36). At 1x both values are the same picture to the byte. A driver that makes no mip levels keeps the internal
      resolution for the run and says so once on stderr. Test switch `RETRORECOMP_HOST_TEST_CRT_PICTURE`. Check
      (`crt_shader_selftest`, 4x, flat soft): a band lit one pixel in four of the drawn picture comes out a quarter lit
      (59.3 on the card, 58.5 in stage 1, on Direct3D 11, OpenGL and Direct3D 12; picking one texel per machine pixel would
      show it black), the one-pixel stripes are averaged (contrast 0.0000 on the card, 0.009 in stage 1), the brightness
      stays within 10 % of the internal resolution's; at 1x the row changes no byte.

* <a id="d36"></a>**D36 — Custom settings per game** (owner's decisions of 27 November 2026, after the study of the same day).
  A game may run on its own settings file, a **profile**, instead of its machine's `datas/Retro-Recomp.ini` (the **base
  file**, shared by every game of the machine folder). Retro-Recomp's launch names one, and since 3 December 2026 the game
  follows its own switch too (below, « The switch in the game »); the shell resolves it
  (`rrhk_settings_path`, `native/hostkit/shell/rrhk_input.c`), the one resolver of the kit; `game_options.h` takes both paths
  from it (`rr_options_init_in`).
  * **The variable**: `RETRO_RECOMP_SETTINGS=<file name>` in the environment of the game's process, set by the converter at
    launch (the front-end and the games list's Play). The value is a **bare file name** looked up in
    `<exe folder>/datas/profiles/`: no `/`, `\`, `:` (drive or stream), `* ? " < > |` or control character, not `.` or
    `..`, no trailing dot or space, no Windows device name (`CON`, `PRN`, `AUX`, `NUL`, `COM1`-`9`, `LPT1`-`9`, `CONIN$`,
    `CONOUT$`, with or without an extension), at most 200 characters (`rrhk_profile_name_ok`). On Windows it is read from the
    wide environment (`_wgetenv`: a name in any script), elsewhere as UTF-8. No variable, or an empty one: the game's own
    profile when its switch is on, else the base file as before.
  * **The switch in the game** (Arthur, 3 December 2026: « choisir dans le jeu », and yes to a start by double-click following
    it). The one state is the key `enabled` (1 or 0) of the profile's header `[Retro-Recomp.Profile]`; the game, the front-end,
    Compiled Games and `RetroRecomp.py profile` read and write it, so all of them show the same thing. Without the variable the
    game looks for `datas/profiles/<executable name without .exe>.ini` (the converter's `profile_file_name`; a name the test
    refuses has none, and no row) and uses it when `enabled=1`; a start by double-click or by the Linux launcher follows it.
    The F2 Options page starts with « Settings: Shared / This game » (`rrhk_profile_switch.inc`, `RRHK_KEY_PROFILE`), not
    offered in a session. **On**: a profile that does not exist is made in the game as the converter makes it (the base file
    without the base-only keys, under the header `schema`, `enabled=1`, `created_by=game`; written beside its place and moved
    over it; `datas/profiles/` is then created by the game); an existing one is used as it was. **Off**: `enabled=0` in its
    header, the profile kept for the way back. Either way every setting is read again at once from the file now in use, as a
    start reads it (`rrhk_load_bindings`, the options of `game_options.h`, the widescreen, the sync mode, the reminders, the
    turn badge, Resume), and the picture follows (filter, display mode, graphics options). What is not a setting stays: the
    pace, the menu and its row, a computer's typing mode (`RrhkUi.settings_reload`). A value the game reads at power-on (DIP
    switches) takes effect at the next restart, as when it is changed by hand. A switch made under the variable wins over it
    for the rest of the process (a restart from the menu included); the converter no longer sets the variable once the
    header says 0.
    `RETRO_RECOMP_SETTINGS_SHARED=1` (`play --no-profile`) asks for the machine's settings whatever the header says.
  * **With a profile** every setting is read from it and written to it: bindings, F2 and F-key choices, video (filter,
    display mode, CRT and LCD styles, sync, graphics page, widescreen), pointer, autofire, rumble, dead zones, start help, turn
    badge, the options of `game_options.h` (sound filter, volume, mute, the Quit, Restart, quick-state, speed and Options
    combinations, the computers' F keys) and the machine rows of the adapters (CPS DIPs, NES sprites, Neo Geo enhanced, Game
    Boy palette, sprite option, computers' autofire). A machine's former file (`legacy_ini`, the former Game Boy file) is
    never read for a profile game.
  * **Base-only keys**, never read from nor written to a profile (a stray copy in a profile is ignored and kept):
    `[Interface] language` (the converter keeps every machine folder's language), `[<Console>.Gamepad.PlayerN] device` and
    `name` (which pad is which player, written by the Gamepad row and by a pin that unpins another player; hot-plug writes
    nothing), `[<Console>.Options] audio_device` (this PC's output), `[NeoGeo.Runtime] aes` (`neogeo_main.c` reads it before
    the kit starts), `[FallbackRecording]` (F12, `runtime_feedback.c`) , `[Mice]` (the two-gun games' mice, D37), `[Wheel.<device>]` (D40), `[LightGun]` (a gun's border, D41, and the shot's flash, D64), `[Interface] screen_rate` and `screen_rate_seen` (Real full screen, D54) and `[Manettes] pad_light` (D61). They are read through `rrhk_base_read_file` (the
    base file, or the machine's former file while there is no base file) and written to `rrhk_base_file` after
    `rrhk_base_write_ready`. Only these keys: `[Interface] start_help` and `turn_badge` follow the profile. The base file's
    bytes never move in a profile session except for these keys.
  * **Failures**: a named profile that does not exist, or a name that is refused: the base file, a notice « Custom settings
    not found: default settings » at start and a `[host]` line on stderr; that run's writes then go to the base file, as a
    stand-alone start. A profile that cannot be written (read-only, full disk): « Config unavailable », never a write to the
    base file instead. A profile deleted while the game runs is not created again: every write site asks `rrhk_write_ready`
    first, which with a profile requires the file to exist (Windows' `WritePrivateProfileString` would otherwise recreate it
    with one key, every other setting at its default). A valid profile says « Custom settings » for three seconds at start.
    Reading creates nothing; `datas/profiles/` is created by the converter, never by the game.
  * **Multiplayer**: the shell ignores the variable when the session variable (`RETRORECOMP_NETPLAY_PIPE`) is set, whoever
    started the game, and says so on stderr: every seat keeps the machine's settings (DIPs and enhanced mode would desync).
  * **Per-game files are not settings of the profile**: what a machine already keeps per game in
    `datas/games/<machine>-<identity>/` (the computers' `player.cfg` with the window size and the keyboard's owner, the CPC's
    `sound.cfg`, the Amiga's `port1.cfg` and `cpu.cfg`, the X68000's `media-session.bin`, quick states, disk copies, saves)
    stays there whether a profile is used or not, and « Reset custom settings » leaves it alone: it is this game's already,
    and the reset brings back the machine's settings, which have no such keys.
  * **Migration**: an older profile follows section 4's rules: a key it lacks takes the kit's default (not the base file's
    value), an old key is read when the new one is missing, an unknown key is kept, a write touches only its own key.
  * **Converter side** (not in the kit): the profile file is the converter's copy of the base file without the base-only
    keys; its header `[Retro-Recomp.Profile]` (schema, enabled, system, identity, created_with) is ignored by the game but
    for `enabled`. An
    export whose host predates this decision ignores the variable: the converter greys the menu for it.
    The converter's half is `retrorecomp/game_profiles.py` (the name test, the copy, the launch variable, the greying); its menus are
    the window's (`gui/src/wall_app.rs`, `gui/src/games_app.rs`). The tick of `compiled-games.json` (UPGRADES.md, « Every machine
    on the host kit ») is now a copy for converter 1.12.1, read only for a profile of 1.12.1 without `enabled`, whose first
    launch from the front-end writes the key. `tests/test_game_profiles.py` runs the vectors of
    `tools/hostkit_profiles/checks.c` through the converter's copy of the name test.
  * **Adventure (ScummVM)** keeps its own menus and reads the variable in its own runtime (patch
    `native/scummvm/patches/0005-retrorecomp-game-profiles.patch`), with the kit's own name test cut from `rrhk_input.c` at
    build time. Its settings are `[Adventure]`; with a profile they come from and go to it, never `Retro-Recomp.ini`, whose
    only change can be the menu language (base-only). The same notices, the same rule for a missing, refused or unwritable
    profile and for a session ([SCUMMVM.md](SCUMMVM.md#custom-settings-per-game)).
  * ROM-free checks: `tools/hostkit_profiles_selftest.py` (the kit started on a fake machine: no variable, a profile,
    base-only changes, missing, unwritable, deleted during play, refused names, a session; the switch from nothing, off and on
    again, a start following the header, the variable's profile switched off, a session without the row, and four copies the
    tool compares with the converter's), `tools/game_options_selftest.py`
    (the options in a profile, the output device in the base file), `tests/test_hostkit_profiles.py` (every write site asks
    the write-ready step; the base-only sites). Start-up only: no hot path, physical latency not affected and not measured.

* <a id="d37"></a>**D37 — Light guns: the pad aims, one gun per player, two mice** (owner's request of 28 November 2026, through
  the lead: « l'intérêt c'est de pouvoir jouer à la souris ou à la manette », then two-gun games and « deux souris, un input
  attribué à chaque entrée de la console, sans conflit »). The shell's pointer (`native/hostkit/shell/rrhk_pointer.c`,
  `rrhk_mice.inc`) does three things:
  * **The pad aims the gun.** A gun follows whichever was used last: the mouse (its absolute position in the picture,
    unchanged) or a pad's left stick and d-pad. The crosshair moves once per guest frame. Its speed is proportional to the
    stick's travel past the stick threshold of D1 (`RRHK_STICK_THRESHOLD`, also the pad word's and the computers' stick
    pointer); the d-pad counts as 60 % of the travel. It accelerates gently while the stick stays pushed (up to 1.75 times
    in 30 frames) and moves 0.3 times as fast while the precision button is held. It is clamped to the picture, and the
    reticle stays drawn. The pad's buttons are those of the mouse:
    * fire is A (the left button);
    * B is the right button (the shot off the screen on a trigger-only gun, the Scope's cursor, the Menacer's A, the PlayStation
      guns' A);
    * X is the middle button (Scope pause, Menacer C);
    * Y is the shot off the screen of a gun whose right button is its own (Scope, Menacer, GunCon, the PlayStation Justifier);
    * L1 held is precision.
    Start stays the gun's Start, from the pad word. While a pad aims a gun, its directions, its stick and its gun buttons
    belong to the gun, not to the pad word (`rrhk_gun_pad`, `rrhk_gun_button`). The F2 gun page has a row « Pad aim speed »
    (Off, 1 to 10, default 5; Off gives the pad back to the game) and a row per gun button (Enter cycles A, B, X, Y, L1, R1
    and none, never a button another row holds). These are kept in the pointer section (`pad_speed`, `pad_fire`, `pad_aux`,
    `pad_secondary`, `pad_precise`, `pad_reload`), so they follow the profile (D36).
  * **A game whose gun is only an option keeps its pad** (28 November 2026 review, G1). The machine's catalogue says it, as
    data beside the title, never as a game condition: `nes_catalog.ZAPPER_OPTIONAL` (Operation Wolf, Bayou Billy, Track &
    Field II, the Super Mario Bros. + Duck Hunt multicarts...), `guns16.GunGame.optional` (T2, Body Count, Tin Star,
    Lamborghini American Challenge). The Master System's Light Phaser catalogue has no such field yet. The adapter gives it
    as `RrhkMachine.pointer_optional`; the speed then starts Off (the pad plays the game,
    the mouse still aims) and the start notice says « F2: aim the gun with the pad ». A speed saved on the F2 page wins.
  * **Every source shoots off the screen** (the same review, G2: the reload of Lethal Enforcers). The shell makes the shot
    (`off_screen_shot`: the aim off the picture, the trigger pulled), on the PC that aims, so a session carries it to every
    seat in the pointer. A trigger-only gun (`RrhkMachine.pointer_trigger_only`: the Zapper, the Light Phaser, the 16-bit
    Konami Justifier) takes it on its second control, the pad's B and the mouse's right button, which then reach the machine
    as nothing else; the two adapters that did it themselves (Master System, NES) no longer do. Another gun takes it on the
    pad's Y and the mouse's side (back) button. With two mice a crosshair may also go past the picture's edge by an eighth
    of the picture, off it, as the system mouse leaves the picture.
  * **One gun per player.** `RrhkUi.gun[RRHK_GUNS]` replaces the single `mouse`; `pointer_input` takes the player
    (`RrhkMachine.pointer_players` 2: the game reads two guns; the Mega Drive and Super Nintendo adapters read both
    in a two-Justifier game, the others read player 1's only).
    * Player 1's gun is the mouse or pad 1; player 2's is pad 2. A third (`pointer_players` 3, the arcade board of Laser Ghost; 3 December 2026) is pad 3's:
      its reticle has the third colour, no mouse takes it, and the gun page says which pad aims which gun. **In a match two guns at most** (`RRHK_MATCH_GUNS`, the
      session's format): the third player shoots and does not aim, the gun page and the lobby say it.
    * **The pad of a seat that has no gun plays**, in a match with one controller per player (`rrhk_session_no_gun`): from 1.11.0 to 1.12.1 its stick, its d-pad and
      its A went to a gun nobody read, for the second player of « a gun and a pad » too.
    * **Player 2's and 3's Start is their pad's or their own key's** (`start_word`; 30 December 2026). A two-gun game does not read port 2's word, so until 1.20.0 a player 2 with a
      second mouse and no pad had no Start: the key of F2's keyboard page did nothing there. Only a gun with a Start is concerned (the Justifiers of the Mega Drive, the Mega-CD and
      the Super Nintendo); the PlayStation's guns have none of their own but the mouse's buttons, and the arcade boards read player 2's word already. It is there before anything has aimed that gun, the pad's too. Alone only: in a match each PC
      reads its one player. Self-test: `tools/hostkit_guns_selftest.py`, case `two`.
    * The reticles are drawn in the colour chosen and the next one.
    * `rrhk_pointer_local(player, pad, frame)` gives a gun's aim whatever its source, and `rrhk_pointer_apply(player, aim)`
      gives an aim to the machine. They are what a multiplayer session carries.
    * In a session, the machine gets the RUN's aims. The reticle of the gun this seat holds is drawn at this PC's own aim
      (`rrhk_pointer_show`, display only: no state, no digest), and the other guns' reticles at the RUN's.
  * **Two mice, one gun each** (games with two guns; study `.build/next-version/two-mice.md`).
    * The mice are told apart by Windows Raw Input, read through SDL's Windows message hook, and by X11 XInput2 raw events,
      read through a SysWM event watcher. XWayland and native Wayland give one mouse. XInput2's fractional raw values
      are carried per mouse, not cut at each event.
    * The first mouse to click takes gun 1 and the next one gun 2. Until a second mouse has a gun, gun 1 keeps the system
      mouse's absolute aim.
    * With two, each crosshair moves by its own mouse's motion, and the system cursor is hidden and kept in the window.
    * An unplugged mouse frees its gun to the pad.
    * The F2 row « Mice » swaps the two mice (Enter) or forgets them (Delete). Their names are base-only keys
      (`[Mice] gun1`, `gun2`: this PC's devices).

* <a id="d38"></a>**D38 — Resume last session** (a player's request, Arthur's go of 29 November 2026; study
  `.build/next-version/autosave-study.md`). A per-game F2 row, « Resume last session », off by default. With it on, closing the
  game writes a quick state of its own, and the next start loads it after its first frames. The shell's part is
  `native/hostkit/shell/rrhk_resume.inc` (included in `rrhk_main.c`, like the session).
  * **Its own file.** `<the game's quick state path>.last`, beside the F8 file, which is never touched. The state is
    written to `<last>.tmp`, renamed over `.last` when it is complete.
  * **The tick** is `[Resume] g<16 hex>` in the preferences (a profile's, when the game runs on one): a hash of the state path,
    which names the game. A copy of the game in another folder starts with the row off.
  * **Saved on every normal stop.** Esc then Yes, the pad's Quit, the F2 Quit tile, the window's close box and a computer's own
    quit key all stop the loop; with the row on, the stop first posts the save and the machine runs on, menus closed and
    sound held, until it is done. Two seconds at most: a machine that never reaches a boundary closes without a save (the log
    says so). A second close while saving does not cut the save. A crash or a kill saves nothing.
  * **Loaded at start** once, after the first two frames, outside menus, at the machine's boundary, with « Last session
    resumed ». A `.last` that does not load (another version's: quick states are refused between releases, GAME_STATES.md)
    or that the machine refuses is set aside as `.last.old` (one kept), and the game goes on from its own start with one
    notice. Nothing else changes and nothing crashes. A stop before the load happened saves nothing, so the waiting
    session is not replaced by a fresh start.
  * **A last session never rolls a save back** (Fable's review, B1). A state carries the cartridge RAM (Master System, Game
    Gear, Mega Drive, Super Nintendo and others) or what the game wrote on its disks (X68000, Atari ST, Commodore 64, MSX,
    Amstrad CPC), and a load brings it back (not a WHDLoad game's on the Amiga: its
    saves are files of their own, which no state holds; a floppy game's state holds the disk in the drive). So `.last`
    exists only while the session before ended with its own save: it is **consumed when it loads**, and **any start that does
    not load it removes it** (the row off, for example in another profile; a network match, which commits the host's saves; a
    restart). One exception: a start that does not offer the row (the runs of « Never in » below but a match, a build without
    states) keeps the waiting file, which is the player's, and since 1.20.0 leaves `<last>.save` beside it: the hash of the game's
    save as that start found it (`session_save`, the image a match carries; the first such run's stays). The next start that would
    resume compares it with the save it finds: the same, the session loads; written since, `.last` is set aside as `.last.<date it was left>.old`
    (`rrhk_last_session.inc`: the five most recent stay) and the game starts from the newer save, with one notice (none after an empty mark: nothing says that the game was saved). A `.last` that another
    program has open can be neither moved nor removed: it is not loaded, keeps the empty mark, and is set aside once it is free; a mark that cannot be read counts as a save that moved. Nothing is
    compared when no such run came between, nor when the machine gives no image on both sides: a game without a save,
    or a save too large for a match (disks rewritten beyond 64 KiB on the Atari ST, 2 MiB elsewhere): the session then loads, and brings an older disk back
    when that run wrote on it (GAME_STATES.md says it to the player). A game whose image
    holds the time (a clock in its save memory) loses the waiting session to such a run, never its save. A session that ends without its save (a crash, a kill, the bound, a failed write) leaves nothing to resume, and
    the next start begins from the saves as they are.
  * **Saves that other programs of ours write too** (1.20.0, `RrhkMachine.resume_save`). The Amiga's games of one archive share their saves folder, and one game may be made on
    two cores, each with quick states of its own: « the start that comes just after » says nothing there. Such a machine gives its saves in one number, as this run knows them (read at its
    start, written since: not as the folder is when it closes, or a save made by another program meanwhile would pass for known). The session always goes with that number as its
    `<last>.save`, and a start that finds another one sets it aside. It never reads the image of a match.
    When a save is held by another program the number is not known (false): the session and its mark stay, nothing is loaded in this run and a later start compares.
  * **A run without the game's save writes none** (1.20.0). Another program held the save file at the start (`native/save_read.h`): the game plays from
    its own disks, so its session holds none of the player's saves and the next start would put it over the file. The adapter says so
    (`rrhk_save_held`, called by `rrc_save_held_notice` on the computers, the X68000 and the NES), and the close writes nothing. Exception: the run resumed a last
    session, which brought the saves, and the adapter says that its states hold all of them (`whole`: the Atari ST, the Commodore 64, the Amstrad CPC,
    the X68000, the NES, a game of one disk on the MSX2+; not the Amiga, whose states hold the disk in the drive only). Such a session is written after its `<last>.save`, the
    hash of the save it resumed, so that the next start sets it aside when the file holds another one; with no image to hash, none is written. A held run that
    leaves the session waiting (the row not offered, or closed before the load) leaves an empty mark as soon as the machine says that its save is held: it matches
    no save, whether or not the machine gives an image of it, and the next start sets the session aside, since the program at the file may have been bringing
    a newer save. A close before the first frame writes nothing, since a machine says that its save is held in a frame.
    A machine that keeps one save file through `native/cart_save.c` (the cartridges, the PC Engine, the Mega-CD, the CD-i, the arcade boards) calls nothing:
    its adapter gives `save_notice` (what became of the file: set aside, saving off, in use elsewhere, left there), and the kit applies this rule with `whole`, since the
    states of those machines hold the whole save, and tells the player once, after the words of a resumed session. The Neo Geo and the CPS-1.5 and CPS-2 boards, whose saves have files of their own,
    answer by the same hook, and so do the PlayStation (its memory card), the Nintendo 64 and the computers for a file that was set aside. The rule is the same for a file that could not be used and stays where it is (`RRHK_SAVE_OFF`, and `RRHK_SAVE_LEFT` where the machine has its own words):
    it may be half of a newer save that a program is still copying there. The Game Boy and the Game Boy Color answer so for a clock file that their runtime refused, and there `session_save`
    gives the files as that start read them: a session resumed goes on while they stay as they are, and gives way once one has changed. In a match
    nothing is said before SETUP has told the seat whether it is a guest (`rrhk_session_waiting`), and nothing to a guest. On the Master System and the Game Gear a reset opens the save again: a file still
    held costs the two seconds and the sentence once more, and one that is free by then is read and saved from there.
  * **A restart starts fresh and writes nothing** (review B2). The kit's own reopen (`rrhk_stop`: the Master System's reset)
    and a machine that starts its program again ([D71](#d71): the Amiga's, the Atari ST's and the Nintendo 64's restart, a Neo Geo
    changing mode, through `RETRORECOMP_RESUME_FRESH` for the next process only) save nothing at that stop, and the next start
    removes any `.last` instead of loading it.
  * **Never in** a hidden-window test run, a test process (`RETRO_RECOMP_TESTING`), a run with `RETRORECOMP_NO_RESUME`, a
    converter's run the machine calls unattended (`RrhkMachine.unattended`: the computers' `--frames`, the X68000's state
    options, the Game Boy's scripts and benchmarks), or a network match. The converter's discovery runs of the Z80 machines
    are `--headless`, without the kit, its other runs use their build folder (the tick is keyed by the state path, so a copy
    elsewhere is never on), and `play --headless` sets `RETRORECOMP_NO_RESUME`.
  * **Offered by opt-in** (`RrhkMachine.resume`), on every machine on the kit but the Nintendo 64 and the PlayStation (too
    large and slow a state for now, Arthur). There, and in Adventure (ScummVM), the row is absent, not greyed. The Master
    System and Game Gear offer it only where their runtime serves a state: the banked engine, not the « functions » one, not
    the reference interpreter (`SMSRECOMP_REFERENCE`), not two Game Gears linked by the environment's switch.
  * **The special cases.**
    * **Game Boy and Game Boy Color:** the adapter names the slot-1 file (`state_path`) once the game runs; the kit asks until it
      has the name, in every run (F8, F9 and the save menu need it too: without a name they are refused, and nothing is written). It reads and writes any other path
      with the runtime's file functions, with the slot's resets after a load.
    * **Master System and Game Gear:** the runtime saves and loads the path it is given (`smsrecomp_state_file_now`, since 1.20.0), at the same instruction
      boundary as F8 and F9: the F8 file is never touched. Until 1.12.1 the adapter renamed it aside around the request; a file a killed game left
      so (`<game>-quicksave.state.hold`) is given back at the next start (`rrhk_hold_recover`).
    * **X68000:** the path the kit gives is used, and a resume is checked against the disks (`RrhkMachine.resume_allowed`).
      Its states carry the writable disks, and a load writes them back. So when the game closes having written its last
      session, the disks' hash is kept in `<last>.disks`, after the core's final flush. A resume is allowed only while the
      disks on file still have it; otherwise « Disks changed since the last session: new start ».
    * **Neo Geo:** a restart into the other mode (AES/MVS) is a restart: no last session saved, the other mode starts fresh.
  * **The converter's resume check.** `RETRORECOMP_HOST_RESUME_QUIT=<frame>` stops a run as a player does, at that frame.
    The log gives `last session saving` / `last session resumed` with the guest frame and the machine's digest, which must
    match. Self-test: `tools/hostkit_resume_selftest.py` (fake machines, no ROM): the save and the load, the runs that never
    resume, a build without states, the bound, a crash after a resume, the row off, restarts, a file a 1.12.1 game left aside, a failed
    rename, a close before the load, a state file named late or never, a save written by a run that does not resume, a save held at the start.
  * **Only at the start and at the close** (Arthur, 29 November 2026): no save while the game runs, so nothing can slow it.
    A tick in the converter's per-game menus may come later.
* <a id="d39"></a>**D39 — The mouse cursor hides while playing** (players' feedback relayed by Arthur, 1 December 2026). In a
  game without a gun, the system cursor hides after 2 seconds without a mouse movement over the game, in a window and in every
  fullscreen mode, and shows again at the first movement. It stays shown while a menu of the kit (F2, F3, the pause and help
  pages, Quit) or the chat is open. One rule for every machine on the kit: `rrhk_cursor_idle` in `rrhk_pointer.c`, called at
  every iteration from `begin_frame` (`rrhk_main.c`), on the kit's clock. No option: a movement brings it back at once.
  * **Gun games** (Zapper, Light Phaser, Menacer, Justifier, Super Scope, GunCon) keep D37's rule (`rrhk_pointer_cursor`):
    hidden over the picture while the mouse aims, shown outside it and over a menu, hidden with two mice.
  * **Computers with a captured mouse** (Amiga, Atari ST, X68000, the CPS-1 spinner): relative mode hides the cursor as
    before. Once released (Ctrl+Alt+M or a middle click), the cursor follows this rule.
  * **ScummVM** is not on the kit: its own backend draws the game's cursor and hides the system one, unchanged.
* <a id="d40"></a>**D40 — Wheels and pedals** (a player's request, Arthur's go of 2 December 2026: « un système simple, un peu universel »;
  project's study). `native/hostkit/shell/rrhk_wheel.inc`, included by `rrhk_input.c`.
  * **Any joystick, learned by moving it.** F2 › Controls › **Wheel and pedals**: no list of models and no degrees, which the PC does
    not know. Four steps, each ended by Enter or by any button: at rest, the wheel turned right **to the full lock the player wants**,
    the accelerator, the brake. The axis that moved most since the rest is the one. A control that did not move is left out, so a
    gamepad player learns the two triggers only and keeps the stick. Esc drops everything.
  * **An axis is (device, axis, rest, end)** and its value `(now - rest) / (end - rest)`: a pedal resting at either end, an inverted one,
    two pedals on one axis (the same rest, opposite ends; pressed together they cancel out), pedals plugged beside the wheel. A pedal
    counts as released until its axis has moved once, because SDL may not know its real rest before.
  * **The device joins the players' list.** A wheel SDL has no gamepad mapping for gets a plain one of its first twelve buttons and its
    hat, only once it was set up (never Back, Start, L3, R3 or Guide, which the Quit, Restart and Options combinations hold: which button of the wheel they
    would be is chance; F2 binds the game's Start); it is then a pad like another (the Gamepad row, F2's bindings, hot-plug, D11) and becomes the
    player's. A wheel nobody set up is ignored, as before. Buttons past the twelfth are not read. Pedals of their own
    that a set-up in use reads are found again when they are plugged again; an axis the device does not have (a damaged file) is left out.
  * **Where the steering goes.** A machine that reads sticks (`analog_sticks`): the left stick's X, in proportion. A digital pad, or a
    DualShock in digital mode (`RrhkMachine.digital_pad`): **pulses**, the direction held during a share of the frames equal to the
    turn (two frames at least, by a remainder carried from one to the next, always past 80 % of the lock), or a **threshold** (held
    past 10 % of the lock). Pulses are the default by reasoning, not by a test: in most of these games the car moves while the
    direction is held. A wheel owner must compare the two.
  * **Where the pedals go.** `RrhkMachine.pedals` (a cabinet): two analogue words, `RRHK_AXIS_RX` the accelerator and `RRHK_AXIS_RY` the
    brake, 0 released to 32767 pressed, both at once; without learned pedals the right stick up and down, and the triggers (D52). Otherwise two buttons of the
    game (the first two face buttons until the rows say otherwise, past 30 %, held and never pulsed), or the right stick when the player
    chose it on a two-stick machine. A test run's script (`rrhk_script.inc`) plays a cabinet with the right stick, by the same rule.
  * **In a session** the port whose pad says digital or analogue is the seat's (`rrhk_session_own_port`), port 1 when the controls are shared or in turns.
  * **A trigger used as a pedal** leaves its own binding and its speed shortcut (Fast forward, Max speed); the page says so.
  * **All of it is made on this PC before the pad word and the sticks**, so a session, a replay and a rollback carry the result and no
    protocol changes. The word asked twice in a frame is the same.
  * **Kept** in `[Wheel.<device>]` (`steer`, `accelerator`, `brake` = device axis rest end, `sensitivity`, `deadzone`, `threshold`,
    `right_stick`, `on`), base-only keys (D36). The device is its GUID without the CRC of its name; another SDL driver numbers the axes its own way and
    is another device. The base file is the one beside the game, so a wheel is set up once per machine's folder. The two buttons the pedals press
    are the machine's: `[<Console>.Wheel] accelerator`, `brake`, in the profile when there is one.
  * **Not done:** force feedback, the PlayStation's neGcon, a clutch. No real wheel has been tried.
  * Self-test: `tools/hostkit_wheel_selftest.py` (virtual wheels, pads and pedals through the real loop).
* <a id="d41"></a>**D41 — Real light guns** (the same request and go; sections 1 to 3 of the same study).
  * **One gun acting as an absolute mouse** aims with the system cursor, as any mouse since 1.6.x: nothing changes there.
  * **In a two-gun game a device that reports positions aims where it points** (D37's two mice): Windows Raw Input with
    `MOUSE_MOVE_ABSOLUTE` (over the primary screen, or the whole desktop with its flag), X11 axes in absolute mode (over the whole
    desktop: a device mapped to one screen by hand is not followed). Before, positions were turned into motions with a drift on
    Windows, and read as motions on X11. Outside the window or the picture is off the screen. An ordinary mouse beside a gun keeps
    its motion. A gun whose cursor is moved by software names no device in Raw Input and cannot be told from another.
  * **The side button** of a gun's own mouse shoots off the screen, as D37 said: the two readers gave three buttons only.
  * **The reticle has a third shape, Hidden**, for a real gun or a game that draws its own sight. The gun page scrolls past ten rows. Since 13 December 2026
    the row is named **Crosshair: Cross / Dot / Hidden** (« Shape » before: Arthur looked for it and did not find it), and Size and Color go away when it is hidden.
    Since 30 December 2026 a gun aimed with a finger shows none, whatever the row says (`rrhk_reticle_shown`): the shot is where the finger touches.
  * **The border** of a gun with a camera: a closed frame of one colour at the edges of the output, then black, then the picture.
    In fullscreen only: in a window the gun's software would spread the window's border over the whole screen. The sizes (thousandths of the height) and the
    colours are a table at the top of the gun page's code in `rrhk_pointer.c`, to be settled with players who have such a gun; Off by
    default. `rrhk_game_rect` places the picture in what remains, so the display modes, the machines' own placement, the looks,
    rotated cabinets, the aim and the reticle follow, and the machine's picture and digests do not move. The frame is drawn last
    (`rrhk_border_draw`), menus included, so that the gun keeps finding the screen. `[LightGun] border`, `border_color`, base-only.
  * **Set, it is drawn whatever aims** (Arthur, 7 December 2026: he set the border, aimed with his pad's gyro, and saw none; « set to ON, the border
    must show whatever is plugged in »). There is no detection of a camera gun: the row is the player's word. In fullscreen only (the row says
    « (in fullscreen) » in a window), and only in a game whose gun is plugged (a pad in the gun's port: no gun, no border). From the review of
    3 December 2026 to then it went away while the pad aimed, or while player 1 played a game whose gun is an option with the pad, and the row said
    « while a gun aims ».
  * **An X11 device that gives positions without their limits** moves by their difference, as a mouse: where it points is not known.
  * **No vendor's software, driver or protocol**: recoil stays the gun's own.
  * **Set up once, for every machine**: before Retro-Recomp starts a game, its machine's base file receives the `[Wheel.<device>]` and `[LightGun]` sections it
    lacks from the other machines of the same Export folder (`retrorecomp/device_settings.py`; the latest written wins, nothing is replaced). A game
    started by hand reads its own file only.
  * Self-test: `tools/hostkit_guns_selftest.py` (cases `absolute` and `border`). No real gun has been tried.
* <a id="d42"></a>**D42 — « Move it here? », and the hold times said** (a player's requests, GitHub issues 6 and 8, accepted by Arthur on 2 and 3 December 2026).
  * **A combination another row holds** (Quit, Restart, the quick ones, Fast forward, Max speed, Options, Screenshot; keyboard or gamepad)
    names that row and asks « … uses it: move it here? ». Enter or A frees it there (that row shows « Unassigned », kept as such) and gives it to
    the row that asked. Any other key or button, the focus lost or a pad unplugged changes nothing. The press that answers is nothing
    else. « Kept for the chat » (R3 + Select) and the fixed keys stay refused. `rr_options_move` in `game_options.h`.
  * **The game's own controls** are as before: a key or a button another control holds swaps with it at once (`rrhk_assign`), both rows showing it.
  * **The hints** of Quick save and Quick load say « Hold 0.5 s » and « Hold 1 s » (« Hold 0.25 s » and « Hold 0.5 s » since [D67](#d67); the self-test checks them against the two constants). In play, a
    quick combination let go before its hold was over says so once (`rrhk_options_let_go`), except a brush (under 60 ms) and
    except when the game itself has one of its buttons or triggers on player 1's pad: there a short press is the game's.
  * `game_options.h` is a host file and is in no quick-state key (`console16_state.state_layout_files`, `tests/test_legacy_compat.py`).
  * A control page shows fourteen rows, not fifteen: the line that says these hints was drawn under the panel, over the game's picture, on a page of
    fifteen rows or more.
* <a id="d43"></a>**D43 — Screenshots** (a player's request, GitHub issue 7, accepted by Arthur on 2 December 2026). `native/hostkit/shell/rrhk_shot.inc`,
  included by `rrhk_main.c`.
  * **The row.** `RR_COMBO_SHOT` (`game_options.h`), the eighth combination of player 1's pages, fired by a press: **F10** by default, no pad button.
    `[<Console>.Options] screenshot_key0` to `2` and `screenshot_pad`; a missing key entry reads as the default, a 0 as cleared. The keys the
    kit uses alone are refused. F10 was free: the kit and the adapters use it nowhere, except as a guest's key of a computer, which keeps it
    (`rrhk_options_screenshot`: `rr_options_host_fkey`'s rule, then Ctrl+F10).
  * **The picture** (G7, Arthur, 6 December 2026, 1.15.0) is the one the player sees: the game's area of the window at its size on the
    screen, with F3's filter or look and its style, read back from the frame (`rrhk_shot_grab`, `SDL_RenderReadPixels`) inside
    `rrhk_present_picture`, before the reticle, the menus, the notices and a gun's border are drawn: none of them is in it, nor the black
    bands beside the game. One read-back per shot (up to 8K). Under fast forward it waits for the next frame shown.
    **The exact way** (rule 13) stays: the machine's own picture (`shot_copy_raw`, `pixels()`), no filter or look, at its internal
    resolution, its rows or columns repeated where its pixels are far from square (`rrhk_picture_shape`, from 1.5 up, the nearest whole
    number, 4 at most) unless the file would pass 3840 x 2160 pixels (`SHOT_REPEATED_MAX`). It is taken when the frame cannot be read
    back (or no frame was shown for 30 iterations), and always in a build with `RRHK_SHOT_RAW` defined (until 1.15.0, the only way).
    A machine without a picture says « Screenshot not saved ».
  * **The frame loop only copies it** (one copy at the press). A thread turns it into a PNG and writes it, one at a time; a second press
    meanwhile does nothing; the window's close waits for it. The PNG and its deflate (fixed codes, a short match search) are written in the file:
    no library joins the games.
  * **Where:** `<Pictures>/Retro-Recomp/<game> <date> <time>.png` (Windows: the shell's My Pictures folder; Linux: `XDG_PICTURES_DIR` of `user-dirs.dirs`, the home folder itself when it says so, else
    `~/Pictures`), the characters a file name cannot hold replaced. `RETRORECOMP_HOST_PICTURES` names another folder (self-tests); without it a
    hidden-window test run writes nothing.
  * Self-tests: `tools/game_options_selftest.py` (the row) and `tools/hostkit_capabilities_selftest.py` (key and pad in the real loop, both files decoded and
    compared pixel by pixel).
* <a id="d44"></a>**D44 — Every host action of a pad takes a combination** (Arthur, 3 December 2026). The game's own controls stay one button each.
  * **The host-side rows of a machine** join the eight combinations: `host_pause`, `host_media`, and the rows of `RrhkMachine.combo_actions` (the PlayStation's
    Analog, the ColecoVision's keypad, the computers' Pause). Each player's own page and pad; the table stays player 1's (D13). One button, the default
    included, is stored as ever and swaps with the game control that has it; several buttons, or a trigger alone, are `RRHK_PAD_COMBO | mask` in the same
    entry, which a game of 1.12.1 ignores (it keeps its default). A game row never takes one. The capture and « move it here? » (D42) are the table's
    (`RrComboHost` in `game_options.h`).
  * **The longest combination held whole wins** on its pad and blocks the shorter ones until they are let go (`rr_pad_longer`). A press inside a longer one
    (Screenshot, Max speed, Autofire, Options, a host-side row) acts when it is let go, and Pause after 200 ms at the latest (the rule of 1.8.2, which this
    replaces). A press nothing contains acts at once, a host-side button by its own event, as before. Holds need no wait. Fast forward starts at once and stops
    when the longer one is complete. Options is no longer refused inside or around another combination. R3 + Select stays the chat's: Options
    never overlaps it, no press equals it, and in a session it counts as a longer combination.
  * **What the game receives.** No game control waits, ever. The pad word holds every button until the combination acts; then the buttons of a combination of two
    or more are left out of that player's word until all of them are up (`rrhk_pad_hide`, read by `pad_held`). Not earlier: a game may read Start + Select
    itself. In a match they are left out of this PC's own word, before it is sent: no seat applies a rule of its own. Not covered: a gun's
    buttons, the sticks, and the rows a machine reads with `rrhk_action_held`.
  * **Autofire** joins the table (`RR_COMBO_FIRE`, `[<Console>.Options] autofire_pad`, F6 on the keyboard, no button by default). Mute, filter, display,
    record and a machine's F5 or F11 have no pad row: the Options menu has them, and the page already scrolls.
  * **Names:** one set for every pad (A B X Y L1 R1 L2 R2 L3 R3 Select Start Guide); a DualSense's Create button is « Select ». Stick directions are not taken.
  * **The Game Boy's Pause/Menu** has no pad button by default any more: it was Guide, which Options takes since 1.9.0, so it never answered.
  * **How a fired action reaches the machine:** as an event of the kit's own in the loop's order, answered by `rrhk_action_pressed`; an adapter reads its
    host-side row with that call, never `ui->buttons`. The F2 tiles, « Quit? », Give and the wheel's page let none through.
  * Self-tests: `tools/game_options_selftest.py` (`nested`) and `tools/hostkit_capabilities_selftest.py` (`host_combo_script`: the real loop and one virtual pad).
* <a id="d45"></a>**D45 — Alt+Enter** (players on Discord, Arthur, 3 December 2026). On every machine on the kit: from the window to the last fullscreen mode used
  (`[<Console>.Video] fullscreen_mode`, 1 to 3, pixel-perfect by default, written by F4 and Alt+Enter alike), from any fullscreen to the window. F4 keeps its cycle.
  * **Taken before everything else** (`rrhk_alt_enter`, first in the event loop): no row, chat line or machine hook sees its Enter. The pad word, the rows a machine
    reads itself and a computer's guest keyboard read `rrhk_keyboard_state()`, where Enter and Alt are up until both are let go. Nothing waits: an Alt
    held alone reaches a computer's program until Enter is pressed.
  * **A computer with the whole keyboard** (Ctrl+Alt+K, or the host's typing in a match) keeps Alt+Enter, except under a menu; Ctrl+Alt+Enter stays the kit's there. AltGr (Ctrl+Alt on
    Windows), Shift and the Windows key are not this shortcut.
  * **Adventure (ScummVM)** is not on the kit: the engine's own default is Alt+Enter too.
  * Self-tests: `tools/hostkit_capabilities_selftest.py` (`alt_enter_script`) and `native/neogeo_controls_checks.c` (the words, with a keyboard of its own).
* <a id="d46"></a>**D46 — A gun or wheel page only where the game takes one** (Arthur, 3 December 2026).
  * **Guns.** `rrhk_pointer_page` (reticle, pad aim, border of a camera gun) exists only in a game whose adapter declares `pointer`, which the converter decided for that game:
    a game whose adapter declares none has no gun setting anywhere. `tests/test_gun_declarations.py` makes every machine of the registry answer « yes, by this list » or « no ».
    The PlayStation's gun games have the page now (until 1.12.1: the gun without its page). The page names the gun (`pointer_name`, else by `pointer`); an arcade cabinet's is « Light gun », no longer « GunCon ».
  * **The gun or the pad in the same port** (`pointer_active`; the PlayStation's mixed games): while it answers no there is no gun. No reticle, pad aim, captured mouse or border, the gun
    page is not offered, the pad's stick and buttons are the pad word's, and port 2 is read. The answer may change between two frames and must be the same on every
    seat of a match; what the session announces and carries keeps the declared gun's shape. Self-test: `tools/hostkit_guns_selftest.py`, case `choice`.
  * **Two pages of the machine** (`page`, `page2`): an arcade gun set has the gun's page and its DIP switches'. Each has its tile; Left and Right turn them.
  * **The gun's or the pointer's tile in Controls** (Arthur, 4 December 2026): the Controls sub-page of F2 has, after the players' tiles and the wheel's, a tile of the
    gun page (a declared gun, whose page is the machine's first) or of a mouse game's « Pointer » page (D47): a pistol or the mouse. That page has its tile there
    only, not on the main page (Arthur, 4 December 2026, the same day); Esc comes back to it; the ring's order does not change. Self-tests:
    `tools/hostkit_guns_selftest.py` (cases `pointer`, `pictures`), `tools/hostkit_capabilities_selftest.py` (the ring).
  * **A page reached by turning the ring opens on its title when its Left and Right change a value** (Arthur, 4 December 2026): the graphics page and the
    « Wheel and pedals » page, on every machine. Before, the next Left/Right changed the first row's value and a player turning with Left/Right was stuck
    there. On the title (a mark each side of it, no row lit) Left/Right, Tab, LB/RB and the D-pad go on turning; Down, Enter or A enter the rows, where
    Left/Right change values and Tab, LB/RB turn as before. Opened from its tile, F3 or the options, the page
    opens on its first row as before. The other pages of the ring (players, the machine's own, options) change their values with Enter, A, + and -, so
    Left/Right always turn them. `RrhkUi.on_title`; self-test: `tools/hostkit_capabilities_selftest.py` (the whole ring of a gun machine with a wheel game
    and DIP switches, both ways, keyboard and pad).
  * **The « Wheel and pedals » tile** (`wheel`): never by default; `RRHK_WHEEL_GAME`, an arcade set whose catalogue has a wheel or a pedal; `RRHK_WHEEL_PLUGGED` on the Mega Drive, the
    Super Nintendo, the PlayStation and the Nintendo 64, until a reviewed list names their driving games: the tile shows while SDL sees a steering wheel or a device was set up. What
    was set up before keeps working wherever the player holds that device.
  * **One gun, a light gun beside a mouse:** both move the system's one cursor, so the device that moved last aims; a camera gun reports all the time, so it wins. No choice is offered.
* <a id="d47"></a>**D47 — A pad's gyro and touchpad as a gun's aim or a mouse** (Arthur, 3 December 2026; `shell/rrhk_motion.inc`).
  * **One path for every machine.** A gun's crosshair takes the gyro's and the touchpad's movement on top of the stick's (`pad_aim`): the gyro for the fine aim, the stick
    for the long way, on every gun page, two-gun games included (each pad its own). A game with a mouse (`session_mouse`: the Amiga, the Atari ST, the X68000, the CD-i,
    the CPS-2 dial boards, horizontally) adds `rrhk_motion_mouse`'s whole counts and buttons to its mouse, captured or in its mouse-game profile. The SNES, Mega Drive,
    PlayStation and MSX mice are modelled by no machine yet: they get it the day one sets `session_mouse`. Both become this PC's aim or mouse counts before a match's
    LOCAL: every seat gets the same values and the session carries nothing new.
  * **The gyro:** SDL's sensor events, integrated on the pad's own clock; turning left and right (yaw) or tilting to a side (roll) moves x, tilting up and down (pitch) moves
    y. The roll since 7 December 2026: Arthur tilted the pad left and right and the crosshair hardly moved across, only the yaw being read; up and down was right.
    SDL's axes: counter-clockwise around each axis seen from its positive end (y up, z toward the player), so a turn or a tilt to the left is positive and across is
    `-(yaw + roll)`. The average while the pad has been still for half a second is taken off the next readings (the page: « Set the pad down a second to calibrate it »). Used only while its row is on, a gun this pad aims
    or the game's mouse reads it, the window has the focus and no menu or pause is up. Since 1.20.0 a menu or a pause leaves it on, unused: turned on again, SDL
    asks the pad for its calibration on the game's own thread, a wait over Bluetooth at each return to the game. A pad changed or plugged back starts again and calibrates again; one given to another player from the menu is asked of SDL (`gyro_on`): its gyro stays on, and goes off with the row, or is turned on again when the change closed the pad.
  * **The touchpad** (DualShock 4, DualSense): a finger's movement moves the pointer, as a laptop's does; a finger put down moves nothing. Pressing it clicks: one finger the
    left button (a gun's trigger), two fingers the right one (a gun's second button). A touchpad button bound to one of the game's controls stays that control. No tap.
  * **Rows** (the end of the gun page; a mouse game's « Pointer » page, which joins the page ring and the tiles when player 1's pad has a gyro or a touchpad), kept in the
    pointer section: Gyro sensitivity (Off, 1 to 10; Off), Gyro while (Always, or a shoulder or stick button held), Gyro vertical (Not inverted, Inverted), Recentre (guns: a
    button that puts the crosshair in the middle; none), Touchpad sensitivity (Off, 1 to 10; 5). Since 7 December 2026 (Arthur: « the numbers 1 to 9 mean nothing ») the
    two speed rows are named sensitivity and their help line says what a higher one does: « Higher: less tilt needed », « Higher: shorter swipe. 2 fingers:
    right »; the other gyro rows say « Set the pad down a second to calibrate it ». Every help line of these rows fits 42 characters in the five game
    languages (Arthur, 7 December 2026: every pad text short; the long explanations are here and in CONTROLS.md). The gyro's rows show only where a pad has one, the touchpad's where a pad has one. In a game whose gun
    is an option, turning the gyro on turns the pad's aim on at its usual speed, and turning it off gives back what the player had. The precision button slows both.
    A gun takes the hold and recentre buttons and the touchpad's click from the pad, as its other buttons; a mouse game takes nothing from the pad, so a hold button
    there is still the game's too.
  * **Bluetooth:** a DualShock 4 or a DualSense shows neither until SDL puts it in its full mode, which takes a hint (`SDL_JOYSTICK_HIDAPI_PS4_RUMBLE`, `_PS5_RUMBLE`). The
    rows show on such a pad, the touchpad as Off; the hint is set once the player turns a row on (`full_mode`), and reset when both rows are off
    (unless the pad light asks for it, [D61](#d61)). SDL cannot put a
    pad back: it stays in its full mode, lost to the programs that read it through DirectInput, until it reconnects; the page says so (« Bluetooth: turns on full mode »,
    then « DirectInput loses the pad until reconnect »). A pad behind Steam Input or
    DS4Windows is an Xbox pad to SDL: no gyro, no touchpad, no row.
  * **Scale, on the screen** (guesses until a hand tries them; `rrhk_motion_to_picture`): gyro 5, 15 degrees cross the shown picture's height and a degree moves as many
    screen pixels across (20 degrees the width of a 4:3 picture), or 10 mouse counts a degree; touchpad 5, a full swipe moves 5/3 of the picture's height, so four
    fifths of the touchpad cross a 4:3 picture (half a picture a swipe until Arthur's Shooting Gallery, 7 December 2026, made him swipe twice), or 320 counts.
    **Why on the screen** (Arthur, 7 December 2026: « up-down is right, left-right too slow » on a 16:9 screen): before, both axes were a share of the picture's width
    in the machine's pixels. On a Master System (256 x 192 at 4:3, square pixels) that was already the same distance on the screen both ways, so the screen's 16:9 and
    the bars at its sides were not his cause: the yaw-only reading above was. But on a machine whose pixels are not square it was not: the NES (256 x 240 at 4:3) moved a
    fifth less down than across, a stretched picture or a 4:3 window changed it again. Now the movement is reckoned in screen pixels, a share of the height the picture is
    shown at (`rrhk_game_rect`), then turned into the machine's pixels by each axis's own scale: one degree, or one width of the touchpad, is the same distance on the
    screen across and down whatever the machine, the screen's shape, a window, a stretch or the bars. No separate across/down balance is needed after that; none is
    offered. **Smooth** (7 December 2026, the same try: the crosshair moved by jerks): the touchpad scans at its own rate, not the frames', so one frame got two
    readings and the next none; each frame now gives the average of its movement and the frame before's (`rrhk_motion_sync`): the same distance, evenly,
    half a frame later (about 8 ms at 60 frames a second). The gyro (250 readings a second) is given as read: 4 or 5 readings a frame, each timed on the pad's clock.
    **The gyro's hops** (7 December 2026, Arthur after the touchpad's fix): no threshold and no rounding in the gyro's path (the crosshair is kept in fractions of the
    machine's pixels), but the reticle was drawn at whole pixels of the machine, about 5.6 screen pixels on a 1080-line screen for a Master System: a slow turn of a third
    of a pixel a frame showed a jump every third frame. The reticle of a pad's crosshair is now drawn between pixels (display only, `fine` in `rrhk_pointer.c`); the
    machine is still given whole pixels, the Light Phaser's own grain, so the shot lands where it did. No smoothing was added to the gyro: no lag.
  * **The stick as a pointer, one function** (`rrhk_stick_travel`, hostkit.h): nothing inside D1's threshold, then the travel past it, round, in integers so that every seat of
    a match agrees. The gun page, the computers' pad-as-mouse and the CD-i's pointer read it; before, there were three copies, the computers' per
    axis (a square). No rest calibration of the stick: the threshold is half the travel, far above a worn stick's offset. **Proof:** `tools/hostkit_guns_selftest.py`, cases `gyro`, `gyro2`, `optional`, `bluetooth`, `pointer` (SDL's events pushed for virtual pads,
    the pads' gyro and touchpad stood in for; `gyro` also checks a tilt to the right moving across as far as a turn), `geometry` (a degree and a swipe the same distance
    on the screen both ways, and the reticle's size, for a Master System, the NES, a 640 x 480 machine and a PlayStation's 320 x 240 aim, each on a 16:9 screen with
    bars, a 4:3 window and stretched). Not proved: that SDL turns a real sensor on, the axes' signs, the feel. The pads tried by a hand are named in CONTROLS.md.
* <a id="d48"></a>**D48 — A key of the machine on a control of the pad** (a player's request, Arthur, 3 December 2026). On the computers (ZX Spectrum, Amstrad CPC, MSX, MSX2, MSX2+,
  Amiga, Atari ST, X68000) each control of a player presses the joystick, as ever, or one key of the machine. `native/hostkit/shell/rrhk_padkeys.inc`, included by `rrhk_menu.c`.
  * **Two links, not one.** F2's binding (a button, or a PC key, presses a control) does not change. What the control presses is new: `rrhk_pad_keys` gives a frame's pad word without
    the controls that hold a key, and those keys as host scancodes. So the pad word decides everything: autofire, a test run's script, a frame run again.
    A control with a key presses that key alone: not the joystick, nor what the machine adds to it (the CPC's and the MSX's cursor keys and SPACE, Start's key).
  * **What a machine declares:** `guest_keys` (its keyboard as it is drawn: a label of three characters at most, the whole name, the host key that stands for it in the adapter's own
    table), `guest_key_columns` (at most 13, for 9 rows), `key_rows`, `pad_default` (what a control presses without a key, when it is a key), `pad_key_defaults` (reviewed keys of one
    game: none today) and `pad_keys_path`. `rrc_pad_key_table` of `rrhk_computer.inc` wires them. A key no PC keyboard has takes one of F13 to F24 in the adapter's table.
  * **One filter.** `rrc_guest_key` says whether the machine has a host key down: a key a pad holds, else the PC's by the rules of the guest keyboard. Every adapter asks it; their
    five copies of « is this key bound to the pad » are gone.
  * **A match** (agreed with the multiplayer specialist; no change of the session's ABI): the host's map is every seat's, port by port; a guest keeps its own bindings. It travels as
    two run-changing options the kit writes and reads itself, around the machine's: `padkeys1=` and `padkeys2=`, two hexadecimal digits per control, the map in force; an empty value is
    no key. SETUP starts every seat from nothing, so a line that does not come is no key for everyone. HELLO, the match's baseline and the host's RELAUNCH
    check write them through one helper. The map is frozen: the page refuses, nobody writes the file, and a guest whose keys differ is told once.
    The keys a pad holds do not depend on this PC's focus or menu there. While the host types, Start's key and the aliases of a pad are left out, a key given to a control never is.
  * **A mouse game of a computer:** a control with a key is no mouse button and moves no pointer, the stick's side of that direction included; the captured mouse keeps its own button.
  * **Six more controls,** « Key 1 » to « Key 6 » (`RRHK_KEY_ACTIONS`), after the machine's own, so that no saved binding changes place. They press nothing until a key is given to
    them, and start on X, Y, L1 and R1, the last two on nothing. A default button another control of the player has, or one of the player's combinations uses, is dropped
    (`rrhk_key_rows_settle`), never shared.
  * **The page.** The gamepad page has a column for what each control presses. K, or Y on the pad, opens the chooser: a press on the PC keyboard is taken at once (the printed letter on
    every layout, any other key by its place, Escape to go back), or the D-pad, A and B walk the machine's keyboard. Restore defaults gives the joystick back. A host-side row (Pause) has no key.
  * **The file** `pad-keys.cfg`, beside the game's `player.cfg` (which a 1.12.1 game drops when anything follows its one line): a first line with its version, then one line for each
    control that differs from the default. A line that is wrong and the whole file is ignored.
  * Self-test: `tools/hostkit_padkeys_selftest.py` (the real loop with virtual pads, on a 1.12.1 preferences file; then each computer's adapter with stubs for its machine: every key of its table, from a
    pad, presses what typing it presses). The X68000's is in `tests/test_x68000_controls.py`.

* <a id="d49"></a>**D49 — A mouse is always a gun** (Arthur, 4 December 2026, after trying the gun games with a plain mouse). On every machine and every gun: the left
  button is the trigger, the right one the gun's second button (the shot off the screen on a trigger-only gun), the middle one its third, and **a turn of the wheel**,
  either way, is the shot off the screen: the reload of the gun games, which a plain mouse could not give in a window or a stretched picture, where nothing lies off the
  picture to click on (Maximum Force refills its clip only so). The side button still does it. A turn made at a menu or outside the game is no shot. With two mice told
  apart (D37), each gun's own mouse reloads with its side button. Self-test: `tools/hostkit_guns_selftest.py`, case `gyro` (the wheel's gate).
  * **One mouse is gun 1.** With the two-mice rule (D37), a mouse remembered on gun 2 no longer waits there while gun 1 has neither a mouse nor a remembered name: it
    takes gun 1 (Arthur's one mouse was remembered on Alien3's gun 2 and aimed player 2). A device without a name (a virtual one) takes no gun by its click.
    Self-test: case `lone`.
  * **A gun game starts calibrated** (the arcade boards). A set whose own gun adjustment would stop a player alone (Alien3:
    its test menu, which sets the gun limits a blank EEPROM lacks) carries that adjustment as script rows (`ArcadeMachine.gun_setting`, `ArcadeGame.gun_setting`: inputs only, our own, no ROM byte). On a first
    start, with no saved memory yet, the window plays them unseen and unheard, then starts the game again from frame 0 with the memory the adjustment wrote; the
    saved memory keeps it from then on. A conversion's runs never do it (they have no saved memory to begin with and play their own routes); `--set-guns` does it
    in a headless run (ARCADE_PLAYER.md). It is done at the first start rather than at the conversion: nothing is added to the executable, and it is the machine's
    own path. Laser Ghost used this until 13 December 2026; its board now starts adjusted
    (SEGA_SYSTEM16.md). In a match (30 December 2026) the host's game plays it before its window opens, then gives its board back as it was just started, with
    the memory the adjustment wrote; a guest's plays none and starts from that memory. The converter says which one is the host's (`RETRORECOMP_NETPLAY_HOST`).
* <a id="d50"></a>**D50 — What the F1 page says of the special controls** (Arthur's G11 and U15, 6 December 2026). `rrhk_special_now`
  (`rrhk_pointer.c`, with `rrhk_wheel_now` from `rrhk_wheel.inc`) fills an `RrhkSpecialNow`: the guns the game reads now, what aimed each one
  last (`RRHK_AIM_NONE`, `_MOUSE`, `_PAD`, `_DEVICE`: its own mouse or a real gun), whether that pad's gyro and touchpad rows are on and the
  pad has them, whether the cabinet is driven with a wheel or pedals (`RrhkMachine.wheel`), and whether a wheel or pedals set up in F2 ›
  Wheel and pedals drive player 1 now. It reads settings and the last aim, so it is valid with a menu open; the words are the interface's.
  Self-tests: `tools/hostkit_guns_selftest.py` (case `gyro`: the pad aims with its gyro, then its row off) and
  `tools/hostkit_wheel_selftest.py` (case `combined`: wheel and pedals, then the pedals unplugged). The converter's side, which game
  reads which special control (a column of the lists, the front-end's « Light Gun » category), is `retrorecomp/special_controls.py`.
* <a id="d51"></a>**D51 — A machine's own stick dead zone** (the System 24 / X / Y Board specialist's proposal for P1, 6 December 2026).
  The F2 « Stick dead zone » row starts at `RrhkMachine.stick_deadzone` (percent, 0 to 30) instead of 0, and Delete and Restore defaults
  give that value back; a value the player chose is kept as before. The other machines leave it at 0, the raw sticks: their games have their own
  dead zone. The arcade player declares MAME 0.289's default, 15 %, for a set with analogue controls (`rrhk_arcade.c`): a cabinet has no
  dead zone of its own, so a pad's stick that drifts would steer a wheel or a yoke, and while it is not 0 the arcade core ignores the
  d-pad. Self-test: `tools/hostkit_capabilities_selftest.py`. Not tried with a real drifting stick.
* <a id="d52"></a>**D52 — The pad's triggers are a cabinet's pedals** (Arthur's choice B for P1, 6 December 2026: « R2 accélère, L2 freine »).
  On a machine with pedals (`RrhkMachine.pedals`: the arcade sets with an accelerator or a brake), a player who learned no pedals in F2 ›
  Wheel and pedals drives them with the triggers too, R2 the accelerator and L2 the brake, in proportion; the right stick still works and
  the stronger of the two wins. Such a trigger is no speed key (Fast forward, Max speed), as a learned one (D40). A trigger the player bound
  to a control of the game stays that control; learned pedals take over from the triggers. A test run's script and a match's replayed
  sticks are as before (the script plays the right stick), so no conversion's routes and no other machine change. `rrhk_wheel.inc`
  (`trigger_pedal`), `rrhk_input.c` (`rrhk_trigger_bound`). Self-test: `tools/hostkit_wheel_selftest.py`, case `sticks`. No real pad
  played a race with it yet.

* <a id="d53"></a>**D53 — Rewind** (Arthur, 6 December 2026; GitHub issue 4). Off by default: an options row « Rewind: Off / 30 s / 1 min », kept for the
  machine (`[<Console>.Options] rewind`). On, the kit keeps a copy of the machine every 6 frames in one ring allocated once (the rollback hooks `snap_bound`,
  `snap_save`, `snap_load`; no file; 256 MB at most, the duration is what fits). **Backspace** held, or player 1's « Rewind » combination (the tenth row of
  the gamepad page, no button by default), goes back: every second shown frame the newest copy is loaded and one frame runs from it, silent, the machine's
  side effects off; let go, the game plays on from there. It never crosses **the game's own save**: when the save image (`session_save`, read-only) changed
  since the last copy, the older copies are dropped (« The game saved here: no further back »). Never in a network session, never in the converter's runs,
  never on F8 / F9 (no file is written). Only a machine that proved it sets `RrhkMachine.rewind` (a run, back, the same run: the same digests and pictures);
  a machine whose guest owns its loop is not offered yet. The fallback counters stay cumulative: a frame run again counts, and teaches nothing. Shell:
  `native/hostkit/shell/rrhk_rewind.inc`. Self-test: `tools/hostkit_capabilities_selftest.py` (`rewind_script`). `RETRORECOMP_NO_REWIND`
  keeps it off (`tools/hostkit_ab.py` sets it, so its scripts count the same rows on both sides of a comparison).
  * **Off, a press says so** (GitHub issue 48, 30 December 2026: a player gave it L2, pulled it, and nothing happened). Its key or its button pressed in play
    says why, once a press: « Rewind is off: F2 > Options > Rewind » (the menu's key as the player set it, the tile's and the row's own names), « Rewind: Not
    with this game », « This game writes its save all the time: no rewind ». Nothing is turned on: the copies take memory (`rrhk_rewind_refused`).
    The same rule holds for the kit's other commands: in a match Rewind, Fast forward and a computer's fast loading say « Not during a multiplayer game »,
    the pad's Max speed « Set by the host in multiplayer » as its key did, and Change disc with no disc « Not with this game ». A button the game itself has stays the
    game's, without a word; several buttons together are no press of the game, and speak (`rrhk_combo_may_speak`). Self-tests: `rewind_refused_script`, `rewind_own_button_script`, and the match's tiles in `tools/hostkit_session_selftest.py`.
  * **Off, nothing runs.** The size of a copy (`snap_bound`, one snapshot on some machines) is asked only once the option is on; a
    build without a copy (a bound of 0) then reads « Not with this game ». Every reset forgets the copies: Shift+F1 and the pad's
    Restart (`rrhk_rewind_forget`), a quick load, a resumed session.
  * **Saves that never stop.** A save is a burst: the copies in a row whose save image changed count once (a serial EEPROM is
    written over several frames). Rewind goes off for the run, with the notice « This game writes its save all the time: no
    rewind », when one burst lasts 30 copies (3 s at 60 Hz) or when 8 saves begin within 40 copies (4 s); a hold stopped by a save
    within 2 s says « This game saves often: rewind stops at each of its saves ». Measured on 6 December 2026, 3,600 frames each
    with Start and A pressed now and then: NBA Jam (Mega Drive, EEPROM) 2 saves, the longest 2 copies; Sonic the Hedgehog 3
    (SRAM) 1; The Legend of Zelda 1 (2 copies); Neutopia none; Dragon Warrior (battery RAM rewritten all the time) 13 saves begun
    in 40 copies, off at the 40th copy. Super Mario RPG and Yoshi's Island wrote theirs at 118 and 158 of 200 copies.
  * **Proof on real games** (6 December 2026, the maintainer's smoke runs: the kit before rewind against this branch, a hash of
    every picture and of all the sound, 1,200 frames, Backspace held from frame 600 to 720). Option off and option on but never
    pressed: every picture and all the sound **identical** to the kit before rewind on Zelda (NES), Neutopia (PC Engine), Phantasy
    Star II (Mega Drive), Final Fight (CPS-1), A Link to the Past, Super Mario RPG, Yoshi's Island (Super Nintendo) and Dragon
    Warrior (NES). Held: Zelda, Neutopia, Phantasy Star II and Final Fight went back (Zelda from frame 599 to 241) with no
    picture that the plain run did not show at that frame, and played on; Zelda's two saves held as walls.
  * **The Super Nintendo's first picture after a load.** On A Link to the Past 6 of 1,200 pictures differed at first, each the first
    one after a copy was loaded: a load put the PPU back but not the raster journal the picture is drawn from (the sprite-overflow
    flags the drawing walk writes came from the same wrong field). Since the SNES fix (`rr_sn_raster_rebase`, « Super Nintendo: the
    first picture after a state load » in UPGRADES) the same smoke shows 0 differing pictures, and `rrhk_snes.c` offers rewind.
* <a id="d54"></a>**D54 — Real full screen: ON / OFF** (first named « Screen refresh: the desktop's or the game's », then « Full screen: Borderless / Real (the game's rate) ») (Arthur, 6 December 2026, the in-game sheet 04 « real full screen »,
  row name B; renamed twice on 7 December 2026: Arthur looked for it in vain on Alex Kidd, then found neither name plain enough). An
  options row of the Graphics part, right after F4 Display, « Real full screen: ON / OFF » (French « Plein écran réel : OUI / NON »,
  the ON / OFF words of every other row; OFF is borderless, the desktop's rate; ON, the game's rate), with no note under it (Arthur,
  7 December 2026: a row that says what it does has none; a note only where the row alone would mislead, as short as can be). Wayland
  keeps « Not on this system ». Its notices say the same words: « Real full screen: OFF » (a refusal, followed by the display mode
  F4 or Alt+Enter then gives) and « Real full screen: ON, kept ». Offered on every machine with the kit, one choice for every game of this PC
  (`[Interface] screen_rate` in the base file, `desktop` by default: a base-only key, so one choice for the games of a games folder,
  never in a game's own settings). With « the
  game's », full screen (F4, Alt+Enter, a saved mode) sets the screen to the desktop's resolution at the game's rate (50 Hz for a PAL
  game; `rrhk_refresh_pick`, within Auto's 1 %, SDL 2 listing whole hertz): `SDL_WINDOW_FULLSCREEN` with that display mode. Never twice
  the rate: Sync to display locks one frame per refresh. The rate is the machine's held for 60 frames, never one frame's (a Game Boy
  recomputes it every frame); back from Alt+Tab, Sync to display measures again; no mode change in a network session (it would stall
  one seat), nor with Sync to display on Variable refresh (the screen already follows the game; the row says « Not with Variable
  refresh »). 59 and 60 are one family (Windows reports a 59.94 Hz mode as 59). A mode this games folder never kept asks for any key
  or button within 10 s and otherwise goes back to the desktop's by itself (the player may see nothing); a kept mode is remembered
  (`[Interface] screen_rate_seen`). The question has its own two plates in the middle of the screen, drawn over the picture, the
  menus, the F2 tiles and the notices at every frame while it waits (`rrhk_refresh_draw`, just before the present), and its 10 s
  start with the first presented frame that shows it (Arthur's first try, 7 December 2026: he never saw it; the cause is not
  established, and both suspects are closed; his base file then held a kept mode no question was ever seen for, case (a)). No
  press counts before the question was presented 3 times and for 1.5 s (a screen takes 1 to 3 s to lock on a new mode), and only
  frames of a window neither hidden nor minimised and holding the keyboard count: SDL 2 stamps an event when it pumps it, not when it
  was pressed, so what was pressed during the black screen of the change is dropped, a key already down then counts only once let
  go and pressed again, a repeat and a modifier alone (Alt, Ctrl, Shift, the Windows key) never count. Escape, F4, Alt+Enter and
  Alt+F4 mean « the desktop's rate, now » at any moment, say it (« Full screen: back to borderless ») and then do what
  they always do (Alt+F4 only closes the window: it no longer cycles a display mode on the way out); only another key or a pad
  button keeps the mode. While the question is up the machine waits as behind a menu: no pad word, no key, the computers' player
  blocked (their mouse's movement drained), the pad's speed, rewind and quick-state combinations closed; so no press made for it
  reaches the game. When it ends, every key, pad button (read from the pad itself, each given back once let go) and mouse button
  still down is hidden from the game until let go, and a captured mouse's movement is dropped (`rrhk_hold_input`). The press that answers goes no further (the Enter that keeps the mode does
  not flip the row back). A question never presented goes back to the desktop's by itself 15 s after its own 10 s. One log line says
  when it was shown and one how it ended (kept by which key, refused by which key, not answered in time, never shown, cancelled and
  why). A question never outlives its mode: F4, a session, another display, another mode (a kept one included) or a mode that could
  not be set takes it off. The mode kept is remembered as `screen_rate_seen` (not the earlier `screen_rate_ok`, which a build whose
  question could be answered unseen wrote; D54 was never released, so that key is simply not read). **Off by default, never by itself**: only the row turns it on. Windows gives the desktop's mode back when the program ends, a crash or a kill included; X11 keeps
  a changed mode after a crash (a guard follows the Linux check). Sync to display (D30) then measures the
  screen again and locks a 50 Hz game it could not lock on a 60 Hz desktop. Named by what it gives rather than « exclusive »: on Windows
  SDL changes the monitor's mode and keeps the flip presents of the borderless window, so no latency is promised and none was measured.
  Nothing changes in a window, when the desktop already runs at the game's rate, when the screen offers no such mode at the
  desktop's resolution (a notice says so once per rate), under Wayland and XWayland (SDL only imitates a mode there: the row reads « Not
  on this system »), and
  in a hidden-window test run. The desktop's mode comes back with the window, with « the desktop's », when the game closes, and when it
  loses the keyboard (SDL minimizes it). `native/hostkit/shell/rrhk_refresh.inc`. Self-test: `tools/hostkit_capabilities_selftest.py`
  (`refresh_pure_checks`: made-up mode lists of a television and a 144 Hz monitor; `refresh_row_script`: the row, kept, read back;
  `refresh_countdown_checks` and `refresh_confirm_script`: the countdown; the question's gold counted in the frame being presented
  and gone with it; a press pushed through SDL's queue before the question was seen dropped, a repeat refused, a fresh press kept;
  the way back 1.5 s after the first frame that showed it).
  Not tried on a real screen yet: a change of mode makes the screen go black a moment, so never while Arthur works; X11 leaves a
  changed mode behind after a crash (to look at with a Linux proof).
* <a id="d56"></a>**D56 — The F1 page: the key first, what this game has** (Arthur's G11, 6 December 2026). Replaced by [D66](#d66),
  which keeps its rules: the key first, the guns, the wheel, the pedals and the coins of this game named on the page (D50), no key cap of
  the options list longer than `RRHK_HELP_CAP_MAX` (16) characters. The version is at the right of the title, as on every page.
* <a id="d57"></a>**D57 — The menus at 66 %, the options in one list** (Arthur's choices of 6 December 2026: sheet en-jeu/01 **B**,
  sheet en-jeu/02 **A**; RECAP « En jeu » A, B and G10).
  * **66 % (G1).** Every menu of the kit (F1, the F2 tiles and pages, the options, Pause, « Quit? », « Give the controller ») is
    the same drawing at 66 % of the window, centred (`rr_menu_panel_layout`, `RRHK_PANEL_PERCENT`). The unit stays whole, so every
    edge and letter stays sharp: of the window's own fit s = min(w / 256, h / 192), the whole unit whose share lies in 60 to 75 %,
    the nearest to 66 % (1920 x 1080: 4, 71 %; 2560 x 1440: 5, 67 %; 3840 x 2160: 7, 62 %; 1366 x 768: 3, 75 %). **1280 x 720
    has none** (2 is 53 %, 3 is 80 %): the nearest, 2. Never under 2 where the window fits 2 or more (a small window keeps a
    readable text). The veil covers the panel's canvas only (`rr_menu_begin_panel`, and the two questions' boxes): the game stays
    visible, undimmed, around it. The start-up
    plates, notices, the chat and a computer's keypad keep their size. `retro_menu.c` keeps the font of the unit used before, so
    a frame that draws at both sizes swaps two textures instead of building one.
  * **One list (G2, G3, G4).** The options are one list in three titled parts, GRAPHICS, MISC, OPTIMISATIONS, with RETRO-RECOMP
    centred over « Options » (`rrhk_menu_title`). Graphics: F3's Filter, CRT style, LCD style, F4 Display, Full screen (D54),
    Screen format, Sync to display; on a machine with graphics options (D14) the machine's options, Filter, CRT style and CRT picture
    come first and Restore defaults closes the part (no graphics page, tile or place in the ring any more; F3 opened the list on
    its first row and closed it until [D67](#d67), when it walks the looks there too). Misc: Settings (D36), Language, Autofire, Vibration, Sound, Volume, Audio filter, Output device, a
    computer's F-keys, Start-up reminders, Turn badge, Resume, Rewind (D53). Optimisations: Precision, the machine's unlocks,
    ` Max speed, F12's recording. A machine's own row goes by its icon: a CPU's speed and a sprite row that changes the run (the
    NES's extra sprites, the Master System's and Game Gear's limit, Enhanced Neo Geo) are unlocks, a picture-only switch (a palette,
    the TMS9918A machines' flicker reduction) Graphics, anything else Misc. Each row says its function first and its key last, in a
    cap (« Filter: Sharp pixels [F3] »): the rows keep their catalogue form and the first word, a function key, M or `, becomes the
    cap. The parts' titles and a row's note are lines of the list: it shows thirteen, scrolls with the selected row (its part's title
    comes into view with a part's first row), Up and Down go over the whole list, Enter / A / + the next value, - the one before, a
    click Enter; Left/Right turn the ring as before. What a row says (a 3D machine's graphics note, « Config unavailable »,
    Precision's notice: notices are not drawn over a menu) shows on the list's hint line until the next change, as the graphics
    page had it. A shared row the list does not place by name still comes, at the end of Misc.
  * **Precision (G10).** `RrhkMachine.precision`: a machine whose exact paths are selectable (rule 13) sets it; the row « Precision
    mode », first of Optimisations, with « Everything exact, without the shortcuts. » under it, changes the run. In a match the
    host's value is every seat's (the lead's decision of 7 December 2026): the kit adds its own line « precision=0|1 » to the
    run-changing options of session ABI 9 (no new field, not in the engine identity) and applies it on every seat with
    `precision(RRHK_PRECISION_MATCH + value)`, which never saves, so a guest's own choice is the same after the match; a guest's
    row is faded and says « Set by the host in multiplayer »; the host's press is kept as alone and starts the match again for
    everyone. The contract of `precision(set)`: -1 reads, 0 and 1 set and keep, 2 and 3 set 0 and 1 for this run only. On a
    machine whose exact paths give the same hashes (NES, GB, SNES) the host's change costs one restart; on one where they do not
    (the Mega Drive's lazy Z80 rendezvous) it is what keeps the seats together. It never undoes an unlock: those stay rows of their own. The precision inventory
    (6 December 2026) found no exact path a player could select then but the Atari ST's timer D row, which stays its machine's own;
    each machine joins with its specialist when its exact path is behind a runtime option.
    **A held direction repeats** (Arthur, 13 December 2026; `rrhk_events.c`): an arrow key, a D-pad button or the left stick (about half
    way; it moved nothing in the menus before) moves once, then again after 350 ms, every 100 ms, and every 50 ms after the eighth: the pace
    of the converter's front-end (Arthur, 28 December 2026; it was 110 ms after 400). Left and Right on a value (graphics, wheel, fit)
    keep 100 ms, to stop on the one wanted. What repeats is the press
    itself, given to the loop like a real one, so no page changes. Never in play, never A, B or Start, never while a key or button is
    being captured, a wheel is set up, the chat is open or « Quit? » is asked. Left and Right repeat only where they move within a
    page (graphics, wheel, the F2 tiles, the saves, Give); elsewhere they turn the F2 pages once. A repeat, and a stick's press, is the
    menus' alone: the machine, the combinations, the held buttons, a Pause bound to that direction and « Keep this mode? » never see
    it. A lost focus stops it, and what is still held then waits to be let go. A diagonal keeps the direction first taken until the
    other axis is half as much again. (The self-test drives the repeat's clock itself, `rrhk_test_clock`.) As with a keyboard, the last direction pressed repeats and letting it go does not bring an
    earlier one back. Checked by the capabilities self-test's held-direction script.
    These times count from the moment each repeat was due, so the pace is the same whatever a picture lasts (28 December 2026). Some
    keyboards send a held key as a release and a press again (a Cooler Master MasterKeys L, 300 times a second), which the system does not mark as repeats: in a menu
    or a pause, a press whose key cannot have been up for 24 ms gets that mark, whatever the key (`keys_watch`, `key_judged`): it does nothing,
    and a held direction goes on. In play the machine gets every press as it came; only the kit's own keys leave out those of a key held since
    a menu, so that Escape or F2 does not open again the menu it closed. The 24 ms are our choice of the shortest pause of a finger between two
    presses, not a measure. SDL says in what order the keys moved, not when: with a slow picture between two readings, the presses found
    together say it (3 ms at least for each pair, our choice too), and a press that may be a hand's always passes. One case is left: a
    system that itself gives a release late, together with the next press, makes the pause look shorter than it was.
    **The limit:** the fewer pairs a second, the closer the readings must be. At 300 a second the hold is recognised across about 40 ms
    without a reading, whatever takes them (checked to 33, a menu's picture): a slower picture, a look being applied or the screen's
    refresh being measured lets one or more presses of a key held down through. A key that closed the menu and is let go in play can act once
    more on a machine that reads the keys once a frame: two frames of 50 Hz are too long to tell (4 times in 200 in the self-test, from 280 to
    330 pairs a second), at 60 Hz about 2 ms are left, so a frame late can do it; read in the middle of the frame, 9 ms are left.
    At 30 a second (no such keyboard is known to us), only while a menu's picture takes less than about 12 ms to draw, and neither in a match nor in play, where the keys are read once a frame: beyond,
    some or all of its pairs act as presses.
    `tools/hostkit_menu_held_selftest.py` holds each direction on each page by a key, such a keyboard, a D-pad and a stick, then Enter,
    Tab, Escape, F2 (from the game too) and an arrow in a pause, and gives quick presses by hand, on five screens, two of them very slow to draw;
    a hand that keeps its own time while a press takes long to handle loses none.
    - **The Mega Drive** (with the 32X's Mega Drive half): the per-pixel picture and the sound CPU's immediate rendezvous, kept per
      game ([UPGRADES.md](UPGRADES.md#mega-drive-precision-mode-1150)).
    - **The row's note.** `RrhkMachine.precision_note`: a machine whose row leaves part of it on its shortcuts gives its own note,
      so « everything exact » is never claimed where it is not; NULL keeps the shell's. The 32X says « Exact on the Mega Drive
      side only. » (`retrorecomp/s32x_patch.py`). `tools/hostkit_capabilities` checks both notes.
    - **The NES** (7 December 2026, `rrhk_nes.c`: its `--exact`, `rr_nes_exact`): a toggle applies at once and loses nothing, through
      the machine's in-process snapshot (saved, the flag flipped, loaded back; no reset), and is kept in the game's settings
      (`[NES.Machine] precision_mode`; [NES.md](NES.md#the-reference-machine---exact)).
    - **The Super Nintendo** (7 December 2026, kept in `[SNES] precision`): its PPU's pinned resolver and sampler, and its APU's
      clock-by-clock time. Neither changes a picture or a sample, so on that machine a seat's choice cannot part a match.
  * **A key fixed on the way.** The MSX family's « Sprite flicker reduction » row (`RRHK_ROW_SPRITES`) had the key of the kit's CRT
    style row (D35, `SDL_NUM_SCANCODES + 22`) since 27 November 2026, so the row changed the CRT style; it is `+ 3` now.
  * Self-tests: `tools/hostkit_capabilities_selftest.py` (`full_script`: the graphics rows in the list, their values, Restore
    defaults, the parts, a long list scrolled by lines; `graphics_entry_script`: F3 and the Options tile, the ring without a
    graphics page; `precision_script`: the Precision row, and the panel at 66 % of a 1536 x 1152 window drawn on a software
    renderer, the game untouched around it), `tools/hostkit_profiles_selftest.py` (Settings, first row of Misc),
    `tools/hostkit_guns_selftest.py` (the ring's pictures).
  The options list's footer (Arthur, 7 December 2026: « two lines for nothing ») puts its three hints on one line, « Enter / A: change | </>: page | Esc: close », the arrows written « </> » in every language, when that line fits the list's 228 units in the language shown (all five game languages do at release, German the tightest at 222); otherwise the two former lines. The line above keeps the page's notices; the footer stays the same whether a notice or a row's hint stands there or not, so the last line never changes under the player's eyes. A computer's row of function keys has its own, longer hint: two lines in every language. The capabilities self-test checks each case in the five languages (short texts). The F1 page measures every text against the room it is drawn in, on every real adapter ([D66](#d66)).
* <a id="d58"></a>**D58 — The ring goes through the F1 page** (Arthur's G5, RECAP « En jeu » C, 6 December 2026: « Gauche/Droite fait le
  tour de toutes les pages utiles : les joueurs, le volant, le pistolet quand il est actif, les pages de la machine, les options et la
  page F1 »). The ring of Left/Right, LB/RB and the D-pad is each player's keyboard and gamepad, the wheel and pedals where offered (D46),
  the machine's own pages (the gun page where the game takes one, D46; DIP switches), the options, then the F1 page, and around again.
  F1 opens that page wherever the player is; reached from the F2 tiles, Esc on it comes back to them and F2 closes it with them. On the
  page itself Left/Right and the D-pad went from section to section from [D66](#d66) to [D67](#d67): since, they turn the ring there too.
  `rrhk_pages_ring` (`rrhk_options.c`) is the ring's pages, the F1 page included. Self-test: `tools/hostkit_capabilities_selftest.py`
  (`ring_help_script`: from F1 in play both ways, a section, LB, from the tiles and back to them).
* <a id="d59"></a>**D59 — A list that scrolls shows a small arrow** (Arthur, 6 December 2026, relayed by the interface lead: « une
  petite flèche en bas à droite qui indique qu'il y a des options qu'on peut faire défiler »). Every in-game list with more rows
  than it shows (the options list, a control page, the F2 tiles past two lines, the gun and pointer page) draws a small gold arrow
  at its right edge (x 244 to 248): pointing down beside its last shown line while rows lie below, pointing up beside its first
  while rows lie above; nothing when everything fits. One drawing for every machine, `rr_menu_scroll_marks` (`retro_menu.c`, a few
  boxes, no image), in place of the former « ^ » and « v » letters. Self-test: `tools/hostkit_capabilities_selftest.py`
  (`arrows_script`: the options list at its top and its end, the F2 tiles of one line, counted in the picture).

* <a id="d55"></a>**D55 — The computers' function keys are the computers' (R26, choice D)** (Arthur, 6 December 2026, after a request on Discord;
  the in-game sheet 03 offered A, B and C; Arthur's choice D takes B's Ctrl keys, A's F12 and C's Ctrl+Alt+K). On the
  computers whose guest has function keys (the Amiga, the Atari ST, the Amstrad CPC, the MSX, the X68000: the machines that set `machine_fkeys`),
  **F1 to F10 go to the game**, and every Retro-Recomp shortcut is under **Ctrl**: Ctrl+F1 help, Ctrl+F2 the menu, Ctrl+F3 the filter or the graphics
  page, Ctrl+F4 the display mode, Ctrl+F5 fast loading, Ctrl+F6 autofire, Ctrl+F7 the language, Ctrl+F8 and Ctrl+F9 the quick states,
  Ctrl+Shift+F1 restart, Ctrl+F12 the fallback hints. **F12 also opens the menu** (and closes it), as Ctrl+F2 does; F11 stays the Pause. A
  function key is still Retro-Recomp's inside a menu and in a multiplayer session (no function key reaches the guest there). **Ctrl+Alt+K
  stays as it is** (the whole keyboard to the computer, with the same Ctrl+F keys for the kit as before, never changed by this), and the
  Amiga's HELP stays on Insert. The consoles and the arcade boards are unchanged.
  * **How.** The rule already existed as an options row, « F1-F10 keys: Retro-Recomp / <the computer> » (`rr_options_keyboard`,
    `fkeys_machine`): it was off by default and only the X68000, the Amiga, the Atari ST and the MSX (F1-F5) offered it. It is now **on by
    default** on the five computers that have function keys (`native/game_options.h`: absent means the computer's; a player's own `fkeys_machine=0` is kept), the CPC, the
    MSX set `machine_fkeys = 10` like the others, and the last guest function key is read from `machine_fkeys` in `rrhk_computer.inc`.
    **A key must never reach neither side** (the review of this decision): only the keys the guest HAS go to it. The CPC maps F1-F9 and F10
    to its f1-f9 and f0 (the keypad's keys press them as before), the MSX maps F1-F5 and sends F6-F10 as Shift+F1-F5, the Amiga, the Atari ST
    and the X68000 have all ten; **the ZX Spectrum has no function key** (`machine_fkeys = 0`) and keeps every F key for Retro-Recomp, F12
    included, exactly as before this decision. The help's second page says what the CPC's and the MSX's keys press.
  * **A host shortcut stays whole.** A function key the host took when it went down stays the host's until it is let go (so letting Ctrl go
    first does not hand the F key to the guest), and the Ctrl of that shortcut is not the guest's while it is held (it would press SYMBOL SHIFT on
    the Spectrum, CTRL at an MSX boot, a fire key elsewhere). The few frames between the Ctrl press and the F key cannot be taken back: Ctrl is the
    guest's own key and a game may read it in that time. Ctrl is taken only when it is what made the key the host's: on the Spectrum (whose F keys are the host's with or without Ctrl) a
    SYMBOL SHIFT held while F8 is tapped stays held.
  * **The kit's own keys under Ctrl too** (the lead's decision of 7 December 2026, after Arthur's X68000 Pinball, where M muted the
    sound and the review of that change). With the game's controls on the keyboard, every key no control takes reaches the computer
    (`rrc_guest_key`), so in play on a computer (`keyboard_pad`) the bare M, backquote, Tab and Backspace are the computer's, and the
    kit's are **Ctrl+M** (Mute), **Ctrl+`** (Max speed), **Ctrl+Tab held** (Fast-forward) and **Ctrl+Backspace held** (Rewind, and
    taken from the guest only where the machine offers Rewind): `rrhk_kit_chord` (`hostkit.h`), one definition for the kit
    (`rrhk_kit_press`, `rrhk_events.c`) and the adapter. On a machine whose keyboard uses Ctrl itself (`kit_keys_alt`: the ZX
    Spectrum, where Ctrl is SYMBOL SHIFT and Right Ctrl the default Fire) they are **Ctrl+Alt+S** (sound), **Ctrl+Alt+`**,
    **Ctrl+Alt+T held** (turbo) and **Ctrl+Alt+R held**, letters no Ctrl+Alt chord of the computers uses (H, O, Q, K, F, M, Y,
    Enter, PageUp, PageDown and Backspace are taken; `hostkit_padkeys` checks no kit chord meets one), and the plain Ctrl chords
    are the guest's. The computer's adapter keeps such a key and its Ctrl from the
    guest until each is let go (`kit_key_host`, `rrc_kit_taken`, as the function keys' latch); the X68000's own keyboard
    (`reference_host.c`) reads the same latch. In a menu, where the guest reads no key, the bare M and backquote act as well; with
    full typing (Ctrl+Alt+K) the whole keyboard, Ctrl included, is the guest's. In a multiplayer session on a computer the Ctrl forms
    apply too (the « sessions unchanged » of the first version meant the consoles and the arcade boards). The help says the forms of
    the machine (and Ctrl+Alt+Y for the chat in a session). The other plain letters of the kit were looked at: K and Delete act only in
    the Controls page, P only in a quit combination the player sets, and no computer binds Pause to a key by default. The consoles and
    the arcade boards keep the bare keys. Self-tests: `bare_keys_script` (a computer and a console: bare, with Ctrl, in a menu);
    `tools/hostkit_padkeys_selftest.py` (the chord never reaches the guest, Ctrl let go first; Ctrl+M on the Spectrum and
    Ctrl+Backspace without Rewind are the guest's); `tests/x68000_controls_harness.c` (the same on the X68000).
  * **The same words everywhere.** `rrhk_ctrl_keys` puts `Ctrl+` before the function keys a text names (help page, options rows, the notice of the
    fallback hints) while `rrhk_fkeys_guest()` holds; it holds with the row on the computer's keys and also with full typing (Ctrl+Alt+K), where
    F1-F10 are the guest's whatever the row says. F12 acts as the menu only from a real key press, never from an options row: the row « F12 Record
    fallback hints » toggles the hints, on a gamepad too. The row remains, to give the keys back to Retro-Recomp; with it set so, F12 is the fallback hints again (the kit's
    own F12). `rrhk_fkeys_guest()` (`rrhk_events.c`) says which of the two rules holds.
  * **What says the keys.** The F1 help page puts `Ctrl+` before each Retro-Recomp function key it names while `rrhk_fkeys_guest()` is true
    (`rrhk_ctrl_keys` in `rrhk_menu.c`: F1 to F10 and F12, with a modifier before ("Shift+F1" is Ctrl+Shift+F1); not F11), so no machine has a
    text of its own to keep in step and the translations stay the catalogue's; the machine's own lines (« F5 Fast loading », the MSX's
    sprite row) follow. The computers' rows of that page ([D66](#d66): the second page under Tab is gone), the start-up reminder (`rrhk_main.c`, and `rrc_start_notice` for the CPC, the MSX
    and the Spectrum) and the notice of Ctrl+Alt+K say the same. The five-language catalogue is left alone, as it was for the other computer
    texts: the new computer-only lines go through `rrhk_tr` (English and French).
  * **Self-tests.** `tools/hostkit_capabilities_selftest.py` (`computer_fkeys_script`, `console_fkeys_script`): F12 and Ctrl+F2 open the
    tiles on a machine with `machine_fkeys`, Ctrl+F12 does not, and on a console F12 does nothing and F2 opens them;
    `tools/game_options_selftest.py` (`computer_keys`: the default, the row's two values, F11 and F12);
    `tests/x68000_menu_harness.c` and `x68000_controls_harness.c` (F1-F10 reach the guest, Ctrl+F8/F9 do not, held Ctrl+F5 is fast
    loading, `rrhk_fkeys_guest`); `tools/hostkit_padkeys_selftest.py` compiles the five adapters and checks each F1-F10 key goes to exactly one side, the latch of a
    host shortcut and the guest's Ctrl; `computer_fkeys_script` also checks the row « F12 Record fallback hints » (`feedback_row_script`).
  * **Not decided here.** In full typing (Ctrl+Alt+K) Ctrl+F1-F12 still reach the kit, so a game that reads Ctrl+F keys itself cannot
    have them; if Arthur wants those to reach the guest in full typing, the host would then have F12 and the Ctrl+Alt chords only.
* <a id="d60"></a>**D60 — The save menu** (a player's request, 6 December 2026, popcar2's pull request 15, ported on 7 December). A tile of F2's main page, « Saves »,
  after Controls, Display, Options and the machine's own pages (Arthur's order of 7 December 2026, D15; it was the first tile, the
  one F2 selected as it opened: F2 now opens on Controls); the opening plate says « F2: Menu ». A row of tiles at the bottom: the quick save first (« Q »: loaded there, never written, so F8's
  file is only F8's), then ten numbered slots, five shown at once; the selected one also shown large, with its date and time. Each picture's
  frame takes that picture's own shape, so no bar is drawn beside it (an empty slot: the game's picture shape as shown now). Left/Right choose; Enter (A) loads, or saves in an empty numbered slot; S (X) saves; Delete (Y) deletes a numbered slot (its files kept by an Undo step, as a save's); Up reaches Undo and Redo, above the row on
  the left, whose line says what the focused one would do. Every slot is written and read by the machine's own `state_file`, so a
  slot is exactly what F8 writes and F9 reads (`<state>.slot<N>`), served at the same safe boundary as F8/F9 (`saves_serve`, divergence
  12). Its picture (`<state>.slot<N>.shot`; F8 writes `<state>.shot`) is the machine's own frame as `pixels()` gives it, at its
  visible size, never the window, a filter or a scale: « RRSS », version 3, width, height, the shape the player saw (×10000), the time,
  its state's tag (the state file's size and its last four bytes), then 0xFFRRGGBB words, little-endian, packed as a zlib stream; a
  picture whose tag is not its state's (another save's, after a crash between the two renames) is shown as « No picture » (versions
  2 and 1, without a tag, are still read). Every state the kit saves (F8,
  the slots, Undo's, the last session) is packed the same way (`native/hostkit/shell/rrhk_pack.inc`, the screenshots' deflate with
  fixed codes and its reader): « RRZS », version 1, the machine's own state's size, then the machine's own file as a zlib stream,
  unpacked beside the state for a load (`<state>.raw`) and checked by its Adler-32. A file without « RRZS » (saved before) is read
  as it is. Every machine writes and reads its state before `state_file` returns: since 1.20.0 the Master System and the Game Gear too, which
  hand every frame to the kit at the end of an instruction, so their states are packed like the others and an unpacked one saved
  before still loads (the deferred way, `state_deferred` and `rrhk_state_done`, is gone from the kit). A build that keeps no state
  says so (`RrhkMachine.no_states`: the « Functions » core, the reference interpreter, two linked Game Gears): F8 and F9 show its own
  notice, its `state_file` is never called and the save menu is hidden. A 264 KB NES state becomes about
  5 KB, a 1.3 MB Super Nintendo state about 170 KB, a picture about 15 KB. The packing takes a few milliseconds for a small state
  and grows with its size and content: on a development bench (a busy PC, not an official figure), 1.3 MB in 2 to 30 ms and 8 MB
  in 15 to 200 ms. So F8 in play packs a state or a picture of 1 MB or more on a thread of its own (the game's frame pays only the
  machine's own write and a copy); F9, the menu, the last session and the game's end wait for it first, and a crash before it is
  written keeps the former quick save. A load's Undo step keeps no picture (none is shown). The packer looks at 24 earlier places
  for each match, as the screenshots always did. The menu draws it with nearest-neighbour scaling and that shape. Undo and Redo hold up to
  sixteen steps of the run, each its own inverse: a save's step swaps the slot's files with the ones it replaced (files only, at once);
  a load's step saves the game as it is now and loads the one kept before the load (`<state>.undo<N>`; served at the boundary, then
  back to the game like F9). A new step drops what Redo held; Undo's files are removed when the game ends (not when a machine reopens in the same process). A slot is whole at every moment of a save, an Undo or a Redo (the review's S1): the new state is written beside it, the former one copied for Undo, then the new one renamed over the slot, so a crash or a kill leaves its former state or its new one. What a run that ended early left (a step's state, a new state not yet renamed in) is sorted at the next run's first step: removed when a slot holds the same bytes, else kept aside as `<state>.kept<N>`; the spare copies go. The kit keeps the newest eight
  (`kept0` the oldest, `kept7` the newest, the oldest dropped past eight) and the page says once « Kept a save from an interrupted
  session: kept<N> », first on its line (rename one to `.slot<N>` to load it). Every rename is tried again a few times a few milliseconds apart
  (a program holding the file for a moment: an antivirus, an indexer, a sync client), an Undo or a Redo stopped after half its swap is
  finished at the next press, never erased, and every file the kit writes (states, pictures, Undo's copies) is flushed before its
  rename, so a power cut leaves the former file or the new one, never an empty one (about 1.5 to 4 ms more a file on the development
  PC's SSD). A packing behind the game that fails says « Cannot save game state » as soon as it ends. Offered out
  of a session, on a build that keeps states (not `no_states`). A
  machine whose guest owns the loop (`driven`) closes the menu as it asks, as F8/F9 wait for the menus to close there. For every
  menu, not this one alone: the keys and pad buttons held as a menu closes into the game (the Enter or A that loaded a slot, which is
  Start in most games) stay the menu's until each is let go (`rrhk_keep_held_keys`, on D54's hold of the keys and pad buttons
  pressed for the screen-mode question, beside D45's Alt+Enter and the Options combination's hold).
  `native/hostkit/shell/rrhk_saves.inc`. Self-test: `tools/hostkit_capabilities_selftest.py` (`saves_script`: a save with its
  picture's size and pixels, Undo and Redo of a save, a load, Undo and Redo of the load, the quick save neither written nor loaded
  when empty, the page's notice drawn on its hint line, no Saves on a `no_states` build, a packed state whose size its file
  could not give refused, F1 over the page). The page is drawn in the 66 % panel (D57) and says its own notices on its last line
  while they last; on a computer the quick save's slot says « Ctrl+F8 »; a request waits while a rewind runs (D53).
* <a id="d63"></a>**D63 — In a window, the picture fills it, at whole pixels** (Arthur, 7 December 2026, Mario Kart Super Circuit
  in a 1041 x 661 window: « quand je suis en mode fenetre ... le jeu colle a la fenetre ... sur toutes les consoles ... si je resize la
  fenetre, ca marche, mais j'ai toujours ce bord »; his choice among three: the window fitted to the game; then: the nearest
  pixel-perfect size). In the window the picture keeps the whole pixels of D2, placed as full screen's Pixel mode places it (the
  same rule in both, computers' non-square pixels included), and the **window is sized to a whole multiple of it**, so the picture
  fills it with no band:
  * **the sizes** are found by asking the placement itself (`placed_mode`, mode 0): its rectangle in a very large output and in one a
    pixel short of it give the step (the picture at 1x); each multiple that the screen's usable area holds (the frame counted) is a
    size, the smallest output that gives it (a Master System keeping its scale from its full 256 columns while a game blanks the left
    one: that column is counted, a few pixels of band then remain on its sides);
  * **after the player's resize**, once it is over: `SDL_WINDOWEVENT_RESIZED` only notes that one happened, the frame loop snaps the
    window 250 ms after the last one, on its real size (`SDL_GetWindowSize`, never an event's payload: Windows queues a drag's
    events, each with the dragged side moved and the other at its start). The side that moved most against the size the window
    had settled at before the drag (a corner: the larger change) chooses the nearest multiple; never under 1x; when the next one
    does not fit, the largest that does;
  * **when the picture's shape changes** (a game's own video mode, the Master System crop, the 16:9 option), once the new shape has
    held half a second: the multiple of the new picture nearest the window's height (the same multiple when the picture's height is
    the same: a Mega Drive at 256 or 320, 16:9; a picture twice as tall, a PlayStation's 640 x 480, half as many, so the window
    keeps its size). The Amiga does not wait when a game opens a display window larger than the measured one: its adapter grows the
    window in that frame, at the same scale (`a_view_window`), and the kit's own rule follows;
  * **at the opening**, the largest multiple whose height the opening size holds;
  * moved back inside the usable area when it would pass its edge;
  * **on another screen** (`SDL_WINDOWEVENT_DISPLAY_CHANGED`), the multiple nearest its height that this one holds;
  * the refit key is the picture's shape **and its step at 1x**, so an interlaced mode (the same shape, twice the step: a PlayStation,
    a Mega Drive) refits too; the window's minimum is lowered to 1x where a machine set a larger one (the computers' 400 x 340);
  * the sizes are output pixels turned into the window's own units (a scaled Wayland or macOS screen: two output pixels to one);
  * a drag that pauses with the button still held (systems that send a drag's events live) is not snapped until it is let go.
  The kit's own sizes are kept as they are (a remembered size, back from full screen, a computer's `player.cfg`):
  `rrhk_window_kit_resize` makes the RESIZED events they bring only record the size. A picture larger than the usable area at 1x
  is not snapped. Nothing changes in full screen, in a maximised window (its size is the screen's: bands remain on two sides), or in
  a test run at a fixed size (`RETRORECOMP_HOST_TEST_WINDOW`); a window snapped to half the screen by Windows is resized to a
  multiple (and so leaves the snap) once the snap's resize is over. **Proof:** the capabilities self-test, `window_fit_script`
  (drags played as Windows reports them, a 320 x 240 picture: from 2x, the right edge past half a step to 3x, 960 x 720; the bottom
  edge to 2x; a corner to 3x; past the screen, the largest multiple a 1024 x 768 area holds, 3x; below 1x, 1x; a size the kit sets
  kept as it is) and `window_shape_script` (16:9 read back at the opening: 854 x 480, 2x; back to 4:3: 640 x 480, the same 2x), the
  picture filling the window each time; then another screen (back to the nearest multiple), 1x under a larger minimum, twice
  the step (a 3x window to 1x of the doubled picture). The scaled screens and the held button are not reached by the self-test.
* <a id="d64"></a>**D64 — The flash of a light gun's shot, hidden from the player** (Arthur, 13 December 2026, the gun games with a mouse: « a big white flash in
  the face » at each shot). A gun game finds where its gun points by flashing the screen: the machine must draw it, the player need not see it.
  `shell/rrhk_flash.inc`, one mechanism for every machine, in the presentation only: for a shot's flash the last normal picture is shown again.
  The machine's picture is read, never written, so what its gun sees, the states, the replays, the rewind and every digest stay what they were; nothing
  of it enters a match (each PC chooses). **Shot flash: Hidden** (the default) **/ Shown**, a row of the gun page, this PC's (`[LightGun] hide_flash`, base-only, D36).
  * **What the games draw** (measured frame by frame with scripted shots, 13 December 2026). Operation Wolf, Gangster Town, Safari Hunt (Master System),
    Lethal Enforcers (Mega Drive): one white frame a few frames after the trigger. Space Gun, Assault City, Rescue Mission (Master System): one or two
    frames of light grey (170 of 255), Space Gun again every four frames while the trigger is held. Maximum Force (PlayStation, 30 pictures a second): two
    white frames. Duck Hunt, Hogan's Alley, Gumshoe (NES): black, then black with a white box per target, then one frame of the background's one colour, then
    a picture not yet whole, and Duck Hunt starts at the trigger's **release**. The Menacer's Pest Control: no flash; Arthur saw none on the Super Nintendo, Alien3
    and Jurassic Park either.
  * **When a picture is not shown.** All of: near a shot (from a trigger pressed until 12 frames after it is let go); nearly all light grey or white (60 % of it, 95 % with the
    black), or nearly all black but for white boxes (90 %), or the two frames that end a black one; not the kind the scene already was when the shot started
    (Assault City's results are white words on black); and within 8 frames of the last normal picture.
  * **What stays visible.** A white or black picture away from a shot (an explosion, a cut): untouched. One that starts near a shot and lasts: shown from its ninth
    frame, an eighth of a second late. A coloured flash (Lethal Enforcers' orange « you are hit »): untouched. A short white flash of the game's own within
    12 frames of a shot is hidden with the gun's: accepted, and the row shows it again.
  * **The cost:** the picture stands still for the frames of the flash (1 to 8) while the crosshair goes on. The pictures are looked at and kept only near a shot.
  * **Real guns.** A gun with a camera (Sinden) finds the screen by its border (D41), drawn apart, and acts as a mouse: hidden is right for it. A gun that
    reads the light of a tube needs the flash: the row's help says « For a real gun on a CRT » on Shown.
  * **Elsewhere:** Sinden's players use a ReShade filter of the same idea (« Flash Guard », a picture held for a set number of frames, set game by game), and Saturn
    players patch the games (Area 51, Maximum Force) one by one. Here the machine's own trigger opens the window, so no setting is needed per game.
  * **Proof:** `tools/hostkit_guns_selftest.py`, case `flash` (the presented pixel of each frame against the machine's). Operation Wolf, Duck Hunt, Lethal Enforcers and
    Maximum Force, the same shots with the row on Shown then Hidden: every flash frame gone, every other presented frame the same to the byte, the last one
    included, so the machine ran the same. On the nine Master System and NES games above, sudden changes of the picture within 20 frames of a shot: 407 shown, 34 hidden before
    the rule of the scene, the fades and cuts of the games themselves for most.
    A test run's script takes a gun's shots since: `FRAME gunN X Y trigger` (`rrhk_script.inc`), and `RETRORECOMP_HOST_TEST_CAPTURE_FRAMES=<a>-<b>` keeps every frame of a range.
* <a id="d75"></a>**D75 — One key for what a machine changes by itself** (Arthur, 30 December 2026: « on intervertit la souris et le pad », then « laisser le joueur binder une combinaison, même si de
  base on ne bind pas »). `RrhkMachine.swap` (`RrhkSwap`: a name, a hint, a function) is the last row of player 1's combinations, `RR_COMBO_SWAP`, on the machines that set it and nowhere else: « Pad or
  mouse » (the « Acts as » row: Amiga 500 and 1200, CD32, CDTV, Atari ST, one function in `rrhk_pad_mouse.inc`), « Swap ports » (Commodore 64). NULL: no row, no key, no button, whatever the file holds.
  * **Ctrl+Alt+J** by default, no pad button. The keys can be moved or cleared on a computer too, unlike the kit's other rows there (`keys_fixed`), but with Ctrl or Alt, and never on a chord the
    computer's adapter answers itself (`chord_taken`). A press, in play only; the machine says the new state. Entries `swap_key0` to `swap_key2` and `swap_pad`.
  * **An older file** reads the same: the table's new row is after the others, whose entries have names. A row already on Ctrl+Alt+J keeps it, and this one starts without a key.
  * **The disc consoles** are a console for the kit and a computer while the whole keyboard is the game's (Ctrl+Alt+K): the player's moved keys come back with the console (`rr_options_read_keys`).
  * Self-tests: `tools/game_options_selftest.py`, `tools/hostkit_padkeys_selftest.py` (`pm_swap_checks`, each adapter), `tools/hostkit_capabilities_selftest.py` (the real loop: the key, then a button).
* <a id="d74"></a>**D74 — « Picture shape: Square pixels / TV »** (GitHub issue 47; Arthur, 30 December 2026: « Oui, ajoute-la »). The NES, the Super Nintendo, the
  Master System, the Mega Drive, the Mega-CD and the 32X show each point of their picture square, as before; a television showed 256 columns 8/7 wider,
  and the Mega Drive's 320 a little narrower. The row, in Graphics under « Fit the picture... », gives that shape. Square is the default: no picture changes unasked. Kept for
  the console (`[<Console>.Video] picture_shape`, 0 or 1) or in the game's own settings (D36).
  * **The width.** A line of these consoles fills the line of the set: 292.6 of its rows on a 60 Hz one, 354.9 on a 50 Hz one, by the dot clock of the console against
    the clock of square pixels (12.27 and 14.75 MHz, halved: one field). `rrhk_tv_width` (`hostkit.h`), for the region the game was made for. A Master System that blanks its left
    column shows the 248 others at the same scale. Its 192 rows at 50 Hz are wider than a 16:9 screen (1.85): the bands are then above and below.
  * **Only the place changes.** The machine says it in `RrhkMachine.tv_width`; `rrhk_shown_width` gives it to the placement alone (`placed_mode`, the opening window), as the
    16:9 format does, which comes first. `display_width` stays what the guns, the mouse and a pad's crosshair are told in, so they aim at what is drawn under them. The machine,
    its states and a match hear nothing: in a match each player chooses. The Master System places its picture itself (`game_rect`) and applies the same width.
  * **In a window** the picture keeps its height and the window takes the new width at once. In « Pixel perfect » a row is a whole number of screen rows and a column is not:
    some are one screen column wider than others, as on the PC Engine and the MSX, which have always had their television's shape.
  * **Not offered** where it would say nothing: a machine that has its set's shape already (PC Engine, MSX, SG-1000, ColecoVision, PlayStation, Nintendo 64, Saturn, CD-i, the arcade
    boards), one with a screen of its own (the handhelds), a computer, whose « Fit to screen » has its monitor's, and the Neo Geo (2 %).
  * **Proof:** `tools/hostkit_shape_selftest.py`: on each of these consoles, 60 and 50 Hz, in both shapes, each display mode, a size of the player's, a camera gun's border:
    the point drawn under the mouse, or under a gun that says where it is, is the point the machine is told.
* <a id="d73"></a>**D73 — A pad's default buttons stand by place** (Arthur, 30 December 2026, « Oui, par position »; issue 49: on a DualShock 4 the four buttons of
  the Super Nintendo were all in the wrong place, the defaults following SDL's letters).
  * **The table is a table of places.** `RrhkAction.pad` names a face button by the Xbox pad's letter at that place (A bottom, B right, X left, Y top). Super Nintendo: B
    bottom, A right, Y left, X top; NES: B bottom, A right, as on the Game Boy. The same day, « Oui, pareil partout »: Mega Drive, Mega-CD, 32X and Saturn A left, B bottom, C right, X on L1,
    Y top, Z on R1; the CPS boards' six-button games punches left, top, L1 and kicks bottom, right, R1; the CD32 green left, yellow top. The former default of a row that moved is in
    `RrhkAction.former_pad`; such a row is part of the page's layout even where it now stands on a shoulder.
  * **Which CPS games have six buttons** is the catalogue's word: the adapter reads buttons 1 to 6 of player 1 in the game's own input table (`RR_CPS1_INPUT_TABLE`), so no set is named
    and no generated file changes. One set of the catalogue has the six of its console's pad and plays with two: Tenchi wo Kurau II on the CPS Changer.
  * **Nintendo's pads** (`shell/rrhk_place.inc`): SDL gives their face buttons by letter. A default nobody touched becomes, on the pad in hand, the letter at the wanted place;
    it follows the pad when players change pads. The pads are known by the mapping SDL chose (the gamepad database's hint line) or, for SDL's own HID drivers, by the driver's
    list. GameCube pads have an order of their own; a pad without a diamond (Nintendo 64, Mega Drive, 8BitDo's M30) keeps SDL's letters.
  * **SDL's switch is not used** (`SDL_GAMECONTROLLER_USE_BUTTON_LABELS` 0): it moves everything at once, so every saved button would need a migration that cannot know on which
    pad it was made (a file holds one button for all pads), the names on the screen would no longer be the printed ones, and A and B would trade places in the menus. Left at 1,
    none of the three moves and there is nothing to migrate. Where the system sets it to 0, SDL gives the places itself and the kit adds nothing.
  * **What a player bound never moves, and a start writes nothing.** A page with a face button in the file is the player's: its other face buttons keep the defaults of the
    version that wrote it, by letter, as before. The first face button bound from now on writes the page's others as they stand, where the next start would not give them anyway. « Restore defaults » gives the page back: its
    buttons are written -1000000, which every version since 1.7.0 reads as an entry that is not there. Files, profiles (D36) and bundles need nothing: there is no new key (but the CPS boards', below).
  * **The « Key » rows of a computer** (D48) are settled again each time the pads are dealt, after the places: a row whose default a combination or another control uses has no button, by
    the letters of the pad in hand. Such a dropped row is never written as the player's choice, and one the player bound stays.
  * **The gun's buttons** (`RrhkUi.pointer_pad`) follow the same rules, each player's pad with its own letters (`rrhk_gun_role_button`).
  * **The pad drawn on a phone** (known by its name) keeps the former defaults: it sends the letters it shows, by the table of before, to games of any version.
  * **Two gamepad pages on the CPS boards** (`RrhkMachine.second_pad_page`). Their games share one section of the file, and the two kinds of page are laid out differently: one choice made in
    Final Fight would have moved Street Fighter II, and the reverse. The six-button page has entries of its own in the same section, the action's name after `Six` (`SixB1`). Until it has one it
    reads the shared page, so a choice of an earlier version is kept in both kinds of game. The first change made to either page (by a game of this version) writes the six-button page whole
    as it reads at that moment, « the default » included; from then on no change of one reaches the other. For each player, and in a game's own settings (D36), whose copy takes both. The keyboard,
    the gamepad choice and the dead zone stay shared. « Restore defaults » writes « the default » on every row of its page, shoulders included.
  * **A PlayStation pad's signs.** `rr_menu_pad_name` and the A, B, X and Y of a hint's keys become four signs drawn in the font's own cells (`retro_menu.c`, characters 1 to 4), so that a line
    keeps its width at every size. By the pad in hand (SDL's type: PS3, PS4, PS5): player 1's for the menus and notices, a page's own player's on it (`rrhk_pad_signs`). Names on the screen
    only: nothing saved, no key changes.
  * **A match** carries each machine's pad words, never the pad's buttons: two players may have different pads and pages.
  * **Proof:** `tools/hostkit_players_selftest.py`, program `place` (virtual pads whose raw buttons are known by place: both kinds of table, two players, pads changing hands; more than 300
    saved pages compared with the former rule on both pads, a six-button page included; one bind, a clear, Restore defaults; the gun; the drawn pad; the list of pads), `tests/test_pad_places.py` (each
    table that moved, and the sets with six buttons). The CD32's colours: photograph « Amiga-CD32-Controller-Flat.jpg » on Wikimedia Commons. **Not proved:** a real Nintendo, GameCube or 8BitDo pad, on either system.
* <a id="d72"></a>**D72 — A resolution too heavy for this PC is said** (28 December 2026; the PlayStation's own notice since 1.7.7, asked for its second core by the
  review of its graphics rows). A machine that draws above the console's resolution, by the player's choice, says how much in `RrhkMachine.drawn_scale`. The kit
  (`native/hostkit/shell/rrhk_heavy.inc`) counts five seconds of play: 8 % behind the console's rate, and one notice, until the resolution changes, asks to lower it, with F2 (the
  player's own key), where the rows are since 1.15 (the old words said F3). Only play without a halt counts: a turn that runs no live frame (a menu, a pause, a match
  that waits for another player), a loaded state, a restart, a speed change or a window that is not seen starts the count again, and the wait for
  another player's frame is taken off. It reads the clock, never the machine.
  Beetle PSX, PSXRecomp, the Saturn and the Nintendo 64 say theirs; no other machine draws above its console's resolution. Self-tests: `tools/hostkit_heavy_selftest.py` (a made-up clock: a slow PC is told once,
  each of these halts never brings the notice) and `tools/psxr_controls_selftest.py`, a game made too slow on purpose.
* <a id="d71"></a>**D71 — A restarted game comes back in front, where it was** (Arthur, 26 December 2026: after a restart the window did
  not always come back in front, on any machine).
  * **Who opens a new window.** Most machines restart inside their process and keep their window, the CD32 and the CDTV among them. A new
    process: the Amiga's games on both cores, the Atari ST, the Nintendo 64, PSXRecomp, a Neo Geo changing mode (F11), whose session is one per process.
    A new window in the same process: the Master System and the Game Gear, whose program owns the loop (`rrhk_stop`).
  * **One function** (`native/hostkit/shell/rrhk_restart.inc`). The machine asks with `rrhk_start_again(argument)` (NULL: the same command
    line; else that argument alone, the Neo Geo's `--mvs`, `--home`, `--aes`) and ends its loop as on Quit; its main calls
    `rrhk_start_again_now()` once every file is written. Refused in a match. No machine starts its program by itself any more
    (`tests/test_hostkit_restart.py`).
  * **In front, on Windows.** Windows lets a program come to the front when the one in front gives it leave. It refuses the leave to a
    process that has made no call to the window system yet (error 87), and takes it back at the player's next input elsewhere: the release
    of the key that chose Restart was enough. So the new process is made as soon as the restart is asked, while the game still runs, and
    stops at a gate before its `main` (`restart_gate`, a constructor of the kit): it has made its first call to the window system, has read
    and opened nothing, and waits. The loop then ends, the kit waits for the keys, the mouse and the pads to be let go while its window
    still has them (one second at most), gives the leave, closes the window, lets the machine write its files, and opens the gate. The new
    run raises its window once. No second window or sound at any time. A game that stops on the way opens nothing: the new process sees it
    end, and ends too. The log says « in front » or « not in front ».
  * **What is still held is no new press.** A key or a pad's combination held longer than that second is told to the new run, which drops it
    until it is let go: a held F11 does not change the mode again, a held Start+Back does not restart again. Each player's pad has its own
    list, and nothing else is kept back: a button pressed while a trigger is still held is the game's. A trigger that rests a little open
    is not held. A keyboard that repeats a held key as a release and a press ([D57](#d57)) still holds it: let go is up for 60 ms.
  * **On Android** a program cannot start itself: the app opens the game again once its process has ended (`RR_ANDROID_AGAIN`, `arm64/android`).
  * **A start that fails is told.** On Windows it is known when the restart is asked: « The game could not restart » shows in the game,
    which goes on as before. Later than that (Linux, where the program is replaced once everything is closed), a message box says it. A
    window closed during the wait closes the game: nothing starts again. Restart asked while the game is paused acts at once.
  * **On Linux** the program is replaced in place (`exec` of `/proc/self/exe`) after the files are written, every file it held open closed:
    the same process, so a bundle, Steam or a terminal still follows it. Before, Restart on the Amiga, the Atari ST and the Nintendo 64
    only closed the game there. The window is raised; a desktop that prevents focus stealing may keep it behind, and under Wayland the desktop alone
    chooses its place.
  * **Same screen, place, size and display mode.** They pass by `RETRO_RECOMP_STARTED_AGAIN` (taken out once read, saved in no file), and
    the window is made at its place at once instead of on the first screen. Full screen opens on the screen it was on, and going back to a window finds
    the earlier one; a maximized window comes back maximized, its size before that is not kept. A window partly outside its screen comes
    back on that screen, moved inside it ([D63](#d63)). A screen that is no longer there: the window opens as on a first start.
  * **Never** in a match; a hidden-window test run restarts but waits for no key and raises nothing.
  * **Proof:** `tools/hostkit_restart_selftest.py`, ROM-free, Windows and Linux: the arguments (spaces, quotes, accents), the files written
    before the new run reads them, the place and the full-screen mode, a screen that is gone, a first run that stops on the way, a match, a key,
    a pad's combination and a trigger held, the window closed during the wait, a program that cannot start, a paused game, the reopening in the same process, a folder in another alphabet; each part checked to fail
    without its code. On Windows it also checks that the new process can be given the leave, and fails on error 87. Hidden runs cannot show a window coming to the front: that is tried by hand on a
    desktop.
* <a id="d70"></a>**D70 — A bundle's game: the screen of covers, its window, and where its files live** (Arthur, 6 December 2026,
  way C of the plan U16; resumed 24 December 2026 for the very small machines; the screen from his preview of 24 December, « Oui, il
  me va »; [BUNDLES.md](BUNDLES.md)).
  * **The screen of covers.** A game started by a bundle's launcher (`RETRO_RECOMP_BUNDLE`, `RETRO_RECOMP_BUNDLE_GAME`) has one
    screen more (`native/hostkit/shell/rrhk_bundle.inc`, `RRHK_MENU_BUNDLE`), drawn on the kit's panel over the darkened game: the
    games' covers in a row (`covers/<id>.bmp` beside the menu file, read with `SDL_LoadBMP`, one texture per game and renderer), the
    selected one large with its name under it, its neighbours smaller and dimmed, ending short of the arrows; a game without a cover
    is a label (the machine's name and the title); dots up to ten games, a counter beyond; one row of keys for the device in use.
    Left and Right (Up and Down too) stop at the ends, Page Up and Down move by five, Home and End go to the ends; Enter and A act
    when let go. `rrhk_bundle_event` takes the screen's events first in `rrhk_poll_events`. It opens by itself once the window is
    open when the launcher says `RETRO_RECOMP_BUNDLE_START`: the game does not go on behind it (a machine that runs its own loop has
    drawn its first frame), nothing else of the kit acts, there or under the « Quit? » asked from it (no F-key, pad combination,
    quick save or restart; F4 and the window's close pass; `rrhk_bundle_start_open`), Enter plays the game shown, Esc and B ask « Quit? », whose No comes back to it. From the F2 tile « Switch game »,
    just before Restart, the kit's F-keys pass as on its other pages; Enter on the running game, Esc and B come back to the tiles,
    F2 closes the menu. A choice that cannot be written is said on the screen, which stays. Never in a multiplayer match, a hidden-window test run or an unattended run of the converter, and never for
    a single executable. Enter on another game writes its id to `<menu file>.choice` (staged, then renamed into place) and ends the
    game by Quit's Yes path (`run->running = false` after the rename), so its cartridge save and its last session are written as on
    Quit (a last session still waiting to load is left as it is). A menu file that does not read, or that does not list this game
    among two or more, gives one log line and nothing else.
  * **The window after a switch.** On Windows a right given to another process is lost at the player's next input that is not its
    own, so the choice is made at Enter's or A's release. The game the player leaves calls `AllowSetForegroundWindow` for the
    launcher (`RETRO_RECOMP_BUNDLE_LAUNCHER`) at the choice and again in `rrhk_bundle_close`, before its window is destroyed; the
    launcher does the same for the new game as soon as that process can be given it (Windows refuses before its first call to the
    window system, error 87: asked again until then, five seconds at most), and the new game, told by `RETRO_RECOMP_BUNDLE_RAISE`,
    calls `SDL_RaiseWindow` once its window is shown. Refusals are logged on both sides. On Linux
    only that last call: X11 window managers that prevent focus stealing and Wayland compositors may keep the window behind (an
    activation token from the game left would need protocol code of the kit's own). The kit takes `START` and `RAISE` out of its
    environment once read, and never acts on them in a hidden-window test run.
  * **Where a game keeps its files.** `native/hostkit/hostkit_home.h` (a kit header, staged with the kit): `rr_home_directory`
    is the folder named by `RETRO_RECOMP_HOME` when it is an absolute path to an existing folder, else the executable's own; the
    variable is ignored in a hidden-window test run. The kit's settings path (`rrhk_settings_path`) and `game_options.h` take it,
    and so do the players of the machines whose profile says `bundle_home` (SG-1000, ColecoVision, Commodore 64, ZX Spectrum), so a stored game keeps
    the settings, profiles, quick states and save slots of the same game converted alone.
  * **Proof:** `tools/hostkit_bundle_selftest.py` (the screen from F2 and at the start, covers and a label, the keys, the choice
    and the ended run, no frame run before a choice at the start, the five languages and their rows of keys, the one-time variables
    taken out, the window raised for a bundle's game only, the settings file in the named folder, the helper's rules; each part
    checked to fail without its code) and `tools/bundle_selftest.py` (the launcher with authored games). Hidden runs cannot show a
    window coming to the front: that is tried by hand on a desktop.
* <a id="d69"></a>**D69 — The kit's table on the keys the player chooses, on the consoles and the handhelds; Previous look** (Arthur, 16 December 2026).
  * **Previous look.** F3's list the other way round, wrapping: **Shift+F3** on the keyboard (Ctrl+Shift+F3 where F1 to F10 are a
    computer's own, R26) and a **Previous look** row among player 1's pad combinations, under Picture, unassigned at first
    (`look_back_pad`), at the press; the same name notice as F3. Kept last in the table (`RR_COMBO_BACK`): the stored entries and capture
    ids of the others do not move.
  * **Consoles and handhelds only.** The keyboard keys of the rows move on a console or a handheld. A computer (`keyboard_pad`: its keyboard
    is the guest's: Amiga, Atari ST, C64, CPC, ZX Spectrum, MSX, X68000) and an arcade board (`RrhkMachine.arcade`: the Neo Geo, the CPS
    boards, Sega's and Konami's) keep them fixed (Arthur, the same day: moving them there made the rules too complex). Their keyboard page
    shows each row's keys as they act there, greyed, without capture, Delete or Home (`fixed_keys`: Ctrl+Tab, the Spectrum's Ctrl+Alt+T
    and Ctrl+Alt+R, Ctrl + a function key while F1 to F10 are the computer's, Frame's own; « - » for the kit's chords while the whole
    keyboard is the computer's); saved `<row>_key` entries are not read there (`rr_options.keys_fixed`), and a control captured there
    never takes Screenshot's key, as before.
    Quit, Restart and Screenshot stay the player's everywhere, as before, and the pad's rows on every machine. The kit's chords (D55, D68)
    are unchanged. The split is the machine's description, never a list of names (`tests/test_hotkey_sides.py` checks each machine).
  * **The keyboard keys of every row move** there (Quick save, Quick load, Fast forward, Max speed, Options, Autofire, Rewind, Picture,
    Previous look, Display, Frame, beside Quit, Restart and Screenshot), on player 1's keyboard page, next to each row's pad entry: Enter
    captures one key or a combination of up to three, Delete clears it, **Home** (or the pad's **Y**) puts the selected row alone back to its
    own default (Frame: its entries deleted, so the machine's default follows; another row on those keys asks « move it here? »), Restore
    defaults gives every row's back. Stored as `<row>_key0..2` in `[<Console>.Options]`; a missing entry is today's key (F8, F9, Tab, `, F2,
    F6, Backspace, F3, Shift+F3, F4, and Frame's, D68), so an old save loads exactly as before, and a stored 0 is a cleared row. The keyboard
    never waits a hold; the pad's holds stay. A modifier's left and right keys are one.
  * **Refused or asked, as the pad's rows:** a key the kit or the machine keeps (Esc, F1, F5, F7, F11, F12, M, Alt+Enter, Alt+F4, a modifier
    alone; Options never on a key the menus read without Ctrl or Alt) is refused (« Reserved key or config unavailable »); another row's keys
    (a modifier's left and right are one) or a game control's key (with Ctrl too, the game still reading the key) ask « … uses it: move it
    here? » (issue 6): Yes writes the row first, then frees it there (a control that cannot be written keeps its key), anything else keeps
    both. A control captured later on a key the player gave a row alone takes it, and the notice says from which (« Moved from Autofire »,
    only once the row's clear is written); a row's default key (Tab, Backspace, `) is never taken so: the control wins while it has it. Quit,
    Restart and Screenshot keep their own rules. Keys left at their defaults keep every rule they had. A row's stored keys are its whole: no
    default stays in a slot (Previous look moved to K is K alone).
  * **How it acts** (`rrhk_hotkey_row`, `rrhk_events.c`): a press that completes a row's moved keys (the longest one, so F3 and Shift+F3 are
    two rows; never Alt+F4 unless the keys hold Alt) acts as the row's own key below, with its conditions (multiplayer refusals, sound keys);
    in a menu too when the keys are a chord or a function key (Options as well: a menu reads its letters). A moved Fast forward, Rewind, Max
    speed or Frame is its row alone, never also its raw key (Fast forward on Shift+F8 does not save). One press is one action: Quit, Restart or
    Screenshot completing as many keys or more takes it, and the kit then drops the press whole, so that no row at its defaults acts on it
    too (Screenshot on Shift+F8 does not save; `rrhk_hotkey_taken`); a table row completing more, around Screenshot's keys, takes it
    from them. The default keys of a row moved
    away do nothing, Shift+F3 and Ctrl+F4 included, as soon as the press completes them more fully than any row's keys. A row at its
    defaults changes nothing in that path.
  * **The Spectrum's own chords** (older than D69, fixed with it): whether a computer's keyboard is the guest's is read as it was before Ctrl
    and Alt were held; the adapter answers « full typing » while they are, which kept the Spectrum's Ctrl+Alt+S, `, T and R from ever acting.
  * **Every text that names a hotkey's key names the player's** (« Ctrl+J », or nothing once cleared; `rrhk_hotkey_name`,
    `rrhk_key_text`): the options rows (F3 Filter, F4 Display, F6 Autofire, ` Max speed), F1 (a moved row's function key dims and the row
    gets its own line with its keys; a cleared one none), the F2 tiles' Display line and its Frame line, the quick save's name in the save
    menu, the start's « F1: Help | F2: Menu », the gun's notice and the Game Boy's pause page.
  * **Proof:** `tools/game_options_selftest.py` (Previous look's row; a reserved key refused, another row's keys asked, a key kept, written,
    read back, the defaults back when the entries are gone, either Shift); capabilities `hotkeys_script` (Picture moved to a letter: it walks
    the looks and F3 no longer does; F1 refused; a control's key asked; a computer's row fixed, no capture; Restore defaults; five rows moved
    and one cleared, then every text above checked, and back), `hotkeys_review_script` (the Spectrum's Ctrl+Alt+S; a computer's and an arcade
    board's rows fixed, a save's keys unread, named as they act; Home and the pad's Y on one row; Frame's entries deleted; the third review's
    Frame on Ctrl+F3 framing and Max speed on Ctrl+F9 acting alone, Quit on Ctrl+K against Picture on Ctrl+Alt+K; the fourth's Fast
    forward on Shift+F8 saving nothing, Max speed on Ctrl+M muting nothing, Screenshot on Ctrl+F6 leaving Autofire) and the full
    script's Shift+F3 step; padkeys (each computer: a saved key unread, its rows fixed, Quit and Restart not, Ctrl+Shift+F3 the kit's).

* <a id="d68"></a>**D68 — « Frame on this screen » in one press, kept for this game** (Arthur, 15 December 2026: « pouvoir mettre une autre
  touche, peut-être contrôle et une autre touche et un des autres boutons sur la manette [...] cropper automatiquement les bandes noires [...]
  ça serait dommage que ça soit appliqué sur toutes les consoles et qu'on doive le refaire à chaque fois »).
  * **In one press, without the bar.** The keyboard's **Ctrl+F4** (never a bare key: the computers use the keyboard; never with Alt: Alt+F4
    closes the window; **Ctrl+Shift+F4** on a computer whose F1 to F10 are its own, where Ctrl+F4 is already its F4, R26; **Ctrl+Alt+C** on
    a machine whose keyboard uses Ctrl itself, `kit_keys_alt`: the Spectrum's Ctrl is SYMBOL SHIFT and its Right Ctrl the Fire). A computer's
    adapter keeps that press and its Ctrl from the guest until each is let go (`rrhk_frame_key`, public; padkeys self-test). Quit, Restart
    and Screenshot cannot be bound to Ctrl+F4 or Ctrl+Shift+F4, nor on the Spectrum to Ctrl+Alt+C. On the pad, a
    **Frame** row among player 1's combinations, after Picture and Display ([D67](#d67)): unassigned at first (`frame_pad`), held 0.25 s,
    in play; the keyboard page shows « Ctrl+F4 », fixed. On F2's **Display tile**, the pad's **Y** (X still opens the bar), and a second
    line under the tile names both. It measures the black borders of the picture shown now, as the bar's button does (D65, `fit_frame`), and
    a notice says what it did (« Framed: 112 % ») or that there was nothing to remove; on the tiles the same line says it for 2.2 s.
  * **Kept for this game.** A Frame, by the key, the pad or the bar's button, is the game's: `[<Console>.Frame] g<hash> = full width, full
    height, window width, window height` in the base file. The key is « g » and the 64-bit FNV-1a of the executable's name (without .exe,
    in UTF-8), in hexadecimal (`rrhk_game_key`): short and ASCII, since an INI file Windows writes in the ANSI code page would make two
    Japanese names the same « ???? » and a long name passes an entry's 256 bytes on Linux. D36's profile is not concerned: it is a file of
    its own, named by the system. Only the pair the player framed is stored; the other is 0 0 and keeps the size of the settings in use. A
    framed pair is read over the settings in use, shared or this game's (D36), so framing one game leaves the others as they are and the
    game opens framed next time; D36's whole switch is not needed for it. The section is base-only: never copied into a D36 profile
    (`game_profiles.is_base_only`, and the game's own copy). While the pair the player is in is framed, the bar's sliders and Scale edit it
    (otherwise a change would be lost at the next start); otherwise they keep their scope as before. **Normal size** on a framed pair clears
    it (« Framing cleared »): the size of the settings in use comes back, and the entry becomes « 0 0 0 0 » once neither pair is framed, read as
    no framing (deleting the key would need `platform_io.c`, a game file of every machine: every game stamp would move for one line). An entry out of range or damaged is ignored. A game without a usable name
    keeps the frame in the settings in use, as before D68.
  * **In a multiplayer match too, on each PC for itself** (Arthur, 15 December 2026). It is display only: it reads this PC's picture,
    writes this PC's base file, and a saved framing is applied there as out of a match. Nothing of it goes over the session
    (`rrhk_session.inc` knows no size), and it touches no input, no state and no frame of the machine: the sizes only place the picture
    in the window (`rrhk_video.c`, the border's black in `rrhk_pointer.c`). The settings rows stay hidden in a match as before (D36's
    switch, the options the host sets); only the frame is allowed.
  * **Nothing is measured again by itself** (D65's reason stands: games change their borders); the per-game memory is what makes it
    automatic for the player.
  * **Unchanged where nothing is framed:** no entry, no change to the picture, the reports or a headless run's hashes.
  * **Proof:** `tools/game_options_selftest.py` (the Frame row, its hold, its keyboard value; Quit, Restart and Screenshot refused on the
    Frame keys); capabilities `fit_script` 55-60 (Ctrl+F4 in play, the entry written and read back at the next start, a damaged one ignored,
    the shared sizes untouched, the other display mode untouched, the hashed key, the key on a computer and on the Spectrum, the Display
    tile's line and Y, the bar editing the framing, Normal size clearing and deleting it) and 8, 20; the padkeys self-test (every computer:
    the Frame key and its Ctrl never reach the guest); the session self-test (in a match: the line is there and Ctrl+F4 frames as out of one); capabilities 56 under the session's variable (the framing read, applied, edited, written to the base file);
    `tests/test_game_profiles.py` (base-only). Each fix of the review was broken on purpose once and its check failed.
* <a id="d67"></a>**D67 — The in-game menus of 15 December 2026: shorter holds, the pad's F3 and F4, F1 and the picture's size** (Arthur's
  remarks and answers of 15 December 2026, `.build/feedback/UI-REMARKS-20261215.md`, points 1 to 6, and F3 on the 3D machines).
  * **Holds: the pad's only.** Quit, Restart and Quick load are held **0.5 s** on the pad, Quick save **0.25 s** (`RR_COMBO_HOLD_MS`,
    `RR_COMBO_SAVE_MS`, `RR_COMBO_LOAD_MS`, `RR_COMBO_VIEW_MS` in `game_options.h`). A keyboard combination never waits (« surtout pas »): one the
    player bound to Quit or Restart acts at its press (`rr_combo_hold_ms`: no hold when the keyboard holds it). The hints say so on each
    page: « Hold 0.5 s: restart » on the gamepad page, « Press: restart » on the keyboard page; F1 no longer writes « (hold) » after a
    keyboard combination. The reviews of the same day settled the keyboard's rule: Quit and Restart act on the KEYDOWN, not a repeat,
    that completes the combination with its other keys held, never polled (`rr_options_event`); never while a kit menu is open (tested
    on the event, before it closes anything: « Quit? » answers with its own keys), never while a computer has the whole keyboard (as
    Screenshot: Ctrl + F1 to F12, without Alt, stay the kit's), and not in the 300 ms after the window comes back (`RR_FOCUS_QUIET_MS`: SDL forgets what is held, a key still down
    comes again as a new press). They hold Ctrl or Alt and a key: a plain key, Shift + a key, modifiers alone, Alt+Enter and Alt+F4 are
    refused at the capture (`rr_quit_keys_refused`), and so is a Ctrl, Alt or Shift that is a control of the game (the Spectrum's Fire is
    Right Ctrl; `RrComboHost.keys_taken`). One press that completes several keyboard combinations is the longest one's (D44), and it is for
    its own frame: both rows are read at every frame, nothing is kept for later. A function key, P or another kit key that is part of one
    stays the kit's when it is pressed alone (Quit on Ctrl + F8 leaves F8 its quick save). A 1.15.0 entry without Ctrl or Alt (a key alone was legal with its half-second hold)
    is put aside at start, written unassigned and said once (« Keyboard Quit and Restart need Ctrl or Alt: unassigned »). A held
    row inside a longer combination of the pad (Quick save Select + LB, Quick load Select + LB + RB) acts when it is let go, if it was held
    its time, or once held as long as the longer row's hold; never while the longer one may still be completed (`late`).
  * **The look and the display mode on the pad.** Two rows join player 1's combinations, after Rewind: **Picture** (what F3 does, the next
    look) and **Display** (what F4 does, the next display mode). Unassigned at first (`look_pad`, `display_pad` in `[<Console>.Options]`), F3 and
    F4 fixed on the keyboard page; once bound, in play, **Picture acts at the press** (Arthur, after trying it the same day: he walks several
    looks in a row; a press inside a longer combination acts when it is let go, as Screenshot and Autofire) and **Display is held 0.25 s**, once per hold. They are the table's rows 10 and 11, so the stored
    entries and the capture ids of the others do not move; where Rewind is not offered the page skips its row (`rrhk_combo_at`).
  * **F3 walks the looks on every machine.** The PlayStation and the Nintendo 64 too (« like the others »): F3 no longer opens the options
    there ([D14](#d14)); their graphics options stay in F2, Options, Graphics, whose Filter row now wears its key, F3. F1 says « Picture ».
  * **F1.** The gamepad section holds the combinations alone (player 1's, then a control bound to a combination of buttons, D44);
    « This game » lists the keyboard's keys only: the pad's own buttons are on F2's controls page already (« ça sert à rien »). The tabs at the
    top stay and light up as the page scrolls; Left/Right (keys and D-pad) turn the F2 ring as LB/RB do, there is no jump to a section any
    more (`rrhk_help_jump` is gone). The footer: « Up/Down: scroll | </>: page | Esc: close ».
  * **The Display tile.** Under the tiles, when Display is selected, a second line says « Space / X: fit the picture » (the pad's part
    where player 1 has a pad, named as the kit names its buttons, `rr_menu_pad_name`). Space, or the pad's X, opens « Fit the picture »
    ([D65](#d65)); Esc or B comes back to the tile, F2 closes all. On another tile Space does nothing.
  * **Fit the picture: Scale and the pad's direct controls.** A **Scale** row under Width and Height moves both and keeps their ratio:
    every step is figured from the pair it started from (`fit_scale`), so rounding never drifts it, and it stops where either value meets
    `RRHK_FIT_MIN` or `RRHK_FIT_MAX`. Its figure is the mean of the two. While the bar is open the pad sets them directly: the right stick
    the width (left, right) and the height (up, down), L2 and R2 the scale, faster the further they are pushed (the square of the push past
    the dead zone, up to 60 % a second; `rrhk_fit_tick`, read once a loop); the values are written once they are let go. A line of the
    bar says so when player 1 has a pad. None of it reaches the game: a menu is open, the machine waits, a match pauses, and R2 and L2
    are no speed controls behind a menu; the bar left with the right stick or a trigger still pushed, that pad's right stick, L2 and R2
    are kept from the game, its pedals (a trigger learned as one included, each on its own) and the speed combinations until each is back
    under its dead zone (`rrhk_fit_kept`).
  * **The tiles.** Two lines of five are shown and the rest scrolls with ^ and v at the right edge (D31); the fullest case, a host in a
    match with shared controls and a machine with its own page, is 12 tiles, three lines of four (D31's balance), ^ and v small at the right edge, nothing cut: pictures in
    `.build/feedback/mockups/ingame-dec15/`.
  * **Proof:** `tools/game_options_selftest.py` (the holds on the pad and at the press on the keyboard, the two new rows, the hints); the
    capabilities self-test (`fit_script`: the scale's ratio at both limits and after many steps, the triggers and the stick, the Display
    tile's note, Space and X; `help_page_script`, `ring_help_script`); `tools/hostkit_f1_selftest.py` (every adapter: the tabs in order
    as the page scrolls).
* <a id="d66"></a>**D66 — The F1 page: F1 to F12 at once, then one page that scrolls** (Arthur, 14 December 2026, on the proposal
  `.build/feedback/mockups/f1-2026`: « Oui, fais-le »). `native/hostkit/shell/rrhk_help.inc`.
  * **First screen:** F1 to F6 at the left, F7 to F12 at the right, always the twelve; a key that does nothing on this machine, or now, is
    dim and has no text; a key with a state says it (Autofire: OFF, the family of the look on F3). Under them four others: fast forward,
    sound, maximum speed (the chat in a match) and restart.
  * **Then three sections:** the machine, by its name (its own keys; on a computer the Ctrl+Alt shortcuts, one a line: the former page
    under Tab is gone), the gamepad (player 1's held combinations and triggers, as they are bound), this game (the guns and what aims them, the wheel,
    each player's controls, keyboard and pad side by side, what the machine adds; since [D67](#d67) the keyboard's alone, the pad's combinations in the gamepad section).
  * **Moving:** small tabs at the top, the one on screen lit; Up/Down and the wheel scroll, Left/Right go from section to section (since
    [D67](#d67): they turn the F2 ring, and the tabs light up as the page scrolls), Page Up/Down a screen, Home/End; the D-pad the same. A bar at the right, and « Below: … » while something lies under. Another content
    (the language, a gun plugged) opens at its top.
  * **One source.** The kit writes its own keys from what is bound (`rrhk_combo_value`, `rrhk.keys`, `rrhk.buttons`, the keyboard's layout),
    never from a list of defaults, and names only
    those that answer now: a key a control of the game took, the pace and a guest's restart in a match, the options the host sets, the
    kit's keys on a computer that has the whole keyboard (Ctrl+Alt+K). A machine adds its rows in one hook, `help_rows` (NULL: the kit's page alone, whole and correct), called
    each time the page is drawn: `rrhk_help_fkey(help, 5, how, "Less flicker", "ON")` names one of the twelve (text NULL: dim),
    `rrhk_help_key(help, section, key, how, text)` a key, `rrhk_help_input` something else than a key (« Middle click »),
    `rrhk_help_note` a line of text, `rrhk_help_sound_note` the sound processor's. `how` is RRHK_HELP_SHIFT, _CTRL, _ALT, _HELD (« (hold) »)
    and _LETTER (a key read by its letter, whatever the layout). A row that does not answer now is not
    added. The texts are English, in `assets/locales` under `runtime` (the five game languages), short: half a line for F1 to F12.
    `help_lines`, `help_controls` and `help_page` are gone.
  * **F12** is named only where the game records fallback hints, asked of the recorder itself: MSX, Amstrad CPC, ZX Spectrum, SG-1000,
    ColecoVision, Game Boy Advance, PC Engine CD, Sega 32X and Sega Saturn record nothing ([RUNTIME_FEEDBACK.md](RUNTIME_FEEDBACK.md)). On a computer with its own F1 to F10, F12 opens the
    menu and the hints are Ctrl+F12. Where nothing is recorded, F2 has no row for it either and the key does nothing (`rrhk_hints_kept`).
  * **A key has one name** in the player's language, on this page and on F2's (`rrhk_key_label`: « Maj gauche », « Pavé 8 »): the sign
    this keyboard prints on it. The game font is ASCII, so (`rr_keyboard_name`, 14 December 2026) the key under Esc, when its sign is another (AZERTY's « ² »), is named by its
    place, « Sous Echap », and the digit row by its digits. F2's rows Sound and Max speed show the same shortcut as this page (`rrhk_kit_row_cap`), with a computer's Ctrl.
  * **Proof:** `tools/hostkit_f1_selftest.py` builds the page of every real adapter (30 pages, on a US and on a French keyboard: the arcade player, the Neo Geo as an MVS and
    as an AES, the gun versions and every computer among them) with stubs for its engine, lists its rows in the five languages, draws every position
    and fails on a text wider than its place (F1's, and each row and note of F2's options list, the graphics rows at every choice), on a row of F2 empty or left in English, on one of the twelve keys missing or named twice, on F5 or F11 named and not answered or answered
    and not named; `--shots <folder>` saves the pictures. `tests/test_f1_lines.py` compares the computers' chords with the rows, from the
    sources. `tools/hostkit_capabilities_selftest.py` (`help_page_script`, `ring_help_script`): the sections, the ways to move, a moved key,
    a kit's key a control took, a computer with the whole keyboard, a machine without the hook; `tools/hostkit_session_selftest.py`: the page a
    host and a guest see in a match.
* <a id="d65"></a>**D65 — « Fit the picture »: the player's own size, and framing on request** (Arthur, 13 December 2026: « auto fit »
  and « manual fit »; after the trial: no automatic mode, an action « Cadrer sur l'écran actuel », a bar at the bottom with the game
  behind it; then, after playing: « marche très bien », but no tile). The row « Fit the picture... » of F2's options, in Graphics after
  Real full screen (D54), opens the bar, live over the game (no figure on the row: « 125 % » read as a preset); Esc or B comes back to that row, F2 closes all:
  * **Width** and **Height**, apart, 50 to 150 % of the place the display mode gives the picture (100: unchanged), one per cent a
    press, repeating while held (D57). **A pair for the window and a pair for full screen**, the bar setting the one the player is in:
    a size framed in full screen would cut the picture in a window of its shape. `[<Console>.Video] fit_width` and `fit_height` (full
    screen; a file with one pair is read as its), `fit_window_width` and `fit_window_height`, written once, when the direction is let
    go or the bar left; an unknown value is 100. While held, an overlay of the picture's size is made again at most every 300 ms.
    One value for every game of the machine, or this game's own: the bar's « Settings » row is D36's switch, for all its settings;
  * **Frame on this screen** measures the black borders of the picture shown now, once (`rrhk_fit_measure`, on the machine's own
    pixels), and sets both values alike: no distortion. The smaller border of each axis counts for both its sides, so nothing lit is
    cut, and the picture never passes the screen. Nothing to gain: 100 %, so a size that cut the picture is put right. A black screen
    or a title alone on black: it says so and changes nothing. **Nothing moves by itself afterwards.** An automatic mode was tried on six games and left out: borders change during a
    game (Perfect Dark's title would have cut 192 of the 227 pictures after it; PlayStation games go from full screen to bands);
  * **Normal size** puts both back to 100 %.
  * **Scale**, the pad's right stick and its triggers, and the Display tile's way in (Space, the pad's X): [D67](#d67).
  The size is applied in `rrhk_game_rect` alone, so the drawing, the looks, the reticle, the mouse, the guns and F10 follow; what
  passes the screen is clipped (a look's screen mask and the Direct3D scissor too, and a camera gun keeps its black margin, D41: what the
  border and the margin cover, or what is past the screen, is off the screen for a mouse and a gun, and the pad's crosshair stays in view). The
  window's own size (D63) and the whole-pixel rule are those of 100 %: another size is no longer whole pixels. ScummVM has its own
  window and not this setting. **Proof:** the capabilities self-test, `fit_script`, `fit_read_script` and `held_script`; the guns self-test, `absolute`; the profiles self-test.
* <a id="d62"></a>**D62 — The reticle, the same size on every screen** (Arthur, 7 December 2026, Shooting Gallery: « tiny »; « the same size on screen on every machine
  that has a gun, whatever its resolution »; « from 3 pixels long, 2 wide »). `rrhk_reticle_size` (`rrhk_pointer.c`): the arms are a share of the height the picture is
  shown at, 7.4 thousandths a step of the gun page's Size row (its default 3: 2.2 %, 24 screen pixels on a 1080-line picture; 1 is 8, 12 is 96), never the machine's
  pixels, so a Master System, a NES, a PlayStation at 640 x 480 or drawn at 4x, and an arcade board show it alike. The arms are 1 pixel wide below 3 pixels long, then
  2, then one more every 8 (24 long: 3 wide). The dot is two thirds of an arm across. The Size row keeps its ranges (Master System 1 to 5, NES 1 to 8, others 1 to 12)
  and its saved values, now as this scale. The Master System's former-file reader no longer sets size 1 when the former file names no dot size (it made every new
  player's Light Phaser reticle 1). Every gun machine: the Master System's Light Phaser, the NES Zapper, the SNES Super Scope and Justifier, the Mega Drive's and
  Mega-CD's Menacer and Justifier, the PlayStation's GunCon and Justifier, the arcade boards' guns (System 16/18, System 24, System 32, the X and Y Boards,
  Konami), and the Sinden copies. **Test runs only:** `RETRORECOMP_HOST_TEST_WINDOW=<w>x<h>`, `RETRORECOMP_HOST_TEST_AIM=<x>,<y>` or `centre` (gun 1's reticle there)
  and `RETRORECOMP_HOST_TEST_CAPTURE=<file.bmp>` (the output as drawn, reticle included, the last 16 frames) give before/after pictures. **Proof:**
  `tools/hostkit_guns_selftest.py`, case `geometry`; captures of Shooting Gallery and Die Hard Trilogy 2 before and after.
* <a id="d61"></a>**D61 — A pad's light** (Arthur, 7 December 2026: a DualShock 4 stayed Sony's white; « a very dim orange, to save the
  battery and to show it is in Retro-Recomp; off if that cannot be »). **Pad light: Dim orange** (the default) **/ Off / Leave as it is**, a row of
  F2 › Options on every machine, near the end of Misc after the sound's rows (moved there on 7 December after Arthur's look at Alex
  Kidd's page); one choice for this PC (`[Manettes] pad_light` = `orange`, `off` or `leave` in the base file,
  a base-only key: never copied into a game's own settings, D36). The converter has the same choice in Options › General for its front-end and its converted-games list, and
  copies it into every machine folder's base file when it changes; after a conversion only into a folder that has none yet, so a choice made in
  a game stays.
  * **One file** (`shell/rrhk_light.inc`, SDL only): the kit (`rrhk_input.c`, at each pad it opens) and the converter's bridge
    (`native/player_gamepad.c`, `rr_player_pads_light`) include it. Set once as a pad opens and again when the choice changes, never each
    frame. A pad SDL gives a light (`SDL_GameControllerHasLED`) or a Sony pad (`SDL_CONTROLLER_TYPE_PS4`, `_PS5`) is sent the colour:
    13, 4, 0 (about 5 % of full; Arthur's DualShock 4 showed 32, 10, 0 with the right hue but far too bright), or 0, 0, 0 for Off. « Leave as it is » calls nothing.
  * **Bluetooth:** SDL lights a DualShock 4 only in its full mode, so the choice (other than « Leave as it is ») asks for D47's hint; SDL
    keeps the colour asked before and gives it as the mode turns on, and a DualSense gets it after its own connection animation. The cost is
    D47's: the pad stays in its full mode, lost to the programs that read it through DirectInput, until it reconnects. The row has no
    note (Arthur, 7 December 2026: no note under a row that says what it does); this page, CONTROLS and the converter's help say both
    in full.
  * **Not given back on exit:** SDL cannot read a pad's colour, so the one before is unknown; the pad keeps ours until it is switched off or
    unplugged, or another program sets its own.
  * **Steam Input, DS4Windows:** a pad Steam Input holds is Steam's virtual pad (vendor 0x28DE): no colour is sent, and stderr says
    « not ours: a Steam pad, or Steam Input holds it » (the vendor is also a Steam Deck's or Steam Controller's), never an error; a pad
    in DS4Windows' Xbox mode has no light to SDL, and a pad without one is not logged.
  * **Matches:** each seat lights its own local pads with its own choice; colours per player are a later idea, not planned.
  * **A test run** (`RETRORECOMP_HOST_TEST_FRAMES`) leaves the PC's pads alone unless `RETRORECOMP_HOST_PAD_LIGHT` names a choice.
  * **Proof:** `tools/hostkit_guns_selftest.py`, case `light` (SDL virtual pads whose SetLED is counted: once at the open, never again in
    sixty frames, Off, nothing for « Leave as it is » even for a pad plugged then, a DualShock 4 stand-in said to wait for its full mode, a
    Steam Input pad never sent a colour, the hint following the choice, the base file); `tests/test_front_end.py` (the Options row, the copy
    into the folders, the bridge's call). Not proved: a real pad's light, how dim it looks, Bluetooth, Steam's hold. Arthur's DualShock 4 is
    the proof.

Rows marked **pending** have no decision yet; the kit rule above applies to
them (one behaviour for everyone, chosen with an A/B measurement and
documented before the phase that moves the family), and they are tracked in
section 8.

| # | Divergence today | Kit behaviour | Sources |
| --- | --- | --- | --- |
| 1 | Stick dead zone 12000 (SMS/GG, X68000) vs 16000 (NES, 16-bit); GB threshold upstream, unknown | 16000 for all (D1). The single kit threshold removes the GB fork | `host-divergences.md:12-22`; `hosts.md:127` |
| 2 | `rr_autofire` (SMS/GG, GB, NES, 16-bit) vs unconditional parity pulse with global clears (X68000) | `rr_autofire` semantics on every FACE-group action, per button, each new press starts on, guest frames (D4). **Applied to the X68000 in phase 3** (decided 28 October 2026, "same rules on every machine", maintainer, which settles open question 5): both game buttons are FACE actions, the key or mouse button bound to one of them is that button and is released with it, the unconditional pulse is gone | `host-divergences.md:24-34`; `hosts.md:128,230` |
| 3 | F2 gamepad capture: selected-player guard (SMS/GG, 16-bit) vs any connected pad (NES, X68000); GB unknown | **Decided on 28 October 2026 (Arthur, D9)**: the selected player's pad only, for every machine. The kit shell applies one guard; the `capture_any_pad` setting is gone. The same rule covers the gamepad Quit/Restart combinations of F2 (1.6.3: the kit sets `capture_guard`/`capture_from` in `game_options.h` from the selected player's pad; same rules on every machine, Arthur, 28 October 2026). Applied to the machines on the kit (Mega Drive, SNES, Neo Geo, CPS-1, NES: the NES changed; the X68000 took any connected pad before phase 3, and SMS/GG applied it to their combinations in phase 4: they already guarded the button bindings); applied to the Game Boy in phase 5 | `host-divergences.md:36-46` |
| 4 | Audio open flags and sample counts differ per family | One callback-ring output (D5) with one open-flag policy (format change allowed with retry, as SMS/GG/NES/GB today) and one requested period, fixed when the output is unified and re-measured before adoption; device negotiation changes land outside "unchanged" phases | `host-divergences.md:48-61`; `hosts.md:307-308,487-489` |
| 5 | Callback ring (SMS, GB, NES, MD runtime) vs `SDL_QueueAudio` push (SNES, NG, CPS-1, X68000) | Callback ring for all (D5). Machine source rates and channel layouts stay machine-specific | `host-divergences.md:63-68`; `hosts.md:131,187-191` |
| 6 | D3D11 driver hint, joystick thread, per-monitor DPI, renderer info line only on SMS/GG | The SMS/GG Windows set for every family (D3); POSIX keeps the vsync hint. **Applied in phase 4** (`rrhk_main.c`: the hints before `SDL_Init`, the renderer line after the renderer is made) | `host-divergences.md:70-81`; `hosts.md:132` |
| 7 | Vsync: X68000 always requests it; others not on Windows, hint on POSIX | Within the single SMS/GG hint set (see row 4 sources): not requested on Windows, actual renderer state printed; POSIX hint kept; the X68000 always-on exception disappears; re-measured before adoption | `host-divergences.md:83-93`; `hosts.md:133,307-308` |
| 8 | Window position/size remembered only by SMS/GG, session-scope, not ini-persisted | Remembered for every family on Windows (D3), adopting the SMS/GG mechanism (restore at startup and when returning from fullscreen, save at shutdown). Persisting across runs is not claimed (open question 7) | `host-divergences.md:95-107`; `hosts.md:134,309` |
| 9 | Windowed scaling: integer+centred (SMS/GG) vs stretch/fit (NES, 16-bit, X68000); GB integer path patched upstream | Integer scale, centred, for all in windowed mode (D2); stretch only in a declared fullscreen mode. **Opening window = the largest integer multiple of the machine's native picture that fits the usable display area** (at most 85% of `SDL_GetDisplayUsableBounds`, at least 1x; a remembered window rectangle (D3) wins); a machine whose opening size is already an exact multiple of its picture keeps it | `host-divergences.md:109-120`; `hosts.md:135` |
| 10 | Pad slot policy: slot memory + swap + first-player preference (SMS) vs first free slot (others); GB policy upstream | **Decided on 28 October 2026 (Arthur, D11)**: Automatic (first free player, plug order) stays the default, and each player's gamepad page of F2 gets a "Gamepad" row (Automatic, each connected controller, None) that pins a controller to that player or leaves the player without one; kept per player as `device` and `name` in the gamepad section of the preferences. The kit owns hot-plug and slot assignment (`hosts.md:312`); the SMS/GG first-player toggle and pad swap were replaced by this row when SMS/GG migrated (phase 4: they are no longer machine capabilities). Applied to the machines on the kit (Mega Drive, SNES, Neo Geo, CPS-1, NES, X68000, and since phase 4 SMS/GG); applied to the Game Boy in phase 5 | `host-divergences.md:122-132` |
| 11 | Autofire feedback: SMS/GG toast, 16-bit/GB status lines, X68000 "Rapid fire", NES silent | **Decided on 28 October 2026 (Arthur, D10)**: one short shared pop-up on every machine, "Autofire ON" / "Autofire OFF" (about 1.8 s), the two catalogue entries that already exist in the eight languages (`assets/locales/*.json`, section `runtime`; games draw the five Latin ones). F6 is the shell's key on every kit machine, the NES included. Applied to the machines on the kit (the X68000's "Rapid fire" retired in phase 3, the SMS/GG toast with its "Tir auto" wording in phase 4); Applied to the Game Boy in phase 5 (its status line retired) | `host-divergences.md:134-144`; `hosts.md:137,315-316` |
| 12 | F8/F9: deferred to a safe CPU/state boundary (SMS/GG, 16-bit) vs executed from the event path (GB, NES, X68000 next frame) | Always deferred to a safe frame/CPU boundary (D6): the kit requests the operation and services it after `state_ready()` / the machine's safe boundary; GB, NES and X68000 stop executing it from the event path | `host-divergences.md:146-156`; `hosts.md:138,273-274` |
| 13 | Gun pages: `[LightPhaser]` 1..5 default 1; `[NES.Zapper]` 1..8 default 3; `[<Console>.Gun]` 1..12 default 3 + SNES turbo | One gun/pointer page, one mapping and one reticle in the kit, with per-machine size ranges and rows; ranges stay as today; sections rename to `[<Console>.Pointer]` through the mapping | `host-divergences.md:158-168`; `hosts.md:139,172-174,331`; `ini-migration.md:208-212,302-306` |
| 14 | Preference layouts: French sections/keys (SMS/GG), numeric English (NES, 16-bit), `[X68000] p0_key0`, flat GB file | English sections and keys for all (D7), per section 4; old keys read when the new one is absent; nothing deleted | `host-divergences.md:170-178`; `hosts.md:140`; `ini-migration.md:174-240` |
| 15 | Autofire stored in `[Manettes]`, `[X68000]`, GB flat `input.autofire` | `[Options] autofire` for every family (D7) | `host-divergences.md:180-188`; `ini-migration.md:192,286,307,315,338` |
| 16 | Title texts differ per family; the cartridge-device state is compiled away on NG/CPS/MD | One set of title states, worded once in the shared catalogue, identical for all families (D8); the cartridge-device state appears exactly when the machine's coverage reports a device; fallback always shown per CPU and per cartridge device | `host-divergences.md:190-200`; `hosts.md:142`; STANDARDS.md rule 8 |
| 17 | "physical latency unmeasured" printed by SMS/GG, 16-bit, X68000; silent on NES and GB | Every family prints the same honesty line (D8). No other latency claim is allowed | `host-divergences.md:202-212`; `hosts.md:143` |
| 18 | Diagnostic tags `[host]`, `[SDL]` (GB patches), `[player]` (X68000) | **Decided on 3 December 2026 (the lead)**: `[host]` for every line of the kit and of its adapters; `[session]` and `[link]` for a match and its link cable; a line an upstream engine writes keeps the upstream's tag | `host-divergences.md:214-225`; `hosts.md:144` |
| 19 | At least eight distinct ini writer paths | One kit ini layer: table-driven readers/writers; a write touches only the key being set and never deletes other sections; POSIX keeps lock-and-rename | `host-divergences.md:227-245`; `hosts.md:145`; `ini-migration.md:13-14,360-362` |
| 20 | Dead second renderer block in the X68000 shell, unreachable | Removed when the X68000 shell moves; zero behaviour change, covered by the unchanged proof | `host-divergences.md:247-257`; `hosts.md:146` |
| 21 | Help language lookup: inline `TR(en,fr)` pairs (SMS/GG), `tr()`+`rr_tr()` mix (NES, 16-bit), catalogue only (X68000, GB partly) | One lookup: the shared catalogue for everything; the inline pairs retire; rendered help must stay pixel-identical per language (EN, FR, IT, ES, DE) | `host-divergences.md:259-274`; `hosts.md:147,315-316,490-495` |
| 22 | Fast-forward, maximum speed, mute, volume and output device: the Game Boy upstream shell only (behind keys no page listed), none elsewhere | **Decided on 29 October 2026 (maintainer, D12)**: kit features with the Game Boy's former keys and behaviour on every machine; see D12 above, and the measurements in "Sound and speed controls: A/B" after phase 5 | `docs/CONTROLS.md` |

## 4. Preferences: one English layout, old keys still read

Files: Windows and POSIX use `datas/Retro-Recomp.ini`; Game Boy used to add
`datas/Retro-Recomp-GameBoy.ini` (since 1.6.3 it is only read, as the former file of that console: phase 5); POSIX reads the same logical keys
through `native/platform_io.c` with a lock-and-rename writer
(`ini-migration.md:4-7,13-14`).

Proposed layout (`ini-migration.md:174-227`):

```ini
[Interface]
language=en                ; en|fr|it|es|de
start_help=1               ; D17 (1.7.4): 0 turns off the plates a game shows for a few seconds when it opens

[Options]
quit_key0=0                ; SDL scancode integer
quit_key1=0
quit_key2=0
restart_key0=0
restart_key1=0
restart_key2=0
quit_pad=<bitmask>         ; integer controller-button bit mask
restart_pad=<bitmask>
autofire=0                 ; 0|1

[Audio]
filter=0                   ; 0 off, 1 light, 2 soft

[<Console>.Keyboard.PlayerN]
<Action>=<scancode>        ; numeric SDL scancode

[<Console>.Gamepad.PlayerN]
<Action>=<button>          ; numeric SDL_GameControllerButton, -1 unassigned
device=auto                ; D11, which controller the player uses: auto | none | the SDL joystick GUID (32 hex digits)
name=                      ; the pinned controller's name, for display only (empty unless device is a GUID)

[<Console>.Video]
filter=0                   ; 0..3
display_mode=0             ; 0 window, 1 pixel/fullscreen integer, 2 fit, 3 stretched (D19, 1.7.4)
reduce_sprite_flicker=0    ; only SMS/NES

[<Console>.Pointer]
shape=0                    ; 0 cross, 1 dot
size=<range>               ; SMS 1..5; NES 1..8; MD/SNES 1..12
color=0                    ; 0 red, 1 green, 2 white
turbo=1                    ; SNES Super Scope only

[<Console>.Options]
audio_filter=0             ; 0 off, 1 light, 2 soft
audio_volume=100           ; D12: 0..200 percent
audio_muted=0              ; D12: 0|1
audio_device=              ; D12: the output device by the name SDL lists it, empty for the system default
fkeys_machine=0            ; only computer-like F-key machines, e.g. X68000

[<Console>.Runtime]
; console-specific runtime settings (Neo Geo enhanced/AES, X68000 guest keyboard)

[FallbackRecording]
<system>.<identity>=1
```

`<Console>` is one of `MasterSystem`, `GameGear`, `NES`, `MegaDrive`, `SNES`,
`NeoGeo`, `CPS1`, `X68000`, `GameBoy`; player numbering stays 1-based, and
`[CPS1.Dips.<set>] DSWA/DSWB/DSWC` keeps its schema-name sections
(`ini-migration.md:224-226`). Bindings use one English action name per action
per machine, numeric values everywhere (`ini-migration.md:228-240`).

Migration rules (`ini-migration.md:342-358`):

1. Read the proposed new key.
2. If absent, read the exact listed old key with the listed value conversion
   (SMS/GG French keys included; `SMSRecomp.ini` stays a whole-file fallback
   only when `datas/Retro-Recomp.ini` does not exist, with the current
   copy-before-first-write behaviour).
3. Validate range/type after conversion; otherwise use the same default as an
   absent key.
4. Write only the new key when the user changes the setting.
5. Never delete old keys, old sections, or unknown keys.
6. For duplicated sources, use the source with the most specific new schema;
   X68000's `player.cfg` never overwrites values already loaded from the ini.
7. The helper is table-driven and unit-tested in both directions: the new
   reader reads every key the old writer produced and the reverse; a file with
   mixed old and new keys loses nothing.

The exact old→new mapping — shared keys, the SMS/GG French keys, NES/16-bit,
X68000 and Game Boy — is section 5 of the local survey `ini-migration.md`;
it is the authoritative table this contract points to. It stays a development
document until the kit lands, like the other local documents listed in
[INDEX.md](INDEX.md).

## 5. Machine-specific capabilities kept outside the kit

These stay behind capabilities in the adapter (`hosts.md:156-199`):

* **X68000** (adapter `rrhk_x68k.inc`; since 1.6.9 what every disk computer shares, from the guest keyboard to the window preferences, is the separate
  `rrhk_computer.inc` that the adapter includes, told its actions by `RRC_*` macros): full guest keyboard (scancode map, guest keyboard mode, F1-F10
  handover, Ctrl+Alt chords), captured relative mouse with the mouse-game
  profile, floppy drives (swap, eject, saved choices, disk snapshots,
  `--disk-events`), the fast-loading detector, variable resolution and
  RGB565/XRGB frames with 4:3 aspect from the core's AV info, IPL/CGROM/RAM
  identity in states, 61.46 fps timing taken from the core
  (`hosts.md:160-167`).
* **Light guns and pointers**: SMS Light Phaser (sensor timing on the cycle
  counter, P2 trigger alias), NES Zapper, Mega Drive Menacer/Justifier, SNES
  Super Scope/Justifier with Scope turbo and pause. The host-side part — mouse
  to picture coordinates, reticle, the F2 gun page — is kit; the sensor/IRQ
  emulation is the machine's (`hosts.md:168-174`).
* **Pads and buttons**: SMS/GG pause as a host-side Start/Menu action (a row with no pad bit, the Pause menu) and the Game
  Gear Start row; Mega Drive six-button pad with Mode; SNES
  shoulders; Neo Geo A-D, coin and AES/MVS; CPS-1 six buttons, per-player coin,
  players 3 and 4 (`hosts.md:175-178`). The SMS/GG two-pad swap and
  first-player toggle are not kept: the Gamepad row (D11) replaces them when
  SMS/GG migrates.
* **Pages and options with no other owner**: CPS-1 DIP switch page, Neo Geo F5
  enhanced mode and F11 AES/MVS restart, NES and SMS/GG sprite flicker
  reduction, Game Boy palette (F5, adapter `rrhk_gb.inc`), Neo Geo boot cover (`hosts.md:179-183`).
* **Picture geometry**: CPS-1 rotated vertical monitors and non-square pixels,
  Mega Drive interlace row density, SMS VDP left-border blanking crop
  (`hosts.md:184-186`).
* **Sound sources**: each machine's native rate and channel layout (NG
  55,556 Hz, CPS-1 OKI/YM, GB 44.1 kHz, NES 48 kHz mono, X68000 44.1 kHz,
  SMS/GG PSG with FIR SRC, MD YM/PSG loop-bridge). The conversion to the device
  format and the ring are kit; only the source rate and layout are
  machine-specific (`hosts.md:187-191`).
* **Persistence payloads**: what a quick state or battery contains; cartridge
  SRAM/EEPROM mapping (MD, SNES), Neo Geo memory card, GB RTC
  (`hosts.md:192-193`).
* **Interpreter-fallback counters**: which CPU or device counts as
  "interpreted". Their display is common; their definition is the machine's
  (`hosts.md:194-195`).
* **Guest-driven input refresh** (SMS/GG): the guest polls a host callback at
  port reads, rate-limited to 1 ms, instead of one sample per frame. The
  `poll_input` capability keeps it; it is not a general requirement
  (`hosts.md:196-199`).

## 6. Fingerprints and file roles

Mechanics today (`hosts.md:348-359`): `role()` is host for a listed name,
build for the toolchain, **game for everything else, including every new
file**; `owners()` scopes by base-name prefix; `_resource_paths` hashes every
file under `native/`; Python modules are fingerprinted by compiled bytecode
including line tables.

Target, once the reproducible-stamp work lands — explicit stamp file lists and
fixed line endings — together with the kit phase 0 (role classification,
directory rule, directory-aware `owners()`), inside the single stamp-breaking
release (`PLAN.md:25-26,34-36,40,43,52`): every `native/hostkit/shell/*` file
and `retrorecomp/hostkit.py` is host role. Exports that link them are
**rebuilt, never rediscovered** (`hosts.md:389,392`); kit core files
(`native/hostkit/core/*`) stay game role because headless runs use them, and
are paid for once in the planned phase 6 campaign (`hosts.md:391`).

Phase 4 (1.6.3) adds the Master System and the Game Gear to the owners of the shell files, of `console16_video.h` and of
`retrorecomp.hostkit`; `rrhk_sms.c` is a host file owned by both (one adapter, `RETRO_GAME_GEAR` chooses the console). They
compile the kit from the common runtime folder: `core.prepare_native_source` (`sega8_conversion.prepare_native_source` since
stamp algorithm v3, owned by the Master System and the Game Gear only) stages it beside `native/CMakeLists.txt`
(`hostkit.stage(native_source, "sms")`), the one converter edit, game role, owned then by every machine like the rest of
`core.py`. `native/host.c`, `controls.c/.h` and `ui.c/.h` are removed from the host stamp of every machine (they were owned
by all of them). See [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#master-system-and-game-gear-exports-in-163-host-kit-phase-4).

Phase 5 (1.6.3) adds the Game Boy to the owners of the shell files, of `console16_video.h` and of `retrorecomp.hostkit`; the
adapter `rrhk_gb.inc` is a host file owned by the Game Boy alone. The Game Boy compiles the kit inside the runtime library of its
project: `gameboy_host.adapt_shell` stages it (`hostkit.stage(project, "gb")`, adapter included but not listed as a source: the patched
`platform_sdl.cpp` includes it) and `gameboy_runtime` lists the shell in its CMake file, both game role (the stamp of the Game Boy
moves once). `gb_menu.inc`, `gb_audio_output.inc`, `gb_input_refresh.inc` and `gameboy_timing.py` are gone from the stamps. See
[UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#game-boy-exports-in-163-host-kit-phase-5).

Status after phase 1: the stamp inputs are explicit lists, so every kit file is
listed in `retrorecomp/stamp_inputs.py` (host role, owned by Mega Drive, SNES,
Neo Geo and CPS-1; each adapter by its own machine) and `retrorecomp/hostkit.py`
is a host module. The kit files live in `native/hostkit/{shell,adapters}/` with
unique `rrhk_` names (several engines own files called `audio.c` or `menu.c`
and a project builds one object per name). The staging code that copies host
files into a project belongs to the game-role modules `console16.py`,
`cps1_build.py` and `neogeo_build.py`; calling `hostkit.stage()` changed those
three modules once, which moves the game stamp of the four machines once, and
every later kit edit is host-only (`tests/test_compilation_inputs.py`). Phase 3 (1.6.3) adds the X68000 to the owners
of the shell files and of `console16_video.h`; its adapter `rrhk_x68k.inc` is a host file owned by the X68000 alone and
replaces `player_ui.inc`; the X68000 compiles the kit from the tree and has no staging call, but `reference_host.c` and
its CMake file (game role) change, which moves the X68000 game stamp, the SDK stamp and the quick-state key once
([UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#x68000-exports-in-163-host-kit-phase-3)). Phase 2 (1.6.2)
adds the NES to the owners of the shell files and of `retrorecomp.hostkit`
(`rrhk_nes.c` by the NES alone, `rrhk_ring.c` with the shell); the staging call entered
the game-role module `nes_runtime.py` once, which moves the NES game stamp once. The
text below is the original reasoning, kept for the record.

Until that release, **no kit file goes into `native/`**: an unclassified new
file defaults to game role for all nine systems, and everything under
`native/` is hashed, so an unscoped `native/hostkit/` directory would change
every system's game stamp on arrival (full rediscovery of every export) and
keep invalidating all nine systems on every kit edit — the same
over-invalidation the survey measured for the unprefixed SMS/GG shell files
(`hosts.md:350-355,371,391-393`). The one-time cost is accepted and planned:
phase 0 moves all nine game stamps exactly once, and phases 1-5 edit no
game-role file (`hosts.md:393,404,412-414`).

## 7. Migration order and verification

Order (`hosts.md:426-461`), with the stamp effect of each phase
(`hosts.md:402-410`):

| Phase | Families | Content |
| --- | --- | --- |
| 0 | — | Kit skeleton, role classification and scoping, tests for roles, byte-identical project proofs; the one change that moves every game stamp; nothing else starts without it |
| 1 | Mega Drive, SNES, Neo Geo, CPS-1 | `console16_host_ui.c` splits into kit + adapters; 1a moves code with zero behaviour change, 1b removes the `#if` branches; waits for the in-flight CPS-1/X68000 branches |
| 2 | NES | Proves the kit on a second, non-16-bit-shaped loop (upstream runner). **Done in 1.6.2**, see "Phase 2" below |
| 3 | X68000 | Already MIT, already on the shared headers, libretro-shaped; resolves divergences 2, 3, 5 and 7. **Done in 1.6.3**, see "Phase 3" below |
| 4 | Master System / Game Gear | Largest single shell; French ini legacy table, guest-driven input refresh, reset unwinding, window rect, the Windows hint set. **Done in 1.6.3**, see "Phase 4" below |
| 5 | Game Boy | Kit functions called from the patched upstream code, never the loop owner. **Done in 1.6.3**, see "Phase 5" below |
| 6 | all | Core flag day (state container with legacy magics, battery container, CLI/script/report, one OS layer), one planned requalification campaign; new machines can adopt shell and core from the first day after phase 1 |

Phases 2-5 touch disjoint files and can run in parallel after phase 1;
**no edit of a game-role file happens during phases 2-5** — adapters call the
existing game-role functions unchanged (`hosts.md:412-414`). Phase 1 is the one
exception: the staging call (`hostkit.stage()`) enters the game-role modules
`console16.py`, `cps1_build.py` and `neogeo_build.py` once, so the game stamp of
md, snes, ng and cps1 moves once, inside the 1.6.0 stamp break (the generated
code is unchanged, so the 1.5.6 stamps can be declared upgradable). Not covered
by the phase 1 A/B battery, so to be added in a later phase: menus driven by a
pad, pad capture from another pad, hot unplug, mouse clicks on option rows, F9
with no state or a failed save, audio open failures, quit by Escape, a fourth
CPS-1 player and a SNES cartridge-chip game.

Verification, per phase and per family — old executable A (current release)
against new executable B (kit build), same game, same inputs
(`hosts.md:463-511`):

* **Frames and audio source, bit identical**: headless runs with the same
  input script; `sequence_hash`, per-frame `frame_hash` and
  `audio_frame_fingerprint` equal.
* **States**: a state written by A loads in B and the continuation trace
  equals A's own; a state written by B loads in A; file bytes equal while the
  container is unchanged (phases 1-5 keep every magic, path and header; phase 6
  adds a versioned reader and tests the old files).
* **Audio output stage, sample identical** for fixed PCM input; device
  negotiation changes (divergence 4) are made one at a time, outside
  "unchanged" phases, with their own measurement.
* **Interface, pixel identical**: offscreen SDL capture (dummy video driver) of
  help, every F2 page, options, pause/notice, per language (EN, FR, IT, ES,
  DE) before and after, driven by scripted key and pad events.
* **Preferences**: B reads every key written by A and the reverse (including
  `[Clavier]`, `p0_key0`, the Game Boy file); no key is lost when two games
  share one ini.
* **Generated project**: where only staging changes, the generated project is
  byte-identical before and after.
* **Linux**: the same set on the Linux host with dummy SDL drivers or Xvfb;
  native Linux build is part of every phase.
* **Fingerprint tests**: the compilation-input tests are extended with the kit
  directories and scoping; a test fails if a game-role file changes during
  phases 1-5.

One or two test games per machine (including a gun game for the pointer path,
an MVS and an AES Neo Geo, a two-player and a four-player CPS-1 game, a Zapper
game, an X68000 keyboard game, a mouse game and a two-disk game, a Light Phaser
game, a palette game); outputs under `.build/`, nothing placed in Export
(`hosts.md:507-511,468-469`).

Phase 1 measurements (Windows, MSVC build, offscreen SDL): `tools/hostkit_ab.py`
builds the old and the new host of the same game against a virtual clock, a
modelled audio device, scripted keys, pads and mouse, and compares the picture
read back at every frame, every push to the audio device, the window log, the
preferences file and the state files. It is the tool of every later phase.

The options page of F2 was unreadable on Linux (GCC) in every export that builds `game_options.h` (a returned `RrOptionRows` kept pointers into the callee's frame, which MSVC hides); the struct now holds its text only, and the page is proven readable on Linux and byte-identical to the Windows capture of the same game (CPS-1, 27 October 2026); `--no-options-page` only serves to compare against builds made before the fix.

Discipline: a host refactor claims only "unchanged" — never native-code
coverage, CPU fidelity, hardware fidelity, gameplay validation or physical
latency (`hosts.md:465-467`). Every behaviour change in section 3 is its own
documented step with its own A/B measurement and never rides on a phase that
claims "unchanged" (`hosts.md:487-489,546-548`).

### Phase 2: the NES (1.6.2)

`nes_host_ui.c` (511 lines) and `nes_audio_output.inc` (150) are gone. The NES runs the same shell as the 16-bit
machines with `native/hostkit/adapters/rrhk_nes.c` (the action table, the F5 sprite-flicker option, the Zapper hook, the
runner's `cyc_sdl_main` entry) and one new shell file, `rrhk_ring.c`, the callback-ring sound output of the NES host
moved unchanged in its logic (`RRHK_AUDIO_RING`, selected by the adapter; the 16-bit machines keep the queue model).
The runner's quick-state functions (`rr_nes_state_*`, `nes_state.c`) are called as they were: the state file, its magic,
its ABI key and the datas path are untouched, so exports and quick states of 1.6.0 and 1.6.1 carry over. Staging goes
through `hostkit.stage(project, 'nes')`, called once from `nes_runtime.py` (the one converter edit; it moves the NES game
stamp once, see [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#nes-exports-of-161-in-162-host-kit-phase-2)).

Kit switches the NES needed, each one a named per-machine setting of `RrhkMachine`, not an `if` on the machine:
`audio_model` / `audio_rate` / `audio_enable` (ring output), `pointer_section` and
`pointer_max` (the `[NES.Zapper]` section and its 1..8 size range, divergence 13), `pointer_keeps_player2` (the Zapper
game still reads the second pad), `save_failed_*` (the F8 failure wording). A `capture_any_pad` setting existed in phase 2
for divergence 3; it was removed on 28 October 2026 when the rule was decided (see below).

Divergences, for this family:

| # | Status for the NES |
| --- | --- |
| 1 stick 16000 | decided (D1); the NES already used it, nothing changed |
| 2 autofire | decided (D4); the NES already used `rr_autofire` on A and B per guest frame; nothing changed |
| 3 F2 pad capture | decided 28 October 2026 (D9), applied after phase 2: the NES takes the selected player's pad only, like the 16-bit machines (it took any connected pad in phase 2); the `capture_any_pad` setting is removed |
| 4 audio open flags and period | **pending** with the unified output: the NES keeps its flags (format change allowed with retry) and its 256-sample request |
| 5 callback ring | decided (D5); the NES already had it, and the kit now owns it (`rrhk_ring.c`); the 16-bit queue model is not moved in this phase |
| 6, 7, 8, 9 Windows set, vsync, window rectangle, integer scaling | decided (D2, D3) but they needed the SMS/GG mechanism: **applied in phase 4** (see below), not in phase 2. The NES keeps its fit/integer rule, except that Pixel mode in a window smaller than 256 x 240 now fits the picture instead of cropping it (the kit's rectangle function) |
| 10 pad slots | decided 28 October 2026 (D11), applied after phase 2: Automatic (first free slot, as in phase 2) stays the default; the F2 gamepad pages gain the Gamepad row and the `device` / `name` keys. The Zapper keeps reading the second pad (`pointer_keeps_player2`) |
| 11 autofire notice | decided 28 October 2026 (D10), applied after phase 2: F6 is no longer handled by the adapter's `key_event`, so the shell's own F6 runs on the NES (same toggle, same memory reset, same `[Manettes] autofire` write) and shows the shared notice "Autofire ON" / "Autofire OFF" (the NES was silent in phase 2) |
| 12 F8/F9 deferred | decided (D6), applied: the kit services them at the top of the loop, after the events, instead of from the event path; the NES boundary is the frame boundary, so no observable change in the battery |
| 13 gun page, mapping, reticle | decided, applied: the NES uses the kit's pointer page, mapping and reticle. Visible changes on Zapper games only: the F2 page has no `>` marker (the highlight stays), the reticle is the kit's (thin cross, 2 pixels; dot sized in picture pixels), the system cursor shows over the window outside the picture, the mouse must have input focus, a setting change writes only its own key |
| 14, 15 preference layout, autofire key | decided (D7), **later** with the preferences phase: the NES still writes `[Manettes] autofire` and `[NES.Zapper]` |
| 16 title texts | decided (D8): the NES texts were already those of the kit |
| 17 latency line | decided (D8), applied: the NES ring output's closing line ends with "physical latency unmeasured" |
| 18 diagnostic tags | decided since (one tag): `[host]` kept |
| 19 ini writers | decided: the NES already used the shared ini layer |
| 20 dead renderer block | X68000 only |
| 21 help language lookup | decided: rendered help is identical in the five languages (A/B captures) |

Also differing from the old NES host, with no decision on file and no observable effect in the battery: the window title
is set once at the start (the same text), the kit's hidden-window test hooks (`RETRORECOMP_HOST_TEST_FRAMES`, ...) and
the explicit timing report (`RETRORECOMP_TIMING_REPORT`) now exist for the NES too, and the pad word is sampled while a
menu is open (autofire memory only).

Measurements (Windows, MSVC, offscreen SDL, `tools/hostkit_ab.py`, one script of 3,700 loop iterations: every key and
controller button of both players, the stick around its threshold, autofire, filters and display modes, F8/F9, reset,
every F2 page and the help in five languages, rebinding, quit/restart combinations, F5 sprites, hot-plug):

* Donkey Kong (NES, mapper 0, NTSC; no Zapper): old host against kit host, same generated game, 3,707 loop iterations.
  **Identical**: 3,707 presented pictures (hash of every one), 11,486 audio callback blocks (hash of each, 2,694,634
  samples produced, 2,671,515 played, 0 missing, 0 trimmed, both sides), both controller words at every frame, the window
  and fullscreen log, the preferences file, the quick-state file (330,024 bytes, byte equal), and 36 saved captures (help
  and every F2 page in five languages, rebinding, combinations, options, sprites). Only stderr differs, by the one
  sentence decision D8 adds ("physical latency unmeasured"), left out of the comparison.
* Duck Hunt (NES, Zapper): the same battery with the mouse outside the window (`--ignore-events C`): 3,745 pictures, all
  identical but the 41 in which the Zapper page of F2 is on screen (the missing `>` marker); audio, pads, states and
  preferences identical. A second script with the mouse moved, clicked and taken off the picture (3,910 iterations): the
  3,462 aim calls (position, trigger, off-picture flag) are identical in both runs; the pictures differ by the reticle, the
  gun page and the cursor lines, as listed above; the preferences hold the same keys and values (the old host wrote
  `shape` first, the kit writes the key it changes).
* Mega Drive (Alex Kidd in the Enchanted Castle), regression of the shared shell: the shell of 1.6.1 against this one,
  same project, 3,694 iterations: **identical** pictures, window log, state file and 35 captures.
* ROM-free: `tools/nes_audio_selftest.py` (the ring against 160 authored timelines, now compiled from `rrhk_ring.c`),
  `tools/autofire_selftest.py` and `tools/start_select_selftest.py` (the NES fixture is now the kit's input module with the
  adapter's action table), all passing; a fresh conversion of Donkey Kong with the kit builds, validates and keeps the
  same quick-state key (`RR_NES_STATE_ABI`).

Divergences 3 and 11 (28 October 2026), measured the same way (`tools/hostkit_ab.py`, Windows, MSVC, offscreen SDL, the
kit of 1.6.2 before the change against after it, same generated project): Donkey Kong (NES) and Blockout (Mega Drive).
The standard battery on the NES (3,707 iterations): the 36 captures, the state file, the preferences, the audio log and
both controller words are identical; the only differing pictures are the 144 consecutive frames of the two F6 presses
(429-572), which now carry the notice. A short script with two virtual pads (rebinding from the other player's pad, F6 in
each language, F6 with the help open, 2,373 iterations): on the NES the old host bound a press of the other player's pad
and the new one keeps "Press a control..." until the selected player's own pad is pressed (both preferences files differ
by exactly that binding); the notice reads "Autofire ON / OFF", "Fuoco automatico ON", "Dauerfeuer AUS", and so on. On the
Mega Drive both scripts are **identical** (pictures, states, preferences, logs): its guard and its notice text were
already these. Not run: the machines of the kit other than these two (same shell code), Linux.

Not covered by this battery (as for phase 1): menus driven by a pad, hot unplug, mouse clicks on option rows, F9 with no
state or a failed save, audio open failures, a NES game with PAL timing or an expansion-audio mapper, Linux.

### Phase 3: the X68000 (1.6.3)

`player_ui.inc` (383 lines) and the window, picture, sound and pad code of `reference_host.c` are gone. The X68000 runs
the shell of the other machines with `native/hostkit/adapters/rrhk_x68k.inc`, an adapter that `reference_host.c`
includes (one translation unit, like the old `player_ui.inc`: the frontend owns the libretro core, the disks and the
quick-state envelope, and a separate file would have needed a dozen of its statics exported). The kit's loop calls the
adapter's `run_frame`, which hands the pad words to the core's input callback and runs `host_frame()`, the body of the old
loop moved into a function that the headless loop calls too: the checks, reports, traces, disk events and `--state-*`
options are the same code as before (a 600-frame headless trace of the old and the new executable is byte identical).
The kit's files are compiled from the tree (`native/x68000_reference/CMakeLists.txt` lists the shell), not staged: the
X68000 export is built from the repository, so `hostkit.stage` is not used and `retrorecomp.hostkit` is not an X68000
input.

What the X68000 keeps as its own, behind hooks of `RrhkMachine` (HOST_KIT.md section 5): the guest keyboard and its
Ctrl+Alt chords (`event`, `keyboard_pad`), the function keys that the options hand to the guest (`machine_fkeys`), the
captured mouse and the mouse-game profile (`event`, `action_held`), the floppy drives (Ctrl+Alt+Page Up/Down/Backspace,
disk events, automatic changes: unchanged in `host_frame`), the fast-loading key (`fast_forward`), the variable picture
size read from the core and its 4:3 placement (`game_rect`), its rows of the F1 page (`help_rows`: its chords, F5 and F11),
the window size of `player.cfg`, and the F11 pause, which became a kit state (`paused`: the machine does not run, the
picture stays, "Paused" is drawn, Esc still quits).

Settings the kit gained for this family (each one a named per-machine field, none an `if` on the machine):
`video_section`, `autofire_section` and `indexed_bindings` (the preferences keep the layout of the first host, divergences
14 and 15 being "later": `[X68000] filter`, `display_mode`, `autofire`, `guest_keyboard` (until 1.6.8; since 1.6.9 the keyboard's
owner is kept per game in `player.cfg` and chosen from an F2 row, [UPGRADES.md](UPGRADES.md)), `p<player>_key<n>`,
`p<player>_pad<n>`, `[X68000.Options] fkeys_machine`), `bindings_clearable` (Delete clears a binding: the old page had
it; the other machines are not given it by this phase; since 1.7.6 every machine clears, [D28](#d28), and the field is gone), `audio_rate` for the queue model (44,100 Hz stereo), `audio_chunked`
(more than one buffer of sound per frame), `machine_fkeys`, and the hooks `event`, `keyboard_pad`, `action_held`,
`fast_forward`, `game_rect`, `help_rows`.

Divergences, for this family:

| # | Status for the X68000 |
| --- | --- |
| 1 stick 16000 | decided (D1), applied: it was 12000 (the stick of the pointer emulation of a mouse game included) |
| 2 autofire | decided (D4) and settled for this machine on 28 October 2026 ("same rules on every machine", maintainer; open question 5): `rr_autofire` per button on both game buttons (they are FACE actions; the old pulse touched Button A only), each new press starts on, guest frames; the key bound to a button is that button (the key the guest reads is released with it), a mouse button of a mouse game is Button A / Button B (it is held into the same autofire state); the unconditional parity pulse, the global clears and the separate mouse pulse are gone; Ctrl+Alt+F is the same toggle as F6 |
| 3 F2 pad capture | decided (D9), applied: it took any connected pad |
| 4 audio open flags and period | **pending**: opened as before (44,100 Hz, stereo, 512 samples, no format change); the start reserve is the kit's queue model's (one frame plus one period plus the adaptive cushion; the old host added 10 ms and counted the frame at 55 Hz): 5,740 bytes queued when the device starts instead of 8,608 on the Columns script |
| 5 callback ring | decided (D5) but not applied to any 16-bit machine either: the X68000 shares the kit's queue output (audio filter, cushion, wait for room) |
| 6, 8 Windows set, window rectangle | decided (D3), **applied in phase 4** (the SMS/GG mechanism); the X68000 also keeps the width and height it keeps in `player.cfg` across runs |
| 7 vsync | decided, applied by the kit's renderer: not requested on Windows (it was always requested), POSIX hint kept. Not measured on a real display: the A/B runs use a virtual clock |
| 9 integer scaling | decided (D2), **applied in phase 4**: the placement is still the X68000's own (aspect-correct fit in Fit mode); the window and Pixel mode are the largest whole multiple of the picture's pixel grid (the window was the aspect-correct fit in phase 3, where the four display modes were measured identical) |
| 10 pad slots | decided (D11), applied: Automatic by default, a Gamepad row on each player's gamepad page, `device` and `name` in `[X68000.Gamepad.PlayerN]`; the old host dealt pads in plug order with no choice |
| 11 autofire notice | decided (D10), applied: "Autofire ON" / "Autofire OFF" for F6 and Ctrl+Alt+F; "Rapid fire" retires |
| 12 F8/F9 deferred | decided (D6), applied: the kit saves and loads at the top of the loop, before the next guest frame; the old host did it after the frame that read the key. A state is therefore taken one guest frame earlier (measured: the machine repeats frame 101 after a load that followed a save at 101, where the old host repeated 102). Its messages are the kit's ("Quick state saved" ...) |
| 13 gun page | not applicable (the mouse is the computer's, captured with Ctrl+Alt+M or a click) |
| 14, 15 preference layout, autofire key | decided (D7), **later** with the preferences phase: the X68000 keeps its layout and `[X68000] autofire` (see above); the files of the old and the new host are identical on the Columns script |
| 16 title texts | decided (D8), applied: "Native code" or "Interpreter fallback" after the title, counted from the CPU's own interpreter counters; the states "Starting" and "Native code + Interpreter fallback" are gone, and the reference prototype (no native CPU) always says "Interpreter fallback" |
| 17 latency line | the kit prints its closing line only when the audio reserve was raised; the old host printed it always. Tag `[host]` instead of `[player]`; the tag decision (18) came later: `[host]` |
| 18 diagnostic tags | decided since (one tag): `[host]` through the kit |
| 19 ini writers | decided: the shared ini layer, as before |
| 20 dead renderer block | removed (zero behaviour change: it was unreachable) |
| 21 help language lookup | decided: the kit's lines come from the catalogue; the X68000's own lines had no translation before and have none now (English in every language) |

Also differing from the old X68000 host, with no decision on file: opposite directions cancel (the kit's pad word, on
every machine), F2 has five pages (a keyboard and a gamepad page per player, then the options) instead of three, F3 shows
the name of the filter for 1.8 s and F4 shows nothing (the old host showed the display mode for 3.5 s and nothing for F3),
every notice is the kit's status line (1.8 s) instead of the old box (3.5 s), the options page, help page, pause word and
binding pages are the kit's drawing, and the picture is converted into a fixed 800 x 600 buffer that the kit uploads whole.

Measurements (Windows, MSVC, offscreen SDL, virtual clock and modelled audio device, `tools/hostkit_ab.py build-x68`:
the same kept build of Columns (Gyagon), Sharp X68000, 2 MiB, compiled once from the tree of the tag `v1.6.2` and once from
this tree, both against the harness; the second script is shifted by one iteration because the old host presents nothing
for its first frame):

* Script `play` (every key of both players, every button, the sticks around and beyond the dead zone, two buttons at once,
  a few thousand iterations of play, the four filters and four display modes with a picture each after the notices are
  gone; 3,280 frames): the per-frame trace (video, sound and RAM hashes, 18 CPU registers, the hardware counters) is
  **identical**; the 506 answers the core received are **identical**; the stream sent to the audio device is **identical**
  (10,336,324 bytes, one hash); the preferences file is **identical**; of the 3,280 pictures 2,099 are identical and 1,181
  differ in eight runs that are exactly the notice windows after each F3 (the kit's notice) and F4 (the old notice).
* Script `keyboard` (Ctrl+Alt+K, keys, F2, F5, F8-F10, Escape and Tab to the guest, back to game mode): all 68 answers
  identical; the trace identical until the F8 and F9 of the game mode, which act one frame apart (divergence 12).
* Script `mouse` (click to capture, motion with and without buttons, Ctrl+Alt+M release and capture again): trace and the 16
  mouse answers identical; the relative mode is set at the same iterations (the kit applies it at the start of the next one).
* Script `autofire` (F6, held keys and buttons, the bound key, both players, Ctrl+Alt+F): the pulses differ from the old
  host exactly as decided (a new press starts on; Button B pulses; the old host pulsed Button A by the parity of the frame).
* Script `states` (F9 with nothing saved, F8, F9 without input): a load returns the machine to the saved frame in both
  hosts; the state of the kit host is one frame earlier (divergence 12). The quick-state key of the X68000 hashes
  `reference_host.c`, so it moves (see [UPGRADES_HISTORY_OLDER.md](UPGRADES_HISTORY_OLDER.md#x68000-exports-in-163-host-kit-phase-3)); a state written by
  the old host is refused, as between any two releases of the X68000.
* Pad slots on the kit host (`tools/hostkit_ab.py pads` scenarios `one`, `two`, `twin`, `twin-unplug`, `next-missing`,
  `replug`, `persist`, `capture`): all probes on the right player; the F2 binding of a player without a pad says "No
  gamepad for player N"; the preferences hold `device` and `name` and a second run on them keeps the pinned pad.
* Mega Drive (Blockout), regression of the shared shell: the shell of 1.6.2 against this one, same project, the standard
  battery of 3,694 iterations: **identical** pictures, window log, state file and 35 captures.
* The headless harness of the converter is unchanged: a 600-frame headless run of the old and the new executable gives the
  same trace file, and a fresh conversion of the same game with this tree builds, runs and passes the converter's own
  comparison of the export with a fresh reference.
* ROM-free: `tests/test_x68000_controls.py` rebuilt on the kit (60 checks of the input callbacks with virtual controllers,
  40 of the computer's events and menus on a real software renderer, 7 of a fresh process).

Not rerun for this phase: the other machines of the kit than the Mega Drive (same shell code; the NES ring output and the
Zapper page are untouched), and the NES in particular. Not covered, as for the other phases: a mouse game (the mouse profile is the same code; Columns does not read the mouse), a
two-disk game, fast loading held during a real load, audio open failures, Linux (the same sources, not built there in this
phase), and a timing measurement on a real display (vsync and the audio start reserve changed).

### Phase 4: the Master System and the Game Gear (1.6.3)

`native/host.c` (759 lines), `controls.c` (422) and `ui.c` (215) are gone. The two consoles run the shell of the others with
`native/hostkit/adapters/rrhk_sms.c`, one adapter for both (the Game Gear is the `RETRO_GAME_GEAR` build: one player, a Pause/Menu
row and a cartridge Start row). Their guest owns the loop: the recompiled Z80 code calls `host_present` once per frame, so the
kit gained a *driven* mode (`RrhkMachine.driven`, `rrhk_open`, `rrhk_frame_done`, `rrhk_stop`, `rrhk_close`). `rrhk_main` and the
guest-driven entry share the same two halves of an iteration (`begin_frame`: events, quit and restart, state requests, pads;
`end_frame`: sound, picture, title, menus, notices, pacing); a menu is a loop inside `rrhk_frame_done`, the guest does not run
meanwhile, and a reset unwinds the generated call stack as before (`reset` sets the launcher's request and calls `rrhk_stop`;
the launcher starts the runtime again and the window is made again at its remembered position and size).

What stays the adapter's own: the action table and the French preference keys it still reads (`settings_loaded`), the guest's
mid-frame refresh of the pads (`host_refresh_input`, at most once a millisecond, now through `rrhk_pad_word` and
`rrhk_pointer_poll`), the Light Phaser (mouse to picture with the crop, the P2 trigger alias, the trigger held while a menu closed does not
shoot), the sprite-flicker option (F5, Master System only; the Game Gear keeps its "Config unavailable"), the Pause menu text, the
crop of the picture (the Game Gear window inside the 256 x 192 frame, the Master System left column the VDP blanks) and its placement rule,
the quick-state requests (`smsrecomp_request_state`, serviced by the guest at a banked-instruction boundary, reported by its callback;
since 1.20.0 `smsrecomp_state_file_now`, at once, D60),
and the sound: `native/audio_output.inc` (the stereo callback ring with its FIR source conversion) is included by the adapter
unchanged. D5 holds for it (a callback ring), but the kit's own mono ring (`rrhk_ring.c`, the NES) and this stereo one are still
two implementations; merging them is a later step with its own measurement.

New per-machine fields and hooks of `RrhkMachine` (all optional, none an `if` on the machine): `driven`, `host_pause` (a row that
is the host's own, no pad bit), `pause_page` (the body of the Pause menu, `RRHK_MENU_PAUSE`), `minimum_window`, `state_deferred`
(with `rrhk_state_done`; both gone in 1.20.0, D60: `no_states` says a build keeps none), `legacy_ini` (the former preferences file, read while `Retro-Recomp.ini` does not exist and copied to it
before the first write, as the Master System host did), `window_icon`, and `RRHK_POINTER_PHASER` (the Light Phaser page; the
`[MasterSystem.Pointer]` keys). Shell behaviour added for everyone, from the SMS/GG host: a menu opened from the Pause menu returns to it
(`parent_menu`), `rrhk_write_ready` (the one place a preference write starts), the window rectangle and the hint set (below).

Divergences, for this family:

| # | Status for the Master System and the Game Gear |
| --- | --- |
| 1 stick 16000 | decided (D1), applied: it was 12000 |
| 2 autofire | decided (D4): the same `rr_autofire` rule per button on the two face buttons; opposite directions now cancel in the pad word (they were both sent to the guest) |
| 3 F2 pad capture | decided (D9), applied to the Quit and Restart combinations (the button bindings already took the selected player's pad only) |
| 4 audio open flags and period | **pending**: the stereo ring opens as before (48,000 Hz, 256 samples, format and frequency change allowed) |
| 5 callback ring | decided (D5): it was one; see above for the two implementations |
| 6, 7, 8 Windows set, vsync, window rectangle | decided (D3), **applied to every kit machine** in this phase: the hints of the Master System host (render scale, XInput, per-monitor DPI — on a Windows display scaled above 100 % a kit window is no longer enlarged by Windows, so it opens physically smaller than in 1.6.2 at the same integer scale, a visible change on every kit machine, Direct3D 11 and the joystick thread on Windows, the vsync hint elsewhere) before `SDL_Init`, the renderer line on stderr, the window position and size kept when going fullscreen and back and across a restart of the guest. F4 from Pixel to Fit no longer calls `SDL_SetWindowFullscreen` (it was a no-op). Not persisted across runs (open question 7). Not measured on a real display |
| 9 integer scaling | decided (D2), **applied to every kit machine** in this phase: whole pixels, centred, in the window and in Pixel mode; only Fit stretches (since [D63](#d63) the window is sized to a whole multiple of the picture, so it fills it) (to the largest size that keeps the aspect). The Master System and the Game Gear already did it (their own `game_rect` keeps its scale from the full picture when a game blanks the left column). The X68000's own placement follows the rule in the window too. **Opening size:** so that a game does not open smaller with borders (the Mega Drive engine reports 256 until its first frame, most games are 320 wide: 768 x 672 would show them at 2x), the window opens at the largest integer multiple of the machine's native picture that fits comfortably in the display's usable area (`opening_size` in `rrhk_main.c`; a machine states its usual picture with `open_width`/`open_height`, the Mega Drive 320 x 240; one whose size is already an exact multiple of the picture it reports keeps it, as every other machine, the Master System and the Game Gear do). A remembered window rectangle wins, and resizing keeps the whole-pixel rule |
| 10 pad slots | decided (D11), applied: Automatic by default and a Gamepad row per player; the first-player preference (`[Manettes] premier_joueur`) is ignored and the C swap is gone |
| 11 autofire notice | decided (D10), applied: "Autofire ON" / "Autofire OFF" from the catalogue; the "Tir auto" toast retires |
| 12 F8/F9 deferred | decided (D6): the Master System already asked the guest for a state at a safe boundary; the kit now owns the request and its notices (they say "Quick state saved / loaded", and one message for a state that cannot be loaded) |
| 13 gun page, mapping, reticle | decided, applied: the kit's pointer page (title "Light Phaser", `[MasterSystem.Pointer]`: `shape` 0/1, `size` 1..5, `color` 0..2), mapping and reticle (thin cross, dot in picture pixels); the Phaser games are not in the A/B battery (no gun game was run) |
| 14, 15 preference layout, autofire key | decided (D7), applied for these two consoles: `[MasterSystem.Keyboard.PlayerN]` and `.Gamepad.PlayerN` (numeric values, English action names `Up`, `Down`, `Left`, `Right`, `Button1`, `Button2`, `Pause`, and `Start` on the Game Gear), `[<Console>.Video]` (`filter`, `display_mode`, `reduce_sprite_flicker`), `[Manettes] autofire` as before. The French keys (`[Clavier]`, `[ClavierJ2]`, `[Manette]`, `[ManetteJ2]` and their Game Gear sections, `[Video] filtre`, `[LightPhaser]`, the 0.8 layout of player 2 ignored) are read where the new key is absent, never deleted; a change writes the new key only. A file written by 1.6.2 therefore keeps its meaning, and one written by 1.6.3 is not read by a 1.6.2 export for the bindings changed since |
| 16 title texts | decided (D8), applied: "Native code" or "Interpreter fallback" counted from the guest's interpreter cycles (once it ran, for the rest of the session); "Fallback interpreter ACTIVE", "Native code \| fallback used earlier" and "Reference interpreter" are gone (the reference interpreter reports as a fallback). The window is first titled "<game> \| Native code" instead of the bare title |
| 17 latency line | decided (D8): the renderer line and the audio line end with "physical latency unmeasured" |
| 18 diagnostic tags | decided since (one tag): `[host]` kept; the `[host] player N controller` line is gone |
| 19 ini writers | decided: the shared ini layer, as before; `controls_load` on every F2 is gone (the kit reads once) |
| 21 help language lookup | decided: the catalogue; the inline `TR(en,fr)` pairs are the kit's `rrhk_tr` |

Also differing from the old host, with no decision on file (the A/B pictures below show each of them): F2 pages are the kit's drawing
("Name: value" rows with the SDL key names, "Player 1" heading on the Game Gear too, no "D: defaults" row, Enter binds any action and
a key can serve two actions); the help page has no "F1 / Esc: close" footer; the F4 notices ("Windowed", "Fullscreen - integer scale") and
the F7 notice wording are the kit's; every notice is the kit's status line (the start hint keeps its 2.4 s); the Pause menu opens with
the key or button bound to Start/Menu of any player (Enter always paused the Master System before: only the bound key does now);
the mouse no longer selects rows of the F2 pages (the kit has no such click: not carried); gamepads are read while the window has no
focus (the old host read nothing then); a Game Gear help line and the pause page still list F5 although the option does not exist on that console.

Measurements (Windows, MSVC, offscreen SDL, `tools/hostkit_ab.py build-sms`, virtual clock and modelled audio device; both sides
compiled from the same kept conversion, the host sources of the tree before this phase (`git archive`, `host.c`, `controls.c`, `ui.c`) against this tree;
the former host built with one harness patch: it handled one event per pass of its menu loop and drew between them, the harness
drains the pending events there so that the iteration numbers of the two sides agree):

* Master System, Bank Panic (Europe) (PAL, one 32 KiB bank), script `play` (every key and button of both players, the sticks at and around the two thresholds,
  opposite directions, 60 timed keys, the four filters and four display modes; 3,614 iterations): **identical**: 2,534 of the
  3,614 pictures and the 9 captures taken after the notices; every audio callback block and the device calls (13,634 lines); the title and
  window log. **Different, as decided**: the 1,080 pictures of nine 120-frame runs that show a notice (the start hint and the eight notices
  of F3 and F4: the kit draws them as its status line, the old host as a box); the 218 pad-byte lines against 194 (the sticks at +-15,999 and +-12,001 are no longer
  directions, left and right held together send neither); the first title line (the old host set it on the first picture); stderr.
* `autofire` (F6, held buttons, both players, 740 iterations): pad bytes (122 lines), audio and every picture outside the notices identical.
* `states` (F9 with nothing saved, F8, F9, F8; 904 iterations): the pad bytes and audio identical, the state file **byte for byte equal**; a state
  written by one host loads in the other (checked both ways: the quick-state format, path and ROM binding are untouched).
* `ui` (help, every F2 page and the Pause menu in five languages, rebinding, the sprite option, Shift+F1): read by eye (see the differences
  above); Shift+F1 restarts the guest, the window comes back and the start hint shows again in both; the preference files differ as listed
  (`[Clavier] bas=J` against `[MasterSystem.Keyboard.Player1] Down=13`).
* Game Gear, Pac-Attack (USA, Europe) (NTSC, 3,496 iterations): the same results: pictures identical outside nine 144-frame notice runs,
  audio identical but two silent callback blocks one iteration apart, state file equal, autofire pad bytes identical.
* Pad slots (`tools/hostkit_ab.py pads` on the kit build, Master System): `one`, `two`, `twin`, `twin-unplug`, `next-missing`, `replug`, `persist`
  all correct (every probe on the right player), `capture` says "No gamepad for player N", `combo` ignores player 2's pad and writes `quit_pad`
  from player 1's. Game Gear (one player): `one` is right for player 1 and nothing reaches a second player, as it should.
* Mega Drive (Blockout), regression of the shared shell: the shell of before this phase against this one with the placement rule of D2 held back
  (same project, 3,694 iterations): **identical** pictures, 35 captures, state file, preferences, pad words; only two `SetWindowFullscreen` calls
  of the log (Pixel to Fit, a no-op) and the renderer line of stderr differ. With D2 and the opening size of row 9 (the harness states a 1920 x 1040 usable
  display area, `RRAB_DISPLAY`), the window opens at 960 x 720 instead of 768 x 672 and the 320-wide picture is shown at 3x (the logo of the title
  measures 235 game pixels in both: 564 screen pixels at 2.4x before, 705 at 3x now, never smaller); the 2,916 pictures presented in the window differ
  by that and by nothing else (the 778 presented in fullscreen, where the placement is the same, are identical, as are the pad words, the audio,
  the state file and the preferences).
* ROM-free: `tools/autofire_selftest.py` and `tools/start_select_selftest.py` (the Master System and Game Gear fixtures are now the kit's
  input module with the adapter's own table), `tools/lazy_data_selftest.py` (read-only startup, the former `SMSRecomp.ini` read in place and
  copied only on the first write), `tools/presentation_selftest.py`, `tools/host_selftest.py` (the kit's adapter driven with synthetic events through
  the generated game: the former French keys, the Pause menu, menus from it, Shift+F1, Esc, a pause leaves the guest untouched, the placement
  rule), `tools/game_options_selftest.py`, `language`, `display_settings`, `audio`, `lightphaser`, `nes_audio`: all passing. `tools/icon_selftest.py`
  needs a converted Alex Kidd (not available here).

Not covered: a Light Phaser game (the page, the reticle and the P2 trigger alias are the kit's and the adapter's code, unrun), a PAL Game Gear, menus driven by a
pad, hot unplug during a menu, audio open failures, a real display (vsync, window position), a Master System game that blanks the left column
in the A/B pictures (the placement is checked by arithmetic only), Linux (the same sources; the adapter defines `rr_resource` for the kit's icon routine
there, and nothing was built on Linux in this phase).

### Phase 5: the Game Boy (1.6.3)

`gb_menu.inc` (345 lines), `gb_audio_output.inc` (73), `gb_input_refresh.inc` (45) and `gameboy_timing.py` are gone, and the
patched `platform_sdl.cpp` of the pinned runtime (4,209 lines upstream, with some eighty text patches on top of it in 1.6.2) is now about 1,100 lines: its
window, ImGui settings panel, bindings, controller handling, preferences file, sound device and pacing are cut out
(`gameboy_host.kit_platform`: named cuts, each failing if the pinned file moved) and the Game Boy runs the shell of the other machines
with `native/hostkit/adapters/rrhk_gb.inc`, which the patched platform file includes (one translation unit, like the X68000: the adapter
sees the runtime's statics and types). What stays upstream's, and is not the player's business: the input scripts and their recording,
the screenshots of selected frames, the battery, clock and state files (atomic writes, injected faults), the display palette of a
frame and the benchmark/headless mode; `gb_platform_*` of `platform_sdl.h` is unchanged for the generated main, which keeps its loop.

The loop is driven like the Master System's: the generated main calls `gb_platform_poll_events` once per slice (what it does is the
scripted input and a live sample of the pads), `gb_platform_render_frame` (or the partial-slice presents) to hand the picture over,
and `gb_platform_vsync(cycles)` at the end of each frame or paced slice: that is the kit's `rrhk_frame_done()`, with the machine's
`frame_seconds` set to the cycles just run (`cycles / 4,194,304`, as upstream paced them). It presents the picture with the chosen
filter, plays the sound of the frame, reads the events, runs a menu as a loop of its own (the guest does not run meanwhile), services
F8/F9 and the restart combinations at the frame boundary and waits for the deadline. A quit asked there ends the loop at the next
slice (`gb_platform_poll_events` and `gb_platform_wait_while_menu` say so). A cartridge's JOYP read asks the host for fresh input, at
most once a millisecond, as before (`refresh_input`, the guest side is unchanged).

New per-machine fields of `RrhkMachine`: `audio_channels` (the ring takes interleaved stereo; the NES stays mono), `audio_margin_ms`
(the start margin of the ring: 10 ms for the Game Boy as before, 30 ms for the NES) and `even_scale2x` (Scale2x shows the picture at an even whole
multiple from 2x up, the rule the Master System, Game Gear and Game Boy had; the Master System and Game Gear keep their own
`game_rect`). `rrhk_ring.c` is the Game Boy's callback ring too (its own `gb_audio_output.inc` is gone); a driven machine that does not
open its own sound device now starts SDL's audio subsystem. `rrhk_input.c` reads the language and the autofire from the machine's
former preferences when the kit's keys are absent (`settings_loaded` sets the values they start from).

What stays the adapter's own: the action table (up, down, left, right, A, B, Start, Select, and the host's own Pause/Menu row, key P and
the Guide button, as the Game Boy had them), the F5 palette (monochrome or classic green; a Game Boy Color game keeps its own colours),
the Pause menu text, the pad word to the JOYP registers and the joypad interrupt, the former preferences, the state functions (slot 1 of
the runtime's own state file, between two frames) and the sound of the APU (44.1 kHz stereo).

Divergences, for this family:

| # | Status for the Game Boy |
| --- | --- |
| 1 stick 16000 | decided (D1): the upstream threshold was already 16000; the stick is now the kit's (left stick as the direction pad), not a per-axis binding |
| 2 autofire | decided (D4): the Game Boy already used `rr_autofire` on A and B by guest frame (cycles / 70,224); the kit's rule is the same (the register sequences of a script with F6, held keys and buttons are identical). **Opposite directions now cancel in the pad word** (they were both sent to the cartridge) |
| 3 F2 pad capture | decided (D9), applied: the Game Boy took any connected pad; it takes the selected player's pad only, in the bindings and in the quit and restart combinations |
| 4 audio open flags and period | **pending**: the ring opens as before (44,100 Hz, 256 samples, format and sample-count change allowed, 10 ms margin); the NES keeps its 30 ms |
| 5 callback ring | decided (D5): it was one, its own; it is now the kit's ring (`rrhk_ring.c`, extended to stereo). Differences: 8,192 frames instead of 16,384, the backlog trimmed at the kit's limit, no volume, mute or output-device choice in this phase (D12 gives them back to every machine), no audio statistics. The Master System and Game Gear stereo ring is the one duplicate left |
| 6, 7, 8 Windows set, vsync, window rectangle | decided (D3): the Game Boy already had the Direct3D 11 hint and the joystick thread; the vsync hint, the renderer line and the window position and size kept across fullscreen toggles are new for it |
| 9 integer scaling | decided (D2): the window opens at 5x (800 x 720), an exact multiple, as before; whole pixels, centred, Fit stretches; **below 1x the picture now fits the window instead of being cropped to 1x**; Scale2x keeps its even rule (`even_scale2x`) |
| 10 pad slots | decided (D11), applied: the Game Boy opened the first controller it found; Automatic by default and a Gamepad row (`[GameBoy.Gamepad.Player1] device`, `name`); one player |
| 11 autofire notice | decided (D10), applied: "Autofire ON" / "Autofire OFF" instead of the status line |
| 12 F8/F9 deferred | decided (D6), applied: the Game Boy saved and loaded from the event path after a slice, which could be in the middle of a frame; it now acts after a completed frame (`state_ready` is the frame boundary). The state file, its path (`datas/games/<game>/<game>.state1`) and its format are the runtime's, unchanged: it is **not byte-identical** to the file the former host wrote at the same iteration (7 of 220,784 bytes differ: the frame-done flag and the cycle counter of the frame), and each host loads the other's |
| 13 gun page | not applicable |
| 14, 15 preference layout, autofire key | decided (D7), applied: `[GameBoy.Keyboard.Player1]`, `[GameBoy.Gamepad.Player1]` (numeric values, English action names `Up`, `Down`, `Left`, `Right`, `A`, `B`, `Start`, `Select`, `Pause`), `[GameBoy.Video] filter`, `display_mode` and `palette` (0 classic green, 1 monochrome), `[Manettes] autofire`, `[Interface] language`. The flat `datas/Retro-Recomp-GameBoy.ini` of 1.6.2 and before (`video.*`, `ui.language`, `input.autofire`, `keyboard.<action>.0`, `controller.<action>.0`) is read where the kit's key is absent, never written and never deleted; the second binding of an action, the axis bindings and the `audio.*` and `savestate.slot` keys are not read |
| 16 title texts | decided (D8), applied: the window is first titled "<game> \| Native code" and says "Interpreter fallback" as soon as the guest uses it (the former host looked every 60 frames) |
| 17 latency line | decided (D8), applied: the renderer line and the ring's closing line end with "physical latency unmeasured" (the Game Boy printed none) |
| 18 diagnostic tags | decided since (one tag): the `[SDL]` lines of the former platform layer are gone, `[host]` is the kit's; the `[AUTO]` and `[SDL]` lines of the retained persistence and screenshot code are upstream's and unchanged |
| 19 ini writers | decided: the shared ini layer (the former flat writer is gone) |
| 21 help language lookup | decided: the catalogue; the F2, help and pause pages are the kit's drawing |

**Retired, by "same rules on every machine"** (the upstream shell had them behind default keys that no page or document listed, and no other
machine has them): the fast-forward key (Tab, the right trigger) and the maximum-speed toggle (backquote, the left trigger), the mute key
(M) with the volume and the output-device choice of the upstream settings panel, the slots of the upstream state keys (F8/F9 use slot 1
only, as the Game Boy already did), the second keyboard and gamepad binding of each action (the right and left shoulders were also A
and B) and the ImGui overlay and panel. The fast-forward, maximum-speed, mute, volume and output-device features **came back the same day as kit features of every machine (D12)**: see D12 in section 3. The second binding of each action stays retired.
ImGui is still compiled into the runtime library of the project, where nothing calls it any more; its notice stays in the game's legal text.

Measurements (Windows, llvm-mingw, offscreen SDL, virtual clock and modelled audio device, `tools/hostkit_ab.py build-gb`): the project of
a conversion made with the tree before this phase (host of 1.6.2) against the same project with the host of this tree (and, for the
second game, against a conversion made with this tree). The harness logs the joypad registers the cartridge is handed at the start of
every slice (`G` lines).

* Kirby's Block Ball (USA, Europe) (MBC1, battery), script `play` (every key and button, the sticks around the threshold, 60 timed keys,
  the four filters and four display modes with a picture each after the notices are gone; 3,386 iterations): the **joypad registers are
  identical** (166 changes), and so are the 9 pictures taken after the notices, the battery file and the fallback record. Of the 3,386
  pictures 2,138 are identical and 1,248 differ in eight runs of 156 pictures: the notice after each F3 and F4 (the kit's status line, the old
  host's box). **Intended differences in this run**: the left and right shoulders no longer press B and A (the script leaves them out, because
  the game would diverge), opposite directions (script `opposite`: `f0` against `ff`), the first title line, the preferences file
  (`[GameBoy.Video] filter=0 display_mode=1` in `Retro-Recomp.ini` against the flat file), the delays of the pacing (`D` lines).
* Sound of the same run: the **non-silent stereo samples are identical, in order, over the whole run** (1,733,700 frames compared; the old
  host handed 216 more at the end) and each side has one recovery of the start reserve (515 silent samples) at a different moment: the
  model's two clocks beat differently with the kit's whole-frame submission, which is not a measurement of a real device. The ring of the
  kit raised its reserve twice (+5 ms) on this run.
* `autofire` (F6, held keys and buttons; 578 iterations): the register sequences are **identical** (72 changes); the pictures differ by the
  two notices only. `states` (F9 with nothing saved, F8, F9, F8; 794 iterations): the pictures after a load and after nothing are identical,
  the state file differs in 7 bytes as said above, and the states cross over (script `load`: a state of either host loaded by either host
  shows the same continuation, except one picture 190 frames after the load of the new host's state by the old one, an animation phase).
* Super Mario Land (MBC1, a conversion with this tree against the former host): the same results (3,385 iterations, registers identical,
  1,248 pictures in the eight notice runs, 2,385,450 non-silent frames identical, one reserve recovery on each side).
* Preferences: a file of 1.6.2 (`video.filter=3`, `display_mode=2`, `palette=green`, `ui.language=fr`, `input.autofire=1`, `keyboard.a.0=key:4`)
  gives scanlines, fit, classic green, French, autofire on and A on the A key; reading writes nothing; once `Retro-Recomp.ini` holds the
  keys they win (`tools/gameboy_display_selftest.py`).
* Pad slots (`tools/hostkit_ab.py pads`, one player: `one`, `capture`, `combo`, and the Game Boy's `gb-replug` and `gb-persist`): every
  probe on the right player (or on nobody: a pad that is not the player's drives nothing), a pinned pad that is unplugged leaves the
  player without a pad and gets it back on hot-plug, a second run on the preferences keeps the pinned pad, the F2 binding says "No gamepad
  for player 1", the quit combination is captured from player 1's pad only.
* Mega Drive (Blockout) and Master System (Bank Panic), regression of the shared shell: the kit of `main` against this one, the full
  battery of 3,694 iterations (Mega Drive) and the scripts `play`, `autofire`, `states` (3,614, 740, 904 iterations, Master System):
  **identical** (pictures, window log, states, preferences, pad words).
* ROM-free: `tools/gameboy_latency_selftest.py` (the adapter against authored pads, clock, scripts, menu and APU samples),
  `tools/gameboy_display_selftest.py` (settings and files), `tools/nes_audio_selftest.py` (the ring, now with a stereo case),
  `tools/autofire_selftest.py` and `tools/start_select_selftest.py` (the Game Boy is now one of the kit machines there; the second needs
  `RETRO_RECOMP_TOOLCHAIN=msvc`, the llvm-mingw linker not finding the Visual Studio SDL), `tools/gameboy_boundary_selftest.py`,
  `gameboy_hardware_selftest.py` and `gameboy_ram_selftest.py`, all passing; two real conversions (Kirby's Block Ball, Super Mario Land)
  with the tree validate their exports as before. The adapter also builds with the Visual Studio toolchain (`tools/gameboy_latency_selftest.py` under
  `RETRO_RECOMP_TOOLCHAIN=msvc`: it caught a `std::min` that the Windows `min` macro breaks).

Not covered, as for the other phases: a Game Boy Color game (the palette option is hidden for one), a game with an RTC or a rumble
cartridge, menus driven by a pad, hot unplug during a menu, audio open failures, a real display (vsync, window position) and a real
sound device (the reserve and start timing are measured on a virtual clock only), Linux (the same sources, not built there in this phase).

### Sound and speed controls: A/B (1.6.3, decision D12)

Measured on 29 October 2026 (Windows, llvm-mingw, offscreen SDL, `tools/hostkit_ab.py` with its virtual clock and modelled audio
device, which hashes every block the device callback is handed; ROMs read in place and never copied outside the kept builds, which were
deleted). Each game was converted with the tree of `main` (27434da) and with this tree (`tools/ab_conversion.py`, quick scan), and the
two harness executables were built from the same kept project. The two conversions differ only in the host files, the host stamp and the
size of the executable (the Game Boy and Master System traces, reports and generated sources are identical, so no game stamp moves).
For the Mega Drive the engine's own audio callback is built against the harness too (`--also native/audio.c`).

* **With the new keys untouched, nothing changes.** Mega Drive Blockout, the whole battery (3,694 iterations: both players' keys, pads, the
  filters and display modes, every language, every F2 page, states, preferences): the window log, **all 5,477 callback blocks of the
  engine's sound, the pad words, the state file and the preferences are identical**; 3,639 of the 3,694 pictures are identical and the 55
  that differ are the five help pages and the five options pages (ten intervals, one per language), which are meant to differ. Master
  System Bank Panic (scripts `play`, `autofire`, `states`: 3,614, 740 and 904 iterations) and Game Boy Kirby's Block Ball (3,386, 579 and
  794 iterations): **identical** in pictures, pad bytes and joypad registers, callback blocks, states and preferences (the Game Boy `states`
  run differs in one line of stderr, the run folder's name); the `ui` scripts differ only in the help, Pause-help and options pictures.
* **Fast-forward** (Mega Drive, Master System, Game Boy; the same scripts on the three): Tab held for 200 iterations slept 1,010 ms of
  virtual time instead of 3,000 (Mega Drive and Game Boy; 1,412 against 3,800 on the Master System, whose frame is 16.67 ms), the
  maximum speed 213 ms for 100 iterations against 1,500 (316 against 1,900); the harness sleeps whole milliseconds, so the ratios (2.7 to 3.0
  and 6.0 to 7.0) are not the ideal 2.5 and 5. The **right trigger** and **left trigger** of a virtual pad do the same. Every callback block
  inside the windows is silent (the few at the edges are the tail of the ring emptied at the change). **Identical guest state after the same
  guest frame count**: a quick state taken at iteration 780 (Mega Drive) or 1,060 (Master System, Game Boy) after Tab held, mute toggled
  twice and the maximum speed toggled on and off is byte for byte the state of the plain run (206,953, 450,897 and 220,784 bytes), and the
  pictures of the iterations that show no notice are identical.
* **Mute**: the run with M pressed twice has, in the callback blocks, one stretch of zeros (Mega Drive 159,744 samples, Master System
  193,536, Game Boy 147,968) and **every other sample equal to the plain run's**: the machine's sound state (the ring, the bridge) was not
  touched. **Volume** 50% (preferences seeded with `audio_volume=50`): every sample of 1.28 million (Mega Drive), 2.1 million (Master
  System) and 1.6 million (Game Boy) equals the plain run's sample times 50%, rounded toward zero; the pictures are identical.
* ROM-free: `tools/game_options_selftest.py` (volume, mute, hold, F32, persistence, the rows and the device cycle, in C and C++),
  `nes_audio_selftest.py`, `autofire_selftest.py`, `start_select_selftest.py` (msvc), `gameboy_latency_selftest.py` and
  `gameboy_display_selftest.py` (the Game Boy's 1.6.2 `audio.*` keys reach the kit's controls), `tests/test_hostkit.py`.
* **Review fixes** (Mega Drive Blockout, harness; a script commands `audioremove`, which pushes `SDL_AUDIODEVICEREMOVED` for the
  harness's device): a pad whose right trigger is held and that is then unplugged slept 5 ms an iteration while held and 15 ms after the
  unplug (the pace of a normal speed; before, the hold stayed); the removal of the device on the Mega Drive, which owns its device,
  logged the close and the open of the engine's sound again in the same iteration. `game_options_checks.c` checks that a volume, a mute
  and a device choice apply when the preferences file has no path; `audio_checks.c` that the Master System and Game Gear output reopens
  on a new device several times and leaves the audio subsystem started once.
* A Game Boy conversion made at a path of more than about 200 characters cannot write its battery file (`.sav.tmp-v1`, 260-character limit),
  which changes what the discovery plays see: keep the `--work` folder of `ab_conversion.py` short (the first Game Boy comparison of this
  work, in a deep folder, showed 8 more observed ROM entries on the side with the short path; both sides at a short path are identical).

Not covered: a real output device (the harness ignores the device name; the enumeration, the reopen on another device, the fallback to the
default and the replacement of an unplugged device are checked by reading and by the C checks only), Linux, the Super Nintendo, Neo Geo,
CPS-1 and X68000 queue output and the NES ring (they call the same stage; the NES and Game Boy share the ring, checked by
`nes_audio_selftest.py`), a gamepad with its triggers on a real device, and the Game Gear (the Master System adapter, one source).

## 8. Open questions

1. ~~**Game Boy upstream rows**: the exact behaviour of divergences 1, 3, 5, 8
   and 9 needed the upstream `platform_sdl.cpp`, absent from the survey
   checkout (`host-divergences.md:285-286`; `hosts.md:538-540`). **Read in phase 5** (1.6.3): the stick threshold was
   already 16000, the capture took any pad, the sound was already a callback ring, the window rectangle was not kept
   and the placement was integer; see the table of "Phase 5".~~
2. ~~**F2 capture rule** for all families~~ **Settled on 28 October 2026
   (Arthur): the selected player's pad only**, for every machine (D9). On the
   kit it is applied, SMS/GG and the X68000 included (phases 3 and 4); Game Boy takes it when it migrates.
3. ~~**Base pad-slot policy** (first free vs slot memory)~~ **Settled on 28
   October 2026 (Arthur)**: Automatic by default plus a Gamepad row per player
   (D11); the SMS swap and first-player preference are replaced by it when
   SMS/GG migrates (`hosts.md:175-178`).
4. **Autofire notice wording and diagnostic tag**: the wording is **settled on
   28 October 2026 (Arthur)**: one short shared pop-up on every machine,
   "Autofire ON" / "Autofire OFF" from the catalogue (D10), applied on the kit
   machines and taken by the X68000 (phase 3) and SMS/GG (phase 4); Game Boy takes it when it migrates. The
   diagnostic tag is **settled on 3 December 2026** (divergence 18).
5. ~~**X68000 autofire aliases**: what guest-keyboard keys and mouse buttons do
   once autofire follows `rr_autofire` semantics (`host-divergences.md:32`).~~
   **Settled on 28 October 2026 (maintainer, "same rules on every machine")**: a
   key or a mouse button bound to a face button is that button, with its
   autofire; no machine-specific pulse (phase 3).
6. **One requested audio period** (256 vs 512 today) and the Mega Drive final
   period, not visible in the checkout (`host-divergences.md:55-67`).
7. **Window rect scope**: session memory (the SMS/GG mechanism, now the kit's) vs
   persisted across runs (`host-divergences.md:95-107`).
8. **Not yet examined**: SMS/GG battery handling (`hosts.md:541-542`: none in the guest today). The X68000
   libretro bridge was examined in phase 3: the frontend keeps the core and calls
   the kit's loop one frame at a time.
9. **Product docs to update when the kit lands**: `docs/UPGRADES.md` (shell
   table), `docs/CONTROLS.md`, `docs/COMPILATION_LIBRARY.md`, and the local
   `PROJECT_STATE.md` (`hosts.md:549-551`).
10. ~~**Fast-forward and mute on every machine**~~ **Settled on 29 October 2026 (maintainer, D12)**: the Game Boy's fast-forward (Tab held,
    right trigger), maximum-speed toggle (backquote, left trigger), mute (M), volume and output-device choice are kit features of every
    machine, with the Game Boy's former keys and behaviour. The second binding of each action stays retired (it is a contract change).
11. ~~**Waiting for the next move of the catalogue or the shell**~~ **Done for the release after 1.12.1**, whose host stamps all move: the adapters' rows and
    the Amiga's table are in the catalogue, `rrhk_text.h` is gone, and the keypad's and the chat's release rule are one shell function,
    `rrhk_pad_released(player)`.

The kit's own effort estimates stay in the local plan (`hosts.md:513-531`);
they are not part of this public contract.
