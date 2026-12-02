/* The Konami 68000 boards for the shared arcade player (arcade_player/arcade_board.h): konami_board.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "konami_board.h"
#include <string.h>

static ArcadeBoard board;

/* The ports are in the order of konami_machine.PORTS, which is konami_board.h's. */
static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "audiocpu", "tiles", "sprites", "k007232", "upd", "title", "k053260", "eeprom"};
    enum { NAMES = sizeof names / sizeof *names, NEEDED = 5 };
    ArcadeRegion found[NAMES] = {{0}};
    konami_config config;
    char text[2048];
    for (int n = 0; n < count; n++) for (int k = 0; k < NAMES; k++) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < NEEDED; k++) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    if (found[0].size >= sizeof text) { snprintf(error, error_bytes, "The board's description is too long."); return false; }
    memcpy(text, found[0].data, found[0].size);
    text[found[0].size] = 0;
    if (!konami_config_parse(&config, text, error, error_bytes)) return false;
    const konami_regions roms = {found[1].data, found[1].size, found[2].data, found[2].size, found[3].data, found[3].size, found[4].data, found[4].size,
                                 found[5].data, found[5].size, found[6].data, found[6].size, found[7].data, found[7].size, found[8].data, found[8].size, found[9].data, found[9].size};
    if (!konami_init(&config, &roms)) { snprintf(error, error_bytes, "The %s board refuses this set.", config.board); return false; }
    board.save_count = konami_has_eeprom();                     /* the player reads the saves after the start */
    if (board.save_count) board.saves[0] = (ArcadeSave){.id = "eeprom", .kind = "ER5911 EEPROM", .bytes = 128, .get = konami_eeprom_get, .put = konami_eeprom_put};
    return true;
}

static void run_frame(const ArcadeInputs *in)
{
    for (int port = 0; port < KONAMI_PORTS; port++) konami_set_port(port, (uint16_t)in->port[port]);
    konami_run_frame();
}
static void picture(int screen, ArcadePicture *out) { (void)screen; *out = (ArcadePicture){konami_framebuffer(), konami_width(), KONAMI_HEIGHT, konami_width()}; }
static bool state_load(const uint8_t *block, size_t size) { return konami_state_load(block, size) != 0; }
static uint64_t cpu_hash(void) { uint64_t machine, memories; konami_hashes(&machine, &memories); return machine; }
static uint64_t ram_hash(void) { uint64_t machine, memories; konami_hashes(&machine, &memories); return memories; }

static int cpus(ArcadeCpu *out)
{
    konami_counters now;
    konami_get_counters(&now);
    out[0] = (ArcadeCpu){ARCADE_MAIN, "68000", now.native_68k, now.interpreted_68k, now.pc};
    out[1] = (ArcadeCpu){ARCADE_SOUND, "Z80", now.native_z80, now.interpreted_z80, now.z80_pc};
    return 2;
}
static void force_reference(bool on) { konami_force_reference(on); }
static void observe(bool on) { konami_observe(on); }

const ArcadeBoard *arcade_board(void)
{
    board = (ArcadeBoard){
        .name = "Konami 68000", .ini_section = L"Konami68000", .init = init, .reset = konami_reset, .run_frame = run_frame, .shutdown = konami_shutdown,
        .frames_numerator = 6000000, .frames_denominator = 384 * 264, .screens = 1, .max_width = KONAMI_MAX_WIDTH, .max_height = KONAMI_HEIGHT,
        .picture = picture, .audio_numerator = KONAMI_YM_CLOCK, .audio_denominator = 64, .audio_channels = 2, .audio = konami_audio,
        .state_bytes = konami_state_bytes, .state_save = konami_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash,
        .cpus = cpus, .force_reference = force_reference, .observe = observe, .write_observed = konami_write_observed};
    return &board;
}
