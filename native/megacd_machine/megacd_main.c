/* A Mega-CD game: the player's disc (after the program, disc_pack.h) and BIOS (resource 103) on the pinned engine, with the native code of the conversion
 * and every interpreted instruction counted. In a window it goes through the host kit (adapters/rrhk_megacd.c); the conversion checks the same executable
 * without one. No user data is written except, in a window, the backup memory of the console. Retro-Recomp's own code, MIT; the engine keeps its terms
 * (licenses/segacdrecomp.md). */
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
#include "console16_state.h"
#include "megacd_backup.h"
#include "runtime_feedback.h"
#include "megacd_disc.h"
#include "megacd_game.h"
#include "megacd_gun.h"
#include "megacd_machine.h"
#include "retro_console16.h"
#include "megacd_sound.h"
#include "runtime_i18n.h"

int rr_megacd_sdl_main(const char *title, int scale);
void rrhk_notice(const char *text, Uint64 milliseconds);
const char *rrhk_tr(const char *english, const char *french);

enum { AUDIO_FRAMES = 4096 };
static int headless, frames;
static unsigned frame;
static const char *report_path, *trace_path, *pcm_path, *script_path, *capture_dir, *backup_path;
static unsigned capture_every = 600;
static FILE *trace_file, *pcm_file;
static int16_t frame_audio[2 * AUDIO_FRAMES];
static size_t audio_count, audio_read;
static uint64_t pcm_hash = 14695981039346656037ull, nonzero_samples;
static unsigned moving_pictures;
static uint64_t backup_start;
static uint64_t fnv64(const uint8_t *data, size_t size)
{
    uint64_t value = 14695981039346656037ull;
    for (size_t n = 0; n < size; ++n) value = (value ^ data[n]) * 1099511628211ull;
    return value;
}
static char fault[512];
static RrMegaCdInput script[8192];
static unsigned script_count, script_at;
static uint16_t held1, held2;
static RrMegaCdDisc disc;
static bool effects_allowed = true;      /* what a frame may do outside the guest: the backup memory's file (rr_megacd_side_effects) */
static const char *save_path, *load_path;
static unsigned save_at, probe_at, probe_count, probe_every;
static int state_failed;

/* The lines of megacd_gun.h, held from their frame on. */
static int load_script(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    while (script_count < 8192 && rr_megacd_input_line(f, &script[script_count])) script_count++;
    const int whole = feof(f);
    fclose(f);
    return whole && script_count;
}

/* One frame with the pads of the script or of the window; 0 when the machine stopped for good. */
/* The player's own record (F12, runtime_feedback.c): where an instruction was interpreted, kept by the machine during play and given once, at the end. The
 * kinds are the Mega Drive's numbers (megacd_conversion.py reads them back), the processor is in the high byte of the auxiliary word: 0 the console's 68000, 1 the CD
 * unit's, 2 the Z80. An instruction of the BIOS leaves its address and its length, no byte. */
static int recording;
static void follow_recording(void)
{
    const int wanted = effects_allowed && rr_feedback_enabled();
    if (wanted == recording) return;
    recording = wanted;
    if (recording) rr_megacd_observe(); else rr_megacd_observe_pause();
}
static void keep_m68k(unsigned cpu, uint32_t pc, const uint16_t *words, unsigned count)
{
    uint8_t bytes[10];
    if (!count || count > 5) return;
    if (!cpu && pc < RR_MEGACD_BIOS) { bytes[0] = (uint8_t)count; rr_feedback_note(RR_FB_MD_ROM, pc, 0, bytes, 1); return; }
    for (unsigned n = 0; n < count; ++n) { bytes[2 * n] = (uint8_t)(words[n] >> 8); bytes[2 * n + 1] = (uint8_t)words[n]; }
    rr_feedback_note(RR_FB_MD_RAM, pc, cpu << 24, bytes, 2 * count);
}
static void keep_z80(uint16_t address, const uint8_t bytes[4]) { rr_feedback_note(RR_FB_MD_Z80, address, 2u << 24, bytes, 4); }

int rr_megacd_host_frame(uint16_t pad1, uint16_t pad2)
{
    if (script_count) {
        for (; script_at < script_count && script[script_at].frame <= frame; ++script_at) {
            held1 = (uint16_t)script[script_at].pad1; held2 = (uint16_t)script[script_at].pad2;
            rr_megacd_aim(&script[script_at]);
        }
        pad1 = held1; pad2 = held2;
    }
    follow_recording();
    const int stopped = rr_megacd_frame(pad1, pad2) != 0;
    const char *damaged = rr_disc_pack_fault(disc.pack);     /* a part of the game's own file: its sectors stop the machine, or are silence in a CD audio track */
    if (damaged && (stopped || headless)) { snprintf(fault, sizeof fault, "%s (frame %u)", damaged, frame); return 0; }
    if (stopped) { rr_megacd_fault(fault, sizeof fault); return 0; }
    ++frame;
    if (damaged) {
        static int said;
        if (!said) rrhk_notice(rrhk_tr("The disc in this game file is damaged: convert it again", "Le disque de ce fichier de jeu est abime : reconvertissez-le"), 12000);
        said = 1;
    }
    audio_count = 2 * rr_megacd_sound_take(rr_megacd_clock(), frame_audio, AUDIO_FRAMES);
    audio_read = 0;
    if (!headless) {
        static int told;
        if (!told) {
            told = 1;
            if (rr_megacd_backup_notice() == 1) rrhk_notice(rr_tr("Save unreadable: set aside"), 6000);
            else if (rr_megacd_backup_notice() == 2) rrhk_notice(rr_tr("Save unreadable: saving is off"), 6000);
        }
        if (effects_allowed) rr_megacd_backup_flush(SDL_GetTicks64(), false);
        return 1;
    }
    uint64_t sound = 14695981039346656037ull;                  /* this frame's alone */
    int low = audio_count ? frame_audio[0] : 0, high = low;    /* a silent frame is a level that does not move, not zeros: the chips rest on an offset */
    for (size_t n = 0; n < audio_count; ++n) {
        sound = (sound ^ (uint16_t)frame_audio[n]) * 1099511628211ull;
        if (!(n & 1) && frame_audio[n] < low) low = frame_audio[n];
        if (!(n & 1) && frame_audio[n] > high) high = frame_audio[n];
        pcm_hash = (pcm_hash ^ (uint16_t)frame_audio[n]) * 1099511628211ull;
        nonzero_samples += frame_audio[n] != 0;
    }
    if (pcm_file) fwrite(frame_audio, sizeof *frame_audio, audio_count, pcm_file);
    const SegaCDMachine *m = rr_megacd();
    uint64_t picture = 14695981039346656037ull; int uniform = 1;
    if (trace_file)
        for (unsigned y = 0; y < m->height; ++y)
            for (unsigned x = 0; x < m->width; ++x) { picture = (picture ^ m->pixels[y][x]) * 1099511628211ull; uniform &= m->pixels[y][x] == m->pixels[0][0]; }
    static uint64_t last;
    if (trace_file) {
        if (!uniform && picture != last) moving_pictures++;
        last = picture;
        fprintf(trace_file, "%u,%016llx,%016llx,%016llx,%zu,%d\n", frame, (unsigned long long)rr_megacd_hash(), (unsigned long long)picture,
                (unsigned long long)sound, audio_count, high - low);
    }
    if (capture_dir && !(frame % capture_every)) {
        char path[4096];
        snprintf(path, sizeof path, "%s/frame-%06u.ppm", capture_dir, frame);
        FILE *f = fopen(path, "wb");
        if (f) {
            fprintf(f, "P6\n%u %u\n255\n", m->width, m->height);
            for (unsigned y = 0; y < m->height; ++y)
                for (unsigned x = 0; x < m->width; ++x) {
                    const unsigned char rgb[3] = {(unsigned char)(m->pixels[y][x] >> 16), (unsigned char)(m->pixels[y][x] >> 8), (unsigned char)m->pixels[y][x]};
                    fwrite(rgb, 1, 3, f);
                }
            fclose(f);
        }
    }
    return 1;
}
size_t rr_megacd_take_audio(int16_t *out, size_t capacity)
{
    size_t count = audio_count - audio_read;
    if (count > capacity) count = capacity & ~(size_t)1;
    memcpy(out, frame_audio + audio_read, count * sizeof *out);
    audio_read += count;
    return count;
}
unsigned rr_megacd_frame_index(void) { return frame; }

/* Power on with the player's BIOS, the disc in the drive and the backup memory as it is now (`memory`), or formatted. */
static int power_on(const uint8_t *memory)
{
    static uint8_t backup[RR_MEGACD_BACKUP_BYTES];
    size_t size = 0;
    const uint8_t *bios = rr_resource(103, &size);
    if (!bios || size != RR_MEGACD_BIOS) { snprintf(fault, sizeof fault, "no Mega-CD BIOS in this executable"); return 0; }
    if (memory) memcpy(backup, memory, sizeof backup); else rr_megacd_backup_format(backup);
    rr_megacd_sound_reset();
    const RrMegaCdSound sound = {rr_megacd_sound_pcm, rr_megacd_sound_cdda, rr_megacd_sound_chip, NULL};
    if (!rr_megacd_start(bios, RR_MEGACD_ZONE, backup, &sound) || !rr_megacd_insert(&disc.toc, rr_megacd_disc_read, &disc)) {
        snprintf(fault, sizeof fault, "the machine does not start"); return 0;
    }
    rr_megacd_pads(RR_MEGACD_SIX_BUTTONS);
    frame = script_at = 0; held1 = held2 = 0; audio_count = audio_read = 0;
    return 1;
}
void rr_megacd_power_cycle(void)
{
    static uint8_t kept[RR_MEGACD_BACKUP_BYTES];
    memcpy(kept, rr_megacd_backup(), sizeof kept);
    rr_megacd_stop();
    (void)power_on(kept);
}

/* A state between two frames: the host's frame, the machine (megacd_state.c), the sound under construction (megacd_sound.cpp). The file around it is
 * console16_state.c's, bound to the disc and to this build; the multiplayer snapshot is the same bytes, in memory only. */
enum { STATE_HEADER = 16 };
size_t rr_megacd_snap_bound(void) { return STATE_HEADER + rr_megacd_state_bytes() + rr_megacd_sound_state_bytes(); }
size_t rr_megacd_snap_save(void *buffer, size_t capacity)
{
    uint8_t *out = buffer;
    const size_t machine = rr_megacd_state_bytes(), size = rr_megacd_snap_bound();
    if (!out || capacity < size || fault[0]) return 0;
    const uint32_t head[2] = {frame, (uint32_t)machine};
    memcpy(out, "RRMCDST1", 8);
    memcpy(out + 8, head, sizeof head);
    rr_megacd_state_save(out + STATE_HEADER);
    rr_megacd_sound_state_save(out + STATE_HEADER + machine);
    return size;
}
bool rr_megacd_snap_load(const void *buffer, size_t size)
{
    const uint8_t *in = buffer;
    const size_t machine = rr_megacd_state_bytes();
    uint32_t head[2];
    if (!in || size != rr_megacd_snap_bound() || memcmp(in, "RRMCDST1", 8)) return false;
    memcpy(head, in + 8, sizeof head);
    if (head[1] != machine || !rr_megacd_state_load(in + STATE_HEADER, machine) || !rr_megacd_sound_state_load(in + STATE_HEADER + machine, size - STATE_HEADER - machine))
        return false;
    frame = head[0];
    script_at = 0; held1 = held2 = 0;
    while (script_at < script_count && script[script_at].frame < frame) {
        held1 = (uint16_t)script[script_at].pad1; held2 = (uint16_t)script[script_at].pad2;
        ++script_at;
    }
    audio_count = audio_read = 0;
    return true;
}
uint64_t rr_megacd_digest(void) { return (rr_megacd_session_hash() ^ ((uint64_t)frame + 1)) * 1099511628211ull; }
void rr_megacd_side_effects(bool allowed) { effects_allowed = allowed; }

bool rr16_state_ready(void) { return true; }
uint8_t *rr16_state_capture(size_t *size)
{
    const size_t bound = rr_megacd_snap_bound();
    uint8_t *data = malloc(bound);
    if (!size || !data || !(*size = rr_megacd_snap_save(data, bound))) { free(data); return NULL; }
    return data;
}
bool rr16_state_restore(const uint8_t *data, size_t size) { return rr_megacd_snap_load(data, size); }
static int state_file(const char *path, int load)
{
    static wchar_t name[32768];
    return rr_from_utf8(path, name, 32768) && rr16_state_file(name, load != 0);
}

/* `--snap-probe AT:N[:EVERY]` (a test of the multiplayer snapshots, headless; EVERY: again that many frames after each, to the end of --frames): at frame AT take one, check that it is the same bytes twice and that a wrong size is
 * refused; run N frames, load it, run the same N again and compare the digest and the sound of every frame. 1 PASS, 0 FAIL (stderr says what differed). */
enum { PROBE_FRAMES = 600 };
static int snap_probe(unsigned count)
{
    static uint64_t seen[2][PROBE_FRAMES];
    const size_t bound = rr_megacd_snap_bound();
    uint8_t *a = malloc(bound), *b = malloc(bound);
    unsigned long differ = 0, quiet = 0; long first = -1;
    if (!a || !b) return 0;
    memset(b, 0xa5, bound);
    const size_t size = rr_megacd_snap_save(a, bound);
    const int same = size && rr_megacd_snap_save(b, bound) == size && !memcmp(a, b, size);
    const uint64_t before = rr_megacd_digest();
    const int refused = !rr_megacd_snap_load(a, size - 1) && rr_megacd_digest() == before;
    for (int run = 0; run < 2; ++run) {
        if (run && (!rr_megacd_snap_load(a, size) || rr_megacd_digest() != before)) { differ = ~0ul; break; }
        for (unsigned n = 0; n < count; ++n) {
            if (!rr_megacd_host_frame(0, 0)) { differ = ~0ul; break; }
            uint64_t sound = 1469598103934665603ull, digest = rr_megacd_digest();
            for (size_t i = 0; i < audio_count; ++i) sound = (sound ^ (uint16_t)frame_audio[i]) * 1099511628211ull;
            quiet += !run && !audio_count;
            digest ^= sound;
            if (!run) seen[0][n] = digest;
            else if (digest != seen[0][n]) { ++differ; if (first < 0) first = (long)n; }
        }
    }
    uint64_t folded = 1469598103934665603ull;         /* every digest of the run in one number: the same on Windows and Linux */
    for (unsigned n = 0; n < count; ++n) folded = (folded ^ seen[0][n]) * 1099511628211ull;
    const int pass = same && refused && !differ && !quiet;
    fprintf(stderr, "snap-probe: %s, %u frames, %zu bytes (bound %zu), same bytes twice %d, wrong size refused %d, frames differing %lu, first +%ld, digests %016llx\n",
            pass ? "PASS" : "FAIL", count, size, bound, same, refused, differ, first, (unsigned long long)folded);
    free(a); free(b);
    return pass;
}

static int report(void)
{
    if (!report_path) return 1;
    FILE *f = fopen(report_path, "wb");
    if (!f) return 0;
    RrMegaCdCounts n;
    rr_megacd_counts(&n);
    fprintf(f, "{\"stage\": \"megacd\", \"frames\": %u, \"native\": [%llu, %llu, %llu], \"interpreted\": [%llu, %llu, %llu], \"open_bus\": [%llu, %llu], "
               "\"address_errors\": [%llu, %llu], \"cdda_faults\": %u, \"unknown_command\": %u, \"hash\": \"%016llx\", \"pcm_hash\": \"%016llx\", "
               "\"nonzero_samples\": %llu, \"moving_pictures\": %u, \"backup_written\": %s, "
               "\"backup_start_hash\": \"%016llx\", \"backup_hash\": \"%016llx\", \"backup_notice\": %u, \"fault\": \"%s\"", frame,
            (unsigned long long)n.native[0], (unsigned long long)n.native[1], (unsigned long long)n.native[2], (unsigned long long)n.interpreted[0],
            (unsigned long long)n.interpreted[1], (unsigned long long)n.interpreted[2], (unsigned long long)n.open_bus[0], (unsigned long long)n.open_bus[1],
            (unsigned long long)n.address_errors[0], (unsigned long long)n.address_errors[1], n.cdda_faults, n.unknown_command,
            (unsigned long long)rr_megacd_hash(), (unsigned long long)pcm_hash, (unsigned long long)nonzero_samples, moving_pictures,
            rr_megacd_backup_changed() ? "true" : "false", (unsigned long long)backup_start,
            (unsigned long long)fnv64(rr_megacd_backup(), RR_MEGACD_BACKUP_BYTES), rr_megacd_backup_notice(), fault);
#if RR16_GUN
    rr16_gun_report(f);
#endif
    fputs("}\n", f);
    return fclose(f) == 0;
}

static int execute(int argc, char **argv)
{
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--headless")) { headless = 1; continue; }
        if (i + 1 >= argc) return 2;
        const char *option = argv[i++];
        if (!strcmp(option, "--frames")) frames = atoi(argv[i]);
        else if (!strcmp(option, "--report")) report_path = argv[i];
        else if (!strcmp(option, "--trace")) trace_path = argv[i];
        else if (!strcmp(option, "--pcm")) pcm_path = argv[i];
        else if (!strcmp(option, "--script")) script_path = argv[i];
        else if (!strcmp(option, "--capture")) capture_dir = argv[i];
        else if (!strcmp(option, "--capture-every")) capture_every = (unsigned)atoi(argv[i]);
        else if (!strcmp(option, "--backup")) backup_path = argv[i];
        else if (!strcmp(option, "--save-state")) save_path = argv[i];       /* a quick state written after the frame of --save-frame */
        else if (!strcmp(option, "--save-frame")) save_at = (unsigned)atoi(argv[i]);
        else if (!strcmp(option, "--snap-probe")) { if (sscanf(argv[i], "%u:%u:%u", &probe_at, &probe_count, &probe_every) < 2 || !probe_count || probe_count > PROBE_FRAMES) return 2; }
        else if (!strcmp(option, "--load-state")) load_path = argv[i];       /* loaded before the first frame */
        else return 2;
    }
    if (frames < 0 || frames > 1000000 || (headless && !frames) || !capture_every) return 2;
    if (script_path && !load_script(script_path)) return 2;
    if (SDL_Init(SDL_INIT_TIMER)) return 3;
    RrDiscPack *pack = rr_disc_pack_open(NULL, fault, sizeof fault);
    if (!pack || !rr_megacd_disc_open(&disc, pack, 0, fault, sizeof fault) || !power_on(NULL)) {
        fprintf(stderr, "%s\n", fault); SDL_Quit(); return 3;
    }
    /* The player's save: beside the game in a window. A headless run touches no file unless --backup names one. */
    static wchar_t backup_file[32768];
    if (backup_path ? rr_from_utf8(backup_path, backup_file, 32768) : !headless && rr_megacd_backup_path(backup_file, 32768))
        rr_megacd_backup_open(backup_file, rr_megacd()->devices.backup);
    backup_start = fnv64(rr_megacd()->devices.backup, RR_MEGACD_BACKUP_BYTES);
    if (pcm_path && !(pcm_file = fopen(pcm_path, "wb"))) return 3;
    if (trace_path && !(trace_file = fopen(trace_path, "wb"))) return 3;
    if (trace_file) fprintf(trace_file, "frame,machine,image,sound,samples,swing\n");
    int ran = 1, host_result = 0;
    rr_feedback_start(!headless);          /* a run without a window records only with RETRO_RECOMP_FEEDBACK=1 */
    if (load_path && !state_file(load_path, 1)) { fprintf(stderr, "the quick state is refused\n"); state_failed = 1; }
    unsigned probes = 0, due = probe_at;
    if (headless) for (int n = 0; n < frames && ran && !state_failed; n++) {
        ran = rr_megacd_host_frame(0, 0);
        if (save_path && frame == save_at && !state_file(save_path, 0)) state_failed = 1;
        if (probe_count && frame >= due) {
            state_failed = !snap_probe(probe_count);
            ++probes; n += (int)probe_count;                      /* the machine went on by that many */
            if (!probe_every) break;
            due = frame + probe_every;
        }
    }
    else { host_result = rr_megacd_sdl_main(RR_MEGACD_TITLE, 3); ran = !fault[0]; }
    if (effects_allowed) rr_megacd_backup_flush(SDL_GetTicks64(), true);
    if (rr_feedback_enabled()) rr_megacd_each_observed(keep_m68k, keep_z80);
    if (probe_every) fprintf(stderr, "snap-probes: %u taken, %s\n", probes, probes && !state_failed ? "every one PASS" : "FAIL");
    if (!ran) fprintf(stderr, "%s\n", fault);
    int good = report() && ran && !host_result && !state_failed;
    if (pcm_file && fclose(pcm_file)) good = 0;
    if (trace_file && fclose(trace_file)) good = 0;
    rr_megacd_stop();
    rr_disc_pack_close(pack);
    SDL_Quit();
    return good ? 0 : 3;
}

#ifdef _WIN32
int main(void)
{
    int argc = 0;
    wchar_t **wide_argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    char **argv = calloc((size_t)argc, sizeof *argv);
    if (!wide_argv || !argv) return 3;
    for (int i = 0; i < argc; i++) {
        int n = WideCharToMultiByte(CP_UTF8, 0, wide_argv[i], -1, NULL, 0, NULL, NULL);
        argv[i] = malloc((size_t)n);
        if (!argv[i]) return 3;
        WideCharToMultiByte(CP_UTF8, 0, wide_argv[i], -1, argv[i], n, NULL, NULL);
    }
    int result = execute(argc, argv);
    if (result && argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Mega-CD", fault[0] ? fault : "Unable to start this Mega-CD game.", NULL);
    for (int i = 0; i < argc; i++) free(argv[i]);
    free(argv);
    LocalFree(wide_argv);
    return result;
}
#else
int main(int argc, char **argv)
{
    int result = execute(argc, argv);
    if (result && argc == 1) SDL_ShowSimpleMessageBox(SDL_MESSAGEBOX_ERROR, "Mega-CD", fault[0] ? fault : "Unable to start this Mega-CD game.", NULL);
    return result;
}
#endif
