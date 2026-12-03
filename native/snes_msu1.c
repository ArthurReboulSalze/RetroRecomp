/* The MSU-1 of a Super Nintendo game. Original RetroRecomp code: MIT. Staged over the pinned engine's own msu1.c
 * (retrorecomp/snes_msu1.py); see snes_msu1.h.
 *
 * Registers, as the chip's public description and the emulators that run the packs agree on them:
 *   read  $2000 status (bit 5 repeat, 4 playing, 3 no such track, 2-0 revision), $2001 next data byte, $2002-$2007 "S-MSU1"
 *   write $2000-$2003 data position (taken on $2003), $2004-$2005 track (taken on $2005), $2006 volume,
 *         $2007 bit 0 play, bit 1 repeat, bit 2 (with bit 0 clear) keep the place for the next time this track is chosen
 *
 * What the game can read depends on the registers it wrote, on the lengths of the files and on the sound asked for, never on the
 * disk's speed: a track's length is read when it is chosen, and music that is not there yet is silence, not a wait. The two busy
 * bits are therefore always clear. */
#ifndef _WIN32
#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#endif
#ifndef SDL_MAIN_HANDLED
#define SDL_MAIN_HANDLED
#endif
#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "platform_io.h"
#include "snes/msu1.h"
#include "snes/snes_msu1.h"
#ifndef _WIN32
#include <dirent.h>
#endif

extern double RtlAudioOutputRate(void);

enum { TRACK_RATE = 44100, HEADER = 8, REVISION = 2, PATH_CAP = 2048,
       BLOCK = 4096, SLOTS = 24, AHEAD = 20 };          /* 20 blocks: 1.8 s of music read ahead */
#define NO_TRACK 0xffffffffu
#define NO_BLOCK UINT64_MAX

static struct {
    bool opened, left_out, present;
    wchar_t base[PATH_CAP];                             /* folder and prefix, without "-<track>.pcm" or ".msu" */
    /* registers */
    bool playing, repeat, missing, chosen;
    uint8_t volume, track_low, seek[4];
    uint16_t track;
    uint32_t resume_track;
    uint64_t resume_position;
    /* music: `position` is the next frame of the track, `fraction` the way to it in 1/output-rate steps */
    uint64_t position, length, loop;
    uint32_t fraction;
    int16_t previous[2];                                /* the frame before `position`, for the interpolation only */
    /* data */
    FILE *data;
    uint64_t data_position, data_size, data_at;
} chip;

/* The blocks of the track in memory. `file` is held by whoever reads the track's file, `table` by whoever looks at the slots. */
static struct {
    SDL_mutex *file, *table;
    SDL_cond *wake;
    SDL_Thread *thread;
    FILE *track;
    bool quit;
    uint64_t wanted, length, loop;                      /* the block playing; the track's frames, its loop frame or NO_BLOCK */
    unsigned generation;
    uint64_t late;
    struct { uint64_t block; int16_t pcm[BLOCK * 2]; } *slot;
} music;

static bool seek_to(FILE *file, uint64_t offset) {
#ifdef _WIN32
    return _fseeki64(file, (int64_t)offset, SEEK_SET) == 0;
#else
    return fseeko(file, (off_t)offset, SEEK_SET) == 0;
#endif
}
static uint64_t file_size(FILE *file) {
#ifdef _WIN32
    if (_fseeki64(file, 0, SEEK_END)) return 0;
    const int64_t size = _ftelli64(file);
#else
    if (fseeko(file, 0, SEEK_END)) return 0;
    const int64_t size = (int64_t)ftello(file);
#endif
    return size > 0 ? (uint64_t)size : 0;
}

/* ---- the pack ------------------------------------------------------------------------------------------------------------- */

static wchar_t lower(wchar_t c) { return c >= L'A' && c <= L'Z' ? (wchar_t)(c + 32) : c; }
static bool ends_with(const wchar_t *name, size_t length, const wchar_t *suffix) {
    const size_t n = wcslen(suffix);
    if (length <= n) return false;
    for (size_t i = 0; i < n; ++i) if (lower(name[length - n + i]) != suffix[i]) return false;
    return true;
}
/* The length of the prefix of a pack's file ("<prefix>-<number>.pcm", "<prefix>.msu"), 0 for another file. */
static size_t prefix_length(const wchar_t *name) {
    size_t n = wcslen(name);
    if (ends_with(name, n, L".msu")) return n - 4;
    if (!ends_with(name, n, L".pcm")) return 0;
    n -= 4;
    size_t digits = n;
    while (digits && name[digits - 1] >= L'0' && name[digits - 1] <= L'9') --digits;
    return digits < n && digits > 1 && name[digits - 1] == L'-' ? digits - 1 : 0;
}
typedef struct { wchar_t prefix[256]; unsigned files; } Candidate;
static void consider(Candidate *list, unsigned *count, unsigned capacity, const wchar_t *name) {
    const size_t n = prefix_length(name);
    if (!n || n >= 256) return;
    unsigned i = 0;
    while (i < *count && (wcslen(list[i].prefix) != n || wcsncmp(list[i].prefix, name, n))) ++i;
    if (i == *count) {
        if (i == capacity) return;
        wmemcpy(list[i].prefix, name, n); list[i].prefix[n] = 0; list[i].files = 0;
        ++*count;
    }
    ++list[i].files;
}
static bool find_pack(const wchar_t *folder) {
    enum { CANDIDATES = 16 };
    Candidate *list = calloc(CANDIDATES, sizeof *list);
    unsigned count = 0, best = 0;
    if (!list) return false;
#ifdef _WIN32
    wchar_t pattern[PATH_CAP];
    WIN32_FIND_DATAW found;
    if (rr_wide_copy(pattern, PATH_CAP, folder) == 0 && rr_wide_append(pattern, PATH_CAP, L"\\*") == 0) {
        HANDLE handle = FindFirstFileW(pattern, &found);
        if (handle != INVALID_HANDLE_VALUE) {
            do if (!(found.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) consider(list, &count, CANDIDATES, found.cFileName);
            while (FindNextFileW(handle, &found));
            FindClose(handle);
        }
    }
#else
    char path[PATH_CAP * 4];
    DIR *directory = rr_to_utf8(folder, path, sizeof path) ? opendir(path) : NULL;
    if (directory) {
        struct dirent *entry;
        wchar_t name[512];
        while ((entry = readdir(directory)) != NULL)
            if (rr_from_utf8(entry->d_name, name, 512)) consider(list, &count, CANDIDATES, name);
        closedir(directory);
    }
#endif
    /* The folder gives its files in no promised order: equal counts are settled by name. */
    for (unsigned i = 1; i < count; ++i)
        if (list[i].files > list[best].files || (list[i].files == list[best].files && wcscmp(list[i].prefix, list[best].prefix) < 0)) best = i;
    const bool ok = count && rr_wide_copy(chip.base, PATH_CAP, folder) == 0 && rr_wide_append(chip.base, PATH_CAP, RR_SLASH_W) == 0 &&
        rr_wide_append(chip.base, PATH_CAP, list[best].prefix) == 0;
    free(list);
    return ok;
}
static FILE *open_part(const wchar_t *suffix) {
    wchar_t path[PATH_CAP];
    if (!chip.opened || rr_wide_copy(path, PATH_CAP, chip.base) || rr_wide_append(path, PATH_CAP, suffix)) return NULL;
    return rr_fopen(path, L"rb");
}

/* ---- the music's blocks --------------------------------------------------------------------------------------------------- */

static bool read_block(FILE *file, uint64_t length, uint64_t block, int16_t *pcm) {
    const uint64_t first = block * BLOCK;
    const size_t frames = first >= length ? 0 : length - first < BLOCK ? (size_t)(length - first) : BLOCK;
    uint8_t *raw = (uint8_t *)pcm;
    const size_t got = frames && seek_to(file, HEADER + first * 4) ? fread(raw, 4, frames, file) : 0;
    memset(raw + got * 4, 0, (size_t)(BLOCK - got) * 4);
    for (size_t i = 0; i < got * 2; ++i) pcm[i] = (int16_t)(raw[i * 2] | (uint16_t)raw[i * 2 + 1] << 8);
    return got == frames;
}
/* The block after `block` in play order; NO_BLOCK past the end of a track that does not repeat. */
static uint64_t block_after(uint64_t block, uint64_t length, uint64_t loop) {
    if ((block + 1) * BLOCK < length) return block + 1;
    return loop == NO_BLOCK ? NO_BLOCK : loop / BLOCK;
}
static int slot_of(uint64_t block) {
    for (int i = 0; i < SLOTS; ++i) if (music.slot[i].block == block) return i;
    return -1;
}
/* A slot that holds nothing wanted soon (the window is shorter than the table, so there is one). */
static int free_slot(void) {
    uint64_t window[AHEAD], block = music.wanted;
    int count = 0;
    for (; count < AHEAD && block != NO_BLOCK; ++count) { window[count] = block; block = block_after(block, music.length, music.loop); }
    for (int i = 0; i < SLOTS; ++i) {
        bool needed = false;
        for (int n = 0; n < count; ++n) needed |= music.slot[i].block == window[n];
        if (!needed) return i;
    }
    return 0;
}
/* Called with `table` held: the next block to read, NO_BLOCK when all of the window is there. */
static uint64_t next_missing(void) {
    uint64_t block = music.wanted;
    for (int n = 0; n < AHEAD && block != NO_BLOCK; ++n) {
        if (slot_of(block) < 0) return block;
        block = block_after(block, music.length, music.loop);
    }
    return NO_BLOCK;
}
static int SDLCALL read_ahead(void *unused) {
    static int16_t pcm[BLOCK * 2];
    (void)unused;
    SDL_LockMutex(music.table);
    while (!music.quit) {
        const uint64_t block = next_missing();
        if (block == NO_BLOCK) { SDL_CondWait(music.wake, music.table); continue; }
        const unsigned generation = music.generation;
        const uint64_t length = music.length;
        SDL_UnlockMutex(music.table);
        SDL_LockMutex(music.file);
        /* Another track may have been chosen meanwhile: its file is in place and these numbers are not its own. */
        SDL_LockMutex(music.table);
        const bool current = generation == music.generation && music.track;
        SDL_UnlockMutex(music.table);
        if (current) read_block(music.track, length, block, pcm);
        SDL_UnlockMutex(music.file);
        SDL_LockMutex(music.table);
        if (current && generation == music.generation && slot_of(block) < 0) {
            const int i = free_slot();
            memcpy(music.slot[i].pcm, pcm, sizeof pcm);
            music.slot[i].block = block;
        }
    }
    SDL_UnlockMutex(music.table);
    return 0;
}
/* The track's file changes hands; the block at `position` is read at once, so a track starts without a hole. */
static void music_set(FILE *file) {
    SDL_LockMutex(music.file);
    SDL_LockMutex(music.table);
    if (music.track && music.track != file) fclose(music.track);
    music.track = file;
    ++music.generation;
    music.length = file ? chip.length : 0;
    music.loop = file && chip.repeat ? chip.loop : NO_BLOCK;
    music.wanted = file ? chip.position / BLOCK : NO_BLOCK;
    for (int i = 0; i < SLOTS; ++i) music.slot[i].block = NO_BLOCK;
    if (file) {
        read_block(file, music.length, music.wanted, music.slot[0].pcm);
        music.slot[0].block = music.wanted;
    }
    SDL_CondSignal(music.wake);
    SDL_UnlockMutex(music.table);
    SDL_UnlockMutex(music.file);
}
static void music_follow(void) {
    SDL_LockMutex(music.table);
    if (music.track) {
        const uint64_t wanted = chip.position / BLOCK, loop = chip.repeat ? chip.loop : NO_BLOCK;
        if (wanted != music.wanted || loop != music.loop) {
            music.wanted = wanted; music.loop = loop;
            SDL_CondSignal(music.wake);
        }
    }
    SDL_UnlockMutex(music.table);
}
static bool music_start(bool streamed) {
    music.file = SDL_CreateMutex(); music.table = SDL_CreateMutex(); music.wake = SDL_CreateCond();
    music.slot = malloc(SLOTS * sizeof *music.slot);
    music.wanted = NO_BLOCK; music.loop = NO_BLOCK; music.quit = false; music.late = 0;
    if (!music.file || !music.table || !music.wake || !music.slot) return false;
    for (int i = 0; i < SLOTS; ++i) music.slot[i].block = NO_BLOCK;
    /* Without the thread the blocks are read when they are played. */
    if (streamed) music.thread = SDL_CreateThread(read_ahead, "MSU-1 music", NULL);
    return true;
}
static void music_stop(void) {
    if (music.thread) {
        SDL_LockMutex(music.table); music.quit = true; SDL_CondSignal(music.wake); SDL_UnlockMutex(music.table);
        SDL_WaitThread(music.thread, NULL);
    }
    if (music.track) fclose(music.track);
    if (music.wake) SDL_DestroyCond(music.wake);
    if (music.table) SDL_DestroyMutex(music.table);
    if (music.file) SDL_DestroyMutex(music.file);
    free(music.slot);
    memset(&music, 0, sizeof music);
}

/* ---- tracks and data ------------------------------------------------------------------------------------------------------ */

/* The file of a track, its length and its loop point; NULL when there is none or it is not a track ("MSU1", then samples). */
static FILE *open_track(uint16_t track, uint64_t *length, uint64_t *loop) {
    wchar_t suffix[32];
    swprintf(suffix, 32, L"-%u.pcm", (unsigned)track);
    FILE *file = open_part(suffix);
    uint8_t header[HEADER];
    if (!file) return NULL;
    const uint64_t size = file_size(file);
    if (size < HEADER + 4 || !seek_to(file, 0) || fread(header, 1, HEADER, file) != HEADER || memcmp(header, "MSU1", 4)) {
        fclose(file);
        return NULL;
    }
    *length = (size - HEADER) / 4;
    *loop = (uint32_t)header[4] | (uint32_t)header[5] << 8 | (uint32_t)header[6] << 16 | (uint32_t)header[7] << 24;
    if (*loop >= *length) *loop = 0;
    return file;
}
static void place(uint64_t position) {
    chip.position = position; chip.fraction = 0;
    chip.previous[0] = chip.previous[1] = 0;
}
static void choose_track(uint16_t track) {
    chip.track = track; chip.chosen = true;
    chip.playing = chip.repeat = false;
    chip.length = chip.loop = 0;
    place(0);
    FILE *file = open_track(track, &chip.length, &chip.loop);
    chip.missing = file == NULL;
    if (file && chip.resume_track == track) {
        place(chip.resume_position < chip.length ? chip.resume_position : 0);
        chip.resume_track = NO_TRACK; chip.resume_position = 0;
    }
    if (music.slot) music_set(file); else if (file) fclose(file);
}
static uint8_t data_byte(void) {
    if (!chip.data || chip.data_position >= chip.data_size) return 0;
    if (chip.data_at != chip.data_position && !seek_to(chip.data, chip.data_position)) return 0;
    const int byte = fgetc(chip.data);
    chip.data_at = ++chip.data_position;
    if (byte == EOF) { clearerr(chip.data); chip.data_at = NO_BLOCK; return 0; }
    return (uint8_t)byte;
}

/* ---- the calls of the pinned engine (snes/msu1.h) -------------------------------------------------------------------------- */

void msu1_init(void) { rr_msu1_close(); }               /* the pack is opened by the backend, never by a variable of the system */
bool msu1_enabled(void) { return chip.present; }
uint8_t msu1_read(uint16_t reg) {
    static const char name[6] = {'S', '-', 'M', 'S', 'U', '1'};
    if (!chip.present) return 0;
    switch (reg & 7) {
    case 0: return (uint8_t)(chip.repeat << 5 | chip.playing << 4 | chip.missing << 3 | REVISION);
    case 1: return data_byte();
    default: return (uint8_t)name[(reg & 7) - 2];
    }
}
void msu1_write(uint16_t reg, uint8_t value) {
    if (!chip.present) return;
    switch (reg & 7) {
    case 0: case 1: case 2: chip.seek[reg & 3] = value; break;
    case 3:
        chip.seek[3] = value;
        chip.data_position = (uint32_t)chip.seek[0] | (uint32_t)chip.seek[1] << 8 | (uint32_t)chip.seek[2] << 16 | (uint32_t)value << 24;
        break;
    case 4: chip.track_low = value; break;
    case 5: choose_track((uint16_t)(chip.track_low | value << 8)); break;
    case 6: chip.volume = value; break;
    case 7:
        if (!chip.chosen || chip.missing) break;
        chip.repeat = (value & 2) != 0;
        chip.playing = (value & 1) != 0;
        if (!chip.playing && (value & 4)) { chip.resume_track = chip.track; chip.resume_position = chip.position; }
        music_follow();
        break;
    }
}

/* ---- the mix -------------------------------------------------------------------------------------------------------------- */

/* One frame of the track as it will be heard, `position` already inside it. */
static bool frame_at(uint64_t position, int16_t out[2]) {
    static int last;
    const uint64_t block = position / BLOCK;
    if (last >= SLOTS || music.slot[last].block != block) last = slot_of(block);
    if (last < 0 && !music.thread) {
        last = free_slot();
        music.slot[last].block = NO_BLOCK;
        read_block(music.track, music.length, block, music.slot[last].pcm);
        music.slot[last].block = block;
    }
    if (last < 0) { last = 0; out[0] = out[1] = 0; return false; }
    memcpy(out, music.slot[last].pcm + (position % BLOCK) * 2, 4);
    return true;
}
static uint64_t frame_after(uint64_t position) {
    if (position == NO_BLOCK || position + 1 < chip.length) return position == NO_BLOCK ? NO_BLOCK : position + 1;
    return chip.repeat ? chip.loop : NO_BLOCK;
}
/* Four-point cubic between b and c, `t` of `whole` of the way. */
static int cubic(int a, int b, int c, int d, uint32_t t, uint32_t whole) {
    const double x = (double)t / whole;
    const double y = b + 0.5 * x * (c - a + x * (2.0 * a - 5.0 * b + 4.0 * c - d + x * (3.0 * (b - c) + d - a)));
    return (int)(y < 0 ? y - 0.5 : y + 0.5);
}
void msu1_mix(int16_t *out, int frames) {
    if (!chip.present || !chip.playing || !music.track || frames <= 0) return;
    const double asked = RtlAudioOutputRate();
    const uint32_t rate = asked >= 1.0 ? (uint32_t)(asked + 0.5) : TRACK_RATE;
    bool late = false;
    SDL_LockMutex(music.table);
    int16_t window[4][2];
    bool loaded = false;
    for (int i = 0; i < frames && chip.playing; ++i) {
        if (!loaded) {
            uint64_t at = chip.position;
            memcpy(window[0], chip.previous, 4);
            for (int n = 1; n < 4; ++n) {
                if (at == NO_BLOCK) window[n][0] = window[n][1] = 0;
                else late |= !frame_at(at, window[n]);
                at = frame_after(at);
            }
            loaded = true;
        }
        for (int side = 0; side < 2; ++side) {
            const int sample = cubic(window[0][side], window[1][side], window[2][side], window[3][side], chip.fraction, rate);
            const int mixed = out[i * 2 + side] + sample * chip.volume / 255;
            out[i * 2 + side] = (int16_t)(mixed < -32768 ? -32768 : mixed > 32767 ? 32767 : mixed);
        }
        chip.fraction += TRACK_RATE;
        for (int passed = 1; chip.fraction >= rate; ++passed) {   /* once at 48 kHz; more at an output slower than the track */
            const uint64_t next = frame_after(chip.position);
            chip.fraction -= rate;
            memcpy(chip.previous, window[passed < 4 ? passed : 3], 4);
            loaded = false;
            if (next == NO_BLOCK) { chip.playing = false; place(0); break; }
            chip.position = next;
        }
    }
    music.late += late;
    SDL_UnlockMutex(music.table);
    music_follow();
}

/* ---- the backend's calls (snes_msu1.h) ------------------------------------------------------------------------------------- */

void rr_msu1_reset(void) {
    if (music.slot) music_set(NULL);
    chip.playing = chip.repeat = chip.missing = chip.chosen = false;
    chip.volume = 255; chip.track_low = 0; chip.track = 0;
    memset(chip.seek, 0, sizeof chip.seek);
    chip.resume_track = NO_TRACK; chip.resume_position = 0;
    chip.length = chip.loop = 0;
    chip.data_position = 0;
    place(0);
    chip.present = chip.opened && !chip.left_out;
}
void rr_msu1_close(void) {
    music_stop();
    if (chip.data) fclose(chip.data);
    const bool left_out = chip.left_out;
    memset(&chip, 0, sizeof chip);
    chip.left_out = left_out;
    rr_msu1_reset();
}
bool rr_msu1_open(const wchar_t *folder, bool streamed) {
    rr_msu1_close();
    if (!folder || !find_pack(folder) || !music_start(streamed)) { rr_msu1_close(); return false; }
    chip.opened = true;
    chip.data = open_part(L".msu");
    if (chip.data) { chip.data_size = file_size(chip.data); chip.data_at = NO_BLOCK; }
    rr_msu1_reset();
    return true;
}
void rr_msu1_leave_out(void) {
    chip.left_out = true;
    rr_msu1_reset();
}
uint64_t rr_msu1_late_blocks(void) { return music.late; }

static void put(uint8_t *out, uint64_t value, unsigned bytes) { for (unsigned i = 0; i < bytes; ++i) out[i] = (uint8_t)(value >> (i * 8)); }
static uint64_t get(const uint8_t *in, unsigned bytes) {
    uint64_t value = 0;
    for (unsigned i = 0; i < bytes; ++i) value |= (uint64_t)in[i] << (i * 8);
    return value;
}
/* 0 "MSU" 1 | 4 flags | 5 volume | 6 track low | 8 seek[4] | 12 track | 16 resume track | 20 fraction | 24 resume position |
 * 32 position | 40 data position | 48 previous frame | 52-63 zero */
void rr_msu1_state_save(uint8_t out[RR_MSU1_STATE_BYTES]) {
    memset(out, 0, RR_MSU1_STATE_BYTES);
    memcpy(out, "MSU\1", 4);
    out[4] = (uint8_t)(chip.present | chip.playing << 1 | chip.repeat << 2 | chip.missing << 3 | chip.chosen << 4);
    if (!chip.present) return;
    out[5] = chip.volume; out[6] = chip.track_low;
    memcpy(out + 8, chip.seek, 4);
    put(out + 12, chip.track, 2); put(out + 16, chip.resume_track, 4); put(out + 20, chip.fraction, 4);
    put(out + 24, chip.resume_position, 8); put(out + 32, chip.position, 8); put(out + 40, chip.data_position, 8);
    put(out + 48, (uint16_t)chip.previous[0], 2); put(out + 50, (uint16_t)chip.previous[1], 2);
}
bool rr_msu1_state_valid(const uint8_t in[RR_MSU1_STATE_BYTES]) {
    if (memcmp(in, "MSU\1", 4) || (in[4] & ~31)) return false;
    if (!(in[4] & 1) && in[4]) return false;                        /* an absent chip plays nothing */
    if ((in[4] & 2) && (!(in[4] & 16) || (in[4] & 8))) return false;   /* what plays was chosen and is there */
    for (unsigned i = 52; i < RR_MSU1_STATE_BYTES; ++i) if (in[i]) return false;
    return true;
}
void rr_msu1_state_load(const uint8_t in[RR_MSU1_STATE_BYTES]) {
    rr_msu1_reset();
    if (chip.left_out || !(in[4] & 1)) return;          /* a state from before the pack: the chip is as at power-on */
    chip.present = true;                                /* a state made with a pack that is gone: the tracks are missing, the game goes on */
    chip.volume = in[5]; chip.track_low = in[6];
    memcpy(chip.seek, in + 8, 4);
    chip.data_position = get(in + 40, 8);
    if (in[4] & 16) {
        choose_track((uint16_t)get(in + 12, 2));
        const uint64_t position = get(in + 32, 8);
        const bool inside = position < chip.length;
        chip.repeat = (in[4] & 4) && !chip.missing;
        chip.playing = (in[4] & 2) && !chip.missing && inside;
        if (inside) {
            place(position);
            chip.fraction = (uint32_t)get(in + 20, 4);
            chip.previous[0] = (int16_t)get(in + 48, 2); chip.previous[1] = (int16_t)get(in + 50, 2);
        }
        if (music.track) music_set(music.track);
    }
    chip.resume_track = (uint32_t)get(in + 16, 4); chip.resume_position = get(in + 24, 8);
}
