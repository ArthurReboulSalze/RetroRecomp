/* The System 16A, 16B and 18 for the shared arcade player (arcade_player/arcade_board.h): the board of sys16_machine.h as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "sys16_machine.h"
#include "sys18_guns.h"
#include "sys16_bat.h"
#include <stdlib.h>
#include <string.h>

/* The ports in the order of sys16_board.PORTS. */
enum { SERVICE, P1, P2, DSW1, DSW2, P3, P4, P5, SERVICE2, BUTTONS2 };      /* the System 16: UNUSED, BUTTONS1 and BUTTONS2 at the end */
/* The analogue slots of the sets with trackballs, in the order of sys16_board.py: four counters, then the two bats of the 16A, or three places a player on the 16B. */
enum { BALLS, BATS = 4 };
static bool balls;
static bool has_mcu, has_speech, guns;
static uint8_t *scratch;                        /* one state, for the hashes: allocated once */

/* MAME keeps the whole work RAM without power on this board (its « nvram » device); whether a real one had a battery was not checked. The cabinet switched off and on
 * therefore finds its work RAM as it was. */
enum { WORK_BYTES = 0x4000 };
static void work_get(uint8_t *out) { uint32_t bytes; memcpy(out, sys16_work_ram(&bytes), WORK_BYTES); }

/* Laser Ghost with a blank memory shows GUN ADJUSTMENT before anything else, and that screen is left by the special weapon buttons of two players together (so does
 * MAME): one player with a mouse cannot. The cabinet therefore starts as one its operator has set up, with what the game's own adjustment writes for guns aimed at its
 * two circles through sys18_guns.h (left, centre, right: left edge, top, right edge, bottom), in its two copies, and the game's check word for those bytes (at power on the
 * game empties a memory whose check word is not theirs). Only a memory with no setting at all is completed: one made from the test menu (left by the test button alone)
 * is the player's. */
static void set_guns(void)
{
    static const uint8_t setting[12] = {0x08, 0xf4, 0xf9, 0x09, 0x07, 0xf6, 0xf9, 0x0a, 0x07, 0xf5, 0xf8, 0x0a};
    enum { SETTING = 0x3c, COPY = 0x9c, CHECK = 0xde };
    static uint8_t ram[WORK_BYTES];
    if (!guns) return;
    work_get(ram);
    for (int n = 0; n < (int)sizeof setting; ++n) if (ram[SETTING + n] || ram[COPY + n]) return;
    memcpy(ram + SETTING, setting, sizeof setting);
    memcpy(ram + COPY, setting, sizeof setting);
    ram[CHECK] = 0x09; ram[CHECK + 1] = 0xba;
    sys16_set_work_ram(ram);
}
static void work_put(const uint8_t *bytes) { sys16_set_work_ram(bytes); set_guns(); }

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "soundcpu", "tiles", "sprites", "opcodes", "soundopcodes", "i8751_program", "speech_program", "speech_data"};
    ArcadeRegion found[10] = {{0}};
    for (int n = 0; n < count; ++n) for (int k = 0; k < 10; ++k) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < 5; ++k) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    const size_t images = found[5].size / found[1].size;
    if (found[0].size != 3 + (images > 1 ? 2 * images : 0) || found[5].size % found[1].size || images > 64 || (found[6].size && found[6].size != 0x8000) ||
        (found[7].size && found[7].size != 0x1000) || (found[8].size && (found[8].size < 0x400 || !found[9].size))) { snprintf(error, error_bytes, "The game's board description is damaged."); return false; }
    has_mcu = found[7].size; has_speech = found[8].size; guns = found[0].data[2] >> 1 & 1; balls = found[0].data[2] >> 2;
    const sys16_config config = {found[0].data[0], found[0].data[1], found[0].data[2] & 1, found[0].data[2] >> 1 & 1, found[0].data[2] >> 2, 0x4000, found[1].data, found[2].data, found[3].data, found[4].data,
                                  found[1].size, found[2].size, found[3].size, found[4].size,
                                  found[5].data, found[0].data + 3, (unsigned)images, found[8].data, found[9].data, found[9].size, found[7].data, found[6].data};
    if (!sys16_init(&config) || !(scratch = malloc(sys16_state_bytes()))) { snprintf(error, error_bytes, "The System 16 board refuses this set."); return false; }
    set_guns();
    return true;
}
static void finish(void) { free(scratch); scratch = NULL; }
static void run_frame(const ArcadeInputs *in)
{
    sys16_inputs inputs = {(uint8_t)in->port[SERVICE], (uint8_t)in->port[P1], (uint8_t)in->port[P2], (uint8_t)in->port[DSW1], (uint8_t)in->port[DSW2],
                                  (uint8_t)in->port[P3], (uint8_t)in->port[P4], (uint8_t)in->port[P5], (uint8_t)in->port[SERVICE2], {{0}}};
    for (int n = 0; n < 3; ++n) sys18_gun_at(n, arcade_gun_x(&in->gun[n], SYS16_WIDTH), arcade_gun_y(&in->gun[n], SYS16_HEIGHT), inputs.gun[n]);
    if (balls) {
        for (int n = 0; n < 4; ++n) inputs.ball[n >> 1][n & 1] = (uint8_t)in->analog[BALLS + n];
#if SYS16_MODEL == SYS16_A
        inputs.bat[0] = (uint8_t)in->analog[BATS]; inputs.bat[1] = (uint8_t)in->analog[BATS + 1];
        inputs.p1 = (uint8_t)in->port[SERVICE2]; inputs.p2 = (uint8_t)in->port[BUTTONS2];
#else
        inputs.p1 = sys16_bat_port((unsigned)in->analog[BATS], (unsigned)in->analog[BATS + 1], (unsigned)in->analog[BATS + 2]);
        inputs.p2 = sys16_bat_port((unsigned)in->analog[BATS + 3], (unsigned)in->analog[BATS + 4], (unsigned)in->analog[BATS + 5]);
#endif
    }
    sys16_run_frame(&inputs);
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){sys16_frame(), SYS16_WIDTH, SYS16_HEIGHT, SYS16_WIDTH}; }
static void reset(void)
{
    static uint8_t kept[WORK_BYTES];
    work_get(kept);
    sys16_power_on();
    sys16_set_work_ram(kept);
}
static const int16_t *audio(size_t *frames)
{
    unsigned count;
    const int16_t *samples = sys16_samples(&count);
    *frames = count;
    return samples;
}
static bool state_load(const uint8_t *block, size_t size) { return sys16_state_load(block, size) != 0; }

static uint64_t fnv(uint64_t hash, const uint8_t *data, size_t bytes) { while (bytes--) hash = (hash ^ *data++) * 1099511628211ull; return hash; }
static uint64_t part_hash(int ram)
{
    sys16_state_save(scratch);
    const sys16_state_parts parts = sys16_state_layout();
    uint64_t hash = 14695981039346656037ull;
    if (ram) return fnv(hash, scratch + parts.ram, parts.ram_bytes);
    hash = fnv(hash, scratch, parts.ram);
    hash = fnv(hash, scratch + parts.ram + parts.ram_bytes, parts.filters - parts.ram - parts.ram_bytes);      /* the filters decide the sound only */
    return fnv(hash, scratch + parts.filters + parts.filter_bytes, sys16_state_bytes() - parts.filters - parts.filter_bytes);
}
static uint64_t cpu_hash(void) { return part_hash(0); }
static uint64_t ram_hash(void) { return part_hash(1); }

static int cpus(ArcadeCpu *out)
{
    sys16_counters now;
    sys16_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "68000", now.native_68k, now.interpreted_68k, now.pc};
    out[1] = (ArcadeCpu){ARCADE_SOUND, "Z80", now.native_z80, now.interpreted_z80, now.z80_pc};
    int count = 2;
    if (has_mcu) out[count++] = (ArcadeCpu){ARCADE_DEVICE, "i8751", 0, now.mcu_instructions, now.mcu_pc};
    if (has_speech) out[count++] = (ArcadeCpu){ARCADE_DEVICE, "uPD7751", 0, now.speech_instructions, 0};
    return count;
}
static void force_reference(bool on) { sys16_force_reference(on); }
static void observe(bool on) { sys16_observe(on); }
static ArcadeNote noted;
static void note_ram(void *context, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length) { (void)context; noted(0, ARCADE_HINT_PLACE, offset, region, bytes, length); }
static void note_sound_rom(uint32_t offset) { noted(1, ARCADE_HINT_ROM, offset, 0, (const uint8_t[1]){0}, 1); }
static void note_sound_ram(uint16_t address, const uint8_t bytes[4]) { noted(1, ARCADE_HINT_SOUND_RAM, address, 0, bytes, 4); }
static void each_observed(ArcadeNote note) { noted = note; sys16_each_observed(note_ram, note_sound_rom, note_sound_ram); }
static void report(FILE *file)
{
    sys16_counters now;
    sys16_get_counters(&now);
    fprintf(file, ",\"open_bus_reads\":%llu,\"mapper_writes\":%llu,\"unknown_states\":%llu", (unsigned long long)now.open_bus_reads, (unsigned long long)now.mapper_writes,
            (unsigned long long)now.unknown_states);
}

const ArcadeBoard *arcade_board(void)
{
    static const ArcadeBoard board = {
        .name = "System 16", .ini_section = L"System16", .init = init, .reset = reset, .run_frame = run_frame, .shutdown = finish,
        .frames_numerator = SYS16_FRAMES_NUMERATOR, .frames_denominator = SYS16_FRAMES_DENOMINATOR, .screens = 1, .max_width = SYS16_WIDTH, .max_height = SYS16_HEIGHT,
        .picture = picture, .audio_numerator = SYS16_SAMPLE_HZ, .audio_denominator = SYS16_SAMPLE_PART, .audio_channels = SYS16_CHANNELS, .audio = audio,
        .state_bytes = sys16_state_bytes, .state_save = sys16_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash,
        .cpus = cpus, .force_reference = force_reference, .observe = observe, .write_observed = sys16_write_observed, .each_observed = each_observed, .report = report,
        .saves = {{"work", "work RAM (kept by MAME on this board)", WORK_BYTES, work_get, work_put}}, .save_count = 1};
    return &board;
}
