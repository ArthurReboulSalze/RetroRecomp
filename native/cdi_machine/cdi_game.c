/* Philips CD-i game: the player's own disc (the pack this executable holds) and player ROM (resource 103) on the adapted cdiPC machine, native steps with
 * every interpreted instruction counted. Windowed play goes through the host kit (adapters/rrhk_cdi.c); the converter's checks run the same
 * executable without a window. No file is written unless the command line asks for it, except, in a window, the battery memory beside the game.
 * Original RetroRecomp code: MIT; the machine keeps its own MIT terms (licenses/cdipc.md). */
#define WIN32_LEAN_AND_MEAN
#include "platform_io.h"
#include "embedded_resources.h"
#ifdef _WIN32
#include <shellapi.h>
#endif
#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "cart_save.h"
#include "cdi.h"
#include "cdi_game.h"
#include "cdi_host.h"
#include "cdi_machine.h"
#include "cdi_steps.h"
#include "runtime_feedback.h"
#include "console16_state.h"
#include "disc.h"
#include "slave.h"
#include "retro16_state_config.h"
#include "runtime_i18n.h"

void rrhk_notice(const char *text, Uint64 milliseconds);
const char *rrhk_tr(const char *english, const char *french);
const char *rr_cdi_disc_fault(const disc *d);      /* cdi_disc.c */

#define FNV_BASIS 14695981039346656037ull
#define FNV_PRIME 1099511628211ull
#define PLAYER_ROM_BYTES 0x80000

static cdi *machine;
static disc *media;
static const uint8_t *rom;
static size_t rom_bytes;
#ifdef RR_CDI_CARTRIDGE
/* The Digital Video cartridge: the player's own ROM (resource 104), the cartridge's own 128 KiB image. */
#define CARTRIDGE_ROM_BYTES 0x20000
static const uint8_t *cartridge;
static size_t cartridge_bytes;
#endif
static uint32_t frame;
static int headless, frames, scripted, diagnostics, reference;
static bool effects_allowed = true;
static const char *report_path, *trace_path, *save_path, *load_path, *pcm_path, *capture_dir, *nvram_path, *observe_path, *disc_path, *handlers_path, *places_path;
static unsigned save_at, capture_every = 600;
static int start_disc = 1, change_to_disc, change_at, restart_at;       /* a run without a window: the discs of a game */
static unsigned tray_changes;   /* the changes of disc the tray went through, out to closed (the report's; no part of a state) */
static int state_loaded, load_rejected, save_failed;
static FILE *trace_file, *pcm;
static uint64_t pcm_hash = FNV_BASIS, image_hash = FNV_BASIS, samples, nonzero, nvram_start_hash;
static unsigned nonuniform_frames;
static char fault[256];
static int16_t frame_audio[2 * 4096];
static size_t frame_audio_count, audio_read;

typedef struct { uint32_t frame; int x, y, buttons; } Input;
static Input script[16384];
static unsigned script_count, script_pos;
static int script_buttons;

/* Part of the states: what the pad has been doing (its pointer moves faster the longer a direction is held), whether the last field was silent, the disc in the
 * drive (from 0), the change asked for (the disc's number from 1; 0: none) and whether a drawer the game opened waits for the player's next press. */
typedef struct { uint32_t held; int32_t fx, fy; uint32_t silent; int32_t disc, change_to, drawer; } HostState;
static HostState host = {.silent = 1};

static wchar_t *wide(const char *text) {
    const size_t n = strlen(text) + 1;
    wchar_t *result = calloc(n, sizeof *result);
    if (result && !rr_from_utf8(text, result, n)) { free(result); result = NULL; }
    return result;
}
static FILE *file_open(const char *path, const wchar_t *mode) {
    wchar_t *name = wide(path);
    FILE *f = name ? rr_fopen(name, mode) : NULL;
    free(name);
    return f;
}
static int state_file(const char *path, int load) {
    wchar_t *name = wide(path);
    const int ok = name && rr16_state_file(name, load != 0);
    free(name);
    return ok;
}

/* "frame x y buttons": the pointer is put there on that frame (0-767, 0-559) and the buttons (bit 0 and 1) are held from then on. */
static int load_script(const char *path) {
    FILE *f = file_open(path, L"rb");
    char line[256];
    uint32_t last = 0;
    while (f && fgets(line, sizeof line, f)) {
        if (line[0] == '#' || line[0] == '\n' || line[0] == '\r') continue;
        Input *row = &script[script_count];
        if (script_count >= sizeof script / sizeof *script - 1 || sscanf(line, "%u %d %d %d", &row->frame, &row->x, &row->y, &row->buttons) != 4 ||
            row->frame < last || row->x < 0 || row->x > 767 || row->y < 0 || row->y > 559 || row->buttons < 0 || row->buttons > 3) {
            fclose(f);
            return 0;
        }
        last = row->frame;
        script_count++;
    }
    scripted = f != NULL;
    return f && !fclose(f);
}

/* ------------------------------------------------------------ the machine */

static int64_t host_clock(void) {
    /* The player's clock starts from this PC's local time; a run without a window starts from the same date every time. */
    if (headless) return rr_cdi_seconds(2000, 1, 1, 12, 0, 0);
    const time_t now = time(NULL);
    const struct tm *t = localtime(&now);
    return t ? rr_cdi_seconds(t->tm_year + 1900, t->tm_mon + 1, t->tm_mday, t->tm_hour, t->tm_min, t->tm_sec) : 0;
}

/* A change of disc as a hand does it: the tray out, the disc swapped, the tray in. The machine's slave reports each step, so its software sees it. */
static void change_disc_step(void) {
    if (!host.change_to) return;
    const int tray = rr_cdi_tray(machine);
    if (host.disc != host.change_to - 1) {
        if (tray == SLAVE_TRAY_OPEN) {
            if (!rr_cdi_disc_select(media, host.change_to - 1)) { host.change_to = 0; return; }
            host.disc = host.change_to - 1;
            cdi_set_disc(machine, media);
        } else if (tray != SLAVE_TRAY_OPENING) rr_cdi_tray_move(machine, 1);
    } else if (tray == SLAVE_TRAY_OPEN) rr_cdi_tray_move(machine, 0);
    else if (tray == SLAVE_TRAY_CLOSED) {
        host.change_to = 0;
        tray_changes++;
    }
}

int rr_cdi_media_count(void) { return media ? rr_cdi_disc_count(media) : 0; }
int rr_cdi_media_current(void) { return host.change_to ? host.change_to - 1 : host.disc; }
bool rr_cdi_media_select(int index) {
    if (rr_cdi_media_count() < 2 || index < 0 || index >= rr_cdi_media_count() || index == rr_cdi_media_current()) return false;
    host.change_to = index + 1;
    return true;
}

/* The power switched on, the disc in the tray, the battery memory as it was. A change of disc asked for is done: the machine starts with the disc chosen. */
static bool power_on(void) {
    const int in_drive = rr_cdi_media_current();
    if (!rr_cdi_disc_select(media, in_drive)) { snprintf(fault, sizeof fault, "the game has no such disc"); return false; }
    uint8_t kept[RR_CDI_NVRAM_BYTES] = {0};
    if (machine) {
        memcpy(kept, rr_cdi_nvram(machine), sizeof kept);
        cdi_destroy(machine);
    }
    machine = cdi_create(rom, rom_bytes);
    if (!machine) { snprintf(fault, sizeof fault, "not enough memory"); return false; }
#ifdef RR_CDI_CARTRIDGE
    if (!cdi_set_dvc(machine, 1, cartridge, cartridge_bytes)) { snprintf(fault, sizeof fault, "not enough memory for the Digital Video cartridge"); return false; }
#endif
    memcpy(rr_cdi_nvram(machine), kept, sizeof kept);
    cdi_set_pal(machine, RR_CDI_PAL);
    cdi_set_disc(machine, media);
    rr_cdi_start(machine, host_clock());
    cdi_reset(machine);
    frame = 0;
    script_pos = 0;
    script_buttons = 0;
    host = (HostState){.silent = 1, .disc = in_drive};
    frame_audio_count = audio_read = 0;
    return true;
}

const uint32_t *rr_cdi_pixels(int *width, int *height) {
    int stride;
    return cdi_screen(machine, width, height, &stride);
}

static uint64_t picture_hash(void) {
    int width, height, uniform = 1;
    const uint32_t *pixels = rr_cdi_pixels(&width, &height);
    uint64_t hash = ((FNV_BASIS ^ (uint64_t)width) * FNV_PRIME ^ (uint64_t)height) * FNV_PRIME;
    for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++) {
            const uint32_t value = pixels[y * CDI_SCREEN_W + x];
            hash = (hash ^ value) * FNV_PRIME;
            if (value != pixels[0]) uniform = 0;
        }
    if (!uniform) nonuniform_frames++;
    return hash;
}

/* ------------------------------------------------------------ the pointer */

/* The pad is a pointing device that only says where it is pushed. In units of the machine (768 across) and 1/256: a stick (its dead zone is the adapter's)
 * goes as far as it is pushed, 14 a field at full tilt; the directions are that stick pushed to the end, 14 from their first field. A game that reads the
 * pointer's travel (Hotel Mario's menu steps once per 50 units) then answers the directions as it answers the stick. Integers only, so that every seat of a
 * match moves the same. */
enum { FULL_TILT = 14 * 256 };
static void move_by_pad(const RrCdiInput *in, int *x, int *y) {
    const int left_right = (in->pad & RR_CDI_RIGHT ? 1 : 0) - (in->pad & RR_CDI_LEFT ? 1 : 0);
    const int up_down = (in->pad & RR_CDI_DOWN ? 1 : 0) - (in->pad & RR_CDI_UP ? 1 : 0);
    if (!left_right && !up_down && !in->stick_x && !in->stick_y) {
        host.held = 0;
        host.fx = host.fy = 0;
        return;
    }
    if (left_right || up_down) { if (host.held < 5) host.held++; } else host.held = 0;     /* fields a direction is held, up to 5 (in the digest) */
    host.fx += left_right * FULL_TILT + in->stick_x * FULL_TILT / 32767;
    host.fy += up_down * FULL_TILT + in->stick_y * FULL_TILT / 32767;
    *x += host.fx / 256;
    *y += host.fy / 256;
    host.fx %= 256;
    host.fy %= 256;
}

/* The game's software opens the drawer itself when it asks for another disc; the player pushes it back by hand. Here the next press does it, with the disc
 * still in (« Change disc » puts the other one in first): a press with the drawer left open had the game wait for it for ever, on a black screen. */
static void push_drawer(int buttons) {
    if (rr_cdi_media_count() < 2 || host.change_to || rr_cdi_tray(machine) != SLAVE_TRAY_OPEN) { host.drawer = 0; return; }
    if (!buttons) host.drawer = 1;
    else if (host.drawer && rr_cdi_tray_move(machine, 0)) host.drawer = 0;
}

static int pointed[4];                           /* where the last field's hand took the pointer from and to (rr_cdi_pointed) */
void rr_cdi_pointed(int moved[4]) { for (int i = 0; i < 4; i++) moved[i] = pointed[i]; }

static void point(const RrCdiInput *in) {
    int x, y, buttons = in->pad & (RR_CDI_BUTTON_1 | RR_CDI_BUTTON_2);
    cdi_get_pointer(machine, &x, &y);            /* the game may have moved it: what the hand does is added to where it is */
    const int from_x = x, from_y = y;
    if (scripted) {
        for (; script_pos < script_count && script[script_pos].frame <= frame; script_pos++) {
            x = script[script_pos].x;
            y = script[script_pos].y;
            script_buttons = script[script_pos].buttons;
        }
        buttons = script_buttons;
    } else {
        move_by_pad(in, &x, &y);
        x += in->mouse_x;
        y += in->mouse_y;
    }
    pointed[0] = from_x; pointed[1] = from_y;
    push_drawer(buttons);
    cdi_set_pointer(machine, x, y, buttons);
    cdi_get_pointer(machine, &pointed[2], &pointed[3]);
}

/* ------------------------------------------------------------ the battery memory (cart_save.c: the rules; its first 8,184 bytes, the clock is not saved) */

static uint8_t saved[RR_CDI_NVRAM_BYTES], observed[RR_CDI_NVRAM_BYTES];
static const RrCartSaveFormat save_format = {{'R', 'R', 'C', 'D', 'I', 'N', 'V', '1'}, RR_CART_SAVE_SET_ASIDE | RR_CART_SAVE_NOTICE_UNREADABLE,
                                             RR_CDI_NVRAM_BYTES, 0, 16};
static RrCartSave save = {&save_format, saved, observed};

static const uint8_t *install(void *context, const uint8_t *payload) {
    (void)context;
    if (payload) memcpy(rr_cdi_nvram(machine), payload, RR_CDI_NVRAM_BYTES);
    return rr_cdi_nvram(machine);
}
static void nvram_open(void) {
    static wchar_t path[32768];
    wchar_t *named = nvram_path ? wide(nvram_path) : NULL;
    if (named) rr_cart_save_open(&save, named, RR_CDI_NVRAM_BYTES, NULL, install, NULL);
    else if (!headless && rr_cart_save_path(path, sizeof path / sizeof *path)) rr_cart_save_open(&save, path, RR_CDI_NVRAM_BYTES, NULL, install, NULL);
    free(named);
}
static void nvram_flush(bool force) {
    if (effects_allowed && rr_cart_save_active(&save)) rr_cart_save_flush(&save, rr_cdi_nvram(machine), RR_CDI_NVRAM_BYTES, NULL, SDL_GetTicks64(), force);
}
static uint64_t nvram_hash(void) {
    const uint8_t *memory = rr_cdi_nvram(machine);
    uint64_t hash = FNV_BASIS;
    for (int n = 0; n < RR_CDI_NVRAM_BYTES; n++) hash = (hash ^ memory[n]) * FNV_PRIME;
    return hash;
}
size_t rr_cdi_session_save(void *out, size_t capacity) {
    if (!out) return RR_CDI_NVRAM_BYTES;
    if (capacity < RR_CDI_NVRAM_BYTES) return 0;
    memcpy(out, rr_cdi_nvram(machine), RR_CDI_NVRAM_BYTES);
    return RR_CDI_NVRAM_BYTES;
}
bool rr_cdi_session_save_put(const void *in, size_t size) {
    if (!in || size != RR_CDI_NVRAM_BYTES) return false;
    memcpy(rr_cdi_nvram(machine), in, size);
    return true;
}
bool rr_cdi_session_save_commit(void) {
    return rr_cart_save_active(&save) && rr_cart_save_commit(&save, rr_cdi_nvram(machine), RR_CDI_NVRAM_BYTES, NULL);
}

/* ------------------------------------------------------------ one field */

static int write_picture(void) {
    char path[4096];
    int width, height;
    const uint32_t *pixels = rr_cdi_pixels(&width, &height);
    snprintf(path, sizeof path, "%s/frame-%06u.ppm", capture_dir, frame);
    FILE *f = file_open(path, L"wb");
    if (!f) return 0;
    fprintf(f, "P6\n%d %d\n255\n", width, height);
    for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++) {
            const uint32_t value = pixels[y * CDI_SCREEN_W + x];
            const unsigned char rgb[3] = {(unsigned char)(value >> 16), (unsigned char)(value >> 8), (unsigned char)value};
            fwrite(rgb, 1, 3, f);
        }
    const int okay = !ferror(f);
    return fclose(f) == 0 && okay;
}

/* The machine gives samples only while the CD interface plays. The window's sound needs one stream: the rest of the field is silence, before the first samples of
 * a sound and after its last ones. A field of a sound that goes on is one sample more or less than its time (two phases): nothing is put there. */
static void take_sound(long long from) {
    const long long due = rr_cdi_clock(machine) * CDI_AUDIO_RATE / CDI_CLOCK - from * CDI_AUDIO_RATE / CDI_CLOCK;
    const int room = (int)(sizeof frame_audio / sizeof *frame_audio) / 2;
    int count = 0;
    for (int n; count < room && (n = cdi_audio(machine, frame_audio + 2 * count, room - count)) > 0;) count += n;
    const int missing = due - count > 32 ? (int)(due > room ? room - count : due - count) : 0;
    if (host.silent) memmove(frame_audio + 2 * missing, frame_audio, (size_t)count * 4);
    memset(frame_audio + (host.silent ? 0 : 2 * count), 0, (size_t)missing * 4);
    host.silent = host.silent ? !count : missing > 0;
    frame_audio_count = 2 * (size_t)(count + missing);
    audio_read = 0;
}

int rr_cdi_host_frame(const RrCdiInput *in) {
    const long long from = rr_cdi_clock(machine);
    point(in);
    change_disc_step();
    if (!cdi_run_frame(machine)) {
        RrCdiHashes at;
        rr_cdi_hashes(machine, &at);
        snprintf(fault, sizeof fault, "the machine stopped at %06x (field %u)", (unsigned)at.pc, frame);
        return 0;
    }
    frame++;
    if (rr_cdi_disc_fault(media)) {
        /* A part of the game's own file is damaged: a run without a window fails, a player is told once and the machine goes on as with a scratched disc. */
        static int said;
        if (headless) {
            snprintf(fault, sizeof fault, "%s (field %u)", rr_cdi_disc_fault(media), frame);
            return 0;
        }
        if (!said) rrhk_notice(rrhk_tr("The disc in this game file is damaged: convert it again", "Le disque de ce fichier de jeu est abime : reconvertissez-le"), 12000);
        said = 1;
    }
    if (!headless) {
        /* A save the game could not use never stops it: it is set aside, the game starts with a blank memory, the player is told once. */
        static int told;
        if (!told) {
            told = 1;
            if (save.notice == 1) rrhk_notice(rr_tr("Save unreadable: set aside"), 6000);
            else if (save.notice == 2) rrhk_notice(rr_tr("Save unreadable: saving is off"), 6000);
        }
        nvram_flush(false);
    }
    take_sound(from);
    uint64_t image = 0, sound = FNV_BASIS;
    if (diagnostics) {
        image = picture_hash();
        image_hash = (image_hash ^ image) * FNV_PRIME;
        for (size_t n = 0; n < frame_audio_count; n++) {
            pcm_hash = (pcm_hash ^ (uint16_t)frame_audio[n]) * FNV_PRIME;
            sound = (sound ^ (uint16_t)frame_audio[n]) * FNV_PRIME;
            samples++;
            nonzero += frame_audio[n] != 0;
        }
    }
    if (pcm && fwrite(frame_audio, sizeof *frame_audio, frame_audio_count, pcm) != frame_audio_count) {
        snprintf(fault, sizeof fault, "PCM write failed");
        return 0;
    }
    if (trace_file) {
        RrCdiHashes at;
        rr_cdi_hashes(machine, &at);
        fprintf(trace_file, "%u,%016llx,%016llx,%016llx,%016llx,%llu\n", frame, (unsigned long long)at.cpu, (unsigned long long)at.ram,
                (unsigned long long)image, (unsigned long long)sound, (unsigned long long)frame_audio_count);
    }
    if (save_path && save_at == frame && !state_file(save_path, 0)) save_failed = 1;
    if (capture_dir && !(frame % capture_every) && !write_picture()) {
        snprintf(fault, sizeof fault, "picture capture failed");
        return 0;
    }
    return 1;
}

size_t rr_cdi_take_audio(int16_t *out, size_t capacity) {
    size_t count = frame_audio_count - audio_read;
    if (count > capacity) count = capacity & ~(size_t)1;
    memcpy(out, frame_audio + audio_read, count * sizeof *out);
    audio_read += count;
    return count;
}
unsigned rr_cdi_frame_index(void) { return frame; }
void rr_cdi_restart(void) { if (!power_on()) exit(3); }
uint64_t rr_cdi_interpreted(void) {
    unsigned long long translated, native, interpreted;
    rr_cdi_counts(machine, &translated, &native, &interpreted);
    return interpreted;
}
void rr_cdi_side_effects(bool allowed) { effects_allowed = allowed; }
void rr_cdi_session_begin(uint64_t clock) { rr_cdi_start(machine, (int64_t)clock); }

/* ------------------------------------------------------------ states: files (console16_state.c) and the snapshots of a match, the same bytes */

enum { STATE_HEADER = 8 + 4 + sizeof(HostState) };
size_t rr_cdi_snap_bound(void) { return machine ? STATE_HEADER + rr_cdi_state_size() : 0; }
size_t rr_cdi_snap_save(void *buffer, size_t capacity) {
    uint8_t *out = buffer;
    const size_t size = rr_cdi_snap_bound();
    if (!out || !size || capacity < size) return 0;
    memcpy(out, "RRCDIST1", 8);
    memcpy(out + 8, &frame, 4);
    memcpy(out + 12, &host, sizeof host);
    return rr_cdi_state_save(machine, out + STATE_HEADER) ? size : 0;
}
bool rr_cdi_snap_load(const void *buffer, size_t size) {
    const uint8_t *in = buffer;
    if (!in || !machine || size != rr_cdi_snap_bound() || memcmp(in, "RRCDIST1", 8)) return false;
    if (!rr_cdi_state_load(machine, in + STATE_HEADER)) return false;
    memcpy(&frame, in + 8, 4);
    memcpy(&host, in + 12, sizeof host);
    rr_cdi_disc_select(media, host.disc);
    /* Between the tray going out and the new disc being in, the drive reads nothing. */
    rr_cdi_disc_attach(machine, host.change_to && host.disc != host.change_to - 1 && rr_cdi_tray(machine) != SLAVE_TRAY_CLOSED ? NULL : media);
    script_buttons = 0;
    for (script_pos = 0; script_pos < script_count && script[script_pos].frame < frame; script_pos++) script_buttons = script[script_pos].buttons;
    frame_audio_count = audio_read = 0;
    return true;
}
uint64_t rr_cdi_session_digest(void) {
    uint64_t digest = machine ? rr_cdi_digest(machine) : 0;
    if (digest) digest = ((digest ^ frame) * FNV_PRIME ^ host.held) * FNV_PRIME;
    if (digest) digest = (((digest ^ (uint32_t)host.fx) * FNV_PRIME ^ (uint32_t)host.fy) * FNV_PRIME ^ host.silent) * FNV_PRIME;
    return digest ? ((digest ^ (uint32_t)host.disc) * FNV_PRIME ^ (uint32_t)host.change_to) * FNV_PRIME : 0;
}
bool rr16_state_ready(void) { return true; }      /* a field ends between two instructions */
uint8_t *rr16_state_capture(size_t *size) {
    uint8_t *data = malloc(rr_cdi_snap_bound());
    if (data) *size = rr_cdi_snap_save(data, rr_cdi_snap_bound());
    return data;
}
bool rr16_state_restore(const uint8_t *data, size_t size) { return rr_cdi_snap_load(data, size); }

/* The player's own hints (F12): the instructions the interpreter ran, known by their words and never by an address (CD-RTOS loads code wherever it has room). The
 * number is the Amiga's, in this machine's own files only: bytes of code there too. A match runs frames again with the effects off: nothing is told then. */
static void record_note(const uint8_t *code, unsigned size) {
    if (effects_allowed && rr_feedback_enabled()) rr_feedback_note(RR_FB_AMIGA, 0, 0, code, size);
}

/* ------------------------------------------------------------ the report and the command line */

static int report(void) {
    if (!report_path) return 1;
    FILE *f = file_open(report_path, L"wb");
    if (!f) return 0;
    unsigned long long translated, native, interpreted;
    rr_cdi_counts(machine, &translated, &native, &interpreted);
    RrCdiHashes at;
    rr_cdi_hashes(machine, &at);
    fprintf(f, "{\"stage\":\"cdi\",\"frames\":%u,\"translated_instructions\":%llu,\"native_instructions\":%llu,\"interpreted_instructions\":%llu,\"reference\":%s,\"image_hash\":\"%016llx\","
               "\"pcm_hash\":\"%016llx\",\"pcm_samples\":%llu,\"nonzero_samples\":%llu,\"nonuniform_frames\":%u,\"pcm_rate\":%d,\"pcm_channels\":2,"
               "\"cpu_hash\":\"%016llx\",\"ram_hash\":\"%016llx\",\"clocks\":%lld,\"pc\":\"%06x\",\"state_loaded\":%s,\"load_rejected\":%s,\"save_failed\":%s,"
               "\"nvram_start_hash\":\"%016llx\",\"nvram_hash\":\"%016llx\",\"nvram_notice\":%u,\"discs\":%d,\"disc\":%d,\"tray_changes\":%u,\"fault\":\"%s\"}\n",
            frame, translated, native, interpreted, reference ? "true" : "false", (unsigned long long)image_hash, (unsigned long long)pcm_hash,
            (unsigned long long)samples, (unsigned long long)nonzero, nonuniform_frames, CDI_AUDIO_RATE, (unsigned long long)at.cpu,
            (unsigned long long)at.ram, at.clock, (unsigned)at.pc, state_loaded ? "true" : "false", load_rejected ? "true" : "false", save_failed ? "true" : "false",
            (unsigned long long)nvram_start_hash, (unsigned long long)nvram_hash(), save.notice, rr_cdi_media_count(), rr_cdi_media_current() + 1, tray_changes, fault);
    const int okay = !ferror(f);
    return fclose(f) == 0 && okay;
}

/* The engine's handler of each opcode, for the generator of the steps. */
static int list_handlers(void) {
    FILE *f = file_open(handlers_path, L"wb");
    if (!f) return 3;
    for (int op = 0; op < 65536; op++) fprintf(f, "%s\n", rr_cdi_handler(op));
    return fclose(f) ? 3 : 0;
}

static int refuse(const char *why) {
    fprintf(stderr, "%s\n", why);
    SDL_Quit();
    return 3;
}

static int execute(int argc, char **argv) {
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i];
        if (!strcmp(a, "--headless")) headless = 1;
        else if (!strcmp(a, "--reference")) reference = 1;
        else if (i + 1 >= argc) return 2;
        else if (!strcmp(a, "--frames")) frames = atoi(argv[++i]);
        else if (!strcmp(a, "--report")) report_path = argv[++i];
        else if (!strcmp(a, "--pcm")) pcm_path = argv[++i];
        else if (!strcmp(a, "--save-state")) save_path = argv[++i];
        else if (!strcmp(a, "--save-at")) save_at = (unsigned)atoi(argv[++i]);
        else if (!strcmp(a, "--load-state")) load_path = argv[++i];
        else if (!strcmp(a, "--nvram")) nvram_path = argv[++i];
        else if (!strcmp(a, "--trace")) trace_path = argv[++i];
        else if (!strcmp(a, "--capture")) capture_dir = argv[++i];
        else if (!strcmp(a, "--capture-every")) capture_every = (unsigned)atoi(argv[++i]);
        else if (!strcmp(a, "--observe")) observe_path = argv[++i];
        else if (!strcmp(a, "--places")) places_path = argv[++i];
        else if (!strcmp(a, "--handlers")) handlers_path = argv[++i];
        else if (!strcmp(a, "--disc")) disc_path = argv[++i];
        else if (!strcmp(a, "--start-disc")) start_disc = atoi(argv[++i]);
        else if (!strcmp(a, "--change-disc")) change_to_disc = atoi(argv[++i]);
        else if (!strcmp(a, "--change-at")) change_at = atoi(argv[++i]);
        else if (!strcmp(a, "--restart-at")) restart_at = atoi(argv[++i]);
        else if (!strcmp(a, "--script")) { if (!load_script(argv[++i])) return 2; }
        else return 2;
    }
    if (handlers_path) return list_handlers();
    if (frames < 0 || frames > 1000000 || (headless && !frames) || !capture_every) return 2;
    diagnostics = report_path || trace_path;
    if (SDL_Init(SDL_INIT_TIMER)) return 3;
    rom = rr_resource(103, &rom_bytes);
    if (!rom || rom_bytes != PLAYER_ROM_BYTES) return refuse("no player ROM in this executable");
#ifdef RR_CDI_CARTRIDGE
    cartridge = rr_resource(104, &cartridge_bytes);
    if (!cartridge || cartridge_bytes != CARTRIDGE_ROM_BYTES) return refuse("no Digital Video cartridge ROM in this executable");
#endif
    media = disc_open(disc_path, fault, sizeof fault, NULL, NULL);
    if (!media) return refuse(fault);
    if (start_disc < 1 || start_disc > rr_cdi_disc_count(media)) return refuse("the game has no such disc");
    host.disc = start_disc - 1;
    if (reference) rr_cdi_reference();
    if (observe_path) rr_cdi_observe();
    if (!power_on()) return refuse(fault);
    nvram_open();
    nvram_start_hash = nvram_hash();
    if (pcm_path && !(pcm = file_open(pcm_path, L"wb"))) return 3;
    if (trace_path) {
        if (!(trace_file = file_open(trace_path, L"wb"))) return 3;
        fprintf(trace_file, "frame,cpu,ram,image,pcm,samples\n");
    }
    if (load_path) {
        state_loaded = state_file(load_path, 1);
        load_rejected = !state_loaded;
        if (!state_loaded) return 4;
    }
    rr_feedback_start(!headless);           /* without a window: only with RETRO_RECOMP_FEEDBACK=1 */
    if (!reference && !observe_path && (!headless || rr_feedback_enabled())) rr_cdi_recorder = record_note;
    int ran = 1, host_result = 0;
    if (headless) {
        const RrCdiInput released = {0};
        for (int n = 0; n < frames && ran; n++) {
            if (change_to_disc && n == change_at) rr_cdi_media_select(change_to_disc - 1);
            if (restart_at && n == restart_at) {       /* the check of a change of disc: the machine after it starts from a blank battery memory */
                memset(rr_cdi_nvram(machine), 0, RR_CDI_NVRAM_BYTES);
                rr_cdi_restart();
            }
            ran = rr_cdi_host_frame(&released);
        }
    } else {
        host_result = rr_cdi_sdl_main(RR_CDI_TITLE, 1);
        ran = !fault[0];
    }
    if (save_path && !save_at && !state_file(save_path, 0)) save_failed = 1;
    nvram_flush(true);
    if (!ran) fprintf(stderr, "%s\n", fault);
    int okay = report() && ran && !save_failed && !host_result;
    if (observe_path) {
        FILE *f = file_open(observe_path, L"wb");
        if (!f || !rr_cdi_observe_write(f)) okay = 0;
        if (f && fclose(f)) okay = 0;
        f = places_path ? file_open(places_path, L"wb") : NULL;
        if (places_path && (!f || !rr_cdi_places_write(f))) okay = 0;
        if (f && fclose(f)) okay = 0;
    }
    if (pcm && fclose(pcm)) okay = 0;
    if (trace_file && fclose(trace_file)) okay = 0;
    cdi_destroy(machine);
    disc_close(media);
    SDL_Quit();
    return okay ? 0 : 3;
}

static int run(int argc, char **argv) {
    const int result = execute(argc, argv);
    if (result && argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Philips CD-i", fault[0] ? fault : "Unable to start this Philips CD-i game.", NULL);
    return result;
}

#ifdef _WIN32
int main(void) {
    int argc = 0;
    wchar_t **wide_argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    char **argv = calloc((size_t)argc + 1, sizeof *argv);
    if (!wide_argv || !argv) return 3;
    for (int i = 0; i < argc; i++) {
        const int n = WideCharToMultiByte(CP_UTF8, 0, wide_argv[i], -1, NULL, 0, NULL, NULL);
        argv[i] = malloc((size_t)n);
        WideCharToMultiByte(CP_UTF8, 0, wide_argv[i], -1, argv[i], n, NULL, NULL);
    }
    const int result = run(argc, argv);
    for (int i = 0; i < argc; i++) free(argv[i]);
    free(argv);
    LocalFree(wide_argv);
    return result;
}
#else
int main(int argc, char **argv) { return run(argc, argv); }
#endif
