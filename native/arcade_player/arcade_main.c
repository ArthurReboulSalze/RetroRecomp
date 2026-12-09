/* The program of an arcade game: the ROMs out of the executable, the headless runs of a conversion with their traces and report, the quick states, the snapshot
 * check, and the window. Every processor is counted apart. Nothing is written unless the command line asks for it. The options are the CPS-1's
 * (docs/ARCADE_PLAYER.md). Original Retro-Recomp code: MIT. */
#define WIN32_LEAN_AND_MEAN
#include "platform_io.h"
#include "embedded_resources.h"
#ifdef _WIN32
#include <shellapi.h>
#endif
#include <SDL.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "miniz.h"
#include "arcade_core.h"
#include "arcade_window.h"
#include "console16_state.h"
#include "arcade_hints.h"
#include "arcade_saves.h"
#include "runtime_feedback.h"

#define FNV_BASIS 14695981039346656037ull
#define FNV_PRIME 1099511628211ull
enum { SCRIPT_ROWS = 8192, CHECKPOINTS = 8, REGIONS = 24 };

static int headless, scripted, diagnostics, performance_only, snapshot_check, ignore_load_error, state_loaded, load_rejected, save_failed;
static long frames;
static const char *report_path, *trace_path, *save_path, *load_path, *capture_dir, *pcm_path;
static unsigned save_at, capture_every = 600, measure_from;
static struct { unsigned frame; const char *path; } checkpoints[CHECKPOINTS];
static unsigned checkpoint_count;
static FILE *trace_file, *pcm;

static uint64_t pcm_hash = FNV_BASIS, image_hash = FNV_BASIS, samples, nonzero, pcm_energy;
static unsigned peak, nonuniform_frames, measured_frames, over_budget_frames;
static double simulation_ms, simulation_max_ms, loop_wall_seconds;
static uint64_t frequency;

typedef struct { unsigned frame; ArcadeHeld held; } Row;
static Row *script;
static unsigned script_count, script_position;
static ArcadeHeld script_held;

/* ------------------------------------------------------------------ files */
static wchar_t *wide(const char *text)
{
    const size_t n = strlen(text) + 1;
    wchar_t *result = calloc(n, sizeof *result);
    if (result && !rr_from_utf8(text, result, n)) { free(result); result = NULL; }
    return result;
}
static FILE *file_open(const char *path, const wchar_t *mode)
{
    wchar_t *name = wide(path);
    FILE *file = name ? rr_fopen(name, mode) : NULL;
    free(name);
    return file;
}
static int state_file(const char *path, int load)
{
    wchar_t *name = wide(path);
    const int ok = name && rr16_state_file(name, load != 0);
    free(name);
    return ok;
}
static uint32_t le32(const uint8_t *p) { return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }

/* ------------------------------------------------------------------ quick states (console16_state.c writes the file around them) */
bool rr16_state_ready(void) { return true; }                             /* asked between two frames only */
uint8_t *rr16_state_capture(size_t *size)
{
    *size = arcade_state_bytes();
    uint8_t *data = malloc(*size);
    if (data) arcade_state_save(data);
    return data;
}
bool rr16_state_restore(const uint8_t *data, size_t size)
{
    if (!arcade_state_load(data, size)) return false;
    script_position = 0;                                                  /* the rows before the state's frame are applied again: what they hold is held */
    memset(&script_held, 0, sizeof script_held);
    arcade_window_discontinuity();
    return true;
}

/* ------------------------------------------------------------------ scripts */
/* « frame p1 p2 [p3 ... p6] [aSLOT=VALUE ...] [gGUN=X,Y | gGUN=off ...] »: pad words in hexadecimal, held until the next line. An analogue position stays where
 * it was put. Lines that begin with # are notes. */
static int parse_row(char *line, Row *row)
{
    char *token = strtok(line, " \t\r\n"), *end;
    if (!token) return 0;
    row->frame = (unsigned)strtoul(token, &end, 10);
    if (*end) return 0;
    int pads = 0;
    while ((token = strtok(NULL, " \t\r\n"))) {
        if (token[0] == 'a' && strchr(token, '=')) {
            const unsigned long slot = strtoul(token + 1, &end, 10);
            if (*end != '=' || slot >= ARCADE_ANALOGS) return 0;
            row->held.analog[slot] = (int32_t)strtol(end + 1, &end, 10);
            row->held.analog_given |= (uint16_t)(1u << slot);
            if (*end) return 0;
        } else if (token[0] == 'g' && strchr(token, '=')) {
            const unsigned long gun = strtoul(token + 1, &end, 10);
            int x, y;
            char tail;
            if (*end != '=' || gun >= ARCADE_GUNS) return 0;
            if (!strcmp(end + 1, "off")) row->held.gun[gun] = (ArcadeGun){0, 0, 1};
            else if (sscanf(end + 1, "%d,%d%c", &x, &y, &tail) == 2 && x >= -32768 && x < 32768 && y >= -32768 && y < 32768)
                row->held.gun[gun] = (ArcadeGun){(int16_t)x, (int16_t)y, 0};
            else return 0;
        } else {
            const unsigned long pad = strtoul(token, &end, 16);
            if (*end || pads >= ARCADE_SEATS || pad >> ARCADE_ACTIONS) return 0;
            row->held.pad[pads++] = (uint16_t)pad;
        }
    }
    return pads >= 1;
}
static int load_script(const char *path)
{
    FILE *file = file_open(path, L"rb");
    if (!file || !(script = calloc(SCRIPT_ROWS, sizeof *script))) return 0;
    char line[512];
    unsigned last = 0;
    while (fgets(line, sizeof line, file)) {
        if (line[0] == '#' || line[0] == '\n' || line[0] == '\r') continue;
        if (script_count == SCRIPT_ROWS || !parse_row(line, &script[script_count]) || script[script_count].frame < last) { fclose(file); return 0; }
        last = script[script_count++].frame;
    }
    fclose(file);
    scripted = 1;
    return script_count != 0;
}
static const ArcadeHeld *scripted_held(void)
{
    script_held.analog_given = 0;
    while (script_position < script_count && script[script_position].frame <= arcade_frame_index()) script_held = script[script_position++].held;
    return &script_held;
}

/* ------------------------------------------------------------------ a gun set's first start (D49) */
/* The adjustment is played a few frames at a time (the window shows its progress between them) or at once (--set-guns). */
static Row *setting_rows;
static unsigned setting_count, setting_last, setting_settle, setting_frame, setting_next;
static ArcadeHeld setting_held;
static void setting_end(void) { free(setting_rows); setting_rows = NULL; setting_count = 0; }

bool arcade_set_guns_begin(const char *text, unsigned settle)
{
    setting_end();
    if (!text || !*text || !arcade_saves_session(NULL, 0) || !(setting_rows = calloc(SCRIPT_ROWS, sizeof *setting_rows))) return false;
    unsigned last = 0;
    for (const char *at = text; *at;) {
        char line[512];
        const size_t length = strcspn(at, "\n");
        if (length >= sizeof line) { setting_end(); return false; }
        memcpy(line, at, length); line[length] = 0;
        at += length + (at[length] == '\n');
        if (!line[0] || line[0] == '#') continue;
        if (setting_count == SCRIPT_ROWS || !parse_row(line, &setting_rows[setting_count]) || setting_rows[setting_count].frame < last) { setting_end(); return false; }
        last = setting_rows[setting_count++].frame;
    }
    if (!setting_count) { setting_end(); return false; }
    setting_last = last; setting_settle = settle; setting_frame = setting_next = 0;
    memset(&setting_held, 0, sizeof setting_held);
    return true;
}

int arcade_set_guns_step(unsigned frames)
{
    if (!setting_rows) return -1;
    const unsigned total = setting_last + setting_settle + 1;
    for (unsigned n = 0; n < frames && setting_frame < total; ++n, ++setting_frame) {
        setting_held.analog_given = 0;
        while (setting_next < setting_count && setting_rows[setting_next].frame <= setting_frame) setting_held = setting_rows[setting_next++].held;
        arcade_frame(&setting_held);
        size_t sound;
        arcade_machine()->audio(&sound);                                  /* this frame's sound: never played */
    }
    if (setting_frame < total) return (int)((uint64_t)setting_frame * 100 / total);
    /* done: frame 0 again, from the memory the adjustment wrote */
    const size_t size = arcade_saves_session(NULL, 0);
    uint8_t *image = malloc(size);
    const bool ok = image && arcade_saves_session(image, size) == size;
    arcade_restart();
    const bool put = ok && arcade_saves_session_put(image, size);
    free(image);
    setting_end();
    return put ? 100 : -1;
}

bool arcade_set_guns(const char *text, unsigned settle)
{
    return arcade_set_guns_begin(text, settle) && arcade_set_guns_step(UINT_MAX) == 100;
}

/* ------------------------------------------------------------------ one frame, with what the run keeps of it */
static void capture(void)
{
    if (!capture_dir || arcade_frame_index() % capture_every) return;
    char path[4096];
    ArcadePicture picture;
    arcade_machine()->picture(0, &picture);
    snprintf(path, sizeof path, "%s/frame-%06u.bmp", capture_dir, (unsigned)arcade_frame_index());
    SDL_Surface *surface = SDL_CreateRGBSurfaceWithFormatFrom((void *)picture.pixels, picture.width, picture.height, 32, picture.pitch * 4, SDL_PIXELFORMAT_RGB888);
    SDL_RWops *rw = SDL_RWFromFile(path, "wb");
    if (!surface || !rw || SDL_SaveBMP_RW(surface, rw, 1)) { fprintf(stderr, "Frame capture failed: %s\n", SDL_GetError()); exit(3); }
    SDL_FreeSurface(surface);
}
static uint64_t picture_hash(int screen, int *uniform)
{
    ArcadePicture picture;
    uint64_t hash = FNV_BASIS;
    arcade_machine()->picture(screen, &picture);
    hash = (hash ^ (unsigned)picture.width) * FNV_PRIME;
    hash = (hash ^ (unsigned)picture.height) * FNV_PRIME;
    *uniform = 1;
    for (int y = 0; y < picture.height; ++y)
        for (int x = 0; x < picture.width; ++x) {
            const uint32_t pixel = picture.pixels[(size_t)y * picture.pitch + x];
            hash = (hash ^ pixel) * FNV_PRIME;
            if (pixel != picture.pixels[0]) *uniform = 0;
        }
    return hash;
}
void arcade_step(const ArcadeHeld *held)
{
    const ArcadeBoard *board = arcade_machine();
    const uint64_t begun = performance_only ? SDL_GetPerformanceCounter() : 0;
    arcade_frame(held);
    const unsigned frame = arcade_frame_index();
    size_t count = 0;
    const int16_t *sound_data = board->audio(&count);
    const size_t values = count * board->audio_channels;
    uint64_t image = 0, sound = FNV_BASIS;
    if (diagnostics) {
        int moving = 0;
        image = FNV_BASIS;
        for (int screen = 0; screen < board->screens; ++screen) {
            int uniform;
            image = (image ^ picture_hash(screen, &uniform)) * FNV_PRIME;
            moving |= !uniform;
        }
        image_hash = (image_hash ^ image) * FNV_PRIME;
        nonuniform_frames += (unsigned)moving;
        for (size_t n = 0; n < values; ++n) {
            const int value = sound_data[n], magnitude = value < 0 ? -value : value;
            pcm_hash = (pcm_hash ^ (uint16_t)value) * FNV_PRIME;
            sound = (sound ^ (uint16_t)value) * FNV_PRIME;
            nonzero += value != 0;
            pcm_energy += (uint64_t)((int64_t)value * value);
            if ((unsigned)magnitude > peak) peak = (unsigned)magnitude;
        }
        samples += values;
    }
    if (pcm && fwrite(sound_data, sizeof *sound_data, values, pcm) != values) { fprintf(stderr, "PCM write failed.\n"); exit(3); }
    if (trace_file)
        fprintf(trace_file, "%u,%016llx,%016llx,%016llx,%016llx,%llu\n", frame, (unsigned long long)board->cpu_hash(), (unsigned long long)board->ram_hash(),
                (unsigned long long)image, (unsigned long long)sound, (unsigned long long)values);
    capture();
    if (save_path && save_at == frame && !state_file(save_path, 0)) save_failed = 1;
    for (unsigned n = 0; n < checkpoint_count; ++n) if (checkpoints[n].frame == frame && !state_file(checkpoints[n].path, 0)) save_failed = 1;
    if (performance_only && frame > measure_from) {
        const double ms = 1000.0 * (double)(SDL_GetPerformanceCounter() - begun) / (double)frequency;
        ++measured_frames; simulation_ms += ms;
        if (ms > simulation_max_ms) simulation_max_ms = ms;
        if (ms * board->frames_numerator > 1000.0 * board->frames_denominator) ++over_budget_frames;
    }
}

/* ------------------------------------------------------------------ the snapshot check (multiplayer) */
/* The determinism of the rollback tier on this very game: a snapshot, frames, the snapshot again, the same frames: the same digests and pictures. A wrong size and
 * a damaged block are refused and change nothing. The pads are pseudo-random and held a few frames, coins and Start included. */
static unsigned check_passed, check_failed;
static void expect(const char *what, int right)
{
    if (right) { ++check_passed; return; }
    ++check_failed;
    fprintf(stderr, "FAIL: %s\n", what);
}
static void check_frame(void)
{
    ArcadeHeld held;
    memset(&held, 0, sizeof held);
    held.live = true;                                                     /* the positions that move are in the snapshots too */
    for (unsigned seat = 0; seat < (unsigned)arcade_game.players; ++seat) {
        uint32_t x = (arcade_frame_index() / 4u + 1u) * 2654435761u ^ (seat + 1u) * 40503u;
        x ^= x >> 15; x *= 2246822519u; x ^= x >> 13;
        held.pad[seat] = (x & 3u) ? 0 : (uint16_t)((x >> 4) & 0xfffu);
    }
    arcade_frame(&held);
}
static int snapshot_self_check(void)
{
    enum { AGAIN = 120, PICTURES = 3 };
    const size_t bytes = arcade_snap_bytes();
    uint8_t *first = malloc(bytes + 8), *second = malloc(bytes + 8);
    static const unsigned phases[] = {0, 1, 57, 333};
    if (!first || !second) return 2;
    for (int n = 0; n < 240; ++n) check_frame();
    for (unsigned phase = 0; phase < sizeof phases / sizeof *phases; ++phase) {
        int uniform, same = 1, pictures_same = 1;
        uint64_t digests[AGAIN], pictures[PICTURES];
        for (unsigned n = 0; n < phases[phase]; ++n) check_frame();
        arcade_snap_save(first);
        memset(second, 0xa5, bytes + 8); arcade_snap_save(second);
        expect("a save over other bytes holds the same bytes", !memcmp(first, second, bytes) && second[bytes] == 0xa5);
        const uint64_t saved = arcade_digest();
        const uint32_t at = arcade_frame_index();
        for (int n = 0; n < AGAIN; ++n) { check_frame(); digests[n] = arcade_digest(); if (n < PICTURES) pictures[n] = picture_hash(0, &uniform); }
        const uint64_t end = arcade_digest();
        expect("the digest is the same when asked twice", arcade_digest() == end);
        expect("a snapshot of another size is refused", !arcade_snap_load(first, bytes - 1) && !arcade_snap_load(first, bytes + 1) && !arcade_snap_load(NULL, bytes));
        second[0] ^= 1;
        expect("a damaged snapshot is refused", !arcade_snap_load(second, bytes));
        expect("a refused load leaves the machine as it was", arcade_digest() == end);
        expect("the snapshot loads", arcade_snap_load(first, bytes));
        expect("the digest and the frame after a load are the saved ones", arcade_digest() == saved && arcade_frame_index() == at);
        for (int n = 0; n < AGAIN; ++n) {
            check_frame();
            same &= arcade_digest() == digests[n];
            if (n < PICTURES) pictures_same &= picture_hash(0, &uniform) == pictures[n];
        }
        expect("the frames run again give the same digests", same);
        expect("and the same pictures", pictures_same);
    }
    printf("{\"stage\":\"arcade_snapshot_check\",\"passed\":%u,\"failed\":%u,\"snapshot_bytes\":%zu,\"frames\":%u}\n", check_passed, check_failed, bytes,
           (unsigned)arcade_frame_index());
    free(first); free(second);
    return check_failed ? 1 : 0;
}

/* ------------------------------------------------------------------ the report */
static const char *const ROLES[] = {"main", "sub", "sub2", "sub3", "sound", "sound2", "device"};
static int report(void)
{
    if (!report_path) return 1;
    FILE *file = file_open(report_path, L"wb");
    if (!file) return 0;
    const ArcadeBoard *board = arcade_machine();
    ArcadeCpu cpus[ARCADE_CPUS];
    const int count = board->cpus(cpus);
    fprintf(file, "{\"stage\":\"arcade\",\"board\":\"%s\",\"set\":\"%s\",\"frames\":%u,\"processors\":[", board->name, arcade_game.set, (unsigned)arcade_frame_index());
    for (int n = 0; n < count; ++n)
        fprintf(file, "%s{\"role\":\"%s\",\"name\":\"%s\",\"native\":%llu,\"%s\":%llu,\"pc\":%u}", n ? "," : "", ROLES[cpus[n].role], cpus[n].name,
                (unsigned long long)cpus[n].native, cpus[n].role == ARCADE_DEVICE ? "emulated" : "interpreted", (unsigned long long)cpus[n].interpreted, (unsigned)cpus[n].pc);
    fprintf(file, "],\"image_hash\":\"%016llx\",\"pcm_hash\":\"%016llx\",\"pcm_samples\":%llu,\"nonzero_samples\":%llu,\"peak\":%u,\"rms\":%.4f,\"nonuniform_frames\":%u,"
                  "\"video_hz\":%.6f,\"pcm_rate\":%.4f,\"pcm_channels\":%u,\"rotation\":%d,\"cpu_hash\":\"%016llx\",\"ram_hash\":\"%016llx\",\"state_bytes\":%zu,"
                  "\"state_loaded\":%s,\"load_rejected\":%s,\"save_failed\":%s,\"loop_wall_seconds\":%.6f,\"performance_only\":%s,\"measured_frames\":%u,"
                  "\"simulation_ms_mean\":%.6f,\"simulation_ms_max\":%.6f,\"simulation_over_budget_frames\":%u",
            (unsigned long long)image_hash, (unsigned long long)pcm_hash, (unsigned long long)samples, (unsigned long long)nonzero, peak,
            samples ? sqrt((double)pcm_energy / (double)samples) : 0.0, nonuniform_frames, (double)board->frames_numerator / board->frames_denominator,
            (double)board->audio_numerator / board->audio_denominator, board->audio_channels, arcade_game.rotation, (unsigned long long)board->cpu_hash(),
            (unsigned long long)board->ram_hash(), arcade_state_bytes(), state_loaded ? "true" : "false", load_rejected ? "true" : "false", save_failed ? "true" : "false",
            loop_wall_seconds, performance_only ? "true" : "false", measured_frames, measured_frames ? simulation_ms / measured_frames : 0.0, simulation_max_ms,
            over_budget_frames);
    if (board->report) board->report(file);
    fputs(",\"observed\":", file);
    if (diagnostics && board->write_observed) board->write_observed(file); else fputs("{}", file);
    fputs("}\n", file);
    const int okay = !ferror(file);
    return fclose(file) == 0 && okay;
}

/* ------------------------------------------------------------------ the ROMs: resource 201 */
/* « RRAP », raw size, zlib of: count, then count times {name[24], size}, then the data. retrorecomp/arcade_game.py writes it. */
static int unpack(uint8_t **content, ArcadeRegion *regions, int *count)
{
    size_t packed;
    const uint8_t *source = rr_resource(201, &packed);
    if (!source || packed < 8 || memcmp(source, "RRAP", 4)) return 0;
    const size_t size = le32(source + 4);
    if (size < 4 || size > (512u << 20)) return 0;
    uint8_t *raw = malloc(size);
    if (!raw) return 0;
    mz_ulong expanded = (mz_ulong)size;
    if (mz_uncompress(raw, &expanded, source + 8, (mz_ulong)(packed - 8)) != MZ_OK || expanded != size) { free(raw); return 0; }
    const uint32_t entries = le32(raw);
    size_t offset = 4 + (size_t)entries * 28;
    if (!entries || entries > REGIONS || offset > size) { free(raw); return 0; }
    for (uint32_t n = 0; n < entries; ++n) {
        const uint8_t *entry = raw + 4 + n * 28;
        const uint32_t length = le32(entry + 24);
        if (entry[23] || length > size - offset) { free(raw); return 0; }
        regions[n] = (ArcadeRegion){(const char *)entry, raw + offset, length};
        offset += length;
    }
    if (offset != size) { free(raw); return 0; }
    *content = raw; *count = (int)entries;
    return 1;
}

static int execute(int argc, char **argv)
{
    const char *dips = NULL;
    int reference = 0, set_guns = 0;
    for (int n = 1; n < argc; ++n) {
        const char *option = argv[n], *value = n + 1 < argc ? argv[n + 1] : NULL;
        if (!strcmp(option, "--headless")) headless = 1;
        else if (!strcmp(option, "--snapshot-check")) { snapshot_check = headless = 1; frames = 1; }
        else if (!strcmp(option, "--reference")) reference = 1;
        else if (!strcmp(option, "--ignore-load-error")) ignore_load_error = 1;
        else if (!strcmp(option, "--set-guns")) set_guns = 1;      /* D49: start as a first start of the window does, the guns set by the set's own adjustment */
        else if (!value) return 2;
        else if (!strcmp(option, "--frames")) { frames = atol(value); ++n; }
        else if (!strcmp(option, "--report")) { report_path = value; ++n; }
        else if (!strcmp(option, "--performance-report")) { report_path = value; performance_only = 1; ++n; }
        else if (!strcmp(option, "--measure-from")) { measure_from = (unsigned)atoi(value); ++n; }
        else if (!strcmp(option, "--pcm")) { pcm_path = value; ++n; }
        else if (!strcmp(option, "--save-state")) { save_path = value; ++n; }
        else if (!strcmp(option, "--save-at")) { save_at = (unsigned)atoi(value); ++n; }
        else if (!strcmp(option, "--load-state")) { load_path = value; ++n; }
        else if (!strcmp(option, "--trace")) { trace_path = value; ++n; }
        else if (!strcmp(option, "--capture")) { capture_dir = value; ++n; }
        else if (!strcmp(option, "--capture-every")) { capture_every = (unsigned)atoi(value); ++n; }
        else if (!strcmp(option, "--dips")) { dips = value; ++n; }          /* development checks only: conversions keep the catalogue's */
        else if (!strcmp(option, "--script")) { if (!load_script(value)) return 2; ++n; }
        else if (!strcmp(option, "--checkpoint") && n + 2 < argc && checkpoint_count < CHECKPOINTS) {
            const int at = atoi(value);
            if (at < 1 || at > 1000000) return 2;
            checkpoints[checkpoint_count].frame = (unsigned)at; checkpoints[checkpoint_count++].path = argv[n + 2];
            n += 2;
        } else return 2;
    }
    if (frames < 0 || frames > 1000000 || !capture_every || (headless && !frames)) return 2;
    diagnostics = (report_path && !performance_only) || trace_path;         /* normal play keeps the honest counters, without hashes or discovery */
    rr_feedback_start(!headless && arcade_board()->each_observed);          /* F12 says OFF on a board whose play teaches nothing yet */
    if (SDL_Init(SDL_INIT_TIMER)) return 3;
    frequency = SDL_GetPerformanceFrequency();
    ArcadeRegion regions[REGIONS];
    int region_count = 0;
    uint8_t *content = NULL;
    char error[256] = "The game's data is damaged.";
    if (!unpack(&content, regions, &region_count) || !arcade_start(regions, region_count, error, sizeof error)) {
        fprintf(stderr, "%s\n", error);
        free(content); SDL_Quit();
        return 3;
    }
    const ArcadeBoard *board = arcade_machine();
    board->force_reference(reference != 0);
    arcade_hints_begin(diagnostics != 0);
    if (dips && !arcade_dips_parse(dips)) return 2;
    if (pcm_path && !(pcm = file_open(pcm_path, L"wb"))) return 3;
    if (trace_path) {
        if (!(trace_file = file_open(trace_path, L"wb"))) return 3;
        fprintf(trace_file, "frame,cpu,ram,image,pcm,samples\n");
    }
    if (set_guns && (!arcade_game.gun_setting || !arcade_set_guns(arcade_game.gun_setting, GUN_SETTING_SETTLE))) return 4;
    if (load_path) {
        state_loaded = state_file(load_path, 1);
        load_rejected = !state_loaded;
        if (!state_loaded && !ignore_load_error) return 4;
    }
    int result = 0;
    if (snapshot_check) result = snapshot_self_check() ? 3 : 0;
    else if (headless) {
        static const ArcadeHeld nothing;
        const uint64_t begun = SDL_GetPerformanceCounter();
        for (long n = 0; n < frames && !arcade_stopped(); ++n) arcade_step(scripted ? scripted_held() : &nothing);
        if (arcade_stopped()) {
            fprintf(stderr, "The board stopped at frame %u: %s\n", (unsigned)arcade_frame_index(), arcade_stopped());
            result = 5;                                                   /* the report below is still written */
        }
        loop_wall_seconds = (double)(SDL_GetPerformanceCounter() - begun) / (double)frequency;
    } else result = arcade_window();
    if (headless) arcade_hints_keep();                                      /* only with RETRO_RECOMP_FEEDBACK=1; the window did it when it closed */
    if (save_path && !save_at && !state_file(save_path, 0)) save_failed = 1;
    const int stopped = result == 5;
    int okay = report() && !save_failed && !result;
    if (pcm && fclose(pcm)) okay = 0;
    if (trace_file && fclose(trace_file)) okay = 0;
    arcade_stop();
    free(content); free(script);
    SDL_Quit();
    return okay ? 0 : stopped ? 5 : 3;
}

static int started(int argc, char **argv)
{
    const int result = execute(argc, argv);
    if (result && argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, arcade_game.title, "Unable to start this game.", NULL);
    return result;
}
#ifdef _WIN32
int main(void)
{
    int argc = 0;
    wchar_t **given = CommandLineToArgvW(GetCommandLineW(), &argc);
    char **argv = given ? calloc((size_t)argc, sizeof *argv) : NULL;
    if (!argv) return 3;
    for (int n = 0; n < argc; ++n) {
        const int bytes = WideCharToMultiByte(CP_UTF8, 0, given[n], -1, NULL, 0, NULL, NULL);
        if (!(argv[n] = malloc((size_t)bytes))) return 3;
        WideCharToMultiByte(CP_UTF8, 0, given[n], -1, argv[n], bytes, NULL, NULL);
    }
    const int result = started(argc, argv);
    for (int n = 0; n < argc; ++n) free(argv[n]);
    free(argv);
    LocalFree(given);
    return result;
}
#else
int main(int argc, char **argv) { return started(argc, argv); }
#endif
