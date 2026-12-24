/* Multiplayer session of the host kit (hostkit_session.h; multiplayer stage 0, .build/multiplayer/HOOKS.md). Included at the
 * end of rrhk_main.c (never compiled by itself), so that no machine's build list changes.
 *
 * Nothing here runs unless the converter's netplay worker started the game with RETRORECOMP_NETPLAY_PIPE: rrhk_session_on stays
 * false and the game plays alone exactly as before. In a session the game is a commanded stepper: once per frame it reports its
 * local pad, then executes the worker's commands in order (silent frames, snapshots of its own ring, digests, pause, notices)
 * until the live frame's RUN, which the loop then runs with the session's port words. The game never blocks on the pipe: it
 * waits at most part of a frame, then shows the last picture and asks again; a closed pipe ends the session.
 *
 * Original Retro-Recomp code, MIT. */
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hostkit/hostkit_internal.h"
#include "hostkit/hostkit_session.h"
#include "runtime_i18n.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
typedef HANDLE RrhkPipe;
#define RRHK_NO_PIPE NULL
#else
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <unistd.h>
typedef int RrhkPipe;
#define RRHK_NO_PIPE (-1)
#endif

bool rrhk_session_on;

static struct {
    RrhkPipe in, out;
    uint8_t rx[2 * (4 + RRHK_SESSION_MAX_PAYLOAD)];
    size_t rx_len;
    bool broken;                    /* the pipe closed, or a message broke the rules */
    uint16_t ports[RRHK_MAX_PLAYERS];
    bool silent;                    /* a re-simulated frame is running */
    int setup_ports;                /* the ports SETUP gave (rrhk_session_ports) */
    bool driven_silent;             /* a driven machine's guest runs a silent frame: done when it calls rrhk_frame_done */
    bool guest;
    bool paused;
    bool restart_pending;           /* the host asked to restart: reported in the LOCALs of one frame */
    bool restarting;                /* a driven machine restarts for everyone: its shell closes and opens again, the session
                                     * stays (pipes, frame count, setup) */
    uint8_t state_pending;          /* the host asked to save (1) or load (2) the match's state: in the LOCALs of one frame */
    uint8_t *state;                 /* the match's state (the host's F8 / F9 for everyone): one slot of snap_bound bytes, in
                                     * memory only, freed with the session; NULL on a machine without snapshots */
    size_t state_size, state_len;
    bool state_used;
    uint8_t *save_in;               /* the host's save image handed before SETUP (SAVE_IN), kept for a restart's put; on
                                     * the host itself, the image it sent in HELLO (a restart puts it back on every seat) */
    size_t save_total, save_got;
    uint8_t *hello_save;            /* the image this game sent in HELLO, until SETUP says whether it is the host's */
    size_t hello_size;
    bool committed;                 /* the host wrote its save back at the match's end (once) */
    uint8_t options[RRHK_SESSION_MAX_PAYLOAD];      /* the host's run-changing options of SETUP, applied again then */
    uint16_t options_length;
    char match_options[RRHK_SESSION_MAX_OPTIONS];   /* the host: its session_options() once SETUP applied them (session ABI 9) */
    size_t match_options_length;
    bool options_known;
    bool relaunching;               /* the host changed one: no more frame, the match starts again (RELAUNCH sent) */
    uint8_t keys_sent[RRHK_KEY_BYTES];          /* the keys this PC typed in that LOCAL (a computer whose keyboard mode is on) */
    bool keys_on;                   /* the RUN being run carries the host's keys (RRHK_RUN_KEYS) */
    uint8_t keys[RRHK_KEY_BYTES];
    uint16_t turns_pending;         /* a pass or a mode switch asked (RRHK_SYS_PASS ...): in the LOCALs of one frame */
    int sharing, holder, seat, seats;               /* TURNS: the shared controls (-1: not said) */
    bool link;                      /* SETUP: a link session (one console per seat) */
    char seat_names[RRHK_MAX_PLAYERS][RRHK_CHAT_MAX_NAME + 1];
    char paused_by[24];
    bool setup;                     /* SETUP received and applied: frames may run */
    Uint64 setup_until;             /* SETUP must come before this (SDL ticks) */
    uint32_t live;                  /* the frame the next live RUN must name */
    uint32_t last_run;              /* the last frame run, live or silent */
    bool local_sent;                /* LOCAL already reported for `live` */
    uint16_t word_sent, system_sent;   /* what that LOCAL said: a change of the system bits before the RUN is reported again */
    int8_t axes_sent[RRHK_AXES];    /* and this PC's sticks (a machine with sticks) */
    int8_t axes[RRHK_MAX_PLAYERS][RRHK_AXES];   /* every port's sticks of the frame being run (RRHK_RUN_AXES) */
    uint8_t pointer_sent[RRHK_POINTER_BYTES];   /* and this PC's pointer (a gun or a computer's mouse, session ABI 10) */
    bool pointers_on;               /* the RUN being run carries the ports' pointers (RRHK_RUN_POINTER) */
    unsigned pointer_count;         /* how many: one per port of that RUN */
    RrhkPointer pointers[RRHK_MAX_PLAYERS];
    RrhkPointer aim_shown;          /* this PC's aim as last sent, for its own reticle (display only, G5) */
    bool aim_local;                 /* it is: a gun's aim, not the neutral one of a menu or the chat */
    Uint64 ending_until;            /* the session ended: the message stays on screen until then, then the game closes */
    uint16_t exit_reason;           /* what EXIT says then (RRHK_EXIT_*): stopped by Retro-Recomp, lost, refused */
    int32_t ppm;                    /* time sync: added to the frame period */
    uint8_t *state_in;              /* session ABI 11: the image a late player starts from (STATE_IN), until SETUP loads it */
    size_t state_in_total, state_in_got;
    bool late;                      /* SETUP said RRHK_SETUP_LATE: silent RUNs catch up from the image's frame (no ring needed) */
    bool watching;                  /* SETUP said RRHK_SETUP_WATCH: a spectator */
    char machine_name[64];          /* HELLO's name, which a state image names */
    size_t machine_name_length;
    uint8_t *ring;                  /* depth slots of slot_size bytes */
    size_t slot_size;
    unsigned depth;
    uint32_t slot_frame[RRHK_SESSION_MAX_RING];
    size_t slot_len[RRHK_SESSION_MAX_RING];
    bool slot_used[RRHK_SESSION_MAX_RING];
} s = {RRHK_NO_PIPE, RRHK_NO_PIPE};

/* Session ABI 11: a machine whose late-join state is not its snapshot gives the three image_* (hostkit.h); without them the
 * snapshot is the image, as before. */
static bool image_hooks(const RrhkMachine *m) { return m->image_bound && m->image_save && m->image_load; }
static size_t image_bound_of(const RrhkMachine *m) {
    if (image_hooks(m)) return m->image_bound();
    return m->snap_bound && m->snap_save && m->snap_load ? m->snap_bound() : 0;
}

bool rrhk_session_active(void) { return rrhk_session_on; }
bool rrhk_session_silent(void) { return s.silent; }
int rrhk_session_ports(void) { return rrhk_session_on && s.setup_ports ? s.setup_ports : 0; }
bool rrhk_session_paused(void) { return rrhk_session_on && s.paused; }
uint16_t rrhk_session_port(int port) { return port >= 0 && port < RRHK_MAX_PLAYERS ? s.ports[port] : 0; }
bool rrhk_session_guest(void) { return rrhk_session_on && s.guest; }
bool rrhk_session_waiting(void) { return rrhk_session_on && !s.setup; }

/* A computer's keyboard in a session (session ABI 9): scancodes 4..100 are bits 0..96, the modifiers 224..231 bits 97..104. */
static int key_bit(int scancode) {
    if (scancode >= 4 && scancode <= 100) return scancode - 4;
    if (scancode >= 224 && scancode <= 231) return 97 + scancode - 224;
    return -1;
}
void rrhk_keys_pack(const uint8_t *state, uint8_t *bits) {
    memset(bits, 0, RRHK_KEY_BYTES);
    if (!state) return;
    for (int code = 4; code <= 231; ++code) {
        const int bit = key_bit(code);
        if (bit >= 0 && state[code]) bits[bit >> 3] |= (uint8_t)(1u << (bit & 7));
    }
}
void rrhk_keys_unpack(const uint8_t *bits, uint8_t *state) {
    memset(state, 0, SDL_NUM_SCANCODES);
    for (int code = 4; code <= 231; ++code) {
        const int bit = key_bit(code);
        if (bit >= 0 && bits[bit >> 3] & (1u << (bit & 7))) state[code] = 1;
    }
}
/* A pointer on the session's pipe (session ABI 10): i16 x, i16 y, u8 bits; a peer's is cleaned as this PC's own is made. */
static int pointer_clamp(int value) {
    return value < -RRHK_POINTER_LIMIT ? -RRHK_POINTER_LIMIT : value > RRHK_POINTER_LIMIT ? RRHK_POINTER_LIMIT : value;
}
static void pointer_pack(RrhkPointer p, uint8_t out[RRHK_POINTER_BYTES]) {
    const int x = pointer_clamp(p.x), y = pointer_clamp(p.y);
    out[0] = (uint8_t)(x & 0xff); out[1] = (uint8_t)((x >> 8) & 0xff);
    out[2] = (uint8_t)(y & 0xff); out[3] = (uint8_t)((y >> 8) & 0xff);
    out[4] = (uint8_t)((p.fire ? RRHK_PTR_FIRE : 0) | (p.aux ? RRHK_PTR_AUX : 0) | (p.secondary ? RRHK_PTR_SECONDARY : 0) |
                       (p.start ? RRHK_PTR_START : 0) | (p.pause ? RRHK_PTR_PAUSE : 0) | (p.turbo ? RRHK_PTR_TURBO : 0) |
                       (p.offscreen ? RRHK_PTR_OFFSCREEN : 0));
}
static RrhkPointer pointer_unpack(const uint8_t in[RRHK_POINTER_BYTES]) {
    const int x = pointer_clamp((int16_t)(uint16_t)(in[0] | in[1] << 8)), y = pointer_clamp((int16_t)(uint16_t)(in[2] | in[3] << 8));
    const uint8_t bits = in[4] & RRHK_PTR_BITS;
    return (RrhkPointer){.x = x, .y = y, .fire = (bits & RRHK_PTR_FIRE) != 0, .aux = (bits & RRHK_PTR_AUX) != 0,
                         .secondary = (bits & RRHK_PTR_SECONDARY) != 0, .start = (bits & RRHK_PTR_START) != 0,
                         .pause = (bits & RRHK_PTR_PAUSE) != 0, .turbo = (bits & RRHK_PTR_TURBO) != 0,
                         .offscreen = (bits & RRHK_PTR_OFFSCREEN) != 0};
}

int rrhk_session_sharing(void) { return rrhk_session_on ? (s.link ? RRHK_SHARING_LINK : s.sharing) : -1; }
bool rrhk_session_link(void) { return rrhk_session_on && s.link; }
int rrhk_session_holder(void) { return rrhk_session_on && s.sharing == RRHK_SHARING_TURNS ? s.holder : -1; }
int rrhk_session_seat(void) { return rrhk_session_on ? s.seat : -1; }
int rrhk_session_seats(void) { return rrhk_session_on ? s.seats : 0; }
const char *rrhk_session_seat_name(int seat) {
    return rrhk_session_on && seat >= 0 && seat < s.seats ? s.seat_names[seat] : "";
}
bool rrhk_session_pass(int to) {
    if (!rrhk_session_on || !s.setup) return false;
    if (s.sharing != RRHK_SHARING_TURNS) { rrhk_notice(rr_tr("Not in turns"), 1800); return false; }
    if (s.guest && to >= 0) { rrhk_notice(rr_tr("Only the host gives the controls"), 1800); return false; }
    if (s.guest && s.holder != s.seat) { rrhk_notice(rr_tr("It is not your turn"), 1800); return false; }
    if (to >= s.seats) return false;
    s.turns_pending = (uint16_t)(RRHK_SYS_PASS | (to >= 0 ? (to + 1) << RRHK_SYS_PASS_TO_SHIFT : 0));
    return true;
}
bool rrhk_session_set_sharing(int mode) {
    if (!rrhk_session_on || !s.setup || (s.sharing != RRHK_SHARING_EVERYONE && s.sharing != RRHK_SHARING_TURNS)) return false;
    if (s.guest) { rrhk_notice(rr_tr("Only the host gives the controls"), 1800); return false; }
    if (mode != RRHK_SHARING_EVERYONE && mode != RRHK_SHARING_TURNS) return false;
    s.turns_pending = mode == RRHK_SHARING_EVERYONE ? RRHK_SYS_SHARE_ALL : RRHK_SYS_SHARE_TURNS;
    return true;
}
bool rrhk_session_keys(uint8_t *state) {
    rrhk_keys_unpack(s.keys, state);
    return rrhk_session_on && s.keys_on;
}
bool rrhk_session_restart(void) {
    if (!rrhk_session_on) return false;
    /* A machine whose restart cannot happen inside a session (the N64 relaunches its process) says so, on every path (Shift+F1,
     * the pad's Restart combination): nothing is asked of the other seats. */
    if (rrhk.machine && rrhk.machine->session_no_restart) { rrhk_notice(rr_tr("Not during a multiplayer game"), 1800); return false; }
    if (s.guest) { rrhk_notice(rr_tr("Only the host can restart"), 1800); return false; }
    s.restart_pending = true;
    return true;
}
/* F8 / F9 (or the pad's Quick save / Quick load) in a session: the host's request goes to every seat at the same frame. The
 * match's state lives in memory for this match only; a player's own quick states are never read or written here. */
bool rrhk_session_states(void) { return rrhk_session_on && s.state && !s.guest; }
void rrhk_session_state(bool load) {
    if (!rrhk_session_on) return;
    if (!s.state) { rrhk_notice(rr_tr("Quick states are off in multiplayer"), 1800); return; }
    if (s.guest) { rrhk_notice(rr_tr("Only the host saves and loads"), 1800); return; }
    if (load && !s.state_used && s.state_pending != 1) { rrhk_notice(rr_tr("No state saved in this match"), 1800); return; }
    s.state_pending = load ? 2 : 1;
}
Uint64 rrhk_session_period(Uint64 period) {
    return s.ppm ? (Uint64)((double)period * (1.0 + (double)s.ppm / 1e6)) : period;
}
/* The sound's factor while the worker stretches the frame period by ppm (time sync): the frames come 1 + ppm slower, so the
 * machine's sound is stretched by as much (the same hook as Sync to display, rrhk_audio_set_base). */
double rrhk_session_audio_base(void) { return 1.0 + (double)s.ppm / 1e6; }

/* ---- the pipe ---- */

static bool pipe_from(const char *text, RrhkPipe *pipe) {
    char *end = NULL;
    const unsigned long long value = strtoull(text, &end, 10);
    if (end == text) return false;
#ifdef _WIN32
    *pipe = (HANDLE)(uintptr_t)value;
    return *pipe != NULL && *pipe != INVALID_HANDLE_VALUE;
#else
    if (value > 65535) return false;
    *pipe = (int)value;
    return fcntl(*pipe, F_GETFD) != -1;
#endif
}

static bool send_message(uint16_t type, const void *payload, size_t length) {
    if (s.broken || length > RRHK_SESSION_MAX_PAYLOAD) return false;
    uint8_t buffer[4 + RRHK_SESSION_MAX_PAYLOAD];
    buffer[0] = (uint8_t)type; buffer[1] = (uint8_t)(type >> 8);
    buffer[2] = (uint8_t)length; buffer[3] = (uint8_t)(length >> 8);
    if (length) memcpy(buffer + 4, payload, length);
    size_t done = 0, total = 4 + length;
    while (done < total) {
#ifdef _WIN32
        DWORD wrote = 0;
        if (!WriteFile(s.out, buffer + done, (DWORD)(total - done), &wrote, NULL) || !wrote) { s.broken = true; return false; }
#else
        const ssize_t wrote = write(s.out, buffer + done, total - done);
        if (wrote < 0 && errno == EINTR) continue;
        if (wrote <= 0) { s.broken = true; return false; }
#endif
        done += (size_t)wrote;
    }
    return true;
}

/* What the pipe holds now, appended to rx; never waits. */
static void pump(void) {
    if (s.broken || s.rx_len >= sizeof s.rx) return;
#ifdef _WIN32
    DWORD available = 0;
    if (!PeekNamedPipe(s.in, NULL, 0, NULL, &available, NULL)) { s.broken = true; return; }
    if (!available) return;
    DWORD room = (DWORD)(sizeof s.rx - s.rx_len), got = 0;
    if (!ReadFile(s.in, s.rx + s.rx_len, available < room ? available : room, &got, NULL)) { s.broken = true; return; }
    s.rx_len += got;
#else
    const ssize_t got = read(s.in, s.rx + s.rx_len, sizeof s.rx - s.rx_len);
    if (got > 0) s.rx_len += (size_t)got;
    else if (got == 0 || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) s.broken = true;
#endif
}

/* Waits until the pipe has bytes or `milliseconds` passed (no busy loop). */
static void wait_input(unsigned milliseconds) {
#ifdef _WIN32
    const Uint64 until = SDL_GetTicks64() + milliseconds;
    for (;;) {
        DWORD available = 0;
        if (!PeekNamedPipe(s.in, NULL, 0, NULL, &available, NULL)) { s.broken = true; return; }
        if (available || SDL_GetTicks64() >= until) return;
        SDL_Delay(1);
    }
#else
    struct pollfd fd = {s.in, POLLIN, 0};
    while (poll(&fd, 1, (int)milliseconds) < 0 && errno == EINTR) {}
#endif
}

/* The next whole message in rx, removed from it: its type, its payload copied to `payload`. 0: none yet. */
static uint16_t take(uint8_t *payload, uint16_t *length) {
    if (s.rx_len < 4) return 0;
    const uint16_t type = (uint16_t)(s.rx[0] | s.rx[1] << 8), size = (uint16_t)(s.rx[2] | s.rx[3] << 8);
    if (size > RRHK_SESSION_MAX_PAYLOAD || !type) { s.broken = true; return 0; }
    if (s.rx_len < 4u + size) return 0;
    memcpy(payload, s.rx + 4, size);
    memmove(s.rx, s.rx + 4 + size, s.rx_len - 4 - size);
    s.rx_len -= 4u + size;
    *length = size;
    return type;
}

static uint32_t u32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void put32(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; ++i) p[i] = (uint8_t)(v >> 8 * i); }

static void refuse(uint16_t code, const char *text) {
    uint8_t payload[3 + 255];
    const size_t n = text ? strlen(text) : 0, kept = n > 255 ? 255 : n;
    put16(payload, code); payload[2] = (uint8_t)kept;
    if (kept) memcpy(payload + 3, text, kept);
    send_message(RRHK_MSG_REFUSED, payload, 3 + kept);
}

/* A name from the worker (already cleaned there), kept printable here too. */
/* A player's name in a notice: games draw ASCII only, so anything else becomes '?', and at most 16 characters are kept (the
 * worker transliterates accents before sending). */
static void copy_name(char *out, size_t cap, const uint8_t *text, size_t length) {
    size_t n = length < 16 ? length : 16;
    if (n > cap - 1) n = cap - 1;
    for (size_t i = 0; i < n; ++i) out[i] = text[i] >= 32 && text[i] < 127 ? (char)text[i] : '?';
    out[n] = 0;
}

/* ---- opening ---- */

/* The run-changing options of this game: the kit's own lines (a computer's keys on the pad, D48), then the machine's, then the kit's
 * « precision=0|1 » for a machine with a Precision row (G10: the host's value for every seat). One place for HELLO, the match's
 * baseline and the host's check for a change, so that the three always compare the same text. */
static bool has_options(const RrhkMachine *m) { return m->guest_keys || m->session_options || m->precision; }
static size_t all_options(const RrhkMachine *m, char *out, size_t capacity) {
    size_t length = rrhk_pad_keys_options(out, capacity);
    if (length > capacity) return length;
    if (m->session_options) {
        const size_t at = length ? length + 1 : 0;
        const size_t more = at < capacity ? m->session_options(out + at, capacity - at) : capacity;
        if (more > capacity) return more;
        if (more) {
            if (length) out[length] = '\n';
            length = at + more;
        }
    }
    if (m->precision) {
        const size_t at = length ? length + 1 : 0;
        if (at + 11 > capacity) return capacity + 1;            /* « precision=1 » does not fit: the caller sees it too long */
        if (length) out[length] = '\n';
        memcpy(out + at, m->precision(-1) ? "precision=1" : "precision=0", 11);
        length = at + 11;
    }
    return length;
}
/* The kit's precision line, on every seat at the match's start and at each restart: the host's value for this run only, never
 * saved on this PC (RRHK_PRECISION_MATCH). 1 taken, 0 not this line, -1 refused. */
static int precision_option(const RrhkMachine *m, const char *key, const char *value) {
    if (strcmp(key, "precision")) return 0;
    if (!m->precision || (strcmp(value, "0") && strcmp(value, "1"))) return -1;
    m->precision(RRHK_PRECISION_MATCH + (value[0] - '0'));
    return 1;
}
/* SETUP's options, at the match's start and at every restart inside it. The kit's lines never reach the machine. */
static bool apply_options(const RrhkMachine *m, const uint8_t *text, size_t length) {
    size_t start = 0;
    rrhk_pad_keys_match();
    while (start < length) {
        size_t end = start;
        while (end < length && text[end] != '\n') ++end;
        char line[256];
        const size_t n = end - start;
        if (n) {
            if (n >= sizeof line) { refuse(RRHK_REFUSED_OPTION, "(too long)"); return false; }
            memcpy(line, text + start, n); line[n] = 0;
            char *equal = strchr(line, '=');
            if (!equal) { refuse(RRHK_REFUSED_OPTION, line); return false; }
            *equal = 0;
            int kit = rrhk_pad_keys_option(line, equal + 1);
            if (!kit) kit = precision_option(m, line, equal + 1);
            if (kit > 0) { start = end + 1; continue; }
            if (kit < 0 || !m->session_option || !m->session_option(line, equal + 1)) { refuse(RRHK_REFUSED_OPTION, line); return false; }
        }
        start = end + 1;
    }
    return true;
}

bool rrhk_session_open(RrhkRun *run) {
    if (rrhk_session_on) {
        /* A driven machine restarted for everyone (RRHK_RUN_RESET): the session goes on from the next frame, with the host's
         * options and a guest's side effects set again on the new run. */
        const RrhkMachine *m = run->machine;
        if (s.setup && !apply_options(m, s.options, s.options_length)) return false;
        if (m->side_effects) m->side_effects(false);          /* nobody writes a save during a match, the host included */
        if (s.setup && s.save_in && m->session_save_put) m->session_save_put(s.save_in, s.save_total);
        if (s.setup && m->session_begin) m->session_begin(RRHK_SESSION_CLOCK);
        return true;
    }
    const char *value = getenv(RRHK_SESSION_ENV);
    if (!value || !*value) return true;                 /* alone: nothing changes */
    if (run->test_frames) return true;                  /* a hidden-window test run (the conversion's checks) is never a session */
    const RrhkMachine *m = run->machine;
    char in_text[32] = {0};
    const char *comma = strchr(value, ',');
    if (!comma || (size_t)(comma - value) >= sizeof in_text || !pipe_from(comma + 1, &s.out)) {
        fprintf(stderr, "[session] %s is not two pipe handles\n", RRHK_SESSION_ENV);
        return false;
    }
    memcpy(in_text, value, (size_t)(comma - value));
    if (!pipe_from(in_text, &s.in)) { fprintf(stderr, "[session] the input pipe is not valid\n"); return false; }
#ifndef _WIN32
    fcntl(s.in, F_SETFL, fcntl(s.in, F_GETFL) | O_NONBLOCK);
    /* The converter gone, a write to its pipe raises SIGPIPE, whose default action kills the game: ignored, the write fails (EPIPE)
     * and the match ends as on Windows, its message shown and the game closed properly. */
    signal(SIGPIPE, SIG_IGN);
#endif
    s.broken = false; s.rx_len = 0;
    /* HELLO: what this game can do in a session; the worker decides the tier (delay, rollback) or refuses the machine. */
    uint8_t hello[16 + 64 + 2 + RRHK_SESSION_MAX_OPTIONS + 4 + 1 + 4];
    const size_t bound = m->snap_bound && m->snap_save && m->snap_load ? m->snap_bound() : 0;
    const uint8_t caps = (uint8_t)((bound ? RRHK_CAP_SNAPSHOT : 0) | (m->digest ? RRHK_CAP_DIGEST : 0) |
                                   (m->pointer || m->session_mouse ? RRHK_CAP_POINTER : 0) |
                                   (m->analog_sticks ? RRHK_CAP_AXES : 0) |
                                   (m->driven ? RRHK_CAP_DRIVEN : 0) | (m->session_keys ? RRHK_CAP_KEYBOARD : 0) |
                                   (m->link_consoles >= 2 ? RRHK_CAP_LINK : 0) |
                                   (m->pointer && m->pointer_players < 2 && m->pointer_keeps_player2 ? RRHK_CAP_GUN_PAD : 0));
    char name[64];
    size_t name_length = 0;
    /* The machine's name as players read it (a CPS-2 board says CPS-2; ini_section stays the preferences' key). */
    if (m->console_name) {
        for (const char *c = m->console_name; *c && name_length < sizeof name - 1; ++c)
            name[name_length++] = (unsigned char)*c >= 32 && (unsigned char)*c < 127 ? *c : '?';
    } else {
        for (const wchar_t *w = m->ini_section; w && *w && name_length < sizeof name - 1; ++w)
            name[name_length++] = *w >= 32 && *w < 127 ? (char)*w : '?';
    }
    memcpy(s.machine_name, name, name_length); s.machine_name_length = name_length;
    put16(hello, RRHK_SESSION_ABI);
    hello[2] = (uint8_t)m->players();
    hello[3] = caps;
    put32(hello + 4, (uint32_t)(bound > 0xffffffffu ? 0 : bound));
    put32(hello + 8, m->frame_seconds > 0.0 ? (uint32_t)(1000.0 / m->frame_seconds + 0.5) : 0);
    hello[12] = (uint8_t)name_length;
    memcpy(hello + 13, name, name_length);
    /* This PC's run-changing options: the host's are what every seat plays with (they come back in SETUP). */
    size_t options = all_options(m, (char *)hello + 15 + name_length, RRHK_SESSION_MAX_OPTIONS);
    if (options > RRHK_SESSION_MAX_OPTIONS) options = 0;
    for (size_t i = 0; i < options; ++i) {
        const uint8_t c = hello[15 + name_length + i];
        if (c != '\n' && (c < 32 || c > 126)) { options = 0; break; }      /* never a byte the worker would refuse */
    }
    put16(hello + 13 + name_length, (uint16_t)options);
    /* This game's save image (session ABI 8): its size in HELLO, then the bytes in SAVE_OUT (the host's travel to every seat). */
    size_t save_size = m->session_save ? m->session_save(NULL, 0) : 0;
    uint8_t *save = save_size && save_size <= RRHK_SESSION_MAX_SAVE ? (uint8_t *)malloc(save_size) : NULL;
    if (!save || m->session_save(save, save_size) != save_size) { free(save); save = NULL; save_size = 0; }
    put32(hello + 15 + name_length + options, (uint32_t)save_size);
    /* The guns this game reads (session ABI 10): the worker plays one turn by turn, two at once (one per seat). */
    hello[19 + name_length + options] = (uint8_t)(m->pointer ? (m->pointer_players >= 2 ? 2 : 1) : 0);
    /* A machine whose late-join state is not its snapshot (session ABI 11, image_*): its bound, the size the worker's cap reads. */
    const size_t image = image_hooks(m) ? m->image_bound() : 0;
    if (image) put32(hello + 20 + name_length + options, (uint32_t)(image > 0xffffffffu ? 0 : image));
    if (!send_message(RRHK_MSG_HELLO, hello, 20 + name_length + options + (image ? 4 : 0))) { free(save); fprintf(stderr, "[session] the pipe is closed\n"); return false; }
    for (size_t at = 0; at < save_size; at += RRHK_SESSION_SAVE_CHUNK) {
        uint8_t chunk[4 + RRHK_SESSION_SAVE_CHUNK];
        const size_t n = save_size - at < RRHK_SESSION_SAVE_CHUNK ? save_size - at : RRHK_SESSION_SAVE_CHUNK;
        put32(chunk, (uint32_t)at);
        memcpy(chunk + 4, save + at, n);
        if (!send_message(RRHK_MSG_SAVE_OUT, chunk, 4 + n)) { free(save); return false; }
    }
    free(s.hello_save);
    s.hello_save = save; s.hello_size = save_size;          /* kept: on the host it is the match's save (SETUP) */
    /* The sticks travel since session ABI 7. A computer's keyboard bindings (keyboard_pad) feed the pad words like any other: in
     * a session the computer adapter gives its guest no key of this PC (rrhk_computer.inc): only the host's keys, which every
     * seat receives in the RUN (RRHK_CAP_KEYBOARD, session ABI 9). A gun or a computer's mouse travels since session ABI 10:
     * this PC's in its LOCAL, every port's in the RUN (RRHK_CAP_POINTER, RRHK_RUN_POINTER). */
    memset(s.ports, 0, sizeof s.ports);
    memset(s.axes, 0, sizeof s.axes);
    s.pointers_on = false; s.pointer_count = 0;
    for (int p = 0; p < RRHK_MAX_PLAYERS; ++p) s.pointers[p] = (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    pointer_pack((RrhkPointer){.x = -1, .y = -1, .offscreen = true}, s.pointer_sent);
    s.aim_local = false;
    memset(s.slot_used, 0, sizeof s.slot_used);
    s.live = s.last_run = 0; s.local_sent = false; s.paused = false; s.restart_pending = false; s.ppm = 0; s.ending_until = 0; s.system_sent = 0; s.exit_reason = 0;
    s.state_pending = 0; s.state_used = false; s.state_len = 0;
    s.options_known = false; s.relaunching = false; s.match_options_length = 0;
    s.keys_on = false; memset(s.keys, 0, sizeof s.keys); memset(s.keys_sent, 0, sizeof s.keys_sent);
    s.turns_pending = 0; s.sharing = s.holder = s.seat = -1; s.seats = 0; memset(s.seat_names, 0, sizeof s.seat_names);
    s.link = false;
    s.setup = false; s.setup_until = SDL_GetTicks64() + 15000;
    rrhk_session_on = true;           /* from here the frames wait for SETUP inside the loop (events and pictures go on) */
    /* The worker started this game from a window in the background: without the focus, the keyboard reaches nothing and the
     * pads are ignored (or read twice through two of Windows' paths, seen on a ThinkPad on 17 Nov 2026). The game asks for it
     * once, as a game opened by the player has it. */
    if (run->win) {
        SDL_SetHint(SDL_HINT_FORCE_RAISEWINDOW, "1");
        SDL_RaiseWindow(run->win);
    }
    return true;
}

/* ---- a state image, for a match joined late (session ABI 11) ---- */

static uint32_t fnv1a(const uint8_t *data, size_t length) {
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < length; ++i) { h ^= data[i]; h *= 16777619u; }
    return h;
}
static uint64_t u64(const uint8_t *p) { return (uint64_t)u32(p) | (uint64_t)u32(p + 4) << 32; }

/* SETUP_LATE: the image is untrusted (it came over the network): every field of the header is checked against this game's own
 * before the machine sees a byte. Returns the frame it starts from, or -1 (the join is refused, the machine untouched). */
static int64_t check_state(const RrhkMachine *m, uint64_t token, const uint8_t **body, size_t *body_length) {
    const size_t bound = image_bound_of(m);
    const uint8_t *image = s.state_in;
    const size_t total = s.state_in_total;
    if (!image || s.state_in_got != total || total < RRHK_STATE_HEADER || memcmp(image, RRHK_STATE_MAGIC, 4)) return -1;
    const size_t head = (size_t)image[6] | (size_t)image[7] << 8;
    const size_t name_length = image[32];
    if ((image[4] | image[5] << 8) != RRHK_SESSION_ABI || head != RRHK_STATE_HEADER + name_length || head > total) return -1;
    if (name_length != s.machine_name_length || memcmp(image + 33, s.machine_name, name_length)) return -1;
    const size_t n = u32(image + 16);
    if (!bound || u32(image + 12) != bound || n == 0 || n > bound || head + n != total) return -1;
    if (u64(image + 20) != token || u32(image + 28) != fnv1a(image + head, n)) return -1;
    *body = image + head; *body_length = n;
    return (int64_t)u32(image + 8);
}

/* SETUP: the seat, the ports, the snapshot ring and the host's run-changing options, applied before frame 0. */
static bool setup(const RrhkMachine *m, const uint8_t *payload, uint16_t length) {
    if (length < 6) { refuse(RRHK_REFUSED_COMMAND, "setup"); return false; }
    const unsigned seat = payload[0], ports = payload[1], depth = payload[2];
    const uint16_t options = (uint16_t)(payload[4] | payload[5] << 8);
    const bool late = (payload[3] & RRHK_SETUP_LATE) != 0, watching = (payload[3] & RRHK_SETUP_WATCH) != 0;
    if ((seat >= RRHK_MAX_PLAYERS && !(watching && seat == 0xff)) || ports > RRHK_MAX_PLAYERS || depth > RRHK_SESSION_MAX_RING ||
        6u + options + (late ? 8u : 0u) != length ||
        (payload[3] & ~(RRHK_SETUP_GUEST | RRHK_SETUP_LINK | RRHK_SETUP_LATE | RRHK_SETUP_WATCH)) ||
        (late && !s.state_in) || (!late && s.state_in) || ((late || watching) && !(payload[3] & RRHK_SETUP_GUEST))) {
        refuse(RRHK_REFUSED_COMMAND, "setup");
        return false;
    }
    s.guest = (payload[3] & RRHK_SETUP_GUEST) != 0;
    s.late = late; s.watching = watching;
    s.seat = watching ? -1 : (int)seat;
    s.link = (payload[3] & RRHK_SETUP_LINK) != 0;
    if (s.link && (watching || !m->link_consoles || (int)ports > m->link_consoles || ports < 2 || seat >= ports)) {
        refuse(RRHK_REFUSED_COMMAND, "link");
        return false;
    }
    s.setup_ports = (int)ports;
    if (!apply_options(m, payload + 6, options)) return false;
    memcpy(s.options, payload + 6, options); s.options_length = options;
    const size_t bound = m->snap_bound && m->snap_save && m->snap_load ? m->snap_bound() : 0;
    if (depth && bound) {
        s.ring = (uint8_t *)malloc(bound * depth);
        if (!s.ring) { refuse(RRHK_REFUSED_SNAPSHOT, "memory"); return false; }
        s.slot_size = bound; s.depth = depth;
    } else if (depth) { refuse(RRHK_REFUSED_SNAPSHOT, "none"); return false; }
    /* The match's state (the host's F8 / F9 for everyone), on any tier, for a machine whose snapshot is a whole state. */
    if (bound && !s.state) {
        s.state = (uint8_t *)malloc(bound);
        if (!s.state) { refuse(RRHK_REFUSED_SNAPSHOT, "memory"); return false; }
        s.state_size = bound;
    }
    /* Nobody writes a save file during the match, the host included: the host writes its own back once, when the match
     * ends cleanly (commit_save). A guest never writes. */
    if (m->side_effects) m->side_effects(false);
    s.committed = false;
    /* The host's save, in memory for this match (it came before SETUP, whole). */
    if (s.save_got != s.save_total) { refuse(RRHK_REFUSED_COMMAND, "save"); return false; }
    if (s.save_in && (!m->session_save_put || !m->session_save_put(s.save_in, s.save_total))) {
        refuse(RRHK_REFUSED_COMMAND, "save");
        return false;
    }
    /* The host plays on its own file, as alone; the image it sent is the match's save. A machine that restarts by opening
     * its shell again (driven) reads its file again, which the host may have written meanwhile: every seat, the host too,
     * then puts this same image back (rrhk_session_open), so the restart starts every seat from equal saves. */
    if (!s.guest && !s.save_in && s.hello_save) {
        s.save_in = s.hello_save; s.save_total = s.save_got = s.hello_size;
        s.hello_save = NULL; s.hello_size = 0;
    }
    free(s.hello_save); s.hello_save = NULL; s.hello_size = 0;
    if (m->session_begin) m->session_begin(RRHK_SESSION_CLOCK);
    if (late) {
        /* Joining a match that runs: the state checked first, then loaded; the frames since it come as silent RUNs. */
        const uint8_t *body = NULL;
        size_t body_length = 0;
        const int64_t frame = check_state(m, u64(payload + 6 + options), &body, &body_length);
        if (frame < 0 || !(image_hooks(m) ? m->image_load(body, body_length) : m->snap_load(body, body_length))) {
            free(s.state_in); s.state_in = NULL; s.state_in_total = s.state_in_got = 0;
            refuse(RRHK_REFUSED_SNAPSHOT, "late");
            return false;
        }
        s.live = (uint32_t)frame;
        s.last_run = frame ? (uint32_t)frame - 1 : 0;
        free(s.state_in); s.state_in = NULL; s.state_in_total = s.state_in_got = 0;
        rrhk_notice(rr_tr("Joining the match"), 2500);
    }
    if (watching) rrhk_notice(rr_tr("Watching the match"), 3000);
    /* The host's options as the match plays them (SETUP's applied): a change of them later is the host's (relaunch). */
    if (!s.guest && has_options(m)) {
        s.match_options_length = all_options(m, s.match_options, sizeof s.match_options);
        s.options_known = s.match_options_length <= sizeof s.match_options;
    }
    if (s.guest && rrhk_pad_keys_differ()) rrhk_notice(rr_tr("The host's pad keys are used in this match"), 4500);
    s.setup = true;
    fprintf(stderr, "[session] started: seat %u, %u ports, ring %u, %s; physical latency unmeasured\n",
            seat + 1, ports, depth, s.guest ? "guest" : "host");
    return true;
}

/* ---- one iteration ---- */

static void effects(const RrhkMachine *m, bool allowed) {
    (void)allowed;                    /* in a session, never: the host writes its save back at the end (commit_save) */
    if (m->side_effects) m->side_effects(false);
}

/* The host's save, written back once when the match ends cleanly: the machine's in-memory save to its own file (the adapter
 * writes atomically and keeps a backup). Never on a guest, never after a desync, a refused boot or a lost connection. */
static void commit_save(const RrhkMachine *m) {
    /* Not before frame 0 ran: a refused boot, or a match stopped before its start (the worker's neutral "ended" for those),
     * leaves the host's file as it was (the msx and md specialists' finding). */
    if (!s.setup || s.guest || s.committed || !m || s.live == 0) return;
    if (!m->session_save_commit) {
        /* An adapter without the hook yet: the host's side effects come back on, so the machine writes its save at its exit
         * as it does alone (its own way, not the atomic write with a backup the hook promises). */
        if (m->side_effects) m->side_effects(true);
        s.committed = true;
        return;
    }
    s.committed = true;
    const bool ok = m->session_save_commit();
    fprintf(stderr, "[session] the host's save %s\n", ok ? "was written back" : "could not be written back");
    rrhk_notice(ok ? rr_tr("Save updated") : rr_tr("Save not updated"), 2500);
}

/* A word from the network is cleaned as the local path cleans its own (rrhk_local_pad_word): only the machine's action bits
 * are kept, and opposite directions held together cancel. A peer can then never hand the machine a word no pad could make
 * (security review K1). */
static uint16_t clean_word(const RrhkMachine *m, uint16_t word) {
    uint16_t valid = 0;
    for (int a = 0; a < m->action_count; ++a) valid |= m->actions[a].bit;
    word &= valid;
    const uint16_t left = m->actions[m->left].bit, right = m->actions[m->right].bit;
    const uint16_t up = m->actions[m->up].bit, down = m->actions[m->down].bit;
    if ((word & (left | right)) == (left | right)) word &= (uint16_t)~(left | right);
    if ((word & (up | down)) == (up | down)) word &= (uint16_t)~(up | down);
    return word;
}

static bool set_ports(const RrhkMachine *m, const uint8_t *payload, uint16_t length) {
    const unsigned count = payload[5];
    const bool sticks = (payload[4] & RRHK_RUN_AXES) != 0, typed = (payload[4] & RRHK_RUN_KEYS) != 0;
    const bool aimed = (payload[4] & RRHK_RUN_POINTER) != 0;
    const unsigned keys_at = 6u + 2u * count + (sticks ? RRHK_AXES * count : 0u);
    const unsigned pointers_at = keys_at + (typed ? RRHK_KEY_BYTES : 0u);
    if (count > RRHK_MAX_PLAYERS || length != pointers_at + (aimed ? RRHK_POINTER_BYTES * count : 0u)) return false;
    /* Every port's pointer (session ABI 10), cleaned as this PC's own (pointer_unpack); a machine without a gun or a
     * mouse ignores them. A RUN without them leaves every pointer off the picture, at rest. */
    s.pointers_on = aimed && (m->pointer || m->session_mouse);
    s.pointer_count = s.pointers_on ? count : 0;
    for (unsigned p = 0; p < RRHK_MAX_PLAYERS; ++p)
        s.pointers[p] = s.pointers_on && p < count ? pointer_unpack(payload + pointers_at + RRHK_POINTER_BYTES * p) :
                                                     (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    /* The host's keys (a computer whose keyboard mode the host turned on): typed on every seat this frame. A machine without a
     * keyboard never gets them (its adapter has no session_keys). */
    s.keys_on = typed && m->session_keys;
    if (s.keys_on) memcpy(s.keys, payload + keys_at, RRHK_KEY_BYTES); else memset(s.keys, 0, sizeof s.keys);
    memset(s.ports, 0, sizeof s.ports);
    memset(s.axes, 0, sizeof s.axes);
    for (unsigned p = 0; p < count; ++p)
        s.ports[p] = clean_word(m, (uint16_t)(payload[6 + 2 * p] | payload[7 + 2 * p] << 8));
    if (sticks && m->analog_sticks)      /* a machine without sticks ignores them (its words are all it reads) */
        for (unsigned p = 0; p < count; ++p)
            for (int a = 0; a < RRHK_AXES; ++a) {
                const int8_t value = (int8_t)payload[6 + 2 * count + RRHK_AXES * p + a];
                s.axes[p][a] = value < -127 ? -127 : value;     /* symmetric, as the kit's own sticks */
            }
    return true;
}

bool rrhk_session_pointer(int port, RrhkPointer *pointer) {
    const bool known = rrhk_session_on && s.pointers_on && port >= 0 && (unsigned)port < s.pointer_count;
    *pointer = known ? s.pointers[port] : (RrhkPointer){.x = -1, .y = -1, .offscreen = true};
    return known;
}

/* The gun this seat holds, -1: none or not known yet. As seat_map.pointers maps them: one controller per player, gun g is
 * seat g's; in turns, the holder's; with everyone on the shared controls (or not said yet), nobody's alone. */
static int own_gun(const RrhkMachine *m) {
    const int guns = m->pointer_players >= 2 ? 2 : 1;
    if (s.link || s.seat < 0) return -1;
    if (s.sharing == RRHK_SHARING_TURNS) return s.holder >= 0 && s.holder == s.seat ? 0 : -1;
    return s.sharing == RRHK_SHARING_PER_PLAYER && s.seat < guns ? s.seat : -1;
}

bool rrhk_session_no_gun(void) {
    return rrhk_session_on && !s.link && s.sharing == RRHK_SHARING_PER_PLAYER && s.seat >= (rrhk.machine->pointer_players >= 2 ? RRHK_MATCH_GUNS : 1);
}
int rrhk_session_own_port(void) {
    return !s.link && s.sharing == RRHK_SHARING_PER_PLAYER && s.seat >= 0 && s.seat < RRHK_MAX_PLAYERS ? s.seat : 0;
}

/* The guns of the frame about to run (session ABI 10), given to the machine before every frame, silent ones included
 * (rrhk_pointer_apply); never this PC's aim. Gun g is port g's pointer (Arthur, 28 Nov 2026): one gun turn by turn, the
 * holder's (the RUN's one port); one gun and a pad, seat 1's; two guns, seat 1's and seat 2's. The reticle of the gun this
 * seat holds is drawn at this PC's aim as last sent (G5 of the 28 Nov review): display only, the others' at the RUN's. */
static void aim(const RrhkMachine *m) {
    if (!rrhk_gun_plugged()) return;
    const int own = own_gun(m);
    for (int gun = 0; gun < (m->pointer_players >= 2 ? 2 : 1); ++gun) {
        RrhkPointer pointer;
        rrhk_session_pointer(gun, &pointer);
        rrhk_pointer_apply(gun, pointer);
        rrhk_pointer_show(gun, gun == own && s.aim_local ? &s.aim_shown : NULL);
    }
}

/* A port's sticks as the machine reads them (-32766..32766: 258 per step of the int8 the session carries). */
void rrhk_session_axes(int port, int16_t axes[RRHK_AXES]) {
    for (int a = 0; a < RRHK_AXES; ++a)
        axes[a] = port >= 0 && port < RRHK_MAX_PLAYERS ? (int16_t)(s.axes[port][a] * 258) : 0;
}

/* This PC's sticks for LOCAL: the gamepad's (after its dead zone), with the machine's stick-from-key actions folded in, as
 * int8 (the original pads' precision: a DualShock and an N64 stick are 8-bit). */
static void local_axes(const RrhkMachine *m, uint64_t input_frame, int8_t out[RRHK_AXES]) {
    int16_t axes[RRHK_AXES];
    rrhk_local_pad_axes(0, input_frame, axes);
    if (m->stick_actions) {
        static const int axis[4] = {RRHK_AXIS_LX, RRHK_AXIS_LX, RRHK_AXIS_LY, RRHK_AXIS_LY};
        static const int16_t edge[4] = {-32767, 32767, -32767, 32767};
        for (int i = 0; i < 4; ++i)
            if (m->stick_actions[i] >= 0 && m->stick_actions[i] < m->action_count && rrhk_action_held(0, m->stick_actions[i]))
                axes[axis[i]] = edge[i];
    }
    for (int a = 0; a < RRHK_AXES; ++a) {
        const int value = axes[a] >= 0 ? (axes[a] + 129) / 258 : -((-axes[a] + 129) / 258);
        out[a] = (int8_t)(value > 127 ? 127 : value < -127 ? -127 : value);
    }
}

/* The session is over (lost, refused, stopped): the reason stays on screen about 3.5 s (events polled, pictures presented, no
 * frame run), then the game closes. Never a window that simply vanishes. */
#ifndef RRHK_SESSION_ENDING_MS      /* the self-tests build with a short one: the message is checked, not its 3.5 s */
#define RRHK_SESSION_ENDING_MS 3500
#endif
/* The in-game chat (rrhk_chat.inc, included at the end of this file). */
static bool chat_show(const uint8_t *payload, uint16_t length);
static void chat_turn(int turn, const char *name);
static void chat_slow(void);
static void chat_reset(void);

/* RUN_STATE_SAVE / RUN_STATE_LOAD, before the frame runs (live, or again in a silent frame after a correction). */
/* ---- a match that runs, joined late (session ABI 11) ---- */

/* EXPORT: the state before `frame` (now, or the ring's snapshot of it), behind the kit's header, in STATE_OUT chunks. */
static bool export_state(const RrhkMachine *m, const uint8_t *payload, uint16_t length) {
    const size_t bound = image_bound_of(m);
    if (length != 12 || s.guest || !bound) { refuse(RRHK_REFUSED_SNAPSHOT, "export"); return false; }
    const uint32_t frame = u32(payload);
    const size_t head = RRHK_STATE_HEADER + s.machine_name_length;
    if (bound > RRHK_SESSION_MAX_STATE - head) { refuse(RRHK_REFUSED_SNAPSHOT, "export"); return false; }
    uint8_t *image = (uint8_t *)malloc(head + bound);
    if (!image) { refuse(RRHK_REFUSED_SNAPSHOT, "memory"); return false; }
    size_t n = 0;
    const bool portable = image_hooks(m);
    if (frame == s.live) {
        n = portable ? m->image_save(image + head, bound) : m->snap_save(image + head, bound);
    } else if (s.ring) {
        const unsigned slot = frame % s.depth;
        if (s.slot_used[slot] && s.slot_frame[slot] == frame && !portable && s.slot_len[slot] <= bound) {
            memcpy(image + head, s.ring + (size_t)slot * s.slot_size, s.slot_len[slot]);
            n = s.slot_len[slot];
        } else if (s.slot_used[slot] && s.slot_frame[slot] == frame && portable) {
            /* The portable state of an older frame: the machine goes back to that frame's snapshot, says it, and comes back
             * to the live state exactly (all in this process; a failure anywhere is a refused export and the live state). */
            const size_t live_bound = m->snap_bound();
            uint8_t *live = (uint8_t *)malloc(live_bound ? live_bound : 1);
            const size_t live_length = live ? m->snap_save(live, live_bound) : 0;
            if (live_length && m->snap_load(s.ring + (size_t)slot * s.slot_size, s.slot_len[slot]))
                n = m->image_save(image + head, bound);
            if (live_length && !m->snap_load(live, live_length)) {
                free(live); free(image);
                refuse(RRHK_REFUSED_SNAPSHOT, "export");
                return false;                               /* the live state could not come back: the session ends */
            }
            free(live);
        }
    }
    if (!n || n > bound) { free(image); refuse(RRHK_REFUSED_SNAPSHOT, "export"); return true; }    /* the match goes on */
    memcpy(image, RRHK_STATE_MAGIC, 4);
    put16(image + 4, RRHK_SESSION_ABI);
    put16(image + 6, (uint16_t)head);
    put32(image + 8, frame);
    put32(image + 12, (uint32_t)bound);
    put32(image + 16, (uint32_t)n);
    memcpy(image + 20, payload + 4, 8);                                 /* the match token, as the worker gave it */
    put32(image + 28, fnv1a(image + head, n));
    image[32] = (uint8_t)s.machine_name_length;
    memcpy(image + 33, s.machine_name, s.machine_name_length);
    const size_t total = head + n;
    bool ok = true;
    for (size_t at = 0; ok && at < total; at += RRHK_SESSION_SAVE_CHUNK) {
        uint8_t chunk[8 + RRHK_SESSION_SAVE_CHUNK];
        const size_t part = total - at < RRHK_SESSION_SAVE_CHUNK ? total - at : RRHK_SESSION_SAVE_CHUNK;
        put32(chunk, (uint32_t)total); put32(chunk + 4, (uint32_t)at);
        memcpy(chunk + 8, image + at, part);
        ok = send_message(RRHK_MSG_STATE_OUT, chunk, 8 + part);
    }
    free(image);
    return ok;
}

static bool match_state(const RrhkMachine *m, uint8_t flags, bool live) {
    if (flags & RRHK_RUN_STATE_SAVE) {
        const size_t n = s.state ? m->snap_save(s.state, s.state_size) : 0;
        if (!n) return false;
        s.state_len = n; s.state_used = true;
        if (live) rrhk_notice(rr_tr("State saved by the host"), 1800);
    } else if (flags & RRHK_RUN_STATE_LOAD) {
        if (!s.state || !s.state_used || !m->snap_load(s.state, s.state_len)) return false;
        if (live) rrhk_notice(rr_tr("State loaded by the host"), 1800);
    }
    return true;
}

static int ending(const char *message, uint16_t reason) {
    if (!s.ending_until) {
        s.exit_reason = reason;
        rrhk_notice(message, RRHK_SESSION_ENDING_MS + 500);
        s.ending_until = SDL_GetTicks64() + RRHK_SESSION_ENDING_MS;    /* nothing more is read; EXIT is sent at close */
    }
    return 0;
}
static int lost(RrhkRun *run, const char *why) {
    (void)run;
    fprintf(stderr, "[session] %s\n", why);
    return ending(rr_tr("Connection to Retro-Recomp lost"), RRHK_EXIT_LOST);
}

int rrhk_session_frame(RrhkRun *run, uint64_t input_frame) {
    const RrhkMachine *m = run->machine;
    uint8_t payload[RRHK_SESSION_MAX_PAYLOAD];
    if (s.ending_until) return SDL_GetTicks64() >= s.ending_until ? -1 : 0;
    if (!s.setup) {
        /* No frame before SETUP; the loop keeps polling events and presenting meanwhile. */
        pump();
        if (s.broken) return lost(run, "the pipe is closed");
        uint16_t length = 0;
        const uint16_t type = take(payload, &length);
        if (s.broken) return lost(run, "a message broke the rules");
        if (type == RRHK_MSG_SETUP) {
            if (setup(m, payload, length)) return 0;
            fprintf(stderr, "[session] the setup was refused\n");
            return ending(rr_tr("Connection to Retro-Recomp lost"), RRHK_EXIT_FAILED);
        }
        if (type == RRHK_MSG_SAVE_IN) {
            /* The host's save image, in order, before SETUP (a guest). */
            if (length < 8) return lost(run, "a SAVE_IN broke the rules");
            const uint32_t total = u32(payload), offset = u32(payload + 4), n = length - 8u;
            if (total > RRHK_SESSION_MAX_SAVE || n > RRHK_SESSION_SAVE_CHUNK || offset != s.save_got || offset + n > total ||
                (s.save_in && total != s.save_total) || (!total && n))
                return lost(run, "a SAVE_IN broke the rules");
            if (!s.save_in && total) {
                s.save_in = (uint8_t *)malloc(total);
                if (!s.save_in) return lost(run, "no memory for the host's save");
                s.save_total = total;
            }
            if (n) memcpy(s.save_in + offset, payload + 8, n);
            s.save_got += n;
            return 0;
        }
        if (type == RRHK_MSG_STATE_IN) {
            /* The state a late player starts from, in order, before SETUP (session ABI 11). */
            if (length < 8) return lost(run, "a STATE_IN broke the rules");
            const uint32_t total = u32(payload), offset = u32(payload + 4), n = length - 8u;
            if (!total || total > RRHK_SESSION_MAX_STATE || n > RRHK_SESSION_SAVE_CHUNK || offset != s.state_in_got ||
                offset + n > total || (s.state_in && total != s.state_in_total))
                return lost(run, "a STATE_IN broke the rules");
            if (!s.state_in) {
                s.state_in = (uint8_t *)malloc(total);
                if (!s.state_in) return lost(run, "no memory for the state");
                s.state_in_total = total;
            }
            memcpy(s.state_in + offset, payload + 8, n);
            s.state_in_got += n;
            return 0;
        }
        if (type) return lost(run, "a message before the setup");
        if (SDL_GetTicks64() >= s.setup_until) return lost(run, "no setup from Retro-Recomp");
        wait_input(4);
        return 0;
    }
    /* Session ABI 9: the host changed a run-changing option (a row, its key, a run-changing page) once its menu is closed. It
     * runs no frame with it: it says it to the worker, which starts the match again for everyone with the new options. */
    if (!s.guest && s.options_known && !s.relaunching && !rrhk.menu && has_options(m)) {
        char now[RRHK_SESSION_MAX_OPTIONS];
        const size_t n = all_options(m, now, sizeof now);
        if (n <= sizeof now && (n != s.match_options_length || memcmp(now, s.match_options, n))) {
            uint8_t out[2 + RRHK_SESSION_MAX_OPTIONS];
            put16(out, (uint16_t)n);
            memcpy(out + 2, now, n);
            if (!send_message(RRHK_MSG_RELAUNCH, out, 2 + n)) return lost(run, "the pipe is closed");
            s.relaunching = true;
            fprintf(stderr, "[session] the host changed an option: the match starts again\n");
            rrhk_notice(rr_tr("The game restarts for everyone with the new option"), 4000);
        }
    }
    if (s.relaunching) {
        /* Until the worker's STOP: no frame runs (a RUN already on its way is not run), events and pictures go on. */
        pump();
        if (s.broken) return lost(run, "the pipe is closed");
        for (;;) {
            uint16_t length = 0;
            const uint16_t type = take(payload, &length);
            if (s.broken) return lost(run, "a message broke the rules");
            if (!type) break;
            if (type == RRHK_MSG_STOP)
                return ending(rr_tr("The game restarts for everyone with the new option"), RRHK_EXIT_STOPPED);
            if (type == RRHK_MSG_CHAT_SHOW && !chat_show(payload, length)) return lost(run, "a CHAT_SHOW broke the rules");
        }
        wait_input(4);
        return 0;
    }
    /* The system bits are read every iteration: a menu opened asks everyone to pause, and closing it (while the session is
     * paused, so no RUN comes) is reported again for the same frame, with the same word; the worker takes the latest. */
    /* The host types (session ABI 9): its keyboard mode is on, no menu, capture or chat holds the keys. A guest never types. */
    uint8_t typed[RRHK_KEY_BYTES];
    const bool typing = m->session_keys && !s.guest && !(rrhk.menu || rrhk.capturing || rrhk_chat_holds_word()) &&
                        m->session_keys(typed);
    const uint16_t system = (uint16_t)((rrhk.menu || rrhk.paused ? RRHK_SYS_PAUSE : 0) |
                                       (s.restart_pending ? RRHK_SYS_RESTART : 0) |
                                       (s.state_pending == 1 ? RRHK_SYS_STATE_SAVE : s.state_pending == 2 ? RRHK_SYS_STATE_LOAD : 0) |
                                       (typing ? RRHK_SYS_KEYBOARD : 0) | s.turns_pending);
    if (!s.local_sent || system != s.system_sent) {
        /* A menu's keys and buttons never reach the game: while one is open (or a binding is being captured), this PC
         * sends the neutral word. */
        if (!s.local_sent) {
            const bool neutral = rrhk.menu || rrhk.capturing || rrhk_chat_holds_word();
            s.word_sent = neutral ? 0 : rrhk_local_pad_word(0, input_frame);
            memset(s.axes_sent, 0, sizeof s.axes_sent);
            if (m->analog_sticks && !neutral) local_axes(m, input_frame, s.axes_sent);
            if (typing) memcpy(s.keys_sent, typed, sizeof s.keys_sent); else memset(s.keys_sent, 0, sizeof s.keys_sent);
            /* This PC's aim (its player is player 1 of its own PC: the mouse or pad 1, rrhk_pointer_local) or its computer's
             * mouse movement; at rest while neutral. The RUN says which gun it becomes. */
            RrhkPointer mine = {.x = -1, .y = -1, .offscreen = true};
            if (rrhk_gun_plugged()) {
                const RrhkPointer read = rrhk_pointer_local(0, s.word_sent, input_frame);
                if (run->win) rrhk_pointer_cursor(run->win);
                if (!neutral) mine = read;
                s.aim_shown = mine; s.aim_local = !neutral;
            } else if (m->session_mouse) {
                RrhkPointer moved = {0};
                if (m->session_mouse(&moved) && !neutral) { mine = moved; mine.offscreen = false; }
            }
            pointer_pack(mine, s.pointer_sent);
        }
        uint8_t local[8 + RRHK_AXES + RRHK_KEY_BYTES + RRHK_POINTER_BYTES];
        size_t local_length = 8;
        put32(local, s.live);
        put16(local + 4, s.word_sent);
        put16(local + 6, system);
        if (m->analog_sticks) { memcpy(local + local_length, s.axes_sent, RRHK_AXES); local_length += RRHK_AXES; }
        if (m->session_keys) { memcpy(local + local_length, s.keys_sent, RRHK_KEY_BYTES); local_length += RRHK_KEY_BYTES; }
        if (m->pointer || m->session_mouse) {
            memcpy(local + local_length, s.pointer_sent, RRHK_POINTER_BYTES); local_length += RRHK_POINTER_BYTES;
        }
        if (!send_message(RRHK_MSG_LOCAL, local, local_length)) return lost(run, "the pipe is closed");
        s.local_sent = true; s.system_sent = system;
    }
    /* Wait for the live frame at most three quarters of a frame, then show the last picture and come back. */
    const unsigned budget = m->frame_seconds > 0.0 ? (unsigned)(m->frame_seconds * 750.0) : 12;
    const Uint64 until = SDL_GetTicks64() + budget;
    for (;;) {
        pump();
        if (s.broken) return lost(run, "the pipe is closed");
        uint16_t length = 0;
        const uint16_t type = take(payload, &length);
        if (s.broken) return lost(run, "a message broke the rules");
        if (!type) {
            if (s.paused) {
                char text[96];
                snprintf(text, sizeof text, rr_tr("Paused by %s"), s.paused_by);
                rrhk_notice(text, 500);
                return 0;
            }
            const Uint64 now = SDL_GetTicks64();
            if (now >= until) return 0;
            wait_input((unsigned)(until - now));
            continue;
        }
        switch (type) {
        case RRHK_MSG_RUN: {
            if (length < 6 || !set_ports(m, payload, length)) return lost(run, "a RUN broke the rules");
            const uint32_t frame = u32(payload);
            /* A restart is over once the next frame comes: a driven machine that closed and opened its shell is back, and one
             * that restarts in place (the MSX) never closed it. Left set, a later close would be taken for a restart's (no
             * EXIT, no save written back: the msx specialist's finding). */
            s.restarting = false;
            if (payload[4] & ~(RRHK_RUN_SILENT | RRHK_RUN_RESET | RRHK_RUN_STATE_SAVE | RRHK_RUN_STATE_LOAD | RRHK_RUN_AXES |
                               RRHK_RUN_KEYS | RRHK_RUN_POINTER))
                return lost(run, "a RUN with unknown flags");
            if (payload[4] & RRHK_RUN_SILENT) {
                /* Re-simulation after a LOAD: frames in order, up to the one before the live frame. */
                if (!s.ring && !s.late) { refuse(RRHK_REFUSED_COMMAND, "silent"); return lost(run, "a silent frame without snapshots"); }
                if (frame != s.live) return lost(run, "a silent RUN out of order");
                s.silent = true; effects(m, false);
                if (payload[4] & RRHK_RUN_RESET) {                 /* the host's restart, run again after a correction */
                    m->reset();
                    if (m->driven) s.restarting = true;    /* its shell closes after this frame and opens again: not the end */
                }
                if (!match_state(m, payload[4], false)) {           /* the host's F8 / F9, run again after a correction */
                    s.silent = false; effects(m, true);
                    refuse(RRHK_REFUSED_SNAPSHOT, "state");
                    return lost(run, "the match's state could not be saved or loaded");
                }
                aim(m);                                             /* this frame's gun, after the state it starts from */
                if (m->driven) {
                    /* A driven machine: its guest runs the frame when rrhk_frame_done returns, and calls it again at the
                     * frame's end, where rrhk_session_silent_done ends it (no picture, no pacing, its sound dropped:
                     * own_audio machines push nothing while rrhk_session_silent() is true). */
                    s.driven_silent = true;
                    s.last_run = frame;
                    s.live = frame + 1;
                    if (s.late) s.local_sent = false;   /* catching up: the frame to report moved on (see below) */
                    return 2;
                }
                const bool ok = m->run_frame(s.ports[0], reads_port2(m) ? s.ports[1] : 0);   /* as the live frame */
                rrhk_audio_discard(run);
                s.silent = false; effects(m, true);
                if (!ok) return lost(run, "the machine stopped");
                s.last_run = frame;
                s.live = frame + 1;
                /* A late player catching up: its LOCAL is of the frame it will run live, so the one sent for the image's frame
                 * no longer counts. Reported again for the new frame, the last one reaches the worker as the first live
                 * frame's (its first own record). A correction's silent frames go back to the same live frame: unchanged. */
                if (s.late) s.local_sent = false;
                break;
            }
            if (frame != s.live) return lost(run, "a RUN for another frame");
            s.late = false;                                     /* caught up: from here the frames are live */
            if (payload[4] & RRHK_RUN_RESET) {
                /* The host's restart, at the same frame on every seat: the machine restarts, then this frame runs (a driven
                 * machine unwinds after it, as Shift+F1 does alone). */
                m->reset(); rrhk_audio_pause_output(run);
                rrhk_notice(rr_tr("Restarted by the host"), 1800);
                if (m->driven) s.restarting = true;    /* its shell closes after this frame and opens again: not the end */
            }
            if (!match_state(m, payload[4], true)) {
                refuse(RRHK_REFUSED_SNAPSHOT, "state");
                return lost(run, "the match's state could not be saved or loaded");
            }
            if (payload[4] & RRHK_RUN_STATE_LOAD) rrhk_audio_pause_output(run);
            aim(m);
            s.last_run = frame;
            return 1;
        }
        case RRHK_MSG_SAVE: case RRHK_MSG_LOAD: {
            if (length != 4 || !s.ring) { refuse(RRHK_REFUSED_SNAPSHOT, "ring"); return lost(run, "a snapshot without a ring"); }
            const uint32_t frame = u32(payload);
            const unsigned slot = frame % s.depth;
            uint8_t *data = s.ring + (size_t)slot * s.slot_size;
            if (type == RRHK_MSG_SAVE) {
                const size_t n = m->snap_save(data, s.slot_size);
                if (!n) { refuse(RRHK_REFUSED_SNAPSHOT, "save"); return lost(run, "a snapshot could not be taken"); }
                s.slot_frame[slot] = frame; s.slot_len[slot] = n; s.slot_used[slot] = true;
            } else {
                if (!s.slot_used[slot] || s.slot_frame[slot] != frame || !m->snap_load(data, s.slot_len[slot])) {
                    refuse(RRHK_REFUSED_SNAPSHOT, "load");
                    return lost(run, "a snapshot could not be loaded");
                }
                /* The frames after it are run again (silent, then live) before the next live frame. */
                s.live = frame;
            }
            break;
        }
        case RRHK_MSG_EXPORT:
            if (!export_state(m, payload, length)) return lost(run, "the state could not be sent");
            break;
        case RRHK_MSG_DIGEST: {
            uint8_t out[12];
            const uint64_t digest = m->digest ? m->digest() : 0;
            put32(out, s.last_run);
            put32(out + 4, (uint32_t)digest); put32(out + 8, (uint32_t)(digest >> 32));
            send_message(RRHK_MSG_DIGEST_OF, out, sizeof out);
            break;
        }
        case RRHK_MSG_PAUSE:
            if (length < 2 || length != 2u + payload[1]) return lost(run, "a PAUSE broke the rules");
            s.paused = payload[0] != 0;
            copy_name(s.paused_by, sizeof s.paused_by, payload + 2, payload[1]);
            if (!s.paused) rrhk_notice(rr_tr("Resumed"), 1200);
            break;
        case RRHK_MSG_NOTICE: {
            if (length < 3 || length != 3u + payload[2]) return lost(run, "a NOTICE broke the rules");
            char name[24], text[128];
            copy_name(name, sizeof name, payload + 3, payload[2]);
            const uint16_t code = (uint16_t)(payload[0] | payload[1] << 8);
            /* The code chooses a catalogue string; only the name comes from the pipe. */
            if (code == RRHK_NOTICE_TURN || code == RRHK_NOTICE_YOUR_TURN) { chat_turn(code == RRHK_NOTICE_YOUR_TURN ? 2 : 1, name); break; }
            if (code == RRHK_NOTICE_CHAT_SLOW) { chat_slow(); break; }
            if (code == RRHK_NOTICE_SEAT) {                  /* a spectator invited to play: the argument is its port, as text */
                s.watching = false;
                snprintf(text, sizeof text, rr_tr("You are player %s now"), name);
                rrhk_notice(text, 3000);
                break;
            }
            if (code == RRHK_NOTICE_WAITING) snprintf(text, sizeof text, rr_tr("Waiting for %s"), name);
            else if (code == RRHK_NOTICE_LEFT) snprintf(text, sizeof text, rr_tr("%s left the game"), name);
            else snprintf(text, sizeof text, "%s", rr_tr("Resumed"));
            rrhk_notice(text, 1800);
            break;
        }
        case RRHK_MSG_TURNS: {
            /* Who plays the shared controls (session ABI 9): kept for the badge and the F2 tiles; the notices of a change
             * come as NOTICE_TURN / NOTICE_YOUR_TURN. */
            if (length < 3 || payload[0] > RRHK_SHARING_LINK || payload[2] > RRHK_MAX_PLAYERS ||
                (payload[1] != 0xff && payload[1] >= payload[2]))
                return lost(run, "a TURNS broke the rules");
            size_t at = 3;
            char names[RRHK_MAX_PLAYERS][RRHK_CHAT_MAX_NAME + 1];
            memset(names, 0, sizeof names);
            for (unsigned i = 0; i < payload[2]; ++i) {
                if (at >= length || payload[at] > RRHK_CHAT_MAX_NAME || at + 1u + payload[at] > length)
                    return lost(run, "a TURNS broke the rules");
                copy_name(names[i], sizeof names[i], payload + at + 1, payload[at]);
                at += 1u + payload[at];
            }
            if (at != length) return lost(run, "a TURNS broke the rules");
            s.sharing = payload[0]; s.holder = payload[1] == 0xff ? -1 : payload[1]; s.seats = payload[2];
            memcpy(s.seat_names, names, sizeof names);
            break;
        }
        case RRHK_MSG_CHAT_SHOW:
            if (!chat_show(payload, length)) return lost(run, "a CHAT_SHOW broke the rules");
            break;
        case RRHK_MSG_PACE: {
            if (length != 4) return lost(run, "a PACE broke the rules");
            const int32_t ppm = (int32_t)u32(payload);
            s.ppm = ppm > 20000 ? 20000 : ppm < -20000 ? -20000 : ppm;
            break;
        }
        case RRHK_MSG_STOP: {
            const uint16_t reason = length >= 2 ? (uint16_t)(payload[0] | payload[1] << 8) : 0;
            fprintf(stderr, "[session] stopped by Retro-Recomp (%u)\n", (unsigned)reason);
            if (reason == RRHK_STOP_ENDED || reason == RRHK_STOP_HOST_CLOSED) commit_save(m);
            return ending(reason == RRHK_STOP_DESYNC ? rr_tr("The games went out of step: the match stops") :
                          reason == RRHK_STOP_BOOT_MISMATCH ? rr_tr("Your game differs from the host's") :
                          reason == RRHK_STOP_RELAUNCH ? rr_tr("The host changed an option: the game restarts") :
                          reason == RRHK_STOP_RESTART ? rr_tr("The host restarts the game for everyone") :
                          rr_tr("The match is over"), RRHK_EXIT_STOPPED);
        }
        default:
            refuse(RRHK_REFUSED_COMMAND, "unknown");
            return lost(run, "an unknown message");
        }
    }
}

/* The end of a driven machine's silent frame (its guest called rrhk_frame_done): true when one had run, and the kit then
 * neither presents nor paces it. */
bool rrhk_session_silent_done(RrhkRun *run) {
    if (!s.driven_silent) return false;
    s.driven_silent = false;
    s.silent = false;
    effects(run->machine, true);
    rrhk_audio_discard(run);
    return true;
}

void rrhk_session_frame_done(RrhkRun *run, Uint64 cost_ticks) {
    uint8_t done[8];
    put32(done, s.live);
    put32(done + 4, (uint32_t)(run->frequency ? cost_ticks * 1000000u / run->frequency : 0));
    send_message(RRHK_MSG_DONE, done, sizeof done);
    ++s.live;
    if (s.system_sent & RRHK_SYS_RESTART) s.restart_pending = false;     /* the worker saw it in this frame's LOCAL */
    if (s.system_sent & (RRHK_SYS_PASS | RRHK_SYS_SHARE_ALL | RRHK_SYS_SHARE_TURNS)) s.turns_pending = 0;
    if (s.system_sent & (RRHK_SYS_STATE_SAVE | RRHK_SYS_STATE_LOAD)) s.state_pending = 0;
    s.local_sent = false;
}

void rrhk_session_close(RrhkRun *run, int reason) {
    if (!rrhk_session_on) return;
    if (s.restarting && !s.ending_until) { s.restarting = false; return; }      /* the shell opens again at once */
    if (!s.exit_reason && reason == RRHK_EXIT_CLOSED) commit_save(run ? run->machine : NULL);   /* the host quit its game */
    uint8_t out[2];
    /* The reason the session recorded when it ended (stopped, lost, refused) wins over the window's own (closed, failed). */
    put16(out, s.exit_reason ? s.exit_reason : (uint16_t)reason);
    send_message(RRHK_MSG_EXIT, out, sizeof out);
#ifdef _WIN32
    CloseHandle(s.in); CloseHandle(s.out);
#else
    close(s.in); close(s.out);
#endif
    s.in = s.out = RRHK_NO_PIPE;
    free(s.ring); s.ring = NULL; s.depth = 0;
    free(s.state); s.state = NULL; s.state_size = s.state_len = 0; s.state_used = false;     /* the match's state ends here */
    free(s.save_in); s.save_in = NULL; s.save_total = s.save_got = 0;                          /* and the host's save */
    free(s.hello_save); s.hello_save = NULL; s.hello_size = 0;
    free(s.state_in); s.state_in = NULL; s.state_in_total = s.state_in_got = 0; s.late = s.watching = false;
    chat_reset();
    rrhk_session_on = false;
}

#include "rrhk_chat.inc"
