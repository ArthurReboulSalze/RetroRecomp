/* The System 24 for the shared arcade player (arcade_player/arcade_board.h): the board of sys24_machine.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "sys24_machine.h"
#include <stdlib.h>
#include <string.h>

/* The ports in the order of sys24_board.PORTS. The analogue slots: 0 to 3 the dials, 4 to 7 the pedals (4 is the golf club too). */
enum { P1, P2, P3, SERVICE, COINAGE, DSW, DIALS = 0, PEDALS = 4 };
/* The « board » region (sys24_board.prepare): the track's size, the cabinet, the latch, whether the second 68000 is encrypted, which slots a control moves, what
 * the pedals and the club read at rest; then the table of an encrypted second 68000. */
enum { TRACK, CABINET = 2, LATCH, LATCH_TABLE, ENCRYPTED = 12, MOVED, RESTING, BOARD_BYTES = RESTING + 5 };
static uint8_t settings[BOARD_BYTES];
static uint8_t *scratch;                        /* one state, for the hashes: allocated once */

/* What the game keeps: the disk's first two tracks. Their size is the set's, so `init` fills it; the player reads the table after that. */
static void describe_saves(void);

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "romboard", "floppy", "loaded", "opcodes"};
    enum { BOARD, PROGRAM, ROMBOARD, FLOPPY, LOADED, OPCODES, REGIONS, RAM = 0x40000 };
    ArcadeRegion found[REGIONS] = {{0}};
    for (int n = 0; n < count; ++n) for (int k = 0; k < REGIONS; ++k) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    const size_t images = found[OPCODES].size / RAM;
    if (found[BOARD].size != BOARD_BYTES + 2 * images || found[PROGRAM].size != RAM || found[OPCODES].size % RAM || images > 255 || found[LOADED].size != (images ? RAM : 0)) {
        snprintf(error, error_bytes, "The game's ROMs do not have the System 24's sizes.");
        return false;
    }
    memcpy(settings, found[BOARD].data, BOARD_BYTES);
    sys24_config config = {
        .program = found[PROGRAM].data, .romboard = found[ROMBOARD].data, .romboard_bytes = found[ROMBOARD].size, .floppy = found[FLOPPY].data, .floppy_bytes = found[FLOPPY].size,
        .track_bytes = settings[TRACK] | (unsigned)settings[TRACK + 1] << 8, .cabinet = settings[CABINET], .latch = settings[LATCH], .encrypted = settings[ENCRYPTED],
        .loaded = found[LOADED].data, .opcodes = found[OPCODES].data, .states = (const uint8_t *)found[BOARD].data + BOARD_BYTES, .images = (unsigned)images};
    memcpy(config.latch_table, settings + LATCH_TABLE, 8);
    if (!sys24_init(&config) || !(scratch = malloc(sys24_state_bytes()))) { snprintf(error, error_bytes, "The System 24 refuses this set."); return false; }
    describe_saves();
    return true;
}
static void finish(void) { free(scratch); scratch = NULL; }
static void run_frame(const ArcadeInputs *in)
{
    sys24_inputs inputs = {.p1 = (uint8_t)in->port[P1], .p2 = (uint8_t)in->port[P2], .p3 = (uint8_t)in->port[P3], .service = (uint8_t)in->port[SERVICE],
                           .coinage = (uint8_t)in->port[COINAGE], .dsw = (uint8_t)in->port[DSW]};
    memset(inputs.mahjong, 0xff, sizeof inputs.mahjong);
    for (unsigned n = 0; n < 4; ++n) {
        const int32_t dial = settings[MOVED] >> (DIALS + n) & 1 ? in->analog[DIALS + n] : 0;
        inputs.dial[n][0] = (uint8_t)dial; inputs.dial[n][1] = (uint8_t)(dial >> 8 & 15);
        inputs.pedal[n] = settings[MOVED] >> (PEDALS + n) & 1 ? (uint8_t)in->analog[PEDALS + n] : settings[RESTING + n];
    }
    inputs.swing = settings[MOVED] >> PEDALS & 1 ? (uint8_t)in->analog[PEDALS] : settings[RESTING + 4];
    sys24_run_frame(&inputs);
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){sys24_frame(), SYS24_WIDTH, SYS24_HEIGHT, SYS24_WIDTH}; }
static const int16_t *audio(size_t *frames)
{
    unsigned count;
    const int16_t *samples = sys24_samples(&count);
    *frames = count;
    return samples;
}
static bool state_load(const uint8_t *block, size_t size) { return sys24_state_load(block, size) != 0; }

static uint64_t fnv(uint64_t hash, const uint8_t *data, size_t bytes) { while (bytes--) hash = (hash ^ *data++) * 1099511628211ull; return hash; }
/* The state is a head, every RAM together, then the chips and the processors. */
static uint64_t cpu_hash(void)
{
    const sys24_state_parts parts = sys24_state_layout();
    sys24_state_save(scratch);
    const uint64_t hash = fnv(14695981039346656037ull, scratch, parts.ram);
    return fnv(hash, scratch + parts.ram + parts.ram_bytes, sys24_state_bytes() - parts.ram - parts.ram_bytes);
}
static uint64_t ram_hash(void)
{
    const sys24_state_parts parts = sys24_state_layout();
    sys24_state_save(scratch);
    return fnv(14695981039346656037ull, scratch + parts.ram, parts.ram_bytes);
}

static int cpus(ArcadeCpu *out)
{
    sys24_counters now;
    sys24_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "68000", now.native_main, now.interpreted_main, now.pc_main};
    out[1] = (ArcadeCpu){ARCADE_SUB, "68000", now.native_sub, now.interpreted_sub, now.pc_sub};
    return 2;
}
static void force_reference(bool on) { sys24_force_reference(on); }
static void observe(bool on) { sys24_observe(on); }
static void report(FILE *file)
{
    sys24_counters now;
    sys24_get_counters(&now);
    fprintf(file, ",\"unmapped_reads\":%llu,\"unknown_states\":%llu,\"unknown_words\":%llu,\"disk_bytes_dropped\":%llu",
            (unsigned long long)now.unmapped_reads, (unsigned long long)now.unknown_states, (unsigned long long)now.unknown_words, (unsigned long long)now.disk_bytes_dropped);
}

static void get_tracks(uint8_t *out) { size_t bytes; const uint8_t *tracks = sys24_saved(&bytes); if (tracks) memcpy(out, tracks, bytes); }

static ArcadeNote noted;
static void note_place(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length) { noted(*(const int *)cpu, ARCADE_HINT_PLACE, offset, region, bytes, length); }
/* A region and its offset in one number (sys24_board.py `hinted`). */
static void note_offset(int cpu, uint32_t region, uint32_t offset) { if (region < 256) noted(cpu, ARCADE_HINT_ROM, region << 24 | offset, 0, (const uint8_t[1]){0}, 1); }
static void each_observed(ArcadeNote note) { noted = note; sys24_each_observed(note_place, note_offset); }

static ArcadeBoard board = {
    .name = "System 24", .ini_section = L"System24", .init = init, .reset = sys24_power_on, .run_frame = run_frame, .shutdown = finish,
    .frames_numerator = SYS24_CLOCK_HZ, .frames_denominator = SYS24_LINE_CLOCKS * SYS24_LINES, .screens = 1, .max_width = SYS24_WIDTH,
    .max_height = SYS24_HEIGHT, .picture = picture, .audio_numerator = SYS24_SAMPLE_HZ, .audio_denominator = 1, .audio_channels = 2, .audio = audio,
    .state_bytes = sys24_state_bytes, .state_save = sys24_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash, .cpus = cpus,
    .force_reference = force_reference, .observe = observe, .write_observed = sys24_write_observed, .each_observed = each_observed, .report = report,
    .saves = {{"disk", "disk tracks", 0, get_tracks, sys24_put_saved}}};
static void describe_saves(void) { board.save_count = sys24_saved(&board.saves[0].bytes) != NULL; }
const ArcadeBoard *arcade_board(void) { return &board; }
