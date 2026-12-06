/* The Konami 68000 boards for the shared arcade player (arcade_player/arcade_board.h): konami_board.c as one ArcadeBoard. MIT, Retro-Recomp. */
#include "arcade_player/arcade_board.h"
#include "konami_board.h"
#include <string.h>

static ArcadeBoard board;

/* The model's number of each port of the player's table: a set declares the ports of its own kind of board (konami_machine.py). */
static int port_of[ARCADE_PORTS];

static bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    static const char *const names[] = {"board", "maincpu", "audiocpu", "sprites", "tiles", "k007232", "upd", "title", "k053260", "eeprom", "k054539", "roz", "text"};
    enum { NAMES = sizeof names / sizeof *names, NEEDED = 4 };       /* Run and Gun has no 052109: its layers are the 053936's and the text's */
    ArcadeRegion found[NAMES] = {{0}};
    konami_config config;
    char text[2048];
    for (int n = 0; n < count; n++) for (int k = 0; k < NAMES; k++) if (!strcmp(regions[n].name, names[k])) found[k] = regions[n];
    for (int k = 0; k < NEEDED; k++) if (!found[k].size) { snprintf(error, error_bytes, "The game holds no %s.", names[k]); return false; }
    if (found[0].size >= sizeof text) { snprintf(error, error_bytes, "The board's description is too long."); return false; }
    memcpy(text, found[0].data, found[0].size);
    text[found[0].size] = 0;
    if (!konami_config_parse(&config, text, error, error_bytes)) return false;
    const konami_regions roms = {
        .maincpu = found[1].data, .maincpu_size = found[1].size, .audiocpu = found[2].data, .audiocpu_size = found[2].size,
        .sprites = found[3].data, .sprites_size = found[3].size, .tiles = found[4].data, .tiles_size = found[4].size,
        .k007232 = found[5].data, .k007232_size = found[5].size, .upd = found[6].data, .upd_size = found[6].size,
        .title = found[7].data, .title_size = found[7].size, .k053260 = found[8].data, .k053260_size = found[8].size,
        .eeprom = found[9].data, .eeprom_size = found[9].size, .k054539 = found[10].data, .k054539_size = found[10].size,
        .roz = found[11].data, .roz_size = found[11].size, .text = found[12].data, .text_size = found[12].size,
    };
    if (!konami_init(&config, &roms)) { snprintf(error, error_bytes, "The %s board refuses this set.", config.board); return false; }
    board.audio_numerator = konami_audio_clock();               /* as the saves: the player reads it after the start */
    for (int n = 0; n < arcade_game.port_count; n++) port_of[n] = konami_port(arcade_game.port_names[n]);
    board.save_count = konami_has_eeprom();                     /* the player reads the saves after the start */
    if (board.save_count) board.saves[0] = (ArcadeSave){.id = "eeprom", .kind = "ER5911 EEPROM", .bytes = 128, .get = konami_eeprom_get, .put = konami_eeprom_put};
    return true;
}

static void run_frame(const ArcadeInputs *in)
{
    for (int n = 0; n < arcade_game.port_count; n++) konami_set_port(port_of[n], (uint16_t)in->port[n]);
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

static ArcadeNote noted;
static void note_place(void *context, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length) { (void)context; noted(0, ARCADE_HINT_PLACE, offset, region, bytes, length); }
static void note_sound_rom(uint32_t offset) { noted(1, ARCADE_HINT_ROM, offset, 0, (const uint8_t[1]){0}, 1); }
static void note_sound_ram(uint16_t address, const uint8_t bytes[4]) { noted(1, ARCADE_HINT_SOUND_RAM, address, 0, bytes, 4); }
static void each_observed(ArcadeNote note) { noted = note; konami_each_observed(note_place, note_sound_rom, note_sound_ram); }

const ArcadeBoard *arcade_board(void)
{
    board = (ArcadeBoard){
        .name = "Konami 68000", .ini_section = L"Konami68000", .init = init, .reset = konami_reset, .run_frame = run_frame, .shutdown = konami_shutdown,
        .frames_numerator = 6000000, .frames_denominator = 384 * 264, .screens = 1, .max_width = KONAMI_MAX_WIDTH, .max_height = KONAMI_HEIGHT,
        .picture = picture, .audio_numerator = 3579545, .audio_denominator = 64, .audio_channels = 2, .audio = konami_audio,
        .state_bytes = konami_state_bytes, .state_save = konami_state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash,
        .cpus = cpus, .force_reference = force_reference, .observe = observe, .write_observed = konami_write_observed, .each_observed = each_observed};
    return &board;
}
