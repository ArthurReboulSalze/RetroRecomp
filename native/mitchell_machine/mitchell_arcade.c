/* Mitchell's Kabuki board for the shared arcade player (arcade_player/arcade_board.h): mitchell_board.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "mitchell_board.h"
#include <inttypes.h>
#include <stdlib.h>
#include <string.h>

static ArcadeBoard board;
static int port_of[ARCADE_PORTS];                               /* the model's number of each port of the player's table */

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "program", "opcodes", "chars", "sprites", "oki", "eeprom"};
    enum { NAMES = sizeof names / sizeof *names, NEEDED = 6 };
    ArcadeRegion found[NAMES] = {{0}};
    mitchell_config config;
    char text[1024];
    for (int n = 0; n < count; n++) for (int k = 0; k < NAMES; k++) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < NEEDED; k++) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    if (found[0].size >= sizeof text) { snprintf(error, error_bytes, "The board's description is too long."); return false; }
    memcpy(text, found[0].data, found[0].size);
    text[found[0].size] = 0;
    if (!mitchell_config_parse(&config, text, error, error_bytes)) return false;
    /* A development switch: the plain start-up of the two games that open on the operator's menu, the reference of tools/mitchell_mame_compare.py. */
    const char *plain = getenv("RETRO_RECOMP_OPERATOR_MENU");
    if (plain && plain[0] == '1') config.menu = 0;
    const mitchell_regions roms = {.program = found[1].data, .program_size = found[1].size, .opcodes = found[2].data, .opcodes_size = found[2].size,
                                   .chars = found[3].data, .chars_size = found[3].size, .sprites = found[4].data, .sprites_size = found[4].size,
                                   .oki = found[5].data, .oki_size = found[5].size, .eeprom = found[6].data, .eeprom_size = found[6].size};
    if (!mitchell_init(&config, &roms)) { snprintf(error, error_bytes, "The board refuses this set."); return false; }
    for (int n = 0; n < arcade_game.port_count; n++) port_of[n] = mitchell_port(arcade_game.port_names[n]);
    board.save_count = 1 + config.battery;                      /* the player reads the saves after the start */
    return true;
}

static void run_frame(const ArcadeInputs *in)
{
    for (int n = 0; n < arcade_game.port_count; n++) mitchell_set_port(port_of[n], (uint8_t)in->port[n]);
    for (int n = 0; n < arcade_game.analog_count; n++)          /* slot 0 the first player's dial, 1 the second's */
        mitchell_set_port(MITCHELL_DIAL1 + arcade_game.analogs[n].slot, (uint8_t)in->analog[arcade_game.analogs[n].slot]);
    mitchell_run_frame();
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){mitchell_framebuffer(), MITCHELL_WIDTH, MITCHELL_HEIGHT, MITCHELL_WIDTH}; }
static bool state_load(const uint8_t *block, size_t size) { return mitchell_state_load(block, size) != 0; }
static uint64_t cpu_hash(void) { uint64_t machine, memories; mitchell_hashes(&machine, &memories); return machine; }
static uint64_t ram_hash(void) { uint64_t machine, memories; mitchell_hashes(&machine, &memories); return memories; }

static int cpus(ArcadeCpu *out)
{
    mitchell_counters now;
    mitchell_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "Z80", now.native, now.interpreted, now.pc};
    return 1;
}
static void force_reference(bool on) { mitchell_force_reference(on); }
static void observe(bool on) { mitchell_observe(on); }

static ArcadeNote noted;
static void note_rom(uint32_t offset) { noted(0, ARCADE_HINT_ROM, offset, 0, (const uint8_t[1]){0}, 1); }
static void note_ram(uint16_t address, const uint8_t bytes[4]) { noted(0, ARCADE_HINT_SOUND_RAM, address, 0, bytes, 4); }
static void each_observed(ArcadeNote note) { noted = note; mitchell_each_observed(note_rom, note_ram); }

static void report(FILE *file)
{
    int64_t down, up;
    mitchell_menu_frames(&down, &up);
    if (down >= 0) fprintf(file, ",\"operator_menu\":{\"button_down\":%" PRId64 ",\"button_up\":%" PRId64 "}", down, up);
}

static ArcadeBoard board = {
    .name = "Mitchell", .ini_section = L"Mitchell", .init = init, .reset = mitchell_reset, .run_frame = run_frame, .shutdown = mitchell_shutdown,
    .frames_numerator = MITCHELL_FRAMES_NUMERATOR, .frames_denominator = MITCHELL_FRAMES_DENOMINATOR, .screens = 1, .max_width = MITCHELL_WIDTH, .max_height = MITCHELL_HEIGHT,
    .picture = picture, .audio_numerator = MITCHELL_AUDIO_CLOCK, .audio_denominator = MITCHELL_AUDIO_DIVIDER, .audio_channels = 1, .audio = mitchell_audio,
    .state_bytes = mitchell_state_bytes, .state_save = mitchell_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash,
    .cpus = cpus, .force_reference = force_reference, .observe = observe, .write_observed = mitchell_write_observed, .each_observed = each_observed, .report = report,
    .saves = {{"eeprom", "93C46 EEPROM", MITCHELL_EEPROM_BYTES, mitchell_eeprom_get, mitchell_eeprom_put},
              {"backup1", "battery RAM", MITCHELL_WORK_BYTES, mitchell_work_get, mitchell_work_put}}, .save_count = 1};
const ArcadeBoard *arcade_board(void) { return &board; }
