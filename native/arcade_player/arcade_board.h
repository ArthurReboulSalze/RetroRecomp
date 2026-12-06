/* What an arcade machine gives to the shared arcade player (docs/ARCADE_PLAYER.md). MIT, Retro-Recomp.
 *
 * The player is the program around the board: the command line of the conversion, the traces and reports, the quick states, the window (through the host
 * kit), the controls, the DIP switches, the saves and the multiplayer hooks. A machine writes its board, fills one ArcadeBoard and links one generated
 * file, arcade_game.c (the set's controls and switches). The player names no machine and no chip.
 *
 * Rules, for every function below:
 * - One board in the process, called from one thread, never from inside one of its own functions.
 * - A frame is a pure function of the state and of the ArcadeInputs given: no clock, no file, no random source, no device of this PC.
 * - run_frame, the states and the counters never allocate after init.
 * - The same bytes on Windows and on Linux for everything a state, a hash or a save holds: fields in a fixed order, never a raw structure. */
#ifndef ARCADE_BOARD_H
#define ARCADE_BOARD_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#ifdef __cplusplus
extern "C" {
#endif

#define ARCADE_SEATS 6                  /* players a board may have; the host kit seats four today */
#define ARCADE_PORTS 16                 /* input ports of a set, in the order of arcade_game.c */
#define ARCADE_ANALOGS 16               /* wheels, pedals, sticks, dials and trackball axes of a set */
#define ARCADE_GUNS 4
#define ARCADE_CPUS 8
#define ARCADE_SCREENS 2                /* the player shows screen 0 only in its first version */
#define ARCADE_DIP_SETTINGS 32
#define ARCADE_SAVES 4

/* ------------------------------------------------------------------ what a frame receives */

/* Where a gun points in the board's own picture, before any rotation; the trigger is in the ports. `share` 0 (a script): pixels. 1 (the window): the share of the width
 * and of the height, 0 to 32767; the board makes pixels of it with the size its own state says, so a frame run again gives the same. A board reads it with the two functions below. */
typedef struct { int16_t x, y; uint8_t offscreen, share; } ArcadeGun;
static inline int arcade_gun_x(const ArcadeGun *gun, int width) { return gun->share ? gun->x * width >> 15 : gun->x; }
static inline int arcade_gun_y(const ArcadeGun *gun, int height) { return gun->share ? gun->y * height >> 15 : gun->y; }
typedef struct {
    /* Each port as the board reads it, the switches included: MAME's value (a pressed control already cleared or set its bits). */
    uint32_t port[ARCADE_PORTS];
    /* Absolute controls: the value MAME's port would have now, between its minimum and maximum. Relative ones (dials, trackballs): the running counter, modulo
     * 65536; the board keeps the bits it has. Where a control IS (a wheel the keyboard turns little by little, a throttle that stays, a dial) is the player's own
     * state: it is in the quick states, the snapshots and the digest beside the board's, so no board integrates anything. Constant during a frame. */
    int32_t analog[ARCADE_ANALOGS];
    ArcadeGun gun[ARCADE_GUNS];
} ArcadeInputs;

/* ------------------------------------------------------------------ what it gives back */

/* The processors, by role. A device run by an emulator on purpose (a V25, an i8751) has the role ARCADE_DEVICE and counts in `interpreted`: the report calls it
 * « emulated », shows it apart and never adds it to a native share. */
typedef enum { ARCADE_MAIN, ARCADE_SUB, ARCADE_SUB2, ARCADE_SUB3, ARCADE_SOUND, ARCADE_SOUND2, ARCADE_DEVICE } ArcadeRole;
typedef struct {
    ArcadeRole role;
    const char *name;                   /* « 68000 », « Z80 », « i8751 »: as the profile's Cpu and the report name it */
    uint64_t native, interpreted;       /* instructions since the start of the process, in the CPU's own unit */
    uint32_t pc;
} ArcadeCpu;

typedef struct {
    const uint32_t *pixels;             /* 0x00RRGGBB, as the board draws it: never rotated here */
    int width, height, pitch;           /* pitch: pixels from one line to the next */
} ArcadePicture;

typedef struct { const char *name; const uint8_t *data; size_t size; } ArcadeRegion;       /* « maincpu », « tiles »...: what retrorecomp packed */

/* A memory the cabinet keeps without power: an EEPROM, a battery RAM, the two tracks of a floppy the game writes. The player writes every piece of a set to one file
 * on this PC, gives them back before the first instruction, and carries the host's in a multiplayer session. The first contents are the board's own (a member of
 * the romset, or a blank chip). Validation runs read and write no file. */
typedef struct {
    const char *id;                     /* « eeprom », « backup1 »: its name in the file, never changed once released */
    const char *kind;                   /* « 93C46 EEPROM », « battery RAM »: for the report */
    size_t bytes;
    void (*get)(uint8_t *out);
    void (*put)(const uint8_t *in);     /* after init or reset, before the next frame. A reset itself keeps what these pieces hold. */
} ArcadeSave;

enum { ARCADE_HINT_ROM = 14, ARCADE_HINT_PLACE = 15, ARCADE_HINT_SOUND_RAM = 16 };
/* One place a processor ran an instruction without a native step, for the player's own hints (arcade_hints.h has the kinds and what each one holds). */
typedef void (*ArcadeNote)(int processor, int kind, uint32_t address, uint32_t region, const uint8_t *bytes, unsigned length);

typedef struct ArcadeBoard {
    const char *name;                   /* « System 16B »: windows, notices, the report's « stage » */
    const wchar_t *ini_section;         /* « System16 »: preferences; never changed once released */
    /* Every ROM of the set, kept by the player for the whole run. false: the message says why (never a crash). Ends as at power-on, before the first frame. */
    bool (*init)(const ArcadeRegion *regions, int count, char *error, size_t error_bytes);
    void (*reset)(void);                /* Shift+F1: the cabinet switched off and on. Work RAM as at power-on; what ArcadeSave keeps stays. */
    void (*run_frame)(const ArcadeInputs *inputs);                       /* to the end of the next picture */
    void (*shutdown)(void);             /* NULL: nothing to free */

    /* Exactly frames_numerator / frames_denominator pictures a second, as integers (a System 16B: 6293700 / 104800). */
    uint32_t frames_numerator, frames_denominator;
    int screens;                        /* 1, or 2 on the Multi 32 */
    int max_width, max_height;          /* of one screen, unrotated */
    void (*picture)(int screen, ArcadePicture *out);                     /* the last frame's; the size may change between two frames */
    uint32_t audio_numerator, audio_denominator;                         /* the rate in Hz as a fraction: 3579545 / 64, 8053975 / 144, 62500 / 1 */
    unsigned audio_channels;                                             /* 1 or 2, interleaved */
    const int16_t *(*audio)(size_t *frames);                             /* the last frame's, in sample frames; valid until the next run_frame */

    /* The quick state: self-describing (its own magic and version), checked whole before anything changes. At a frame's end only. The bytes never depend on the
     * path (native or interpreted) that led there. state_bytes is fixed after init. */
    size_t (*state_bytes)(void);
    void (*state_save)(uint8_t *block);
    bool (*state_load)(const uint8_t *block, size_t size);               /* false: refused, the board is as it was */
    /* Multiplayer rollback takes the same block unless the board gives a faster one. Both or none. */
    size_t (*snap_bytes)(void);
    void (*snap_save)(uint8_t *block);
    bool (*snap_load)(const uint8_t *block, size_t size);

    /* For the trace: what the processors hold (registers, clocks, pending lines), and every RAM. 64-bit FNV or better. The multiplayer digest is made of the
     * two and the frame number, so together they cover everything that decides the next frame. */
    uint64_t (*cpu_hash)(void);
    uint64_t (*ram_hash)(void);

    int (*cpus)(ArcadeCpu *out);        /* at most ARCADE_CPUS; the same count and order for the whole run */
    void (*force_reference)(bool on);   /* every processor with native steps interpreted: the fresh reference */
    void (*observe)(bool on);           /* keep where interpreted instructions run: a conversion's runs, and a play while F12 records */
    void (*write_observed)(FILE *file); /* one JSON object: { "<key>": [rows] or {object}, ... }. The machine's own Python reads it. */
    void (*each_observed)(ArcadeNote note);  /* NULL: a play teaches nothing. The same rows, those the machine's Python reads back: never a ROM it translates whole. */
    void (*report)(FILE *file);         /* more members of the run's report, each « ,"name":value »; NULL: none */

    ArcadeSave saves[ARCADE_SAVES];     /* save_count of them; 0: the cabinet keeps nothing */
    int save_count;
    /* NULL function, or a NULL result while all is well. Otherwise why the board cannot go on (an opcode its interpreter does not have): it keeps its last picture and
     * runs no more. A headless run ends there and fails with these words, since a frozen reference would equal a frozen native run; the window says them once. A state
     * that goes back before the stop takes the reason away. */
    const char *(*stopped)(void);
} ArcadeBoard;

/* The one function a machine defines for the player. The table and its functions stay valid for the whole run. It may read arcade_game first (a family whose sets have
 * one channel or two): arcade_game is a constant of the executable. */
const ArcadeBoard *arcade_board(void);

/* ------------------------------------------------------------------ the set's own tables: arcade_game.c, written by retrorecomp/arcade_game.py */

/* The bits of a player's pad word, in the menu's order. */
enum { ARCADE_B1, ARCADE_B2, ARCADE_B3, ARCADE_B4, ARCADE_B5, ARCADE_B6, ARCADE_START, ARCADE_COIN, ARCADE_UP, ARCADE_DOWN, ARCADE_LEFT, ARCADE_RIGHT,
       ARCADE_B7, ARCADE_B8,
       ARCADE_TEST, ARCADE_SERVICE,        /* the cabinet's two inside buttons, player 1's: the catalogue's « service » (it opens the test menu) and « service1 » (it selects
                                            * there, and gives a free credit) */
       ARCADE_ACTIONS };
/* Pressed: the bits of `mask` take the value they do not have in the port's default, so both polarities work.
 * `toggle`: 0, or from 1 a number of its own (32 at most) for a control that keeps its place, as a two-position gear lever (MAME's PORT_TOGGLE): each press changes it.
 * `when_mask`: 0, or the switches of `when_port` that must read `when_value` for the control to exist (MAME's PORT_CONDITION): which coin slot is player 1's. */
typedef struct { uint8_t port, player, action; uint32_t mask; uint8_t toggle, when_port; uint32_t when_mask, when_value; } ArcadeControl;

typedef enum { ARCADE_WHEEL, ARCADE_PEDAL, ARCADE_THROTTLE, ARCADE_STICK_X, ARCADE_STICK_Y, ARCADE_DIAL, ARCADE_TRACKBALL_X, ARCADE_TRACKBALL_Y, ARCADE_SPRING } ArcadeAnalogKind;
typedef struct {
    ArcadeAnalogKind kind;
    uint8_t player, slot;               /* the index in ArcadeInputs.analog */
    uint8_t reversed, accelerator;      /* a pedal: 1 the accelerator (the right stick pushed up), 0 the brake. A throttle stays where it is put */
    int32_t minimum, maximum, centre;   /* MAME's PORT_MINMAX and default; a dial has none */
    int32_t sensitivity, key_delta;     /* MAME's */
    /* Buttons of the pad word that stand for a pedal (`more`), move a throttle up and down, or push a spring the right stick's positive way and the other: ones the game
     * itself does not read, -1 when it leaves none (the stick alone). */
    int8_t more, less;
} ArcadeAnalog;

/* A DIP switch with MAME's English names. `condition_port` -1: always shown. The page (konami's) reads and writes values through arcade_dips. */
typedef struct {
    uint8_t port, count;
    uint32_t mask, fallback;
    const char *name;
    uint32_t values[ARCADE_DIP_SETTINGS];
    const char *labels[ARCADE_DIP_SETTINGS];
    int8_t condition_port;
    uint8_t condition_equals;
    uint32_t condition_mask, condition_value;
} ArcadeDip;

typedef enum { ARCADE_TOGGLE_SWITCH, ARCADE_TOGGLE_GEAR } ArcadeToggleForm;
typedef struct { uint8_t number, form; const char *name; } ArcadeToggle;      /* form: ArcadeToggleForm; name: the catalogue's, ASCII */

typedef struct {
    const char *set, *title, *version;
    int players;                        /* 1 to ARCADE_SEATS */
    int buttons;                        /* 0 to 8: what the controls page lists */
    int rotation;                       /* 0, 90, 180 or 270: how the cabinet's monitor is turned (MAME's ROT) */
    int guns;
    /* A cabinet without a Start button (konami's four-player boards): the Start of the pad also presses Button 1. A rule of the window's controls only: a
     * script, a movie and a session carry the words after it. */
    bool start_is_button1;
    const char *port_names[ARCADE_PORTS];                                /* the catalogue's: the preferences keep a switch by its port's name and its mask */
    uint32_t port_defaults[ARCADE_PORTS];
    int port_count;
    const ArcadeControl *controls; int control_count;
    const ArcadeAnalog *analogs; int analog_count;
    const ArcadeDip *dips; int dip_count;
    /* A gun set's own adjustment (D49: a gun game starts calibrated), as script rows (« frame p1 p2 ... gN=X,Y », arcade_main.c): what the conversion's routes play
     * from a blank memory; NULL for a set without one. Inputs only, our own: no ROM byte. */
    const char *gun_setting;
    /* The controls that keep their place and say so when they change (the window's notice): `number` is ArcadeControl.toggle. A gear lever is in low gear at
     * power-on (its first place) and says « Gear: High/Low »; another says « NAME: ON/OFF ». A toggle not listed here changes without a word. */
    const ArcadeToggle *toggles; int toggle_count;
} ArcadeGame;
extern const ArcadeGame arcade_game;

/* ------------------------------------------------------------------ for the DIP page and for a board's own checks */

/* The ports' switch bits as they are now: the player keeps them, applies them to every frame, stores them in the preferences and sends them in a session. A change
 * counts from the next frame; most boards read their switches at power-on only. */
uint32_t arcade_dip_bits(int port);
void arcade_dip_set(int index, int setting);                             /* index in arcade_game.dips, setting in its values */
int arcade_dip_setting(int index);                                       /* -1: the bits match no setting */
bool arcade_dip_visible(int index);
#ifdef __cplusplus
}
#endif
#endif
