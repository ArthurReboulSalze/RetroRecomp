/* The X Board for the shared arcade player (arcade_player/arcade_board.h): the board of xboard_machine.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "xboard_machine.h"
#include <stdlib.h>
#include <string.h>

/* The ports in the order of xboard_board.PORTS. The analogue slots are the converter's channels. */
enum { PORT_0A, PORT_0B, PORT_1A, PORT_1B, DSW_A, DSW_B };
/* The « board » region (xboard_board.prepare): the set's settings, the guns, which channels a control moves, and what the others read. */
enum { ROAD_BEHIND, LEVEL_6_IS_4, MOTOR_PORT, ADC_REVERSE, GUNS, MOVED, RESTING, BOARD_BYTES = RESTING + 8 };
static uint8_t settings[BOARD_BYTES];
static uint8_t *scratch;                        /* one state, for the hashes: allocated once */
static uint8_t kept[2][0x4000];                 /* the battery RAMs as the writer last saw them */

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "subcpu", "soundcpu", "gfx1", "sprites", "segaic16road", "pcm"};
    enum { REGIONS = sizeof names / sizeof *names };
    ArcadeRegion found[REGIONS] = {{0}};
    for (int n = 0; n < count; ++n) for (int k = 0; k < REGIONS; ++k) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < REGIONS; ++k) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    if (found[0].size != BOARD_BYTES || found[1].size != 0x80000 || found[2].size != 0x80000 || found[3].size != 0x10000) {
        snprintf(error, error_bytes, "The game's ROMs do not have the X Board's sizes.");
        return false;
    }
    memcpy(settings, found[0].data, BOARD_BYTES);
    const xboard_config config = {
        .program = found[1].data, .sub_program = found[2].data, .sound = found[3].data, .tiles = found[4].data, .sprites = found[5].data, .road = found[6].data,
        .pcm = found[7].data, .tile_bytes = found[4].size, .sprite_bytes = found[5].size, .road_bytes = found[6].size, .pcm_bytes = found[7].size,
        .road_behind = settings[ROAD_BEHIND], .level_6_is_4 = settings[LEVEL_6_IS_4], .motor_port = settings[MOTOR_PORT], .adc_reverse = settings[ADC_REVERSE]};
    if (!xboard_init(&config) || !(scratch = malloc(xboard_state_bytes()))) { snprintf(error, error_bytes, "The X Board refuses this set."); return false; }
    memset(kept, 0, sizeof kept);
    return true;
}
static void finish(void) { free(scratch); scratch = NULL; }
static uint8_t scaled(int value, int size) { return (uint8_t)(value <= 0 ? 0 : value >= size - 1 ? 255 : (value * 255 + (size - 1) / 2) / (size - 1)); }
static void run_frame(const ArcadeInputs *in)
{
    xboard_inputs inputs = {(uint8_t)in->port[PORT_0A], (uint8_t)in->port[PORT_0B], (uint8_t)in->port[PORT_1A], (uint8_t)in->port[PORT_1B],
                            (uint8_t)in->port[DSW_A], (uint8_t)in->port[DSW_B], {0}};
    for (unsigned n = 0; n < 8; ++n) inputs.analogue[n] = settings[MOVED] >> n & 1 ? (uint8_t)in->analog[n] : settings[RESTING + n];
    /* A gun is two channels: its place on the picture, as the cabinet's potentiometers give it. */
    for (unsigned n = 0; n < settings[GUNS]; ++n) if (!in->gun[n].offscreen) {
        inputs.analogue[2 * n] = scaled(in->gun[n].x, XBOARD_WIDTH);
        inputs.analogue[2 * n + 1] = scaled(in->gun[n].y, XBOARD_HEIGHT);
    }
    xboard_run_frame(&inputs);
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){xboard_frame(), XBOARD_WIDTH, XBOARD_HEIGHT, XBOARD_WIDTH}; }
static const int16_t *audio(size_t *frames)
{
    unsigned count;
    const int16_t *samples = xboard_samples(&count);
    *frames = count;
    return samples;
}
static bool state_load(const uint8_t *block, size_t size) { return xboard_state_load(block, size) != 0; }

static uint64_t fnv(uint64_t hash, const uint8_t *data, size_t bytes) { while (bytes--) hash = (hash ^ *data++) * 1099511628211ull; return hash; }
/* The state is a head, every RAM together, then the chips and the processors. */
static uint64_t cpu_hash(void)
{
    const xboard_state_parts parts = xboard_state_layout();
    xboard_state_save(scratch);
    const uint64_t hash = fnv(14695981039346656037ull, scratch, parts.ram);
    return fnv(hash, scratch + parts.ram + parts.ram_bytes, xboard_state_bytes() - parts.ram - parts.ram_bytes);
}
static uint64_t ram_hash(void)
{
    const xboard_state_parts parts = xboard_state_layout();
    xboard_state_save(scratch);
    return fnv(14695981039346656037ull, scratch + parts.ram, parts.ram_bytes);
}

static int cpus(ArcadeCpu *out)
{
    xboard_counters now;
    xboard_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "68000", now.native_main, now.interpreted_main, now.pc_main};
    out[1] = (ArcadeCpu){ARCADE_SUB, "68000", now.native_sub, now.interpreted_sub, now.pc_sub};
    out[2] = (ArcadeCpu){ARCADE_SOUND, "Z80", now.native_z80, now.interpreted_z80, now.pc_z80};
    return 3;
}
static void force_reference(bool on) { xboard_force_reference(on); }
static void observe(bool on) { xboard_observe(on); }
static void report(FILE *file)
{
    xboard_counters now;
    xboard_get_counters(&now);
    fprintf(file, ",\"unmapped_reads\":%llu", (unsigned long long)now.unmapped_reads);
}

/* The two battery RAMs are the main 68000's whole work RAM: they change at nearly every frame. */
static void get_ram(unsigned which, uint8_t *out) { uint32_t bytes; memcpy(out, xboard_ram(which, &bytes), sizeof kept[0]); }
static bool ram_changed(unsigned which)
{
    uint32_t bytes;
    const uint8_t *ram = xboard_ram(which, &bytes);
    if (!memcmp(kept[which], ram, sizeof kept[0])) return false;
    memcpy(kept[which], ram, sizeof kept[0]);
    return true;
}
static void get_1(uint8_t *out) { get_ram(0, out); }
static void get_2(uint8_t *out) { get_ram(1, out); }
static void put_1(const uint8_t *in) { xboard_put_backup(0, in); }
static void put_2(const uint8_t *in) { xboard_put_backup(1, in); }
static bool changed_1(void) { return ram_changed(0); }
static bool changed_2(void) { return ram_changed(1); }

const ArcadeBoard *arcade_board(void)
{
    static const ArcadeBoard board = {
        .name = "X Board", .ini_section = L"XBoard", .init = init, .reset = xboard_power_on, .run_frame = run_frame, .shutdown = finish,
        .frames_numerator = XBOARD_CLOCK_HZ, .frames_denominator = XBOARD_LINE_CLOCKS * XBOARD_LINES, .screens = 1, .max_width = XBOARD_WIDTH,
        .max_height = XBOARD_HEIGHT, .picture = picture, .audio_numerator = XBOARD_SAMPLE_HZ, .audio_denominator = 1, .audio_channels = 2, .audio = audio,
        .state_bytes = xboard_state_bytes, .state_save = xboard_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash, .cpus = cpus,
        .force_reference = force_reference, .observe = observe, .write_observed = xboard_write_observed, .report = report,
        .saves = {{"backup1", "battery RAM", 0x4000, get_1, put_1, changed_1}, {"backup2", "battery RAM", 0x4000, get_2, put_2, changed_2}}, .save_count = 2};
    return &board;
}
