/* The Y Board for the shared arcade player (arcade_player/arcade_board.h): the board of yboard_machine.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "yboard_machine.h"
#include <stdlib.h>
#include <string.h>

/* The ports in the order of yboard_board.PORTS. The analogue slots are the converter's inputs, the multiplexed ones from 3. */
enum { PORT_A, PORT_B, PORT_C, DSW, COINAGE, CHANNELS = 7 };
/* The « board » region (yboard_board.prepare): the guns, which inputs a control moves, what the others read, and the guns' values for each column and row of the picture. */
enum { GUNS, MOVED, RESTING, AIM_X = RESTING + CHANNELS, AIM_Y = AIM_X + YBOARD_WIDTH, BOARD_BYTES = AIM_Y + YBOARD_HEIGHT };
static uint8_t settings[BOARD_BYTES];
static uint8_t *scratch;                        /* one state, for the hashes: allocated once */

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "subx", "suby", "soundcpu", "bsprites", "ysprites", "pcm"};
    enum { REGIONS = sizeof names / sizeof *names };
    ArcadeRegion found[REGIONS] = {{0}};
    for (int n = 0; n < count; ++n) for (int k = 0; k < REGIONS; ++k) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < REGIONS; ++k) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    if (found[0].size != BOARD_BYTES || found[1].size != 0x80000 || found[2].size != 0x40000 || found[3].size != 0x40000 || found[4].size != 0x10000) {
        snprintf(error, error_bytes, "The game's ROMs do not have the Y Board's sizes.");
        return false;
    }
    memcpy(settings, found[0].data, BOARD_BYTES);
    const yboard_config config = {
        .program = found[1].data, .program_x = found[2].data, .program_y = found[3].data, .sound = found[4].data, .sprites = found[5].data, .ysprites = found[6].data,
        .pcm = found[7].data, .sprite_bytes = found[5].size, .ysprite_bytes = found[6].size, .pcm_bytes = found[7].size};
    if (!yboard_init(&config) || !(scratch = malloc(yboard_state_bytes()))) { snprintf(error, error_bytes, "The Y Board refuses this set."); return false; }
    return true;
}
static void finish(void) { free(scratch); scratch = NULL; }
static int within(int value, int size) { return value < 0 ? 0 : value >= size ? size - 1 : value; }
static void run_frame(const ArcadeInputs *in)
{
    yboard_inputs inputs = {(uint8_t)in->port[PORT_A], (uint8_t)in->port[PORT_B], (uint8_t)in->port[PORT_C], (uint8_t)in->port[DSW], (uint8_t)in->port[COINAGE], {0}};
    for (unsigned n = 0; n < CHANNELS; ++n) inputs.analogue[n] = settings[MOVED] >> n & 1 ? (uint8_t)in->analog[n] : settings[RESTING + n];
    /* A gun is two channels: the values the game takes for that place of the picture (sega_cabinets.aim). */
    for (unsigned n = 0; n < settings[GUNS]; ++n) if (!in->gun[n].offscreen) {
        inputs.analogue[2 * n] = settings[AIM_X + within(arcade_gun_x(&in->gun[n], YBOARD_WIDTH), YBOARD_WIDTH)];
        inputs.analogue[2 * n + 1] = settings[AIM_Y + within(arcade_gun_y(&in->gun[n], YBOARD_HEIGHT), YBOARD_HEIGHT)];
    }
    yboard_run_frame(&inputs);
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){yboard_frame(), YBOARD_WIDTH, YBOARD_HEIGHT, YBOARD_WIDTH}; }
static const int16_t *audio(size_t *frames)
{
    unsigned count;
    const int16_t *samples = yboard_samples(&count);
    *frames = count;
    return samples;
}
static bool state_load(const uint8_t *block, size_t size) { return yboard_state_load(block, size) != 0; }

static uint64_t fnv(uint64_t hash, const uint8_t *data, size_t bytes) { while (bytes--) hash = (hash ^ *data++) * 1099511628211ull; return hash; }
/* The state is a head, every RAM together, then the chips and the processors. */
static uint64_t cpu_hash(void)
{
    const yboard_state_parts parts = yboard_state_layout();
    yboard_state_save(scratch);
    const uint64_t hash = fnv(14695981039346656037ull, scratch, parts.ram);
    return fnv(hash, scratch + parts.ram + parts.ram_bytes, yboard_state_bytes() - parts.ram - parts.ram_bytes);
}
static uint64_t ram_hash(void)
{
    const yboard_state_parts parts = yboard_state_layout();
    yboard_state_save(scratch);
    return fnv(14695981039346656037ull, scratch + parts.ram, parts.ram_bytes);
}

static int cpus(ArcadeCpu *out)
{
    yboard_counters now;
    yboard_get_counters(&now);
    for (int n = 0; n < 3; ++n) out[n] = (ArcadeCpu){(ArcadeRole)(ARCADE_MAIN + n), "68000", now.native[n], now.interpreted[n], now.pc[n]};
    out[3] = (ArcadeCpu){ARCADE_SOUND, "Z80", now.native_z80, now.interpreted_z80, now.pc_z80};
    return 4;
}
static void force_reference(bool on) { yboard_force_reference(on); }
static void observe(bool on) { yboard_observe(on); }
static void report(FILE *file)
{
    yboard_counters now;
    yboard_get_counters(&now);
    fprintf(file, ",\"unmapped_reads\":%llu", (unsigned long long)now.unmapped_reads);
}

/* The battery RAM is the last 16 KiB of the X processor's. */
static void get_backup(uint8_t *out) { memcpy(out, yboard_backup(), YBOARD_BACKUP_BYTES); }

static ArcadeNote noted;
static void note_place(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length) { noted(*(const int *)cpu, ARCADE_HINT_PLACE, offset, region, bytes, length); }
static void note_rom3(uint32_t offset) { noted(3, ARCADE_HINT_ROM, offset, 0, (const uint8_t[1]){0}, 1); }
static void note_ram3(uint16_t address, const uint8_t bytes[4]) { noted(3, ARCADE_HINT_SOUND_RAM, address, 0, bytes, 4); }
static void each_observed(ArcadeNote note) { noted = note; yboard_each_observed(note_place, note_rom3, note_ram3); }

const ArcadeBoard *arcade_board(void)
{
    static const ArcadeBoard board = {
        .name = "Y Board", .ini_section = L"YBoard", .init = init, .reset = yboard_power_on, .run_frame = run_frame, .shutdown = finish,
        .frames_numerator = YBOARD_FRAME_HZ, .frames_denominator = 1, .screens = 1, .max_width = YBOARD_WIDTH,
        .max_height = YBOARD_HEIGHT, .picture = picture, .audio_numerator = YBOARD_SAMPLE_NUMERATOR, .audio_denominator = YBOARD_SAMPLE_DENOMINATOR, .audio_channels = 2, .audio = audio,
        .state_bytes = yboard_state_bytes, .state_save = yboard_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash, .cpus = cpus,
        .force_reference = force_reference, .observe = observe, .write_observed = yboard_write_observed, .each_observed = each_observed, .report = report,
        .saves = {{"backup", "battery RAM", YBOARD_BACKUP_BYTES, get_backup, yboard_put_backup}}, .save_count = 1};
    return &board;
}
