/* The GX400 family of boards for the shared arcade player (arcade_player/arcade_board.h): gx400_board.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "gx400_board.h"
#include <string.h>

static int port_of[ARCADE_PORTS];                               /* the model's number of each port of the player's table */

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "audiocpu", "k007232", "vlm", "maindata", "k005289"};
    enum { NAMES = sizeof names / sizeof *names, NEEDED = 3 };
    ArcadeRegion found[NAMES] = {{0}};
    gx400_config config;
    char text[1024];
    for (int n = 0; n < count; n++) for (int k = 0; k < NAMES; k++) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < NEEDED; k++) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    if (found[0].size >= sizeof text) { snprintf(error, error_bytes, "The board's description is too long."); return false; }
    memcpy(text, found[0].data, found[0].size);
    text[found[0].size] = 0;
    if (!gx400_config_parse(&config, text, error, error_bytes)) return false;
    const gx400_regions roms = {.maincpu = found[1].data, .maincpu_size = found[1].size, .audiocpu = found[2].data, .audiocpu_size = found[2].size,
                                .k007232 = found[3].data, .k007232_size = found[3].size, .vlm = found[4].data, .vlm_size = found[4].size,
                                .maindata = found[5].data, .maindata_size = found[5].size, .k005289 = found[6].data, .k005289_size = found[6].size};
    if (!gx400_init(&config, &roms)) { snprintf(error, error_bytes, "The %s board refuses this set.", config.board); return false; }
    for (int n = 0; n < arcade_game.port_count; n++) port_of[n] = gx400_port(arcade_game.port_names[n]);
    return true;
}

static void run_frame(const ArcadeInputs *in)
{
    for (int n = 0; n < arcade_game.port_count; n++) gx400_set_port(port_of[n], (uint16_t)in->port[n]);
    for (int n = 0; n < arcade_game.analog_count; n++)          /* slot 0 the wheel, 1 the pedal (tools/build_gx400_catalogue.py) */
        gx400_set_port(arcade_game.analogs[n].slot ? GX400_ACCEL : GX400_WHEEL, (uint16_t)(in->analog[arcade_game.analogs[n].slot] & 0xff));
    gx400_run_frame();
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){gx400_framebuffer(), GX400_WIDTH, GX400_HEIGHT, GX400_WIDTH}; }
static bool state_load(const uint8_t *block, size_t size) { return gx400_state_load(block, size) != 0; }
static uint64_t cpu_hash(void) { uint64_t machine, memories; gx400_hashes(&machine, &memories); return machine; }
static uint64_t ram_hash(void) { uint64_t machine, memories; gx400_hashes(&machine, &memories); return memories; }

static int cpus(ArcadeCpu *out)
{
    gx400_counters now;
    gx400_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "68000", now.native_68k, now.interpreted_68k, now.pc};
    out[1] = (ArcadeCpu){ARCADE_SOUND, "Z80", now.native_z80, now.interpreted_z80, now.z80_pc};
    return 2;
}
static void force_reference(bool on) { gx400_force_reference(on); }
static void observe(bool on) { gx400_observe(on); }

static ArcadeNote noted;
static void note_place(void *context, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length) { (void)context; noted(0, ARCADE_HINT_PLACE, offset, region, bytes, length); }
static void note_sound_rom(uint32_t offset) { noted(1, ARCADE_HINT_ROM, offset, 0, (const uint8_t[1]){0}, 1); }
static void note_sound_ram(uint16_t address, const uint8_t bytes[4]) { noted(1, ARCADE_HINT_SOUND_RAM, address, 0, bytes, 4); }
static void each_observed(ArcadeNote note) { noted = note; gx400_each_observed(note_place, note_sound_rom, note_sound_ram); }

const ArcadeBoard *arcade_board(void)
{
    static const ArcadeBoard board = {
        .name = "Konami GX400", .ini_section = L"KonamiGX400", .init = init, .reset = gx400_reset, .run_frame = run_frame, .shutdown = gx400_shutdown,
        .frames_numerator = 6144000, .frames_denominator = 384 * 264, .screens = 1, .max_width = GX400_WIDTH, .max_height = GX400_HEIGHT,
        .picture = picture, .audio_numerator = 3579545, .audio_denominator = 64, .audio_channels = 2, .audio = gx400_audio,
        .state_bytes = gx400_state_bytes, .state_save = gx400_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash,
        .cpus = cpus, .force_reference = force_reference, .observe = observe, .write_observed = gx400_write_observed, .each_observed = each_observed};
    return &board;
}
