/* The System 16B for the shared arcade player (arcade_player/arcade_board.h): the board of sys16b_machine.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "sys16b_machine.h"
#include <stdlib.h>
#include <string.h>

/* The ports in the order of sys16_board.PORTS. */
enum { SERVICE, P1, P2, DSW1, DSW2, P3, P4 };
static bool has_mcu;
static uint8_t *scratch;                        /* one state, for the hashes: allocated once */

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "soundcpu", "tiles", "sprites", "opcodes", "soundopcodes", "i8751_program"};
    ArcadeRegion found[8] = {{0}};
    for (int n = 0; n < count; ++n) for (int k = 0; k < 8; ++k) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < 5; ++k) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    const size_t images = found[5].size / found[1].size;
    if (found[0].size != 3 + (images > 1 ? 2 * images : 0) || found[5].size % found[1].size || images > 64 || (found[6].size && found[6].size != 0x8000) ||
        (found[7].size && found[7].size != 0x1000)) { snprintf(error, error_bytes, "The game's board description is damaged."); return false; }
    has_mcu = found[7].size;
    const sys16b_config config = {found[0].data[0], found[0].data[1], found[0].data[2], 0x4000, found[1].data, found[2].data, found[3].data, found[4].data,
                                  found[1].size, found[2].size, found[3].size, found[4].size,
                                  found[5].data, found[0].data + 3, (unsigned)images, found[7].data, found[6].data};
    if (!sys16b_init(&config) || !(scratch = malloc(sys16b_state_bytes()))) { snprintf(error, error_bytes, "The System 16B board refuses this set."); return false; }
    return true;
}
static void finish(void) { free(scratch); scratch = NULL; }
static void run_frame(const ArcadeInputs *in)
{
    const sys16b_inputs inputs = {(uint8_t)in->port[SERVICE], (uint8_t)in->port[P1], (uint8_t)in->port[P2], (uint8_t)in->port[DSW1], (uint8_t)in->port[DSW2],
                                  (uint8_t)in->port[P3], (uint8_t)in->port[P4]};
    sys16b_run_frame(&inputs);
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){sys16b_frame(), SYS16B_WIDTH, SYS16B_HEIGHT, SYS16B_WIDTH}; }
/* MAME keeps the whole work RAM without power on this board (its « nvram » device); whether a real one had a battery was not checked. The cabinet switched off and on
 * therefore finds its work RAM as it was. */
enum { WORK_BYTES = 0x4000 };
static void work_get(uint8_t *out) { uint32_t bytes; memcpy(out, sys16b_work_ram(&bytes), WORK_BYTES); }
static void reset(void)
{
    static uint8_t kept[WORK_BYTES];
    work_get(kept);
    sys16b_power_on();
    sys16b_set_work_ram(kept);
}
static const int16_t *audio(size_t *frames)
{
    unsigned count;
    const int16_t *samples = sys16b_samples(&count);
    *frames = count;
    return samples;
}
static bool state_load(const uint8_t *block, size_t size) { return sys16b_state_load(block, size) != 0; }

static uint64_t fnv(uint64_t hash, const uint8_t *data, size_t bytes) { while (bytes--) hash = (hash ^ *data++) * 1099511628211ull; return hash; }
static uint64_t part_hash(int ram)
{
    sys16b_state_save(scratch);
    const sys16b_state_parts parts = sys16b_state_layout();
    uint64_t hash = 14695981039346656037ull;
    if (ram) return fnv(hash, scratch + parts.ram, parts.ram_bytes);
    hash = fnv(hash, scratch, parts.ram);
    hash = fnv(hash, scratch + parts.ram + parts.ram_bytes, parts.filters - parts.ram - parts.ram_bytes);      /* the filters decide the sound only */
    return fnv(hash, scratch + parts.filters + parts.filter_bytes, sys16b_state_bytes() - parts.filters - parts.filter_bytes);
}
static uint64_t cpu_hash(void) { return part_hash(0); }
static uint64_t ram_hash(void) { return part_hash(1); }

static int cpus(ArcadeCpu *out)
{
    sys16b_counters now;
    sys16b_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "68000", now.native_68k, now.interpreted_68k, now.pc};
    out[1] = (ArcadeCpu){ARCADE_SOUND, "Z80", now.native_z80, now.interpreted_z80, now.z80_pc};
    out[2] = (ArcadeCpu){ARCADE_DEVICE, "i8751", 0, now.mcu_instructions, now.mcu_pc};
    return has_mcu ? 3 : 2;
}
static void force_reference(bool on) { sys16b_force_reference(on); }
static void observe(bool on) { sys16b_observe(on); }
static void report(FILE *file)
{
    sys16b_counters now;
    sys16b_get_counters(&now);
    fprintf(file, ",\"open_bus_reads\":%llu,\"mapper_writes\":%llu,\"unknown_states\":%llu", (unsigned long long)now.open_bus_reads, (unsigned long long)now.mapper_writes,
            (unsigned long long)now.unknown_states);
}

const ArcadeBoard *arcade_board(void)
{
    static const ArcadeBoard board = {
        .name = "System 16", .ini_section = L"System16", .init = init, .reset = reset, .run_frame = run_frame, .shutdown = finish,
        .frames_numerator = SYS16B_PIXEL_HZ, .frames_denominator = SYS16B_FRAME_PIXELS, .screens = 1, .max_width = SYS16B_WIDTH, .max_height = SYS16B_HEIGHT,
        .picture = picture, .audio_numerator = SYS16B_SAMPLE_HZ, .audio_denominator = 1, .audio_channels = 1, .audio = audio,
        .state_bytes = sys16b_state_bytes, .state_save = sys16b_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash,
        .cpus = cpus, .force_reference = force_reference, .observe = observe, .write_observed = sys16b_write_observed, .report = report,
        .saves = {{"work", "work RAM (kept by MAME on this board)", WORK_BYTES, work_get, sys16b_set_work_ram}}, .save_count = 1};
    return &board;
}
