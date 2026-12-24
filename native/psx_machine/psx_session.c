/* Retro-Recomp PlayStation session (psx_session.h). Original Retro-Recomp code, MIT; linked with Beetle PSX (GPL-2.0), the
 * program it ends up in is GPL-2.0 as a whole.
 *
 * The pack. The files of the player's disc are served to the core under `rrdisc://<name>` by the virtual file system below; a
 * pack names them in a manifest stored at the end of a file (the game's executable, or a pack file of the conversion):
 *
 *     [...][manifest text][trailer: "RRPSXPK1", u64 manifest offset, u64 manifest size, little endian]
 *
 *     RRPSX-PACK 1
 *     source <n> self | <UTF-8 path>             a file the data comes from (self: the pack file itself)
 *     file <name> raw <source> <offset> <size>   bytes of a source
 *     file <name> pbp <source> <image> <data> <blocks> <size>
 *                                                raw sectors of one disc of a PS1 Classics EBOOT: `image` is the file offset of its
 *                                                PSISOIMG0000, `data` the file offset its block offsets count from, `blocks` the
 *                                                number of 16-sector blocks of its table (at image + 0x4000)
 *     disc <name>                                the sheet the core loads for each disc, in order
 *
 * A conversion's pack file names the player's files where they are (sources by path); an exported game names only itself. */
#include "psx_session.h"

#include <libretro.h>
#include "mednafen/psx/gpu.h"
#include "mednafen/psx/psx_mem.h"
#include "libretro_vulkan_host.h"
#include <encodings/deflate.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#endif

/* Set by the session before retro_load_game; read by Beetle's BIOS loader (our anchored change of libretro.c). */
extern const unsigned char *rr_psx_bios_data;
extern void (*rr_psx_bios_hook)(uint32_t pc, uint32_t ld_which, uint32_t ld_value);
/* The Analog button of each pad and the pad as the console reads it (our anchored changes of input.c). */
extern int rr_psx_analog_held[];
int rr_psx_dualshock_analog(unsigned port);   /* our anchored change of frontio.c */
uint32_t rr_psx_input_buttons(unsigned player);
void input_update(bool libretro_supports_bitmasks, retro_input_state_t input_state_cb);
/* Counted by Beetle's instruction fetch and by the game's native steps (our anchored changes of cpu.c). */
extern uint64_t rr_psx_fetched_count, rr_psx_native_count, rr_psx_unrun_count;
/* The CPU state between two frames (our anchored change of cpu.c) and the GTE's registers (Beetle's own readers). */
void rr_psx_cpu_registers(uint32_t out[41]);
uint32_t GTE_ReadCR(unsigned int which);
uint32_t GTE_ReadDR(unsigned int which);

#define PACK_MAGIC "RRPSXPK1"
#define MAX_SOURCES 16
#define MAX_FILES 256
#define MAX_DISCS 8
#define PBP_BLOCK (16u * 2352u)
#define MAX_OPTIONS 48

typedef struct {
    char name[96];
    int pbp, source;
    uint64_t offset, size;          /* raw: bytes of the source; pbp: the image offset, and the decoded size */
    uint64_t data;
    uint32_t blocks;
    uint32_t *block_offset;         /* pbp: file offset of each block */
    uint32_t *block_size;
} PackFile;

struct RrPsxSession {
    char error[256];
    FILE *sources[MAX_SOURCES];
    PackFile files[MAX_FILES];
    int file_count;
    char discs[MAX_DISCS][96];
    int disc_count, disc;
    int swap_frames, swap_target;   /* a disc change in progress */
    uint64_t disc_read[16];         /* bytes of each disc the core read since the session opened (the conversion's disc check) */
    /* The automatic disc change (1.15.7, rr_psx_auto_disc): the CD controller's commands of the frame running, the last one that was
     * not GetStat, the Stop that arms the rule and the GetStat-only polling since (its first and last frame), the changes made. Kept
     * by the session, never in a quick state: a state loaded or a Restart starts it again. */
    int auto_disc;
    unsigned cd_commands, cd_other, cd_last;
    int cd_armed;
    uint64_t cd_poll_first, cd_poll_last;
    unsigned auto_changes;
    struct { char key[64], value[64]; } options[MAX_OPTIONS];
    int option_count, options_changed;
    unsigned pad[2];
    int16_t sticks[2][4];
    int gun_kind[2];                /* RR_PSX_PAD, RR_PSX_GUNCON or RR_PSX_JUSTIFIER, from RrPsxGame.guns */
    int16_t gun_x[2], gun_y[2];     /* libretro's light-gun range, -32767..32767 across the picture */
    unsigned gun_buttons[2];        /* RR_PSX_GUN_* */
    uint16_t rumble[2][2];
    int loaded;                     /* the core has the game: it is unloaded at close */
    /* 1.7.7: the renderer drawing (1 the graphics card, 0 the CPU), why the card asked for was not used, the card's picture
     * read back (0x00RRGGBB, `hw_capacity` pixels). */
    int renderer;
    char renderer_note[160];
    uint32_t *hw_picture;
    size_t hw_capacity;
    int halve;                  /* the card's frames reduced by two (Supersampling) */
    int halve_next, halve_wait; /* a change waiting for the core's new drawing size (it comes a frame after the option) */
    unsigned last_w, last_h;    /* the card's last frame as drawn (placeholders under 128 pixels left out) */
    /* The last picture: the core's own frame surface, never copied (it lives until the core's next frame); `pitch` pixels
     * between rows. Its pixels are 0x00RRGGBB (Beetle writes no alpha). With the graphics card, `hw_picture`. */
    const uint32_t *picture;
    int pitch;
    int width, height;
    double aspect, fps;
    int16_t audio[2 * 8192];
    size_t audio_frames;
    uint64_t frame;
    struct retro_disk_control_ext_callback disk;
    int has_disk;
    uint8_t *bios;
};

static RrPsxSession *g;                       /* Beetle keeps its state in globals: one session per process */

static FILE *open_utf8(const char *path) {
#ifdef _WIN32
    wchar_t wide[4096];
    if (!MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 4096)) return NULL;
    return _wfopen(wide, L"rb");
#else
    return fopen(path, "rb");
#endif
}

static int seek64(FILE *f, uint64_t offset) {
#ifdef _WIN32
    return _fseeki64(f, (long long)offset, SEEK_SET);
#else
    return fseeko(f, (off_t)offset, SEEK_SET);
#endif
}

static int read_at(FILE *f, uint64_t offset, void *buffer, size_t length) {
    return seek64(f, offset) == 0 && fread(buffer, 1, length, f) == length;
}

static void fail(RrPsxSession *s, const char *format, ...) {
    va_list args;
    va_start(args, format);
    vsnprintf(s->error, sizeof s->error, format, args);
    va_end(args);
}

/* ---- the pack -------------------------------------------------------------------------------------------------------- */

#define SWAP_FRAMES 60           /* a disc change: the lid open for a second, the disc replaced in the middle of it */
#define PLAYLIST "discs.m3u"      /* psx_pack.PLAYLIST: the sheets of a game of several discs, one a line */

static int load_pbp_table(RrPsxSession *s, PackFile *file) {
    FILE *f = s->sources[file->source];
    uint8_t *table = (uint8_t *)malloc((size_t)file->blocks * 32u);
    if (!table) return 0;
    file->block_offset = (uint32_t *)malloc(file->blocks * sizeof(uint32_t));
    file->block_size = (uint32_t *)malloc(file->blocks * sizeof(uint32_t));
    if (!file->block_offset || !file->block_size || !read_at(f, file->offset + 0x4000u, table, (size_t)file->blocks * 32u)) {
        free(table);
        return 0;
    }
    for (uint32_t i = 0; i < file->blocks; ++i) {
        const uint8_t *e = table + (size_t)i * 32u;
        file->block_offset[i] = (uint32_t)e[0] | (uint32_t)e[1] << 8 | (uint32_t)e[2] << 16 | (uint32_t)e[3] << 24;
        file->block_size[i] = (uint32_t)e[4] | (uint32_t)e[5] << 8;
        if (!file->block_size[i] || file->block_size[i] > PBP_BLOCK) { free(table); return 0; }
    }
    free(table);
    return 1;
}

static int open_pack(RrPsxSession *s, const char *path) {
    FILE *f = open_utf8(path);
    uint8_t trailer[24];
    if (!f) { fail(s, "cannot open %s", path); return 0; }
    if (fseek(f, -24, SEEK_END) != 0 || fread(trailer, 1, 24, f) != 24 || memcmp(trailer, PACK_MAGIC, 8) != 0) {
        fclose(f);
        fail(s, "%s holds no PlayStation pack", path);
        return 0;
    }
    uint64_t offset = 0, size = 0;
    for (int i = 7; i >= 0; --i) { offset = offset << 8 | trailer[8 + i]; size = size << 8 | trailer[16 + i]; }
    if (size == 0 || size > (1u << 20)) { fclose(f); fail(s, "bad pack manifest"); return 0; }
    char *text = (char *)malloc((size_t)size + 1);
    if (!text || !read_at(f, offset, text, (size_t)size)) { free(text); fclose(f); fail(s, "cannot read the pack manifest"); return 0; }
    text[size] = 0;
    s->sources[0] = f;   /* "self" is always source 0 */
    int ok = strncmp(text, "RRPSX-PACK 1\n", 13) == 0;
    for (char *line = strtok(text, "\n"); ok && line; line = strtok(NULL, "\n")) {
        int n = 0;
        if (strncmp(line, "source ", 7) == 0) {
            char *name;
            int index = (int)strtol(line + 7, &name, 10);
            while (*name == ' ') ++name;
            if (index <= 0 || index >= MAX_SOURCES) { ok = 0; break; }
            if (strcmp(name, "self") == 0) continue;
            if (!(s->sources[index] = open_utf8(name))) { fail(s, "cannot open %s", name); ok = 0; }
        } else if (strncmp(line, "file ", 5) == 0) {
            PackFile *file;
            char kind[8];
            unsigned long long a, b, c, d;
            int source;
            if (s->file_count >= MAX_FILES) { ok = 0; break; }
            file = &s->files[s->file_count];
            memset(file, 0, sizeof *file);
            if (sscanf(line + 5, "%95s %7s %d %llu %llu%n", file->name, kind, &source, &a, &b, &n) < 5) { ok = 0; break; }
            if (source < 0 || source >= MAX_SOURCES || !s->sources[source]) { ok = 0; break; }
            file->source = source;
            file->offset = a;
            if (strcmp(kind, "raw") == 0) {
                file->size = b;
            } else if (strcmp(kind, "pbp") == 0 && sscanf(line + 5 + n, "%llu %llu", &c, &d) == 2) {
                file->pbp = 1;
                file->data = b;
                file->blocks = (uint32_t)c;
                file->size = d;
                if (!file->blocks || file->size > (uint64_t)file->blocks * PBP_BLOCK || !load_pbp_table(s, file)) {
                    fail(s, "bad EBOOT block table in the pack");
                    ok = 0;
                    break;
                }
            } else { ok = 0; break; }
            ++s->file_count;
        } else if (strncmp(line, "disc ", 5) == 0) {
            if (s->disc_count >= MAX_DISCS) { ok = 0; break; }
            snprintf(s->discs[s->disc_count++], sizeof s->discs[0], "%s", line + 5);
        }
    }
    free(text);
    if (!ok || !s->disc_count) { if (!s->error[0]) fail(s, "bad pack manifest"); return 0; }
    return 1;
}

static PackFile *find_file(RrPsxSession *s, const char *path) {
    const char *name = path;
    if (strncmp(path, "rrdisc:", 7) != 0) return NULL;
    for (const char *p = path; *p; ++p) if (*p == '/' || *p == '\\' || *p == ':') name = p + 1;
    for (int i = 0; i < s->file_count; ++i)
        if (strcmp(s->files[i].name, name) == 0) return &s->files[i];
    return NULL;
}

/* ---- the virtual file system the core reads its disc through ----------------------------------------------------------- */

struct retro_vfs_file_handle {
    PackFile *file;
    char path[192];                 /* the path it was opened with: the core reopens files by it */
    uint64_t pos;
    int32_t cached;                 /* pbp: the block in `block`, -1 none */
    uint8_t *block;
    void *inflater;
};

static int64_t pbp_read(struct retro_vfs_file_handle *h, uint8_t *out, uint64_t length) {
    RrPsxSession *s = g;
    PackFile *file = h->file;
    uint64_t done = 0;
    while (done < length) {
        uint64_t pos = h->pos + done;
        uint32_t index = (uint32_t)(pos / PBP_BLOCK), within = (uint32_t)(pos % PBP_BLOCK);
        if (index >= file->blocks) break;
        if (h->cached != (int32_t)index) {
            uint32_t stored = file->block_size[index];
            uint8_t *in = (uint8_t *)malloc(stored);
            if (!in || !read_at(s->sources[file->source], file->data + file->block_offset[index], in, stored)) { free(in); return -1; }
            if (stored == PBP_BLOCK) {
                memcpy(h->block, in, PBP_BLOCK);
            } else {
                size_t got = 0, wrote = 0;
                if (!h->inflater && !(h->inflater = rinflate_new(-15))) { free(in); return -1; }
                rinflate_reset(h->inflater, -15);
                rinflate_set_in(h->inflater, in, stored);
                rinflate_set_out(h->inflater, h->block, PBP_BLOCK);
                int code = rinflate_process(h->inflater, &got, &wrote);
                if (code == RDEFLATE_PROCESS_ERROR) { free(in); return -1; }
                if (wrote < PBP_BLOCK) memset(h->block + wrote, 0, PBP_BLOCK - wrote);
            }
            free(in);
            h->cached = (int32_t)index;
        }
        uint64_t n = PBP_BLOCK - within;
        if (n > length - done) n = length - done;
        memcpy(out + done, h->block + within, (size_t)n);
        done += n;
    }
    return (int64_t)done;
}

static const char *RETRO_CALLCONV vfs_get_path(struct retro_vfs_file_handle *h) { return h ? h->path : NULL; }

static struct retro_vfs_file_handle *RETRO_CALLCONV vfs_open(const char *path, unsigned mode, unsigned hints) {
    (void)hints;
    PackFile *file = g ? find_file(g, path) : NULL;
    if (!file || (mode & RETRO_VFS_FILE_ACCESS_WRITE)) return NULL;
    struct retro_vfs_file_handle *h = (struct retro_vfs_file_handle *)calloc(1, sizeof *h);
    if (!h) return NULL;
    h->file = file;
    snprintf(h->path, sizeof h->path, "%s", path);
    h->cached = -1;
    if (file->pbp && !(h->block = (uint8_t *)malloc(PBP_BLOCK))) { free(h); return NULL; }
    return h;
}

static int RETRO_CALLCONV vfs_close(struct retro_vfs_file_handle *h) {
    if (!h) return -1;
    if (h->inflater) rinflate_free(h->inflater);
    free(h->block);
    free(h);
    return 0;
}

static int64_t RETRO_CALLCONV vfs_size(struct retro_vfs_file_handle *h) { return h ? (int64_t)h->file->size : -1; }
static int64_t RETRO_CALLCONV vfs_tell(struct retro_vfs_file_handle *h) { return h ? (int64_t)h->pos : -1; }

static int64_t RETRO_CALLCONV vfs_seek(struct retro_vfs_file_handle *h, int64_t offset, int whence) {
    int64_t base = whence == RETRO_VFS_SEEK_POSITION_CURRENT ? (int64_t)h->pos
                 : whence == RETRO_VFS_SEEK_POSITION_END ? (int64_t)h->file->size : 0;
    if (base + offset < 0) return -1;
    h->pos = (uint64_t)(base + offset);
    return (int64_t)h->pos;
}

static int64_t RETRO_CALLCONV vfs_read(struct retro_vfs_file_handle *h, void *buffer, uint64_t length) {
    if (!h) return -1;
    if (h->pos >= h->file->size) return 0;
    if (length > h->file->size - h->pos) length = h->file->size - h->pos;
    int64_t got;
    if (h->file->pbp) {
        got = pbp_read(h, (uint8_t *)buffer, length);
    } else {
        FILE *f = g->sources[h->file->source];
        if (seek64(f, h->file->offset + h->pos) != 0) return -1;
        got = (int64_t)fread(buffer, 1, (size_t)length, f);
    }
    if (got > 0) {
        h->pos += (uint64_t)got;
        const int disc = h->file->name[0] == 'd' ? atoi(h->file->name + 4) : 0;      /* "disc2-1.bin": the pack's own names */
        if (disc > 0 && disc <= 16) g->disc_read[disc - 1] += (uint64_t)got;
    }
    return got;
}

static int64_t RETRO_CALLCONV vfs_write(struct retro_vfs_file_handle *h, const void *b, uint64_t n) { (void)h; (void)b; (void)n; return -1; }
static int RETRO_CALLCONV vfs_flush(struct retro_vfs_file_handle *h) { (void)h; return 0; }
static int RETRO_CALLCONV vfs_remove(const char *path) { (void)path; return -1; }
static int RETRO_CALLCONV vfs_rename(const char *a, const char *b) { (void)a; (void)b; return -1; }
static int64_t RETRO_CALLCONV vfs_truncate(struct retro_vfs_file_handle *h, int64_t n) { (void)h; (void)n; return -1; }

static int RETRO_CALLCONV vfs_stat(const char *path, int32_t *size) {
    PackFile *file = g ? find_file(g, path) : NULL;
    if (!file) return 0;
    if (size) *size = (int32_t)(file->size > 0x7fffffff ? 0x7fffffff : file->size);
    return RETRO_VFS_STAT_IS_VALID;
}

static int RETRO_CALLCONV vfs_mkdir(const char *dir) { (void)dir; return -1; }
static struct retro_vfs_dir_handle *RETRO_CALLCONV vfs_opendir(const char *dir, bool hidden) { (void)dir; (void)hidden; return NULL; }
static bool RETRO_CALLCONV vfs_readdir(struct retro_vfs_dir_handle *d) { (void)d; return false; }
static const char *RETRO_CALLCONV vfs_dirent_name(struct retro_vfs_dir_handle *d) { (void)d; return NULL; }
static bool RETRO_CALLCONV vfs_dirent_is_dir(struct retro_vfs_dir_handle *d) { (void)d; return false; }
static int RETRO_CALLCONV vfs_closedir(struct retro_vfs_dir_handle *d) { (void)d; return -1; }

static struct retro_vfs_interface vfs_iface = {
    vfs_get_path, vfs_open, vfs_close, vfs_size, vfs_tell, vfs_seek, vfs_read, vfs_write, vfs_flush, vfs_remove, vfs_rename,
    vfs_truncate, vfs_stat, vfs_mkdir, vfs_opendir, vfs_readdir, vfs_dirent_name, vfs_dirent_is_dir, vfs_closedir
};

/* ---- the libretro frontend --------------------------------------------------------------------------------------------- */

/* The core options this session sets; every other option keeps the core's default. Deterministic choices only: the disc is
 * read synchronously at the console's speed, the memory card of slot 1 is the core's own buffer, slot 2 is empty, the real
 * boot runs, no frame is duplicated, the software renderer draws at the console's resolution. */
static const char *const DEFAULTS[][2] = {
    {"beetle_psx_cd_access_method", "sync"},
    {"beetle_psx_cd_fastload", "2x(native)"},
    {"beetle_psx_use_mednafen_memcard0_method", "libretro"},
    {"beetle_psx_enable_memcard1", "disabled"},
    {"beetle_psx_skip_bios", "disabled"},
    {"beetle_psx_internal_resolution", "1x(native)"},
    {"beetle_psx_frame_duping", "disabled"},
    {"beetle_psx_cpu_dynarec", "disabled"},
    {"beetle_psx_display_internal_fps", "disabled"},
    /* The DualShock powers on in digital mode, as the console's pad does (Beetle's default keeps it in analog mode, where a
     * game that reads the d-pad in digital mode, Tomba! for one, sees no direction); the Analog button switches it. */
    {"beetle_psx_analog_toggle", "enabled"},
    /* A 480-line picture shown whole (the GPU draws both fields of the displayed frame), the graphics page's default. */
    {"beetle_psx_deinterlacer", "off"},
    /* The software renderer draws (the reference of every check); the Vulkan renderer compiled beside it is not opened. */
    {"beetle_psx_renderer", "software"},
};

static void set_option(RrPsxSession *s, const char *key, const char *value) {
    for (int i = 0; i < s->option_count; ++i)
        if (strcmp(s->options[i].key, key) == 0) {
            if (strcmp(s->options[i].value, value) != 0) s->options_changed = 1;
            snprintf(s->options[i].value, sizeof s->options[i].value, "%s", value);
            return;
        }
    if (s->option_count < MAX_OPTIONS) {
        snprintf(s->options[s->option_count].key, sizeof s->options[0].key, "%s", key);
        snprintf(s->options[s->option_count].value, sizeof s->options[0].value, "%s", value);
        ++s->option_count;
        s->options_changed = 1;
    }
}

static void RETRO_CALLCONV log_quiet(enum retro_log_level level, const char *format, ...) {
    if (level < RETRO_LOG_WARN || !getenv("RR_PSX_LOG")) return;
    va_list args;
    va_start(args, format);
    vfprintf(stderr, format, args);
    va_end(args);
}

static bool RETRO_CALLCONV rumble_state(unsigned port, enum retro_rumble_effect effect, uint16_t strength) {
    if (!g || port > 1) return false;
    g->rumble[port][effect == RETRO_RUMBLE_STRONG ? 0 : 1] = strength;
    return true;
}

/* The core's own default of each of its options, as it declares them (RETRO_ENVIRONMENT_SET_VARIABLES: "Description;
 * default|other|..."): what a frontend answers for an option it does not set. Answering nothing would leave the core on the
 * initial values of its variables, which are not always its defaults: the DualShock's mode combination was then "no button",
 * and every release of the pad switched it between digital and analog (Tomba! needed two presses to walk back). */
#define MAX_CORE_DEFAULTS 256
static struct { char key[64], value[64]; } core_defaults[MAX_CORE_DEFAULTS];
static int core_default_count;

static void keep_core_defaults(const struct retro_variable *v) {
    core_default_count = 0;
    for (; v && v->key && core_default_count < MAX_CORE_DEFAULTS; ++v) {
        const char *values = v->value ? strstr(v->value, "; ") : NULL;
        if (!values || strlen(v->key) >= sizeof core_defaults[0].key) continue;
        values += 2;
        const size_t n = strcspn(values, "|");
        if (n >= sizeof core_defaults[0].value) continue;
        snprintf(core_defaults[core_default_count].key, sizeof core_defaults[0].key, "%s", v->key);
        memcpy(core_defaults[core_default_count].value, values, n);
        core_defaults[core_default_count].value[n] = 0;
        core_default_count++;
    }
}

/* The libretro Vulkan side shared with the Nintendo 64 (native/libretro_vulkan_host.c): one per process, like the core. */
static RrVkHost vulkan;

static bool RETRO_CALLCONV environment(unsigned cmd, void *data) {
    RrPsxSession *s = g;
    {
        int answer = 0;
        if (rr_vk_host_environment(&vulkan, cmd, data, &answer)) return answer != 0;
    }
    switch (cmd) {
    case RETRO_ENVIRONMENT_GET_VARIABLE: {
        struct retro_variable *var = (struct retro_variable *)data;
        var->value = NULL;
        /* A core built with its hardware renderers (1.7.7: the Vulkan one) names its options beetle_psx_hw_<name>: they are
         * answered under the name the session and the graphics page use, beetle_psx_<name>. */
        char plain[96];
        const char *key = var->key;
        if (key && !strncmp(key, "beetle_psx_hw_", 14) && strlen(key) < sizeof plain) {
            snprintf(plain, sizeof plain, "beetle_psx_%s", key + 14);
            key = plain;
        }
        for (int i = 0; s && i < s->option_count; ++i)
            if (strcmp(s->options[i].key, key) == 0) { var->value = s->options[i].value; return true; }
        for (int i = 0; i < core_default_count; ++i)
            if (strcmp(core_defaults[i].key, var->key) == 0) { var->value = core_defaults[i].value; return true; }
        return false;
    }
    case RETRO_ENVIRONMENT_SET_VARIABLES:
        keep_core_defaults((const struct retro_variable *)data);
        return true;
    case RETRO_ENVIRONMENT_GET_VARIABLE_UPDATE:
        *(bool *)data = s && s->options_changed;
        if (s) s->options_changed = 0;
        return true;
    case RETRO_ENVIRONMENT_SET_PIXEL_FORMAT:
        return *(const enum retro_pixel_format *)data == RETRO_PIXEL_FORMAT_XRGB8888;
    case RETRO_ENVIRONMENT_GET_LOG_INTERFACE:
        ((struct retro_log_callback *)data)->log = log_quiet;
        return true;
    case RETRO_ENVIRONMENT_GET_CAN_DUPE:
        *(bool *)data = false;
        return true;
    case RETRO_ENVIRONMENT_GET_INPUT_BITMASKS:
        return true;
    case RETRO_ENVIRONMENT_GET_RUMBLE_INTERFACE:
        ((struct retro_rumble_interface *)data)->set_rumble_state = rumble_state;
        return true;
    case RETRO_ENVIRONMENT_GET_AUDIO_VIDEO_ENABLE:
        *(int *)data = 3;
        return true;
    case RETRO_ENVIRONMENT_GET_VFS_INTERFACE: {
        struct retro_vfs_interface_info *info = (struct retro_vfs_interface_info *)data;
        if (info->required_interface_version > 3) return false;
        info->required_interface_version = 3;
        info->iface = &vfs_iface;
        return true;
    }
    case RETRO_ENVIRONMENT_GET_SYSTEM_DIRECTORY:
    case RETRO_ENVIRONMENT_GET_SAVE_DIRECTORY:
        /* A folder that holds nothing: the BIOS comes from memory, the memory card from rr_psx_card. */
        *(const char **)data = "rrsys://";
        return true;
    case RETRO_ENVIRONMENT_SET_DISK_CONTROL_EXT_INTERFACE:
        if (s) { s->disk = *(const struct retro_disk_control_ext_callback *)data; s->has_disk = 1; }
        return true;
    case RETRO_ENVIRONMENT_GET_DISK_CONTROL_INTERFACE_VERSION:
        *(unsigned *)data = 1;   /* the second one: it takes the disc to start with */
        return true;
    case RETRO_ENVIRONMENT_SET_SYSTEM_AV_INFO: {
        const struct retro_system_av_info *av = (const struct retro_system_av_info *)data;
        if (s) { s->fps = av->timing.fps; s->aspect = av->geometry.aspect_ratio; }
        return true;
    }
    case RETRO_ENVIRONMENT_SET_GEOMETRY: {
        const struct retro_game_geometry *geometry = (const struct retro_game_geometry *)data;
        if (s) s->aspect = geometry->aspect_ratio;
        return true;
    }
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_DISPLAY:
    case RETRO_ENVIRONMENT_SET_CORE_OPTIONS_UPDATE_DISPLAY_CALLBACK:
    case RETRO_ENVIRONMENT_SET_INPUT_DESCRIPTORS:
    case RETRO_ENVIRONMENT_SET_CONTROLLER_INFO:
    case RETRO_ENVIRONMENT_SET_MEMORY_MAPS:
    case RETRO_ENVIRONMENT_SET_SERIALIZATION_QUIRKS:
    case RETRO_ENVIRONMENT_SET_PERFORMANCE_LEVEL:
    case RETRO_ENVIRONMENT_SET_MESSAGE:
    case RETRO_ENVIRONMENT_SET_MESSAGE_EXT:
        return true;
    default:
        return false;
    }
}

static void RETRO_CALLCONV video_refresh(const void *data, unsigned width, unsigned height, size_t pitch) {
    RrPsxSession *s = g;
    if (!s || !data) return;   /* a duplicated frame keeps the last picture */
    if (data == RETRO_HW_FRAME_BUFFER_VALID) {
        /* The graphics card's picture of this frame, copied into ours (a frame it could not give keeps the last picture). */
        int bgra = 0;
        const uint8_t *src = width && height && width <= RR_PSX_PICTURE_LIMIT && height <= RR_PSX_PICTURE_LIMIT
                                 ? rr_vk_host_read_back(&vulkan, width, height, &bgra) : NULL;
        if (!src) return;
        /* A change of Supersampling takes effect with the first frame drawn at the new size (twice or half the last one), at
         * most four frames later; a session that has drawn nothing yet takes it at once. Beetle's small placeholder frames (64 x
         * 64 while the console shows nothing) are never reduced and do not count as a size. */
        const int placeholder = width < 128 || height < 128;
        if (s->halve_wait && !placeholder) {
            const int doubled = width == 2 * s->last_w && height == 2 * s->last_h, halved = 2 * width == s->last_w && 2 * height == s->last_h;
            if ((s->halve_next && doubled) || (!s->halve_next && halved) || !s->last_w || --s->halve_wait == 0) {
                s->halve = s->halve_next;
                s->halve_wait = 0;
            }
        }
        if (!placeholder) { s->last_w = width; s->last_h = height; }
        if (s->halve && !placeholder) {
            /* Supersampling: each pixel the mean of a 2x2 block of the card's frame, rounded (an odd last row or column is left). */
            const unsigned ow = width / 2, oh = height / 2;
            if ((size_t)ow * oh > s->hw_capacity) {
                uint32_t *grown = (uint32_t *)realloc(s->hw_picture, (size_t)ow * oh * sizeof(uint32_t));
                if (!grown) return;
                s->hw_picture = grown;
                s->hw_capacity = (size_t)ow * oh;
            }
            const int r = bgra ? 2 : 0, b = bgra ? 0 : 2;
            for (unsigned y = 0; y < oh; ++y) {
                const uint8_t *row0 = src + (size_t)(2 * y) * width * 4, *row1 = row0 + (size_t)width * 4;
                uint32_t *out = s->hw_picture + (size_t)y * ow;
                for (unsigned x = 0; x < ow; ++x) {
                    const uint8_t *p = row0 + x * 8, *q = row1 + x * 8;
                    const unsigned red = (p[r] + p[4 + r] + q[r] + q[4 + r] + 2) >> 2;
                    const unsigned green = (p[1] + p[5] + q[1] + q[5] + 2) >> 2;
                    const unsigned blue = (p[b] + p[4 + b] + q[b] + q[4 + b] + 2) >> 2;
                    out[x] = (uint32_t)red << 16 | (uint32_t)green << 8 | blue;
                }
            }
            s->picture = s->hw_picture;
            s->pitch = s->width = (int)ow;
            s->height = (int)oh;
            return;
        }
        if ((size_t)width * height > s->hw_capacity) {
            uint32_t *grown = (uint32_t *)realloc(s->hw_picture, (size_t)width * height * sizeof(uint32_t));
            if (!grown) return;
            s->hw_picture = grown;
            s->hw_capacity = (size_t)width * height;
        }
        rr_vk_host_picture(src, bgra, s->hw_picture, (size_t)width * height);
        s->picture = s->hw_picture;
        s->pitch = (int)width;
        s->width = (int)width;
        s->height = (int)height;
        return;
    }
    if (width > RR_PSX_PICTURE_LIMIT) width = RR_PSX_PICTURE_LIMIT;
    if (height > RR_PSX_PICTURE_LIMIT) height = RR_PSX_PICTURE_LIMIT;
    s->picture = (const uint32_t *)data;
    s->pitch = (int)(pitch / sizeof(uint32_t));
    s->width = (int)width;
    s->height = (int)height;
}

static size_t RETRO_CALLCONV audio_batch(const int16_t *data, size_t frames) {
    RrPsxSession *s = g;
    if (!s) return frames;
    size_t room = sizeof s->audio / sizeof s->audio[0] / 2 - s->audio_frames;
    size_t n = frames < room ? frames : room;
    memcpy(s->audio + s->audio_frames * 2, data, n * 2 * sizeof(int16_t));
    s->audio_frames += n;
    return frames;
}

static void RETRO_CALLCONV audio_sample(int16_t left, int16_t right) {
    int16_t pair[2] = {left, right};
    audio_batch(pair, 1);
}

static void RETRO_CALLCONV input_poll(void) {}

static int16_t RETRO_CALLCONV input_state(unsigned port, unsigned device, unsigned index, unsigned id) {
    RrPsxSession *s = g;
    if (!s || port > 1) return 0;
    if (device == RETRO_DEVICE_JOYPAD) {
        if (id == RETRO_DEVICE_ID_JOYPAD_MASK) return (int16_t)s->pad[port];
        return (int16_t)((s->pad[port] >> id) & 1u);
    }
    if (device == RETRO_DEVICE_ANALOG && index <= RETRO_DEVICE_INDEX_ANALOG_RIGHT && id <= RETRO_DEVICE_ID_ANALOG_Y)
        return s->sticks[port][index * 2 + id];
    if (device == RETRO_DEVICE_LIGHTGUN && s->gun_kind[port]) {
        const unsigned b = s->gun_buttons[port];
        switch (id) {
        case RETRO_DEVICE_ID_LIGHTGUN_SCREEN_X: return s->gun_x[port];
        case RETRO_DEVICE_ID_LIGHTGUN_SCREEN_Y: return s->gun_y[port];
        case RETRO_DEVICE_ID_LIGHTGUN_IS_OFFSCREEN: return (b & RR_PSX_GUN_OFFSCREEN) != 0;
        case RETRO_DEVICE_ID_LIGHTGUN_TRIGGER: return (b & RR_PSX_GUN_TRIGGER) != 0;
        case RETRO_DEVICE_ID_LIGHTGUN_AUX_A: return (b & RR_PSX_GUN_A) != 0;
        /* The GunCon's B; the Justifier's second button is its Start */
        case RETRO_DEVICE_ID_LIGHTGUN_AUX_B: return s->gun_kind[port] == RR_PSX_GUNCON && (b & RR_PSX_GUN_B) != 0;
        case RETRO_DEVICE_ID_LIGHTGUN_START: return s->gun_kind[port] == RR_PSX_JUSTIFIER && (b & RR_PSX_GUN_B) != 0;
        default: return 0;
        }
    }
    return 0;
}

/* ---- the session ------------------------------------------------------------------------------------------------------ */

static void set_device(RrPsxSession *s, int port) {
    retro_set_controller_port_device((unsigned)port, s->gun_kind[port] == RR_PSX_GUNCON ? RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_LIGHTGUN, 0)
                                                   : s->gun_kind[port] == RR_PSX_JUSTIFIER ? RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_LIGHTGUN, 1)
                                                   : RETRO_DEVICE_SUBCLASS(RETRO_DEVICE_ANALOG, 1));
}

void rr_psx_plug(RrPsxSession *s, int port, int device) {
    if (!s || port < 0 || port > 1 || device < RR_PSX_PAD || device > RR_PSX_JUSTIFIER || s->gun_kind[port] == device) return;
    s->gun_kind[port] = device;
    s->gun_buttons[port] = RR_PSX_GUN_OFFSCREEN;
    set_device(s, port);
}

/* The disc in the drive when the game loads, of a game loaded by its playlist: the core takes it when the path is the one it makes of
 * the playlist's line. The first one needs nothing. */
static void start_with_disc(RrPsxSession *s) {
    char path[128];
    if (!s->disc || !s->has_disk || !s->disk.set_initial_image) return;
#ifdef _WIN32
    snprintf(path, sizeof path, "rrdisc://pack\\%s", s->discs[s->disc]);
#else
    snprintf(path, sizeof path, "rrdisc://pack/%s", s->discs[s->disc]);
#endif
    s->disk.set_initial_image((unsigned)s->disc, path);
}

RrPsxSession *rr_psx_open(const RrPsxGame *game, char *error, size_t error_size) {
    if (g) { if (error) snprintf(error, error_size, "a PlayStation session is already open"); return NULL; }
    RrPsxSession *s = (RrPsxSession *)calloc(1, sizeof *s);
    if (!s) { if (error) snprintf(error, error_size, "out of memory"); return NULL; }
    g = s;
    s->aspect = 4.0 / 3.0;
    s->fps = 59.94;
    for (size_t i = 0; i < sizeof DEFAULTS / sizeof DEFAULTS[0]; ++i) set_option(s, DEFAULTS[i][0], DEFAULTS[i][1]);
    for (int port = 0; port < 2; ++port) {
        s->gun_kind[port] = game->guns[port] == RR_PSX_GUNCON || game->guns[port] == RR_PSX_JUSTIFIER ? game->guns[port] : RR_PSX_PAD;
        s->gun_buttons[port] = RR_PSX_GUN_OFFSCREEN;
    }
    /* A gun aims with the player's pointer (the mouse, as a light gun reads it); the host kit draws the reticle, not the core. */
    set_option(s, "beetle_psx_gun_input_mode", "lightgun");
    set_option(s, "beetle_psx_gun_cursor", "off");
    /* A session opened again keeps the options it had (the renderer is built with them: Beetle's in-place rebuild keeps the programs
     * of the old multisampling); the renderer itself is decided below. */
    for (int i = 0; game->options && i < game->option_count; ++i)
        if (strcmp(game->options[i][0], "beetle_psx_renderer") && strcmp(game->options[i][0], "beetle_psx_renderer_software_fb"))
            set_option(s, game->options[i][0], game->options[i][1]);
    /* The graphics card, when asked for and when this computer has a Vulkan loader at all. The software renderer keeps its copy
     * of VRAM at 1x beside it ("Software Framebuffer"): what a game reads back is the console's, and the checks compare it. */
    /* RETRORECOMP_TEST_VULKAN (tests only): "none" acts as a computer without a Vulkan loader, "device" as a card whose device
     * the renderer cannot run on; the fallback to the CPU is then what a player without a usable card gets. */
    const char *test_vulkan = getenv("RETRORECOMP_TEST_VULKAN");
    const int test_none = test_vulkan && !strcmp(test_vulkan, "none"), test_device = test_vulkan && !strcmp(test_vulkan, "device");
    const int want_card = game->vulkan && !test_none && rr_vk_host_loader() != NULL;
    if (game->vulkan && !want_card) snprintf(s->renderer_note, sizeof s->renderer_note, "%s", "No Vulkan loader on this computer.");
    if (want_card) {
        set_option(s, "beetle_psx_renderer", "hardware_vk");
        set_option(s, "beetle_psx_renderer_software_fb", "enabled");
    }
    s->options_changed = 0;
    if (!open_pack(s, game->pack)) goto failed;
    s->disc = game->disc >= 0 && game->disc < s->disc_count ? game->disc : 0;
    if (game->bios) {
        if (!(s->bios = (uint8_t *)malloc(RR_PSX_BIOS_BYTES))) { fail(s, "out of memory"); goto failed; }
        memcpy(s->bios, game->bios, RR_PSX_BIOS_BYTES);
    }
    rr_psx_bios_data = s->bios;
    retro_set_environment(environment);
    retro_set_video_refresh(video_refresh);
    retro_set_audio_sample(audio_sample);
    retro_set_audio_sample_batch(audio_batch);
    retro_set_input_poll(input_poll);
    retro_set_input_state(input_state);
    retro_init();
    {
        char path[128];
        struct retro_game_info info;
        /* Every disc of the game, as a playlist the pack holds: the core changes only to a disc it was given when the game loads.
         * With the first disc's sheet alone, « Change disc » closed the lid on an empty drive. */
        const int playlist = s->disc_count > 1 && find_file(s, "rrdisc://pack/" PLAYLIST) != NULL;
        if (playlist) start_with_disc(s);
        snprintf(path, sizeof path, "rrdisc://pack/%s", playlist ? PLAYLIST : s->discs[s->disc]);
        memset(&info, 0, sizeof info);
        info.path = path;
        if (!retro_load_game(&info)) { fail(s, "the core could not load %s", s->discs[s->disc]); retro_deinit(); goto failed; }
        s->loaded = 1;
        if (want_card) {
            /* The device the renderer creates through its negotiation, then its context. Any refusal: the machine starts again on
             * the CPU renderer (the game has not run a frame), and the note says why. */
            const char *why = !vulkan.negotiation ? "The graphics card renderer did not start."
                            : test_device ? "The Vulkan device lacks what the renderer needs (a test)."
                            : (vulkan.refuse_cpu_device = 1, !rr_vk_host_open(&vulkan, rr_vk_host_loader(), "Retro-Recomp PSX", NULL,
                                                                             NULL, NULL)) ? vulkan.error : NULL;
            if (why) {
                snprintf(s->renderer_note, sizeof s->renderer_note, "%s", why ? why : "");
                retro_unload_game();
                retro_deinit();
                s->loaded = 0;
                rr_vk_host_close(&vulkan);
                set_option(s, "beetle_psx_renderer", "software");
                s->options_changed = 0;
                retro_init();
                if (playlist) start_with_disc(s);       /* forgotten when the game was unloaded */
                if (!retro_load_game(&info)) { fail(s, "the core could not load %s", s->discs[s->disc]); retro_deinit(); goto failed; }
                s->loaded = 1;
            } else {
                if (vulkan.hw.context_reset) vulkan.hw.context_reset();
                s->renderer = 1;
            }
        }
    }
    if (s->disc && s->has_disk && s->disk.get_num_images() > 1 && s->disk.get_image_index() != (unsigned)s->disc) {
        fail(s, "the core did not start with disc %d", s->disc + 1);
        goto failed;
    }
    /* The DualShock, or the light gun the game reads on that port (Beetle's GunCon and Justifier, input.h's subclasses of the
     * libretro light gun). */
    for (int port = 0; port < 2; ++port) set_device(s, port);
    {
        struct retro_system_av_info av;
        retro_get_system_av_info(&av);
        s->fps = av.timing.fps;
        s->aspect = av.geometry.aspect_ratio;
    }
    return s;
failed:
    if (error) snprintf(error, error_size, "%s", s->error[0] ? s->error : "cannot open the game");
    rr_psx_close(s);
    return NULL;
}

void rr_psx_close(RrPsxSession *s) {
    if (!s) return;
    if (g == s && s->renderer) rr_vk_host_close_context(&vulkan);
    if (g == s && s->loaded) { retro_unload_game(); retro_deinit(); }
    if (g == s && s->renderer) rr_vk_host_close(&vulkan);
    free(s->hw_picture);
    for (int i = 0; i < s->file_count; ++i) { free(s->files[i].block_offset); free(s->files[i].block_size); }
    for (int i = 0; i < MAX_SOURCES; ++i) if (s->sources[i]) fclose(s->sources[i]);
    rr_psx_bios_data = NULL;
    free(s->bios);
    if (g == s) g = NULL;
    free(s);
}

int rr_psx_gun_kind(const RrPsxSession *s, int port) { return s && port >= 0 && port < 2 ? s->gun_kind[port] : RR_PSX_PAD; }

void rr_psx_gun(RrPsxSession *s, int port, int x, int y, int width, int height, unsigned buttons) {
    if (!s || port < 0 || port > 1 || !s->gun_kind[port]) return;
    /* Beetle scales libretro's range across the picture it shows (input.c, input_handle_lightgun): the position is a fraction of
     * that picture, its first pixel -32767 and its last +32767. */
    if (width < 2 || height < 2 || x < 0 || y < 0 || x >= width || y >= height) buttons |= RR_PSX_GUN_OFFSCREEN;
    else {
        s->gun_x[port] = (int16_t)(((int64_t)x * 65534) / (width - 1) - 32767);
        s->gun_y[port] = (int16_t)(((int64_t)y * 65534) / (height - 1) - 32767);
    }
    s->gun_buttons[port] = buttons;
}

unsigned rr_psx_input_gun(unsigned player, int *x, int *y);   /* input.c (psx_beetle.py) */

unsigned rr_psx_gun_probe(RrPsxSession *s, int port, int x, int y, int width, int height, unsigned buttons, int *gx, int *gy) {
    if (!s || port < 0 || port > 1 || !s->gun_kind[port]) return 0;
    const int16_t saved_x = s->gun_x[port], saved_y = s->gun_y[port];
    const unsigned saved_buttons = s->gun_buttons[port];
    rr_psx_gun(s, port, x, y, width, height, buttons);
    input_update(true, input_state);
    const unsigned got = rr_psx_input_gun((unsigned)port, gx, gy);
    s->gun_x[port] = saved_x;
    s->gun_y[port] = saved_y;
    s->gun_buttons[port] = saved_buttons;
    input_update(true, input_state);
    return got;
}

void rr_psx_pad(RrPsxSession *s, int player, unsigned bits, const int16_t sticks[4]) {
    if (player < 0 || player > 1) return;
    s->pad[player] = bits & 0xffffu;
    /* A stick at its very edge reads -32768 on one side: Beetle's DualShock turns -32768 into the byte of the other edge
     * (32768 + right - left * 32768 / 32767 is -1, shifted to 0xFF), so a stick pushed straight left went right while every
     * diagonal went left (Ape Escape, 15 November 2026). libretro's analog range is -32767..32767: the edge is held there. */
    for (int i = 0; i < 4; ++i) {
        const int16_t v = sticks ? sticks[i] : 0;
        s->sticks[player][i] = v < -32767 ? -32767 : v;
    }
}

void rr_psx_analog_button(RrPsxSession *s, int player, int held) {
    (void)s;
    if (player >= 0 && player <= 1) rr_psx_analog_held[player] = held != 0;
}

int rr_psx_pad_analog_mode(const RrPsxSession *s, int player) {
    (void)s;
    return player >= 0 && player <= 1 ? rr_psx_dualshock_analog((unsigned)player) : -1;
}

uint32_t rr_psx_pad_probe(RrPsxSession *s, int player, unsigned bits, int analog) {
    if (player < 0 || player > 1) return 0;
    const unsigned saved = s->pad[player];
    const int saved_analog = rr_psx_analog_held[player];
    s->pad[player] = bits & 0xffffu;
    rr_psx_analog_held[player] = analog != 0;
    input_update(true, input_state);   /* what the core reads at its next frame (the frontend answers bit masks) */
    const uint32_t buttons = rr_psx_input_buttons((unsigned)player);
    s->pad[player] = saved;
    rr_psx_analog_held[player] = saved_analog;
    input_update(true, input_state);
    return buttons;
}

/* The automatic disc change (Arthur's wish of 20 December 2026: the change done when the game asks for it). A game that asks for
 * another disc stops the drive (Stop, 08h) and then only asks its status (GetStat, 01h) at least every AUTO_POLL_GAP frames, waiting
 * for the lid to open: AUTO_WAIT_FRAMES of that, the lid closed and no change going on, and the next disc goes in, as « Change disc »
 * puts it (after the last, the first; a wrong one makes the game ask again). Measured on Final Fantasy VII and Metal Gear Solid; no
 * Stop in 26 normal routes of 13 games of several discs (docs/PLAYSTATION.md). Abe's Exoddus waits with Pause, as in its own menu: it
 * is left to « Change disc ». Beetle calls the hook for every command it starts (psx_beetle.py). */
enum { AUTO_WAIT_FRAMES = 120, AUTO_POLL_GAP = 10, CD_GETSTAT = 0x01, CD_STOP = 0x08 };
static RrPsxSession *cd_session;
extern void (*rr_psx_cd_hook)(unsigned command);
static void cd_command(unsigned command) {
    RrPsxSession *s = cd_session;
    if (!s) return;
    ++s->cd_commands;
    if (command != CD_GETSTAT) { s->cd_other = 1; s->cd_last = command; }
}
static void auto_disc_forget(RrPsxSession *s) { s->cd_commands = s->cd_other = 0; s->cd_armed = 0; s->cd_poll_first = 0; }
static void auto_disc_frame(RrPsxSession *s) {
    if (s->cd_commands) {
        if (s->cd_other) {
            s->cd_armed = s->cd_last == CD_STOP;
            s->cd_poll_first = 0;
        } else if (s->cd_armed) {
            if (!s->cd_poll_first || s->frame - s->cd_poll_last > AUTO_POLL_GAP) s->cd_poll_first = s->frame;
            s->cd_poll_last = s->frame;
            if (s->auto_disc && s->disc_count > 1 && !s->swap_frames && s->frame - s->cd_poll_first >= AUTO_WAIT_FRAMES &&
                rr_psx_disc_select(s, (s->disc + 1) % s->disc_count)) {
                ++s->auto_changes;
                auto_disc_forget(s);
            }
        }
    }
    s->cd_commands = s->cd_other = 0;
}
void rr_psx_auto_disc(RrPsxSession *s, int on) { if (s) { s->auto_disc = on != 0; auto_disc_forget(s); } }
unsigned rr_psx_auto_disc_changes(const RrPsxSession *s) { return s ? s->auto_changes : 0; }

int rr_psx_frame(RrPsxSession *s) {
    s->audio_frames = 0;
    cd_session = s;
    rr_psx_cd_hook = cd_command;
    if (s->swap_frames) {
        /* A disc change: the lid is open for a few frames, the disc is replaced, then the lid closes. */
        if (--s->swap_frames == 30 && s->has_disk) s->disk.set_image_index((unsigned)s->swap_target);
        if (s->swap_frames == 0 && s->has_disk) { s->disk.set_eject_state(false); s->disc = s->swap_target; }
    }
    retro_run();
    ++s->frame;
    auto_disc_frame(s);
    return 0;
}

const char *rr_psx_error(const RrPsxSession *s) { return s->error; }

/* A session that has drawn nothing yet (just opened: a Restart, a renderer switch, while a menu holds the machine) shows black,
 * never no picture: the window's filters read the pixels (xBR and Scale2x read them directly). 320 x 240 with a pitch of 320,
 * the sizes the adapter assumes when the session gives none. */
static const uint32_t black_picture[320 * 240];

const uint32_t *rr_psx_picture(const RrPsxSession *s, int *width, int *height, double *aspect) {
    if (width) *width = s->picture ? s->width : 0;
    if (height) *height = s->picture ? s->height : 0;
    if (aspect) *aspect = s->aspect;
    return s->picture ? s->picture : black_picture;
}

void rr_psx_keep_picture(RrPsxSession *s, const uint32_t *pixels, int w, int h, int pitch) {
    if (!s || !pixels || w <= 0 || h <= 0 || pitch < w) return;
    if ((size_t)w * h > s->hw_capacity) {
        uint32_t *grown = (uint32_t *)realloc(s->hw_picture, (size_t)w * h * sizeof(uint32_t));
        if (!grown) return;
        s->hw_picture = grown;
        s->hw_capacity = (size_t)w * h;
    }
    for (int y = 0; y < h; ++y) memcpy(s->hw_picture + (size_t)y * w, pixels + (size_t)y * pitch, (size_t)w * sizeof(uint32_t));
    s->picture = s->hw_picture;
    s->pitch = w;
    s->width = w;
    s->height = h;
}

int rr_psx_picture_pitch(const RrPsxSession *s) { return s->picture ? s->pitch : 0; }

size_t rr_psx_audio(RrPsxSession *s, int16_t *pcm, size_t capacity) {
    size_t n = s->audio_frames < capacity ? s->audio_frames : capacity;
    memcpy(pcm, s->audio, n * 2 * sizeof(int16_t));
    return n;
}

double rr_psx_fps(const RrPsxSession *s) { return s->fps; }

int rr_psx_rumble(const RrPsxSession *s, int player, uint16_t *low, uint16_t *high) {
    if (player < 0 || player > 1) return 0;
    *low = s->rumble[player][0];
    *high = s->rumble[player][1];
    return *low || *high;
}

int rr_psx_disc_count(const RrPsxSession *s) { return s->disc_count; }
int rr_psx_disc_current(const RrPsxSession *s) { return s->disc; }
/* The disc the core itself has under the closed lid, 0-based; -1: none, or the lid open. Never what the session asked for. */
int rr_psx_disc_in_drive(const RrPsxSession *s) {
    if (!s->has_disk || s->disk.get_eject_state()) return -1;
    const unsigned index = s->disk.get_image_index();
    return index < s->disk.get_num_images() ? (int)index : -1;
}
uint64_t rr_psx_disc_read(const RrPsxSession *s, int disc) { return disc >= 0 && disc < 16 ? s->disc_read[disc] : 0; }
int rr_psx_disc_next(const RrPsxSession *s) { return s->swap_frames ? s->swap_target : s->disc; }

int rr_psx_disc_select(RrPsxSession *s, int index) {
    if (!s->has_disk || index < 0 || index >= s->disc_count || index == s->disc || s->swap_frames) return 0;
    s->disk.set_eject_state(true);
    s->swap_target = index;
    s->swap_frames = SWAP_FRAMES;
    return 1;
}

void rr_psx_set_halve(RrPsxSession *s, int halve) {
    if (!s) return;
    s->halve_next = halve != 0;
    s->halve_wait = s->halve_next != s->halve ? 4 : 0;
    if (!s->last_w) { s->halve = s->halve_next; s->halve_wait = 0; }   /* nothing drawn yet: at once */
}
int rr_psx_option_count(const RrPsxSession *s) { return s ? s->option_count : 0; }
void rr_psx_option_at(const RrPsxSession *s, int index, char key[64], char value[64]) {
    snprintf(key, 64, "%s", s && index >= 0 && index < s->option_count ? s->options[index].key : "");
    snprintf(value, 64, "%s", s && index >= 0 && index < s->option_count ? s->options[index].value : "");
}

int rr_psx_option(RrPsxSession *s, const char *key, const char *value) {
    char full[64];
    snprintf(full, sizeof full, "beetle_psx_%s", key);
    set_option(s, full, value);
    return 1;
}

static uint64_t fnv(const void *data, size_t size, uint64_t h) {
    const uint8_t *p = (const uint8_t *)data;
    for (size_t i = 0; i < size; ++i) { h ^= p[i]; h *= 0x100000001b3ull; }
    return h;
}

/* The core's GPU (mednafen/psx/gpu.c): its VRAM, at its upscale factor. With the Vulkan renderer the software renderer keeps
 * a copy at 1x ("Software Framebuffer"), the one a game reads back. */
extern PS_GPU GPU;

void rr_psx_frame_info(const RrPsxSession *s, RrPsxFrameInfo *info) {
    const uint64_t basis = 0xcbf29ce484222325ull;
    memset(info, 0, sizeof *info);
    info->frame = s->frame;
    info->width = s->width;
    info->height = s->height;
    info->video = basis;
    for (int y = 0; s->picture && y < s->height; ++y)
        info->video = fnv(s->picture + (size_t)y * s->pitch, (size_t)s->width * 4u, info->video);
    info->pcm = fnv(s->audio, s->audio_frames * 4u, basis);
    info->samples = (uint32_t)s->audio_frames;
    const void *ram = retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    info->ram = ram ? fnv(ram, RR_PSX_RAM_BYTES, basis) : 0;
    uint32_t cpu[41 + 64];
    rr_psx_cpu_registers(cpu);
    for (unsigned n = 0; n < 32; ++n) { cpu[41 + n] = GTE_ReadDR(n); cpu[73 + n] = GTE_ReadCR(n); }
    uint8_t bytes[sizeof cpu];
    for (size_t n = 0; n < sizeof cpu / sizeof cpu[0]; ++n)
        for (unsigned b = 0; b < 4; ++b) bytes[n * 4 + b] = (uint8_t)(cpu[n] >> (8 * b));
    info->cpu = fnv(bytes, sizeof bytes, basis);
    info->vram = GPU.vram ? fnv(GPU.vram, ((size_t)1024 << GPU.upscale_shift) * ((size_t)512 << GPU.upscale_shift) * 2u, basis) : 0;
    for (int y = 0; s->picture && y < s->height && !info->nonblack; ++y)
        for (int x = 0; x < s->width; ++x) if (s->picture[(size_t)y * s->pitch + x] & 0x00ffffffu) { info->nonblack = 1; break; }
    for (size_t i = 0; i < s->audio_frames * 2; ++i) if (s->audio[i] > 64 || s->audio[i] < -64) { info->audible = 1; break; }
}

/* Tests: the BIOS's A and B functions as the CPU calls them (rr_psx_bios_calls). One session at a time runs the CPU. */
static RrPsxBiosCall bios_call;
static void bios_vector(uint32_t pc, uint32_t ld_which, uint32_t ld_value) {
    uint32_t cpu[41];
    rr_psx_cpu_registers(cpu);
    if (ld_which < 32) cpu[ld_which] = ld_value;
    cpu[0] = 0;
    bios_call(((pc & 0xF0u) << 4) | (cpu[9] & 0xFFu), cpu);
}
void rr_psx_bios_calls(RrPsxSession *s, RrPsxBiosCall call) {
    (void)s;
    bios_call = call;
    rr_psx_bios_hook = call ? bios_vector : NULL;
}

int rr_psx_vram(const RrPsxSession *s, uint16_t *out) {
    (void)s;
    if (!GPU.vram) return 0;
    const unsigned shift = GPU.upscale_shift;
    for (size_t y = 0; y < 512; ++y)
        for (size_t x = 0; x < 1024; ++x) out[y * 1024 + x] = GPU.vram[((y << shift) << (10 + shift)) + (x << shift)];
    return 1;
}

/* Multiplayer (hostkit_session.h, the delay tier): the state a game's next frames depend on, the same on every seat and on
 * Windows and Linux. FNV-1a 64 over, in this order: the CPU state of the trace (the R3000A's 41 words, then the GTE's 64
 * registers, each written little-endian), the 2 MiB of RAM and the 1 KiB scratchpad (the console's byte order, as the core keeps
 * them), the 512 KiB of sound RAM (its 256 Ki halfwords written little-endian) and the memory card of slot 1 (128 KiB). No VRAM:
 * the software renderer's copy grows with its internal resolution; nothing of the picture or the sound sent to the PC. */
const uint16_t *rr_psx_spu_ram(void);   /* our anchored change of spu.c (retrorecomp/psx_beetle.py) */
uint64_t rr_psx_digest(const RrPsxSession *s) {
    (void)s;
    uint64_t h = 0xcbf29ce484222325ull;
    uint32_t cpu[41 + 64];
    rr_psx_cpu_registers(cpu);
    for (unsigned n = 0; n < 32; ++n) { cpu[41 + n] = GTE_ReadDR(n); cpu[73 + n] = GTE_ReadCR(n); }
    uint8_t bytes[sizeof cpu];
    for (size_t n = 0; n < sizeof cpu / sizeof cpu[0]; ++n)
        for (unsigned b = 0; b < 4; ++b) bytes[n * 4 + b] = (uint8_t)(cpu[n] >> (8 * b));
    h = fnv(bytes, sizeof bytes, h);
    const void *ram = retro_get_memory_data(RETRO_MEMORY_SYSTEM_RAM);
    if (ram) h = fnv(ram, RR_PSX_RAM_BYTES, h);
    if (ScratchRAM && ScratchRAM->data8) h = fnv(ScratchRAM->data8, 1024, h);
    const uint16_t *spu = rr_psx_spu_ram();
    uint8_t chunk[4096];
    for (size_t at = 0; at < 524288 / 2; at += sizeof chunk / 2) {
        for (size_t n = 0; n < sizeof chunk / 2; ++n) { chunk[2 * n] = (uint8_t)spu[at + n]; chunk[2 * n + 1] = (uint8_t)(spu[at + n] >> 8); }
        h = fnv(chunk, sizeof chunk, h);
    }
    const void *card = retro_get_memory_data(RETRO_MEMORY_SAVE_RAM);
    const size_t card_size = retro_get_memory_size(RETRO_MEMORY_SAVE_RAM);
    if (card && card_size) h = fnv(card, card_size, h);
    return h;
}

uint8_t *rr_psx_card(RrPsxSession *s, size_t *size) {
    (void)s;
    if (size) *size = retro_get_memory_size(RETRO_MEMORY_SAVE_RAM);
    return (uint8_t *)retro_get_memory_data(RETRO_MEMORY_SAVE_RAM);
}

uint64_t rr_psx_interpreted(const RrPsxSession *s) {
    (void)s;
    return rr_psx_fetched_count - rr_psx_native_count - rr_psx_unrun_count;
}
uint64_t rr_psx_native(const RrPsxSession *s) { (void)s; return rr_psx_native_count; }
uint64_t rr_psx_unrun(const RrPsxSession *s) { (void)s; return rr_psx_unrun_count; }

/* The picture state of the next frame (our anchored change of libretro.c): the deinterlacer's memory and the frame surface,
 * which weave reads the previous field from. Left out of a state when larger than DISPLAY_STATE_LIMIT (a high internal
 * resolution): the first picture after loading such a state may then show one field of an interlaced screen. */
size_t rr_psx_display_size(void);
size_t rr_psx_display_save(uint8_t *out, size_t capacity);
bool rr_psx_display_load(const uint8_t *in, size_t size);
#define DISPLAY_STATE_LIMIT ((size_t)32 << 20)

static void put_u32(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; ++i) p[i] = (uint8_t)(v >> (8 * i)); }
static uint32_t get_u32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

/* [disc (low 4 bits) and the disc a change is putting in (high 4 bits), port 1's device, port 2's device, the frames left of that
 * change or 0] [machine bytes: u32] [the core's state] [display bytes: u32] [the picture state, or nothing] */
uint8_t *rr_psx_state_capture(RrPsxSession *s, size_t *size) {
    const size_t n = retro_serialize_size();
    size_t d = rr_psx_display_size();
    if (d > DISPLAY_STATE_LIMIT) d = 0;
    uint8_t *data = n ? (uint8_t *)malloc(12 + n + d) : NULL;
    if (!data || !retro_serialize(data + 8, n)) { free(data); return NULL; }
    data[0] = (uint8_t)(s->disc | (s->swap_frames ? s->swap_target << 4 : 0));
    data[1] = (uint8_t)s->gun_kind[0]; data[2] = (uint8_t)s->gun_kind[1]; data[3] = (uint8_t)s->swap_frames;
    put_u32(data + 4, (uint32_t)n);
    if (d && rr_psx_display_save(data + 12 + n, d) != d) d = 0;
    put_u32(data + 8 + n, (uint32_t)d);
    if (size) *size = 12 + n + d;
    return data;
}

int rr_psx_state_restore(RrPsxSession *s, const uint8_t *data, size_t size) {
    if (!data || size < 12 || (data[0] & 15) >= s->disc_count || (data[0] >> 4) >= s->disc_count || data[3] > SWAP_FRAMES ||
        data[1] > RR_PSX_JUSTIFIER || data[2] > RR_PSX_JUSTIFIER) return 3;
    const size_t n = get_u32(data + 4);
    if (size < 12 + n || size != 12 + n + get_u32(data + 8 + n)) return 3;
    /* The core's state holds the devices of its ports: they are plugged first (another device has another size). */
    const int had[2] = {s->gun_kind[0], s->gun_kind[1]};
    for (int port = 0; port < 2; ++port) rr_psx_plug(s, port, data[1 + port]);
    if (n != retro_serialize_size()) { for (int port = 0; port < 2; ++port) rr_psx_plug(s, port, had[port]); return 3; }
    const size_t d = get_u32(data + 8 + n);
    if (!retro_unserialize(data + 8, n)) return 3;
    /* A picture state of another surface (another internal resolution) is left out: the machine is loaded all the same. */
    if (d) rr_psx_display_load(data + 12 + n, d);
    /* The disc of the state, and the change it was taken in, if any: never one this session had begun. */
    s->disc = data[0] & 15;
    s->swap_target = data[0] >> 4;
    s->swap_frames = data[3];
    s->audio_frames = 0;
    auto_disc_forget(s);
    return 0;
}

/* ---- quick states ----------------------------------------------------------------------------------------------------- */

#define STATE_MAGIC "RRPSXST1"

static FILE *open_write(const char *path) {
#ifdef _WIN32
    wchar_t wide[4096];
    if (!MultiByteToWideChar(CP_UTF8, 0, path, -1, wide, 4096)) return NULL;
    return _wfopen(wide, L"wb");
#else
    return fopen(path, "wb");
#endif
}

int rr_psx_state_save(RrPsxSession *s, const char *path, const char *abi) {
    size_t size = retro_serialize_size();
    uint8_t *data = (uint8_t *)malloc(size ? size : 1);
    if (!data || !retro_serialize(data, size)) { free(data); return 3; }
    FILE *f = open_write(path);
    if (!f) { free(data); return 4; }
    char head[80] = {0};
    snprintf(head, sizeof head, "%s %.64s", STATE_MAGIC, abi ? abi : "");
    uint8_t meta[12];
    uint64_t length = size;
    uint32_t disc = (uint32_t)s->disc;
    for (int i = 0; i < 8; ++i) meta[i] = (uint8_t)(length >> (8 * i));
    for (int i = 0; i < 4; ++i) meta[8 + i] = (uint8_t)(disc >> (8 * i));
    int ok = fwrite(head, 1, sizeof head, f) == sizeof head && fwrite(meta, 1, sizeof meta, f) == sizeof meta
          && fwrite(data, 1, size, f) == size;
    ok = (fclose(f) == 0) && ok;
    free(data);
    return ok ? 0 : 4;
}

int rr_psx_state_load(RrPsxSession *s, const char *path, const char *abi) {
    FILE *f = open_utf8(path);
    if (!f) return 1;
    char head[80], want[80] = {0};
    uint8_t meta[12];
    snprintf(want, sizeof want, "%s %.64s", STATE_MAGIC, abi ? abi : "");
    if (fread(head, 1, sizeof head, f) != sizeof head || fread(meta, 1, sizeof meta, f) != sizeof meta) { fclose(f); return 3; }
    if (memcmp(head, STATE_MAGIC, 8) != 0) { fclose(f); return 3; }
    if (memcmp(head, want, sizeof head) != 0) { fclose(f); return 2; }
    uint64_t length = 0;
    for (int i = 7; i >= 0; --i) length = length << 8 | meta[i];
    uint32_t disc = (uint32_t)meta[8] | (uint32_t)meta[9] << 8 | (uint32_t)meta[10] << 16 | (uint32_t)meta[11] << 24;
    if (length != retro_serialize_size() || (int)disc >= s->disc_count) { fclose(f); return 2; }
    uint8_t *data = (uint8_t *)malloc((size_t)length);
    if (!data || fread(data, 1, (size_t)length, f) != length) { free(data); fclose(f); return 3; }
    fclose(f);
    int ok = retro_unserialize(data, (size_t)length);
    free(data);
    if (ok) s->disc = (int)disc;
    return ok ? 0 : 3;
}

int rr_psx_renderer(const RrPsxSession *s) { return s ? s->renderer : 0; }
const char *rr_psx_renderer_note(const RrPsxSession *s) { return s && s->renderer_note[0] ? s->renderer_note : NULL; }
const char *rr_psx_gpu_name(const RrPsxSession *s) { return s && s->renderer ? vulkan.gpu_name : ""; }
