/* PlayStation game: the player's disc appended to this executable, run on Beetle PSX (psx_session.c) with the player's BIOS
 * embedded as resource 104 (none: OpenBIOS, built into the core). Windowed play goes through the host kit
 * (adapters/rrhk_psx.c); the converter's checks run the same executable headless. Nothing is written unless asked for on the
 * command line, except the memory card of slot 1 in the game's data folder.
 * Original Retro-Recomp code, MIT; linked with Beetle PSX, the program is GPL-2.0 as a whole (licenses/beetle-psx.md). */
#define WIN32_LEAN_AND_MEAN
#include "platform_io.h"
#include "embedded_resources.h"
#ifdef _WIN32
#include <shellapi.h>
#else
#include <unistd.h>
#endif
#include <SDL.h>
#include <math.h>
#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "console16_state.h"
#include "retro16_state_config.h"
#include "psx_game.h"
#include "psx_session.h"
#include "runtime_feedback.h"
#include "save_set_aside.h"

/* Runtime hints: the instructions of main RAM or the BIOS that the game's native steps did not hold and the interpreter ran,
 * while the player records hints (F12). They are gathered by 16-byte block (the words run there, a mask of which, how often)
 * and handed to the bounded recorder at the end of the game, the most run first, so that its records go to the code that
 * counts: the next conversion makes them native steps after the same checks as the code its routes ran. Called by the core's
 * step hook (our anchored change of cpu.c). */
enum { HINT_SLOTS = 1 << 16 };
static int effects_allowed = 1;   /* multiplayer: a guest, or a frame run again, records nothing (RrhkMachine.side_effects) */
typedef struct { uint32_t block, words[4], count; uint8_t mask; } Hint;
static Hint *hints;
static unsigned hint_count;

/* --interpreted: every (physical address, word) the interpreter ran in this process, with its count (the
 * conversion lists them by address in its report, each with its reason). Exact, unlike the hints: a full table is said. */
enum { RAN_SLOTS = 1 << 18 };
typedef struct { uint32_t address, word; uint64_t count; } Ran;
static Ran *ran;
static unsigned ran_count;
static int ran_full;
static const char *interpreted_path;

static void ran_note(uint32_t physical, uint32_t instr) {
    if (!ran && !(ran = (Ran *)calloc(RAN_SLOTS, sizeof *ran))) { ran_full = 1; return; }
    for (unsigned slot = ((physical >> 2) * 2654435761u ^ instr * 40503u) & (RAN_SLOTS - 1), n = 0; n < RAN_SLOTS;
         ++n, slot = (slot + 1) & (RAN_SLOTS - 1)) {
        Ran *r = &ran[slot];
        if (!r->count) {
            if (ran_count >= RAN_SLOTS / 2) { ran_full = 1; return; }
            r->address = physical; r->word = instr; ran_count++;
        } else if (r->address != physical || r->word != instr) {
            continue;
        }
        r->count++;
        return;
    }
}

static int ran_order(const void *a, const void *b) {
    const Ran *x = (const Ran *)a, *y = (const Ran *)b;
    if (x->address != y->address) return x->address < y->address ? -1 : 1;
    return x->word < y->word ? -1 : x->word > y->word;
}

static int ran_write(void);

void rr_psx_fallback(uint32_t pc, uint32_t instr) {
    const uint32_t physical = pc & 0x1FFFFFFFu;
    if (interpreted_path) ran_note(physical, instr);
    if (!(physical < 0x200000u || physical - 0x1FC00000u < 0x80000u) || (physical & 3)) return;
    if (!rr_feedback_enabled() || !effects_allowed) return;
    if (!hints && !(hints = (Hint *)calloc(HINT_SLOTS, sizeof *hints))) return;
    const uint32_t block = physical & ~15u;
    const unsigned word = (physical >> 2) & 3;
    /* A block whose word differs (code loaded over other code) takes another slot: each variant is kept. */
    for (unsigned n = 0, slot = (block >> 4) * 2654435761u & (HINT_SLOTS - 1); n < 64; ++n, slot = (slot + 1) & (HINT_SLOTS - 1)) {
        Hint *h = &hints[slot];
        if (!h->count) {
            if (hint_count >= HINT_SLOTS / 2) return;
            h->block = block | 1u;   /* | 1: an empty slot matches no block */
            hint_count++;
        } else if (h->block != (block | 1u) || ((h->mask >> word) & 1 && h->words[word] != instr)) {
            continue;
        }
        h->words[word] = instr;
        h->mask |= (uint8_t)(1u << word);
        if (h->count != UINT32_MAX) h->count++;
        return;
    }
}

static int hint_order(const void *a, const void *b) {
    const Hint *x = (const Hint *)a, *y = (const Hint *)b;
    if (x->count != y->count) return x->count < y->count ? 1 : -1;
    return x->block < y->block ? -1 : x->block > y->block;
}

/* At the end of the game: the blocks to the recorder, the most run first (it keeps what fits and writes at exit). */
static void hints_finish(void) {
    if (!hints) return;
    if (rr_feedback_enabled()) {
        unsigned used = 0;
        for (unsigned n = 0; n < HINT_SLOTS; ++n) if (hints[n].count) hints[used++] = hints[n];
        qsort(hints, used, sizeof *hints, hint_order);
        for (unsigned n = 0; n < used; ++n) {
            uint8_t bytes[16];
            for (unsigned w = 0; w < 4; ++w)
                for (unsigned b = 0; b < 4; ++b) bytes[w * 4 + b] = (uint8_t)(hints[n].words[w] >> (8 * b));
            rr_feedback_note(RR_FB_PSX, hints[n].block & ~1u, hints[n].mask, bytes, 16);
        }
    }
    free(hints);
    hints = NULL;
    hint_count = 0;
}

int rr_psx_sdl_main(const char *title, int scale);

#define FNV_BASIS 14695981039346656037ull
#define FNV_PRIME 1099511628211ull
#define BIOS_RESOURCE 104
#define MAX_SCRIPT 65536

static RrPsxSession *session;

/* datas/ and the folder of `path` (datas/saves/, datas/ports/) beside the game, created on the first write. */
static void make_game_folders(const wchar_t *path) {
    for (int level = 2; level > 0; --level) {
        wchar_t folder[4096];
        wcsncpy(folder, path, 4095);
        folder[4095] = 0;
        for (int up = 0; up < level; ++up) {
            wchar_t *slash = wcsrchr(folder, L'/'), *back = wcsrchr(folder, L'\\');
            if (back > slash) slash = back;
            if (!slash) { if (!up) return; break; }     /* a bare name, or a path of one folder */
            *slash = 0;
        }
        rr_mkdir(folder);
    }
}
static unsigned frame;
static int headless, frames, scripted, diagnostics;
static const char *report_path, *trace_path, *save_path, *load_path, *capture_dir, *pack_override;
/* Evidence of the multiplayer digest (headless): --match plays as a multiplayer game does (the adapter's session_begin), --digests
 * writes "frame,digest" before the first frame, every 60 frames (the session's cadence) and after the last. */
static const char *digests_path;
static FILE *digests_file;
static int match_option;
static const char *match_values[8];   /* --session-option key=value: the host's values a session would push */
static int match_value_count;
void rr_psx_match_begin(void);   /* rrhk_psx.c: the session's start, without a session */
bool rr_psx_match_option(const char *key, const char *value);
#ifdef RR_PSX_OBSERVE
static const char *observe_path;
int rr_psx_observe_write(FILE *f);    /* psx_observe.c: the conversion's observing build only */
#endif
static unsigned save_at, capture_every = 600;
static int state_loaded, load_rejected, save_failed;
static FILE *trace_file;
static uint64_t pcm_hash = FNV_BASIS, image_hash = FNV_BASIS, samples, nonzero;
static unsigned nonuniform_frames;
static char fault[256];
/* A gun's row of a script: its position in the picture and its RR_PSX_GUN_* buttons (x < 0: off the picture). */
typedef struct { int x, y; unsigned buttons; } GunInput;
typedef struct { unsigned frame, pads[2]; GunInput gun[2]; } Input;
static Input *script;
static unsigned script_count, script_pos;
static uint16_t script_pads[2];
static GunInput script_guns[2] = {{-1, -1, RR_PSX_GUN_OFFSCREEN}, {-1, -1, RR_PSX_GUN_OFFSCREEN}};
/* The window's pointer of each gun port (rrhk_psx.c), as the script's rows */
static GunInput host_guns[2] = {{-1, -1, RR_PSX_GUN_OFFSCREEN}, {-1, -1, RR_PSX_GUN_OFFSCREEN}};
void rr_psx_host_gun(int port, int x, int y, unsigned buttons) {
    if (port >= 0 && port < 2) host_guns[port] = (GunInput){x, y, buttons};
}
static int16_t frame_audio[2 * 8192];
static FILE *pcm_file;   /* --pcm: the sound of every frame as the host receives it, raw 16-bit stereo (evidence) */
static size_t frame_audio_count, audio_read;
static wchar_t card_path[4096];
static uint64_t card_hash;
static uint8_t *host_card;   /* the match's card (session ABI 8), in memory: the host's, then the card as a reset found it */
static size_t host_card_size;
static int matched;          /* a multiplayer game: its card is the match's, never this PC's file again */
static int auto_disc = 1;    /* the automatic disc change (psx_session.c): the player's F2 row, --auto-disc; never in a match */
#define RR_PSX_CARD_LIMIT (128u * 1024u)   /* a card file's size; a backup keeps up to four times it, whatever the file holds */
static int card_option;     /* --card: a headless run reads and writes this card file as the window does its own (evidence) */
static unsigned card_notice; /* 0 nothing to say; 1 an unusable card file was set aside; 2 it could not be, saving is off */
unsigned rr_psx_card_notice(void) { return card_notice; }

RrPsxSession *rr_psx_host_session(void) { return session; }

static FILE *file_open(const char *path, const wchar_t *mode) {
    wchar_t name[4096];
    return rr_from_utf8(path, name, 4096) ? rr_fopen(name, mode) : NULL;
}

static int state_file(const char *path, int load) {
    wchar_t name[4096];
    return rr_from_utf8(path, name, 4096) && rr16_state_file(name, load != 0);
}

/* "frame p1 p2 [x1 y1 b1 [x2 y2 b2]]": the pad words (hex, the session's bits), held from that frame on; then, for a game with a
 * light gun, the gun of each port: its position in the picture (decimal pixels, x < 0 off the picture) and its buttons (hex,
 * RR_PSX_GUN_*). A row without a gun leaves the gun off screen, its buttons released. */
static int load_script(const char *path) {
    FILE *f = file_open(path, L"rb");
    if (!f) return 0;
    if (!(script = (Input *)calloc(MAX_SCRIPT, sizeof *script))) { fclose(f); return 0; }
    char line[256];
    unsigned last = 0;
    while (fgets(line, sizeof line, f)) {
        if (line[0] == '#' || line[0] == '\n' || line[0] == '\r') continue;
        if (script_count >= MAX_SCRIPT) { fclose(f); return 0; }
        Input *row = &script[script_count];
        row->gun[0] = row->gun[1] = (GunInput){-1, -1, RR_PSX_GUN_OFFSCREEN};
        const int got = sscanf(line, "%u %x %x %d %d %x %d %d %x", &row->frame, &row->pads[0], &row->pads[1],
                               &row->gun[0].x, &row->gun[0].y, &row->gun[0].buttons, &row->gun[1].x, &row->gun[1].y,
                               &row->gun[1].buttons);
        if ((got != 3 && got != 6 && got != 9) || row->frame < last || row->pads[0] > 0xffff || row->pads[1] > 0xffff) {
            fclose(f);
            return 0;
        }
        last = row->frame;
        script_count++;
    }
    fclose(f);
    scripted = 1;
    return script_count != 0;
}

static uint64_t fnv(const void *data, size_t size, uint64_t h) {
    const uint8_t *p = (const uint8_t *)data;
    for (size_t i = 0; i < size; ++i) h = (h ^ p[i]) * FNV_PRIME;
    return h;
}

/* The memory card of slot 1 is written to the game's data folder when it changed (the core keeps it in memory). It is the raw
 * 128 KiB of the card (the .mcr form other programs read too). A file the game cannot use (another size, a folder, unreadable)
 * is moved aside whole to "<card>.unusable-N" and the game starts with the core's empty card; when it cannot be moved, it stays
 * untouched and nothing is saved this session. A card of the right size with damaged contents is the console's own case: the
 * BIOS or the game says so and offers to format it. */
static int card_write(const uint8_t *card, size_t size);
static void card_sync(int load) {
    size_t size = 0;
    uint8_t *card = rr_psx_card(session, &size);
    if (!card || !size || !card_path[0]) return;
    if (load) {
        uint8_t *read = (uint8_t *)malloc(size);
        if (!read) { card_path[0] = 0; card_notice = 2; return; }
        errno = 0;
        FILE *f = rr_fopen(card_path, L"rb");
        int usable = 0, present = f != NULL || (errno != 0 && errno != ENOENT);
        if (f) {
            usable = fread(read, 1, size, f) == size && fgetc(f) == EOF && !ferror(f);
            fclose(f);
        }
        if (usable) memcpy(card, read, size);
        free(read);
        if (present && !usable) {
            card_notice = rr_save_set_aside(card_path) ? 1 : 2;
            if (card_notice == 2) card_path[0] = 0;
            fprintf(stderr, card_notice == 1 ? "The memory card file could not be used: set aside, the game starts with an "
                                               "empty card.\n"
                                             : "The memory card file could not be used nor set aside: nothing is saved.\n");
        }
        card_hash = fnv(card, size, FNV_BASIS);
        return;
    }
    if (matched && !effects_allowed) return;   /* a match: no seat writes until the host's commit at its clean end */
    uint64_t h = fnv(card, size, FNV_BASIS);
    if (h == card_hash) return;
    if (card_write(card, size)) card_hash = h;
}

/* Bytes into a file whole: a temporary file beside it, then a rename over it (an interrupted write leaves the old file). */
static int file_replace(const wchar_t *path, const uint8_t *data, size_t size) {
    wchar_t temporary[4100];
    swprintf(temporary, 4100, L"%ls.tmp", path);
    FILE *f = rr_fopen(temporary, L"wb");
    if (!f) return 0;
    int ok = fwrite(data, 1, size, f) == size;
    ok = (fclose(f) == 0) && ok;
    return ok && rr_replace(temporary, path);
}

/* The card into its file (datas/ and datas/saves/ beside the game, created on the first write). */
static int card_write(const uint8_t *card, size_t size) {
    wchar_t folder[4096];
    make_game_folders(card_path);
    return file_replace(card_path, card, size);
}

/* --tty FILE (tests, off unless asked): what a program prints through the BIOS, as a console's serial TTY shows it: each
 * character of std_out_putchar (B3Dh), the function the BIOS's own printf, puts and putchar end in, in the order the CPU calls it
 * (as tools/psx_hardware_selftest.py's harness reads it). Test programs print their verdicts there (JaCzekanski's ps1-tests,
 * AmiDog's). */
static FILE *tty_file;
static void tty_call(unsigned function, const uint32_t regs[32]) {
    if (function == 0xB3D) fputc((int)(regs[4] & 0xFFu), tty_file);
}

/* --vram FILE [--vram-at FRAME] (tests): the console's VRAM after that frame (the last one by default), 1024 x 512 halfwords
 * little-endian, row by row (1 MiB), what a test program that draws is compared with. */
static const char *vram_path;
static unsigned vram_at;
static int vram_failed;
static void vram_dump(void) {
    uint16_t *vram = (uint16_t *)malloc(1024u * 512u * sizeof *vram);
    FILE *f = vram && rr_psx_vram(session, vram) ? file_open(vram_path, L"wb") : NULL;
    int okay = f != NULL;
    for (size_t n = 0; okay && n < 1024u * 512u; ++n)
        okay = fputc(vram[n] & 0xFF, f) != EOF && fputc(vram[n] >> 8, f) != EOF;
    if (f && fclose(f)) okay = 0;
    free(vram);
    if (!okay) vram_failed = 1;
}

/* One frame with the pads of the script or of the window; 0 when the machine stopped. */
/* The Analog button of each player, held for a few frames after a press of its key or button (the pad reads the press). */
enum { ANALOG_PRESS_FRAMES = 6 };
static int analog_held[2];
void rr_psx_host_analog(int player) { if (player >= 0 && player < 2) analog_held[player] = ANALOG_PRESS_FRAMES; }

int rr_psx_host_frame(const uint16_t pads[2], const int16_t axes[2][4]) {
    if (!session) return 0;             /* it could not be opened again: `fault` says why */
    unsigned words[2] = {pads[0], pads[1]};
    if (scripted) {
        while (script_pos < script_count && script[script_pos].frame <= frame) {
            script_pads[0] = (uint16_t)script[script_pos].pads[0];
            script_pads[1] = (uint16_t)script[script_pos].pads[1];
            script_guns[0] = script[script_pos].gun[0];
            script_guns[1] = script[script_pos].gun[1];
            script_pos++;
        }
        words[0] = script_pads[0];
        words[1] = script_pads[1];
    }
    {
        int width = 0, height = 0;
        double aspect = 0;
        rr_psx_picture(session, &width, &height, &aspect);
        for (int port = 0; port < 2; ++port) {
            /* a script aims in the picture's own pixels, the window in fractions of it (rrhk_psx.c, feed_gun) */
            const GunInput *gun = scripted ? &script_guns[port] : &host_guns[port];
            rr_psx_gun(session, port, gun->x, gun->y, scripted ? width : RR_PSX_GUN_SPAN, scripted ? height : RR_PSX_GUN_SPAN, gun->buttons);
        }
    }
    rr_psx_pad(session, 0, words[0], scripted || !axes ? NULL : axes[0]);
    rr_psx_pad(session, 1, words[1], scripted || !axes ? NULL : axes[1]);
    for (int p = 0; p < 2; ++p) {
        rr_psx_analog_button(session, p, analog_held[p] > 0);
        if (analog_held[p] > 0) analog_held[p]--;
    }
    if (rr_psx_frame(session) != 0) { snprintf(fault, sizeof fault, "%s", rr_psx_error(session)); return 0; }
    frame++;
    if (vram_path && vram_at && frame == vram_at) vram_dump();
    frame_audio_count = rr_psx_audio(session, frame_audio, sizeof frame_audio / sizeof frame_audio[0] / 2) * 2;
    if (pcm_file) fwrite(frame_audio, sizeof frame_audio[0], frame_audio_count, pcm_file);
    audio_read = 0;
    if (diagnostics) {
        RrPsxFrameInfo info;
        rr_psx_frame_info(session, &info);
        image_hash = (image_hash ^ info.video) * FNV_PRIME;
        pcm_hash = (pcm_hash ^ info.pcm) * FNV_PRIME;
        samples += info.samples;
        for (size_t n = 0; n < frame_audio_count; n++) nonzero += frame_audio[n] != 0;
        if (info.nonblack) nonuniform_frames++;
        if (trace_file)
            fprintf(trace_file, "%u,%016llx,%016llx,%016llx,%u,%d,%dx%d,%016llx,%016llx\n", frame, (unsigned long long)info.ram,
                    (unsigned long long)info.video, (unsigned long long)info.pcm, info.samples, info.audible, info.width,
                    info.height, (unsigned long long)info.cpu, (unsigned long long)info.vram);
    }
    if (save_path && save_at == frame && !state_file(save_path, 0)) save_failed = 1;
    if (capture_dir && !(frame % capture_every)) {
        char path[4096];
        int w, h;
        const uint32_t *pixels = rr_psx_picture(session, &w, &h, NULL);
        snprintf(path, sizeof path, "%s/frame-%06u.ppm", capture_dir, frame);
        FILE *image = file_open(path, L"wb");
        if (!image) { snprintf(fault, sizeof fault, "picture capture failed"); return 0; }
        fprintf(image, "P6\n%d %d\n255\n", w, h);
        const int pitch = rr_psx_picture_pitch(session);
        for (int i = 0; i < w * h; i++) {
            const uint32_t pixel = pixels[(size_t)(i / w) * pitch + i % w];
            unsigned char rgb[3] = {(unsigned char)(pixel >> 16), (unsigned char)(pixel >> 8), (unsigned char)pixel};
            fwrite(rgb, 1, 3, image);
        }
        if (fclose(image)) { snprintf(fault, sizeof fault, "picture capture failed"); return 0; }
    }
    if ((!headless || card_option) && !(frame % 300)) card_sync(0);
    return 1;
}

size_t rr_psx_take_audio(int16_t *out, size_t capacity) {
    size_t count = frame_audio_count - audio_read;
    if (count > capacity) count = capacity & ~(size_t)1;
    memcpy(out, frame_audio + audio_read, count * sizeof *out);
    audio_read += count;
    return count;
}
unsigned rr_psx_frame_index(void) { return frame; }

/* Multiplayer (hostkit_session.h; the adapter's session_save, session_save_put, session_begin, side_effects and digest). The
 * host's memory card travels to every seat for the match (the owner, 17 November 2026: the host's saves for the match; session
 * ABI 8): this PC's card as its file gave it (rr_psx_host_card_image, sent by a host), then the host's bytes put on every seat
 * before the boot digest (rr_psx_host_card_put; the host itself is handed nothing and keeps the card it sent). A guest plays on
 * them in memory and never writes its own file (side_effects off for the whole match); the host goes on saving to its own file,
 * as alone. No seat reads its card file again during the match: the host's restart carries the card as it is at that frame,
 * the same on every seat, into the machine started again. */
size_t rr_psx_host_card_image(void *out, size_t capacity) {
    size_t size = 0;
    const uint8_t *card = rr_psx_card(session, &size);
    if (!card || !size) return 0;
    if (!out) return size;
    if (capacity < size) return 0;
    memcpy(out, card, size);
    return size;
}
int rr_psx_host_card_put(const void *in, size_t size) {
    size_t have = 0;
    uint8_t *card = rr_psx_card(session, &have);
    if (!card || !in || size != have) return 0;
    if (!host_card && !(host_card = (uint8_t *)malloc(size))) return 0;
    memcpy(host_card, in, size);
    host_card_size = size;
    memcpy(card, in, size);
    return 1;
}
/* The match's card into the core: the one put or kept, else (the host, handed nothing) this seat's own as its file gave it. */
static void match_card(void) {
    size_t size = 0;
    uint8_t *card = rr_psx_card(session, &size);
    if (!card || !size) return;
    if (host_card && host_card_size == size) memcpy(card, host_card, size);
    else if (!host_card && (host_card = (uint8_t *)malloc(size)) != NULL) { memcpy(host_card, card, size); host_card_size = size; }
    card_hash = fnv(card, size, FNV_BASIS);   /* a write (the host's only) follows a change the game makes */
}
/* A reset in a match: the card as it is now goes into the machine started again. */
static void keep_match_card(void) {
    size_t size = 0;
    const uint8_t *card = rr_psx_card(session, &size);
    if (matched && card && host_card && size == host_card_size) memcpy(host_card, card, size);
}
/* The Analog button pressed while the seats waited for the match reaches no seat's first frames. */
void rr_psx_host_match(void) { matched = 1; analog_held[0] = analog_held[1] = 0; match_card(); if (session) rr_psx_auto_disc(session, 0); }
void rr_psx_host_auto_disc(int on) { auto_disc = on != 0; if (session) rr_psx_auto_disc(session, auto_disc && !matched); }
unsigned rr_psx_host_auto_changes(void) { return session ? rr_psx_auto_disc_changes(session) : 0; }
/* The host's card written back once when the match ends cleanly (RrhkMachine.session_save_commit; the owner, 19 November 2026:
 * « Oui, réécris la carte de l'hôte à la fin »): the card in memory, with the progress made together, into the host's own card
 * file, atomically; the file it replaces is kept as `<card>.bak` (one step). 1 written. */
int rr_psx_host_card_commit(void) {
    size_t size = 0;
    const uint8_t *card = rr_psx_card(session, &size);
    if (!card || !size || !card_path[0]) return 0;
    wchar_t backup[4100];
    swprintf(backup, 4100, L"%ls.bak", card_path);
    FILE *old = rr_fopen(card_path, L"rb");
    if (old) {
        uint8_t *bytes = (uint8_t *)malloc(4u * RR_PSX_CARD_LIMIT);
        const size_t got = bytes ? fread(bytes, 1, 4u * RR_PSX_CARD_LIMIT, old) : 0;
        const int whole = bytes && !ferror(old) && feof(old);
        fclose(old);
        const int kept = whole && file_replace(backup, bytes, got);
        free(bytes);
        if (!kept) return 0;   /* no backup, no write: the old file stays as it is */
    }
    if (!card_write(card, size)) return 0;
    card_hash = fnv(card, size, FNV_BASIS);
    return 1;
}
void rr_psx_host_effects(int allowed) { effects_allowed = allowed != 0; }
uint64_t rr_psx_host_digest(void) { return session ? rr_psx_digest(session) : 0; }

static int open_session(void);
/* The device of each port. A game with a choice (RR_PSX_GUN_CHOICE: 1 the gun by default, 2 the pad; one gun, which serves only part
 * of the game or sits beside a pad) starts with the player's, kept per game; a headless run, a check of the conversion, with the
 * default (--port1 or --port2 for a test). The choice is the port of the game's one gun: port 1, or port 2 beside port 1's pad (Die
 * Hard Trilogy 2: retrorecomp/psx_guns.py). */
#define GUN_PORT (RR_PSX_GUN1 ? 0 : 1)
static int plugged[2] = {GUN_PORT == 0 && RR_PSX_GUN_CHOICE == 2 ? RR_PSX_PAD : RR_PSX_GUN1,
                         GUN_PORT == 1 && RR_PSX_GUN_CHOICE == 2 ? RR_PSX_PAD : RR_PSX_GUN2};
static wchar_t port_path[4096];
int rr_psx_host_gun_plugged(void) { return plugged[0] != RR_PSX_PAD || plugged[1] != RR_PSX_PAD; }
/* The choice written for the next start (« port1=gun » or « port2=gun »); nothing is plugged (a match's host: the change comes with
 * the match started again). */
void rr_psx_host_keep_gun(int gun) {
    if (!RR_PSX_GUN_CHOICE || !port_path[0]) return;
    make_game_folders(port_path);
    FILE *f = rr_fopen(port_path, L"wb");
    if (!f) return;
    fprintf(f, "port%d=%s\n", GUN_PORT + 1, gun ? "gun" : "pad");
    fclose(f);
}
/* Plugged now, between two frames, for this run only. */
void rr_psx_host_plug_gun(int gun) {
    if (!RR_PSX_GUN_CHOICE) return;
    plugged[GUN_PORT] = gun ? (GUN_PORT ? RR_PSX_GUN2 : RR_PSX_GUN1) : RR_PSX_PAD;
    rr_psx_plug(session, GUN_PORT, plugged[GUN_PORT]);
    host_guns[GUN_PORT] = (GunInput){-1, -1, RR_PSX_GUN_OFFSCREEN};       /* unplugged with the trigger held: at rest */
}
static void load_gun_choice(void) {
    char word[8] = "";
    int port = 0;
    if (!RR_PSX_GUN_CHOICE || !rr_game_data_file(port_path, 4096, "ports", RR16_STATE_NAME, RR16_STATE_ROM, ".cfg")) return;
    FILE *f = rr_fopen(port_path, L"rb");
    if (!f) return;
    if (fscanf(f, "port%d=%7s", &port, word) == 2 && port == GUN_PORT + 1 && (!strcmp(word, "gun") || !strcmp(word, "pad")))
        rr_psx_host_plug_gun(word[0] == 'g');
    fclose(f);                          /* anything else (another port's line too): the default */
}
/* The renderer asked for (1.7.7): 1 the graphics card (Vulkan), 0 the CPU. A window starts with the card (the saved choice of F3 then
 * switches it at once); a headless run, a check of the conversion, draws with the CPU unless --gfx renderer=0 asks for the card. */
static int want_vulkan;
/* The disc in the drive at power-on: the console starts with the disc that is in it, so a restart keeps it. A game whose second disc is
 * a game of its own (Command & Conquer's Nod campaign, Resident Evil 2's Claire) starts by « Change disc », then Restart. */
static int start_disc;
int rr_psx_host_reset(void) {
    start_disc = session ? rr_psx_disc_next(session) : 0;
    card_sync(0);
    keep_match_card();
    rr_psx_close(session);
    session = NULL;
    frame = 0; script_pos = 0; memset(script_pads, 0, sizeof script_pads);
    frame_audio_count = audio_read = 0;
    return open_session();
}

/* The renderer, switched in play: the machine taken as a quick state, the session opened again with the other renderer, the state
 * given back (nothing to keep before the first frame). 1 done (the card may still be refused: rr_psx_renderer_note), 0 the session
 * could not open again (`fault`). */
static int reopen_session(void);
int rr_psx_host_set_renderer(int vulkan) {
    if (!session || want_vulkan == (vulkan != 0)) return session != NULL;
    want_vulkan = vulkan != 0;
    return reopen_session();
}

/* The session opened again on the same renderer, the machine carried as a quick state: a change Beetle's renderer cannot take in
 * place (multisampling: the in-place rebuild keeps the programs of the old sample count, and the picture breaks at the game's
 * next display mode change). */
int rr_psx_host_reopen(void) { return session ? reopen_session() : 0; }

static char carried[64][2][64];   /* the core options a session opened again starts with */
static int carried_count;
static int reopen_session(void) {
    start_disc = rr_psx_disc_current(session);
    carried_count = rr_psx_option_count(session) < 64 ? rr_psx_option_count(session) : 64;
    for (int i = 0; i < carried_count; ++i) rr_psx_option_at(session, i, carried[i][0], carried[i][1]);
    size_t size = 0;
    uint8_t *state = frame ? rr16_state_capture(&size) : NULL;
    /* The last picture, shown again until the machine's next frame: a window draws while F3 holds the machine. */
    int w = 0, h = 0;
    const uint32_t *shown = rr_psx_picture(session, &w, &h, NULL);
    const int pitch = rr_psx_picture_pitch(session);
    uint32_t *last = w > 0 && h > 0 && pitch >= w ? (uint32_t *)malloc((size_t)w * h * sizeof(uint32_t)) : NULL;
    if (last) for (int y = 0; y < h; ++y) memcpy(last + (size_t)y * w, shown + (size_t)y * pitch, (size_t)w * sizeof(uint32_t));
    card_sync(0);
    rr_psx_close(session);
    session = NULL;
    const int opened = open_session();
    if (opened && state && !rr16_state_restore(state, size)) frame = 0;
    if (opened && last) rr_psx_keep_picture(session, last, w, h, w);
    free(last);
    free(state);
    return opened;
}

/* ------------------------------------------------------------ quick states (console16_state.c) */

enum { STATE_HEADER = 16 };
static void put32(uint8_t *p, uint32_t v) { for (unsigned n = 0; n < 4; n++) p[n] = (uint8_t)(v >> (8 * n)); }
static uint32_t get32(const uint8_t *p) { uint32_t v = 0; for (unsigned n = 0; n < 4; n++) v |= (uint32_t)p[n] << (8 * n); return v; }

bool rr16_state_ready(void) { return true; }   /* a frame ends with the CPU between instructions */
uint8_t *rr16_state_capture(size_t *size) {
    size_t machine = 0;
    uint8_t *payload = rr_psx_state_capture(session, &machine);
    if (!size || !payload || !machine || machine > (64u << 20)) { free(payload); return NULL; }
    uint8_t *data = (uint8_t *)malloc(STATE_HEADER + machine);
    if (!data) { free(payload); return NULL; }
    memcpy(data, "RRPSXST2", 8);
    put32(data + 8, frame);
    put32(data + 12, (uint32_t)machine);
    memcpy(data + STATE_HEADER, payload, machine);
    free(payload);
    *size = STATE_HEADER + machine;
    return data;
}
bool rr16_state_restore(const uint8_t *data, size_t size) {
    if (!data || size < STATE_HEADER || memcmp(data, "RRPSXST2", 8) || get32(data + 12) != size - STATE_HEADER) return false;
    if (rr_psx_state_restore(session, data + STATE_HEADER, size - STATE_HEADER) != 0) return false;
    for (int port = 0; port < 2; ++port) plugged[port] = rr_psx_gun_kind(session, port);   /* the state's devices */
    frame = get32(data + 8);
    script_pos = 0; memset(script_pads, 0, sizeof script_pads);
    while (script_pos < script_count && script[script_pos].frame < frame) {
        script_pads[0] = (uint16_t)script[script_pos].pads[0];
        script_pads[1] = (uint16_t)script[script_pos].pads[1];
        script_guns[0] = script[script_pos].gun[0];
        script_guns[1] = script[script_pos].gun[1];
        script_pos++;
    }
    frame_audio_count = audio_read = 0;
    return true;
}

/* ------------------------------------------------------------ the session and the report */

static int self_path(char *out, size_t capacity) {
#ifdef _WIN32
    wchar_t wide[4096];
    DWORD n = GetModuleFileNameW(NULL, wide, 4096);
    return n > 0 && n < 4096 && rr_to_utf8(wide, out, capacity);
#else
    /* the link itself, never the name it reads: an export replaced while it runs is only reachable through it (as disc_pack.c) */
    return snprintf(out, capacity, "/proc/self/exe") < (int)capacity;
#endif
}

static int open_session(void) {
    char pack[4096];
    size_t bios_size = 0;
    const uint8_t *bios = (const uint8_t *)rr_resource(BIOS_RESOURCE, &bios_size);
    if (bios && bios_size != RR_PSX_BIOS_BYTES) bios = NULL;
    if (pack_override) snprintf(pack, sizeof pack, "%s", pack_override);
    else if (!self_path(pack, sizeof pack)) { snprintf(fault, sizeof fault, "cannot find this executable's path"); return 0; }
    RrPsxGame game = {pack, bios, NULL, start_disc, want_vulkan, (const char (*)[2][64])carried, carried_count, {plugged[0], plugged[1]}};
    session = rr_psx_open(&game, fault, sizeof fault);
    carried_count = 0;
    if (!session) return 0;
    rr_psx_auto_disc(session, auto_disc && !matched);
    if (matched) match_card();
    else if (!headless || card_option) card_sync(1);
    return 1;
}

/* "RRPSX-INTERPRETED 1", then "<address> <word> <count>" (hex, hex, decimal) sorted by address, then the total of the
 * interpreted instructions ("total": those outside main RAM and the BIOS are the difference) and "full" if the table
 * filled up. */
static int ran_write(void) {
    FILE *f = file_open(interpreted_path, L"wb");
    if (!f) return 0;
    fprintf(f, "RRPSX-INTERPRETED 1\n");
    if (ran) {
        unsigned used = 0;
        for (unsigned n = 0; n < RAN_SLOTS; ++n) if (ran[n].count) ran[used++] = ran[n];
        qsort(ran, used, sizeof *ran, ran_order);
        for (unsigned n = 0; n < used; ++n)
            fprintf(f, "%08x %08x %llu\n", ran[n].address, ran[n].word, (unsigned long long)ran[n].count);
    }
    fprintf(f, "total %llu\n%s", (unsigned long long)(session ? rr_psx_interpreted(session) : 0), ran_full ? "full\n" : "");
    int okay = !ferror(f);
    return fclose(f) == 0 && okay;
}

static int report(void) {
    if (!report_path) return 1;
    FILE *f = file_open(report_path, L"wb");
    if (!f) return 0;
    char escaped[sizeof fault * 2];
    size_t e = 0;
    for (size_t n = 0; fault[n] && e + 2 < sizeof escaped; n++) {
        char c = fault[n];
        if (c == '"' || c == '\\') escaped[e++] = '\\';
        escaped[e++] = (c >= 32 && c < 127) ? c : '?';
    }
    escaped[e] = 0;
    size_t bios_size = 0;
    const int in_drive = session ? rr_psx_disc_in_drive(session) : -1;      /* the core's own answer, and what it read of that disc */
    int player_bios = rr_resource(BIOS_RESOURCE, &bios_size) != NULL && bios_size == RR_PSX_BIOS_BYTES;
    fprintf(f, "{\"stage\":\"psx\",\"frames\":%u,\"interpreted_instructions\":%llu,\"native_instructions\":%llu,\"unrun_fetches\":%llu,\"pad_analog_mode\":[%d,%d],"
               "\"bios\":\"%s\",\"discs\":%d,\"disc_in_drive\":%d,\"disc_read\":%llu,\"auto_disc_changes\":%u,\"image_hash\":\"%016llx\",\"pcm_hash\":\"%016llx\",\"pcm_samples\":%llu,"
               "\"nonzero_samples\":%llu,\"nonuniform_frames\":%u,\"pcm_rate\":%u,\"pcm_channels\":2,"
               "\"state_loaded\":%s,\"load_rejected\":%s,\"save_failed\":%s,\"fault\":\"%s\"}\n",
            frame, (unsigned long long)(session ? rr_psx_interpreted(session) : 0),
            (unsigned long long)(session ? rr_psx_native(session) : 0),
            (unsigned long long)(session ? rr_psx_unrun(session) : 0),
            session ? rr_psx_pad_analog_mode(session, 0) : -1, session ? rr_psx_pad_analog_mode(session, 1) : -1,
            player_bios ? "player" : "free",
            session ? rr_psx_disc_count(session) : 0, in_drive + 1,
            (unsigned long long)(session ? rr_psx_disc_read(session, in_drive) : 0), session ? rr_psx_auto_disc_changes(session) : 0u,
            (unsigned long long)image_hash, (unsigned long long)pcm_hash,
            (unsigned long long)samples, (unsigned long long)nonzero, nonuniform_frames, RR_PSX_AUDIO_RATE,
            state_loaded ? "true" : "false", load_rejected ? "true" : "false", save_failed ? "true" : "false", escaped);
    int okay = !ferror(f);
    return fclose(f) == 0 && okay;
}

int rr_psx_input_check(RrPsxSession *s, FILE *out);   /* the adapter: every action reaches its own button of the console */
void rr_psx_gfx_defaults(void);
bool rr_psx_gfx_assign(const char *assignment, bool windowed);

static int execute(int argc, char **argv) {
    const char *gfx[8];
    int gfx_count = 0, input_check = 0;
    /* --gfx-at FRAME:KEY=INDEX (tests): a graphics row changed between two frames of a headless run, as F3 changes it in play. */
    unsigned gfx_at_frame[8];
    const char *gfx_at[8];
    int gfx_at_count = 0;
    unsigned gun_at_frame[8];
    int gun_at[8], gun_at_count = 0;
    unsigned disc_at_frame[8], reset_at = 0;
    int disc_at[8], disc_at_count = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--headless")) headless = 1;
        else if (i + 1 < argc && !strcmp(argv[i], "--frames")) frames = atoi(argv[++i]);
        else if (i + 1 < argc && !strcmp(argv[i], "--report")) report_path = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--save-state")) save_path = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--save-at")) save_at = (unsigned)atoi(argv[++i]);
        else if (i + 1 < argc && !strcmp(argv[i], "--load-state")) load_path = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--trace")) trace_path = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--digests")) digests_path = argv[++i];
        else if (!strcmp(argv[i], "--match")) match_option = 1;
        else if (i + 1 < argc && !strcmp(argv[i], "--session-option") && match_value_count < 8) match_values[match_value_count++] = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--capture")) capture_dir = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--capture-every")) capture_every = (unsigned)atoi(argv[++i]);
        else if (i + 1 < argc && !strcmp(argv[i], "--pack")) pack_override = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--gfx") && gfx_count < 8) gfx[gfx_count++] = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--gfx-at") && gfx_at_count < 8) {
            const char *spec = argv[++i], *colon = strchr(spec, ':');
            if (!colon) return 2;
            gfx_at_frame[gfx_at_count] = (unsigned)atoi(spec);
            gfx_at[gfx_at_count++] = colon + 1;
        }
        /* --portN gun|pad, --portN-at FRAME:gun|pad (tests, a game with the choice; N the port of its gun, 1 or 2): what F2's row
         * does, before the start or in play */
        else if (i + 1 < argc && !strcmp(argv[i], GUN_PORT ? "--port2" : "--port1")) {
            const char *device = argv[++i];
            if (!RR_PSX_GUN_CHOICE || (strcmp(device, "gun") && strcmp(device, "pad"))) return 2;
            rr_psx_host_plug_gun(device[0] == 'g');
        }
        else if (i + 1 < argc && !strcmp(argv[i], GUN_PORT ? "--port2-at" : "--port1-at") && gun_at_count < 8) {
            const char *spec = argv[++i], *colon = strchr(spec, ':');
            if (!RR_PSX_GUN_CHOICE || !colon || (strcmp(colon + 1, "gun") && strcmp(colon + 1, "pad"))) return 2;
            gun_at_frame[gun_at_count] = (unsigned)atoi(spec);
            gun_at[gun_at_count++] = colon[1] == 'g';
        }
        /* --disc-at FRAME:N (tests): what « Change disc » does in play, for disc N (1 the first) */
        else if (i + 1 < argc && !strcmp(argv[i], "--disc-at") && disc_at_count < 8) {
            const char *spec = argv[++i], *colon = strchr(spec, ':');
            if (!colon || atoi(colon + 1) < 1) return 2;
            disc_at_frame[disc_at_count] = (unsigned)atoi(spec);
            disc_at[disc_at_count++] = atoi(colon + 1) - 1;
        }
        /* --auto-disc 0|1: the automatic disc change off or on (on unless said; the F2 row in play) */
        else if (i + 1 < argc && !strcmp(argv[i], "--auto-disc")) auto_disc = atoi(argv[++i]) != 0;
        /* --reset-at FRAME (tests): the window's Restart, once */
        else if (i + 1 < argc && !strcmp(argv[i], "--reset-at")) reset_at = (unsigned)atoi(argv[++i]);
        else if (i + 1 < argc && !strcmp(argv[i], "--pcm")) { if (!(pcm_file = file_open(argv[++i], L"wb"))) return 3; }
        else if (!strcmp(argv[i], "--input-check")) input_check = 1;
        else if (i + 1 < argc && !strcmp(argv[i], "--interpreted")) interpreted_path = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--tty")) { if (!(tty_file = file_open(argv[++i], L"wb"))) return 3; }
        else if (i + 1 < argc && !strcmp(argv[i], "--vram")) vram_path = argv[++i];
        else if (i + 1 < argc && !strcmp(argv[i], "--vram-at")) vram_at = (unsigned)atoi(argv[++i]);
        else if (i + 1 < argc && !strcmp(argv[i], "--card")) {
            if (!rr_from_utf8(argv[++i], card_path, 4096)) return 2;
            card_option = 1;
        }
#ifdef RR_PSX_OBSERVE
        else if (i + 1 < argc && !strcmp(argv[i], "--observe")) observe_path = argv[++i];
#endif
        else if (i + 1 < argc && !strcmp(argv[i], "--script")) { if (!load_script(argv[++i])) return 2; }
        else return 2;
    }
    if (frames < 0 || frames > 1000000 || (headless && !frames && !input_check) || !capture_every) return 2;
    diagnostics = report_path || trace_path;
    want_vulkan = !headless && !input_check;
    if (!headless) rr_game_data_file(card_path, 4096, "saves", RR16_STATE_NAME, RR16_STATE_ROM, ".mcr");
    if (!headless && !input_check) load_gun_choice();
    if (SDL_Init(SDL_INIT_TIMER)) return 3;
    if (!open_session()) { fprintf(stderr, "%s\n", fault[0] ? fault : "no PlayStation disc in this executable"); SDL_Quit(); return 3; }
    rr_feedback_start(!headless && !input_check);   /* runtime hints: play in the window only, never a conversion run */
    if (tty_file) rr_psx_bios_calls(session, tty_call);
    if (input_check) {
        int failures = rr_psx_input_check(session, stdout);
        if (RR_PSX_GUN_CHOICE) {            /* the other device too */
            rr_psx_host_plug_gun(!rr_psx_host_gun_plugged());
            failures += rr_psx_input_check(session, stdout);
        }
        rr_psx_close(session);
        SDL_Quit();
        return failures ? 5 : 0;
    }
    /* The graphics options: the kit applies them in a window; a headless run applies the defaults (and --gfx) itself. */
    if (headless) rr_psx_gfx_defaults();
    for (int n = 0; n < gfx_count; ++n)
        if (!rr_psx_gfx_assign(gfx[n], !headless)) { fprintf(stderr, "unknown graphics option %s\n", gfx[n]); return 2; }
    for (int n = 0; n < match_value_count; ++n) {
        char key[64];
        const char *equals = strchr(match_values[n], '=');
        if (!equals || (size_t)(equals - match_values[n]) >= sizeof key) return 2;
        memcpy(key, match_values[n], (size_t)(equals - match_values[n]));
        key[equals - match_values[n]] = 0;
        if (!rr_psx_match_option(key, equals + 1)) { fprintf(stderr, "session option %s refused\n", match_values[n]); return 2; }
    }
    if (headless && match_option) rr_psx_match_begin();
    if (digests_path) {
        if (!(digests_file = file_open(digests_path, L"wb"))) return 3;
        fprintf(digests_file, "frame,digest\n%u,%016llx\n", frame, (unsigned long long)rr_psx_digest(session));
    }
    if (trace_path) {
        if (!(trace_file = file_open(trace_path, L"wb"))) return 3;
        fprintf(trace_file, "frame,ram,image,pcm,samples,audible,size,cpu,vram\n");   /* format 2 (retrorecomp/psx_conversion.py) */
    }
    if (load_path) {
        state_loaded = state_file(load_path, 1);
        load_rejected = !state_loaded;
        if (!state_loaded) return 4;
    }
    int ran = 1, host_result = 0;
    if (headless) {
        static const uint16_t released[2];
        for (int n = 0; n < frames && ran; n++) {
            for (int k = 0; k < gfx_at_count; ++k)
                if (gfx_at_frame[k] == frame && !rr_psx_gfx_assign(gfx_at[k], false)) {
                    fprintf(stderr, "graphics option %s at frame %u failed%s%s\n", gfx_at[k], frame, fault[0] ? ": " : "", fault);
                    ran = 0;
                }
            for (int k = 0; k < gun_at_count; ++k) if (gun_at_frame[k] == frame) rr_psx_host_plug_gun(gun_at[k]);
            if (reset_at && reset_at == frame) { reset_at = 0; if (!(ran = rr_psx_host_reset())) break; }
            for (int k = 0; k < disc_at_count; ++k)
                if (disc_at_frame[k] == frame) {
                    if (!rr_psx_disc_select(session, disc_at[k])) fprintf(stderr, "disc %d at frame %u refused\n", disc_at[k] + 1, frame);
                    disc_at_frame[k] = UINT_MAX;       /* once, also after --reset-at */
                }
            if (ran) ran = rr_psx_host_frame(released, NULL);
            if (ran && digests_file && (frame % 60 == 0 || n + 1 == frames))
                fprintf(digests_file, "%u,%016llx\n", frame, (unsigned long long)rr_psx_digest(session));
        }
        if (card_option) card_sync(0);
    } else {
        host_result = rr_psx_sdl_main(RR_PSX_TITLE, 3);
        ran = !fault[0];
        card_sync(0);
    }
    if (save_path && !save_at && !state_file(save_path, 0)) save_failed = 1;
    if (vram_path && !vram_at && ran) vram_dump();
    if (!ran) fprintf(stderr, "%s\n", fault);
    int okay = report() && ran && !save_failed && !host_result;
#ifdef RR_PSX_OBSERVE
    if (observe_path) {
        FILE *f = file_open(observe_path, L"wb");
        if (!f || !rr_psx_observe_write(f)) okay = 0;
        if (f && fclose(f)) okay = 0;
    }
#endif
    if (trace_file && fclose(trace_file)) okay = 0;
    if (digests_file && fclose(digests_file)) okay = 0;
    if (interpreted_path && !ran_write()) okay = 0;
    if (pcm_file && fclose(pcm_file)) okay = 0;
    if (tty_file) { rr_psx_bios_calls(session, NULL); if (fclose(tty_file)) okay = 0; }
    if (vram_failed) okay = 0;
    hints_finish();
    rr_psx_close(session);
    SDL_Quit();
    return okay ? 0 : 3;
}

#ifdef _WIN32
int main(void) {
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    int argc = 0;
    wchar_t **wide_argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    char **argv = calloc((size_t)argc, sizeof *argv);
    if (!wide_argv || !argv) return 3;
    for (int i = 0; i < argc; i++) {
        int n = WideCharToMultiByte(CP_UTF8, 0, wide_argv[i], -1, NULL, 0, NULL, NULL);
        argv[i] = malloc(n);
        WideCharToMultiByte(CP_UTF8, 0, wide_argv[i], -1, argv[i], n, NULL, NULL);
    }
    int result = execute(argc, argv);
    if (result && argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "PlayStation", "Unable to start this PlayStation game.", NULL);
    for (int i = 0; i < argc; i++) free(argv[i]);
    free(argv);
    LocalFree(wide_argv);
    return result;
}
#else
int main(int argc, char **argv) {
    int result = execute(argc, argv);
    if (result && argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "PlayStation", "Unable to start this PlayStation game.", NULL);
    return result;
}
#endif
