/* A multiplayer session of the host kit (multiplayer stage 0, .build/multiplayer/HOOKS.md).
 *
 * A game is in a session only when the converter's netplay worker started it with RETRORECOMP_NETPLAY_PIPE="<in>,<out>": two
 * anonymous pipe handles (Windows HANDLE values, POSIX file descriptors) the game inherited. Without it nothing below runs and
 * the game plays alone exactly as before: the kit's only cost is the test of rrhk_session_on, once per frame.
 *
 * In a session the game opens no socket and decides nothing. Once per frame it reports its local pad (LOCAL) and executes the
 * worker's commands: run a frame with the given port words (live, or silent: no picture, no sound), save or load a snapshot of
 * its own ring (memory only), give a digest, pause, show a notice, stop. Since session ABI 11 one snapshot may leave the process:
 * the host's EXPORT hands its state (the snapshot, or the machine's image_* when it has them) to a player let in late, so that state
 * holds no host pointer and nothing tied to its process, and a loader takes it as untrusted input (it range-checks before the
 * image replaces the machine; the kit checked the header and the checksum first).
 *
 * Messages, both ways: u16 type, u16 payload length, payload (little-endian, at most RRHK_SESSION_MAX_PAYLOAD bytes). A message
 * that breaks these rules stops the session ("connection to Retro-Recomp lost"); the game never blocks on the pipe.
 *
 * Original Retro-Recomp code, MIT. */
#ifndef RR_HOSTKIT_SESSION_H
#define RR_HOSTKIT_SESSION_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Raised whenever a message, a field or the meaning of one changes. The lobby also compares the host stamp. */
#define RRHK_SESSION_ABI 11          /* 2: restart for everyone (RRHK_SYS_RESTART, RRHK_RUN_RESET); 3: the chat (CHAT_OUT, CHAT_SHOW,
                                     * the turn notices, NOTICE_CHAT_SLOW); 4: the host's quick save and load for everyone
                                     * (RRHK_SYS_STATE_*, RRHK_RUN_STATE_*); 5: a driven machine with snapshots takes silent
                                     * RUNs (its guest runs the frame; rollback for every machine); 6: HELLO carries the game's
                                     * run-changing options (RrhkMachine.session_options), the host's go to every seat;
                                     * 7: the sticks travel (LOCAL and RUN carry RRHK_AXES int8 values per player);
                                     * 8: the host's save travels (HELLO's save size, SAVE_OUT, SAVE_IN);
                                     * 9: the host changes a run-changing option in a match (RELAUNCH, STOP_RELAUNCH: the
                                     * match starts again for everyone with it) and the host types on a computer (LOCAL and
                                     * RUN carry its keys, RRHK_CAP_KEYBOARD, RRHK_SYS_KEYBOARD, RRHK_RUN_KEYS); the shared
                                     * controls from the game (RRHK_SYS_PASS, RRHK_SYS_SHARE_*) and who holds them (TURNS); the
                                     * link cable of the handhelds (RRHK_CAP_LINK, RRHK_SETUP_LINK: every PC runs every linked
                                     * console, the pads alone travel); 10: the light guns and the mice travel (HELLO's pointer
                                     * port, LOCAL's and RUN's pointers: RRHK_CAP_POINTER, RRHK_RUN_POINTER); 11: joining a
                                     * match that runs and watching one (EXPORT, STATE_OUT, STATE_IN, RRHK_SETUP_LATE,
                                     * RRHK_SETUP_WATCH, RRHK_NOTICE_SEAT) */
#define RRHK_SESSION_MAX_PAYLOAD 4096
#define RRHK_SESSION_MAX_RING 64
#define RRHK_SESSION_MAX_OPTIONS 1024
#define RRHK_SESSION_MAX_SAVE (2u * 1024u * 1024u)   /* the largest save image a game gives or takes */
#define RRHK_SESSION_SAVE_CHUNK 4000                 /* the data of one SAVE_OUT / SAVE_IN / STATE_OUT / STATE_IN */
/* A state sent to a player who joins a match that runs (session ABI 11): the kit's header, then the machine's snapshot.
 *   "RRS1", u16 ABI, u16 header length, u32 frame, u32 snap_bound, u32 snapshot length, u64 match token, u32 FNV-1a of the
 *   snapshot, u8 name length, the machine's name (HELLO's).
 * The joining game checks every field against its own (ABI, name, snap_bound, a length within it, the token its worker gave in
 * SETUP, the checksum) before the machine sees a byte: an image that came over the network is untrusted input. */
#define RRHK_SESSION_MAX_STATE (16u * 1024u * 1024u)
#define RRHK_STATE_MAGIC "RRS1"
#define RRHK_STATE_HEADER 33u                        /* without the name */
#define RRHK_SESSION_ENV "RETRORECOMP_NETPLAY_PIPE"
/* The clock every seat's machine runs on in a session (RrhkMachine.session_begin): 1 January 2000, 00:00 UTC, so that two PCs
 * whose clocks differ start alike. A clock the host gives would be a change of SETUP (a new ABI). */
#define RRHK_SESSION_CLOCK 946684800ull

enum {
    /* game -> worker */
    RRHK_MSG_HELLO = 1,      /* u16 abi, u8 players, u8 caps (RRHK_CAP_*), u32 snap_bound, u32 frame_rate_millihertz,
                              * u8 name length, the machine's name (console_name, else ini_section; ASCII), u16 options
                              * length, this PC's run-changing options ("key=value" lines, ASCII, at most
                              * RRHK_SESSION_MAX_OPTIONS bytes), u32 the size of this game's save image (0: none), u8 the
                              * guns the game reads (0: none, or a computer's mouse with RRHK_CAP_POINTER; 1; 2: a two-gun
                              * game, RrhkMachine.pointer_players; session ABI 10) */
    RRHK_MSG_LOCAL = 2,      /* u32 frame about to run, u16 word (player 1's controls of this PC), u16 system bits, then for a
                              * machine with sticks (RRHK_CAP_AXES) RRHK_AXES x i8 (LX, LY, RX, RY: -127..127, the original
                              * pads' precision), then for a computer (RRHK_CAP_KEYBOARD) RRHK_KEY_BYTES: the keys this PC
                              * types (rrhk_keys_pack), all zero unless RRHK_SYS_KEYBOARD; only the host's are ever used;
                              * then for a game with a gun or a mouse (RRHK_CAP_POINTER) RRHK_POINTER_BYTES: this PC's
                              * pointer (a gun's aim from rrhk_pointer_local, a computer's mouse movement) */
    RRHK_MSG_DONE = 3,       /* u32 frame just run live, u32 cost in microseconds */
    RRHK_MSG_DIGEST_OF = 4,  /* u32 last frame run, u64 digest */
    RRHK_MSG_REFUSED = 5,    /* u16 code (RRHK_REFUSED_*), u8 length, text (an option key) */
    RRHK_MSG_EXIT = 6,       /* u16 reason (RRHK_EXIT_*) */
    RRHK_MSG_CHAT_OUT = 7,   /* u8 phrase (RRHK_PHRASE_*, 0: free text), u8 length, text: printable ASCII, 1 to
                              * RRHK_CHAT_MAX_TEXT bytes for free text, none with a phrase. The host stamps the name. */
    RRHK_MSG_SAVE_OUT = 8,   /* u32 offset, data (at most RRHK_SESSION_SAVE_CHUNK): the game's save image right after HELLO, in
                              * order, as much as HELLO said; the host's is what every seat plays on */
    RRHK_MSG_STATE_OUT = 10, /* the host only, right after an EXPORT: u32 total, u32 offset, data (at most
                              * RRHK_SESSION_SAVE_CHUNK): the state image, in order (session ABI 11) */
    RRHK_MSG_RELAUNCH = 9,   /* the host only: u16 length, its run-changing options now ("key=value" lines, at most
                              * RRHK_SESSION_MAX_OPTIONS bytes). The host changed one in the match: it runs no more frame and
                              * the worker starts the match again for everyone with these options (STOP_RELAUNCH first). */
    /* worker -> game */
    RRHK_MSG_SETUP = 32,     /* u8 local seat, u8 ports, u8 ring depth, u8 flags (RRHK_SETUP_*), u16 length, options
                              * "key=value" lines separated by '\n' (ASCII) */
    RRHK_MSG_RUN = 33,       /* u32 frame, u8 flags (RRHK_RUN_*), u8 count, count x u16 port words, then with RRHK_RUN_AXES
                              * count x RRHK_AXES x i8 sticks, then with RRHK_RUN_KEYS RRHK_KEY_BYTES: the host's keys, which
                              * every seat's computer types this frame, then with RRHK_RUN_POINTER count x
                              * RRHK_POINTER_BYTES: every port's pointer (session ABI 10) */
    RRHK_MSG_SAVE = 34,      /* u32 frame: snapshot of the state before that frame runs, into the ring */
    RRHK_MSG_LOAD = 35,      /* u32 frame: back to the snapshot taken before that frame */
    RRHK_MSG_DIGEST = 36,    /* (empty): answer DIGEST_OF for the state now */
    RRHK_MSG_PAUSE = 37,     /* u8 on, u8 length, name of who paused (UTF-8, already cleaned by the worker) */
    RRHK_MSG_NOTICE = 38,    /* u16 code (RRHK_NOTICE_*), u8 length, argument (a player's name) */
    RRHK_MSG_PACE = 39,      /* i32 parts per million added to the frame period (time sync), within +-20000 */
    RRHK_MSG_STOP = 40,      /* u16 reason (RRHK_STOP_*) */
    RRHK_MSG_CHAT_SHOW = 41, /* u8 phrase (0: free text), u8 name length, name (printable ASCII, at most RRHK_CHAT_MAX_NAME),
                              * u8 text length, text (printable ASCII, 1 to RRHK_CHAT_MAX_TEXT for free text, none with a
                              * phrase). Every line of the room, this player's own included, in the host's order. */
    RRHK_MSG_SAVE_IN = 42,   /* before SETUP, a guest: u32 total, u32 offset, data (at most RRHK_SESSION_SAVE_CHUNK): the host's
                              * save image, which the game plays on in memory for this match (RrhkMachine.session_save_put)
                              * and never writes; total 0: no save */
    RRHK_MSG_EXPORT = 44,    /* the host only (session ABI 11): u32 frame, u64 match token: send the state before `frame` in
                              * STATE_OUT (the state now when `frame` is the next frame to run, else the ring's snapshot of
                              * it); none: REFUSED_SNAPSHOT */
    RRHK_MSG_STATE_IN = 45,  /* before SETUP, a player who joins late (session ABI 11): u32 total, u32 offset, data (at most
                              * RRHK_SESSION_SAVE_CHUNK): the state image its SETUP (RRHK_SETUP_LATE) starts from */
    RRHK_MSG_TURNS = 43,     /* who plays the shared controls, at the match's start and at every change: u8 sharing
                              * (RRHK_SHARING_*), u8 holder seat (0xff: none, not in turns), u8 seats, then per seat u8 length
                              * and its name (printable ASCII, at most RRHK_CHAT_MAX_NAME) */
};

enum { RRHK_CAP_SNAPSHOT = 1, RRHK_CAP_DIGEST = 2, RRHK_CAP_POINTER = 4, RRHK_CAP_AXES = 8, RRHK_CAP_KEYBOARD = 16,
       RRHK_CAP_DRIVEN = 32,
       RRHK_CAP_LINK = 64,              /* the game runs linked consoles (RrhkMachine.link_consoles) */
       RRHK_CAP_GUN_PAD = 128 };        /* a one-gun game still reads port 2's pad beside the gun (pointer_keeps_player2): the
                                         * « gun and pad » mode can play; without it seat 2 would have nothing (session ABI 10) */
enum { RRHK_SETUP_GUEST = 1,            /* a guest never writes its cartridge save */
       RRHK_SETUP_LINK = 2,             /* a link session: one console per seat (the ports), all run on every PC, this PC shows
                                         * and hears its seat's (rrhk_session_link, rrhk_session_seat) */
       RRHK_SETUP_LATE = 4,             /* session ABI 11: the game starts from the STATE_IN image, not from power-on; SETUP then
                                         * carries a u64 match token after the options, which the image must name */
       RRHK_SETUP_WATCH = 8 };          /* session ABI 11: a spectator: its LOCALs count for nothing, it plays no port */
enum { RRHK_RUN_SILENT = 1,            /* re-simulation: no picture, no sound, no side effects (a driven machine's guest runs it
                                      * and ends it at its next rrhk_frame_done) */
       RRHK_RUN_RESET = 2,             /* the machine restarts before this frame runs (live or silent): the host asked it */
       RRHK_RUN_STATE_SAVE = 4,        /* the match's state is saved before this frame runs (the host's F8, on every seat) */
       RRHK_RUN_STATE_LOAD = 8,        /* the match's state is loaded back before this frame runs (the host's F9). The
                                      * match's state is one slot in memory: never a file, never sent, gone with the match;
                                      * the player's own quick states are not touched. At most one of RESET, STATE_SAVE,
                                      * STATE_LOAD in a RUN. */
       RRHK_RUN_AXES = 16,             /* the RUN carries every port's sticks after the words */
       RRHK_RUN_KEYS = 32,             /* the host types: its keys follow (the computer's keyboard mode, for every seat) */
       RRHK_RUN_POINTER = 64 };        /* the RUN carries every port's pointer after the keys (session ABI 10) */
/* A pointer in a session (session ABI 10): i16 x, i16 y, u8 bits. A gun's x and y are the picture position the kit gives the
 * machine (RrhkPointer), -1 off the picture; a computer's mouse is the movement of the frame. A peer's values are clamped to
 * -RRHK_POINTER_LIMIT..RRHK_POINTER_LIMIT and its unknown bits dropped. */
enum { RRHK_POINTER_BYTES = 5, RRHK_POINTER_LIMIT = 1023 };
enum { RRHK_PTR_FIRE = 1, RRHK_PTR_AUX = 2, RRHK_PTR_SECONDARY = 4, RRHK_PTR_START = 8, RRHK_PTR_PAUSE = 16,
       RRHK_PTR_TURBO = 32, RRHK_PTR_OFFSCREEN = 64, RRHK_PTR_BITS = 127 };
enum { RRHK_SYS_PAUSE = 1,             /* the player asked for a pause (the Pause key, a menu) */
       RRHK_SYS_RESTART = 2,           /* the host asked to restart (Shift+F1, the pad combination): in one frame's LOCALs */
       RRHK_SYS_STATE_SAVE = 4,        /* the host asked to save the match's state (F8, the pad's Quick save) */
       RRHK_SYS_STATE_LOAD = 8,        /* the host asked to load it back (F9, the pad's Quick load) */
       RRHK_SYS_KEYBOARD = 16,         /* this PC types (Ctrl+Alt+K on a computer): its LOCAL's keys count (the host's only) */
       RRHK_SYS_PASS = 32,             /* pass the shared controls: the holder to the next seat, the host to the seat in bits
                                      * 8-10 (its number + 1; 0: the next) */
       RRHK_SYS_SHARE_ALL = 64,        /* the host: the shared controls go to everyone at once */
       RRHK_SYS_SHARE_TURNS = 128 };   /* the host: the shared controls are taken in turns */
#define RRHK_SYS_PASS_TO_SHIFT 8
enum { RRHK_SHARING_PER_PLAYER = 0, RRHK_SHARING_EVERYONE = 1, RRHK_SHARING_TURNS = 2, RRHK_SHARING_LINK = 3 };
/* The keys a computer's keyboard can be typed with in a session: one bit each, SDL scancodes 4 (A) to 100 (the key left of Z
 * on ISO keyboards) as bits 0..96, then the eight modifiers 224..231 as bits 97..104. Nothing else is ever typed. */
#define RRHK_KEY_BYTES 16
enum { RRHK_REFUSED_OPTION = 1, RRHK_REFUSED_SNAPSHOT = 2, RRHK_REFUSED_COMMAND = 3 };
enum { RRHK_EXIT_CLOSED = 1, RRHK_EXIT_LOST = 2, RRHK_EXIT_STOPPED = 3, RRHK_EXIT_FAILED = 4 };
enum { RRHK_NOTICE_WAITING = 1, RRHK_NOTICE_RESUMED = 2, RRHK_NOTICE_LEFT = 3,
       RRHK_NOTICE_TURN = 4,            /* shared controls taken in turns: the argument's player has them now */
       RRHK_NOTICE_YOUR_TURN = 5,       /* the same, and it is this player (no argument) */
       RRHK_NOTICE_CHAT_SLOW = 6,       /* a CHAT_OUT was refused: too many lines (no argument) */
       RRHK_NOTICE_SEAT = 7 };          /* session ABI 11: this PC plays now (a spectator invited); the argument is the port's
                                         * number, 1 to 4, as text */
/* The in-game chat: a line is at most 80 characters, a name 16 (the converter transliterates both to ASCII). A phrase is sent
 * as its number, so that every player reads it in the language of their own game. */
#define RRHK_CHAT_MAX_TEXT 80
#define RRHK_CHAT_MAX_NAME 16
enum { RRHK_PHRASE_GG = 1, RRHK_PHRASE_READY = 2, RRHK_PHRASE_AGAIN = 3, RRHK_PHRASE_PAUSE = 4, RRHK_PHRASE_MOMENT = 5,
       RRHK_PHRASE_THANKS = 6, RRHK_PHRASE_COUNT = 6 };
enum { RRHK_STOP_HOST_CLOSED = 1, RRHK_STOP_DESYNC = 2, RRHK_STOP_ENDED = 3,
       RRHK_STOP_BOOT_MISMATCH = 4,     /* this game does not start from the host's state: the launch is refused */
       RRHK_STOP_RELAUNCH = 5,          /* the host changed an option: the match starts again (no save written back) */
       RRHK_STOP_RESTART = 6 };         /* session ABI 11: the host's restart after a late join, on a machine whose restart goes back
                                         * to a snapshot of its own first frame: the match starts again for everyone */

#endif
