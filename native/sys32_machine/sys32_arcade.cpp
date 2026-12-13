/* The Sega System 32 as the shared arcade player sees it (native/arcade_player/arcade_board.h). Original RetroRecomp code: MIT. */
#include "arcade_board.h"

#include <algorithm>
#include <cstdio>
#include <cstring>

#include "sys32_board.h"
#include "sys32_sound.h"
#include "sys32_state.h"
#include "sys32_v25.h"
#include "sys32_video.h"
#include "z80_board_cpu.h"

extern "C" {
RR_BOARD_Z80(0)
extern const Sys32V60Native sys32_v60_game;
}

extern "C" void sys32_v60_stopped(const char *reason) {
    static char kept[160];
    std::snprintf(kept, sizeof(kept), "%s", reason);
    throw Sys32V60Stop{kept};
}

namespace {

/* The ports of a set, in the order of sys32_machine.PORTS. */
enum { P1, P2, PORTC, SERVICE12, SERVICE34, EXTRA1, EXTRA2, EXTRA3 };
/* The slots of ArcadeInputs.analog: the converter's four inputs, then x and y of three trackballs. */
enum { CONVERTER = 0, TRACKBALLS = 4 };

struct Config {                     /* the region « config », ten bytes written by sys32_machine.py */
    uint8_t kind, module, v25_table, guns;
    uint8_t analog_rest[4];         /* what an input of the converter reads when no control of the set feeds it */
    uint8_t link;
    uint8_t flip;                   /* the cabinet shows the monitor in a mirror, so the program draws upside down (MAME's ORIENTATION_FLIP_Y) */
} config;
enum { AIM_WIDTH = 320, AIM_HEIGHT = SYS32_HEIGHT, AIM = AIM_WIDTH + AIM_HEIGHT };
const uint8_t *aim;                 /* for each of the two guns, the potentiometers' values that put the game's cursor on a pixel (sys32_board.aim) */
uint8_t analog_fed;                 /* a bit an input of the converter that a wheel, a pedal or a stick of the set moves */

uint32_t pixels[SYS32_WIDTH * SYS32_HEIGHT];
int width = 416;
const int16_t *samples;
size_t sample_frames;

/* Where instructions ran on the core: bounded, in the order they were met. */
enum { SEEN = 256 };
uint32_t seen[SEEN];
unsigned seen_count;
uint64_t seen_more;
bool observing;

void note_interpreted(uint32_t pc) {
    if (!observing) return;
    for (unsigned i = 0; i < seen_count; ++i)
        if (seen[i] == pc) return;
    if (seen_count < SEEN) seen[seen_count++] = pc;
    else ++seen_more;
}

/* MAME draws the picture when the blanking starts, before its interrupt. */
void at_vblank() {
    width = sys32_video_draw(pixels);
    if (config.flip)
        for (int y = 0; y < SYS32_HEIGHT / 2; ++y) std::swap_ranges(pixels + y * SYS32_WIDTH, pixels + (y + 1) * SYS32_WIDTH, pixels + (SYS32_HEIGHT - 1 - y) * SYS32_WIDTH);
}

bool init(const ArcadeRegion *regions, int count, char *error, size_t error_bytes) {
    const ArcadeRegion *eeprom = nullptr;
    bool configured = false;
    for (int i = 0; i < count; ++i) {
        const ArcadeRegion &r = regions[i];
        uint32_t size = uint32_t(r.size);
        if (!std::strcmp(r.name, "maincpu")) sys32_board.maincpu = r.data, sys32_board.maincpu_bytes = size;
        else if (!std::strcmp(r.name, "soundcpu")) sys32_board.soundcpu = r.data, sys32_board.soundcpu_bytes = size;
        else if (!std::strcmp(r.name, "tiles")) sys32_graphics.tiles = r.data, sys32_graphics.tiles_bytes = size;
        else if (!std::strcmp(r.name, "sprites")) sys32_graphics.sprites = r.data, sys32_graphics.sprites_bytes = size;
        else if (!std::strcmp(r.name, "v25_program") && size == 0x10000) sys32_board.mcu = r.data;
        else if (!std::strcmp(r.name, "eeprom") && size == 128) eeprom = &r;
        else if (!std::strcmp(r.name, "config") && size == sizeof(config)) std::memcpy(&config, r.data, sizeof(config)), configured = true;
        else if (!std::strcmp(r.name, "aim") && size == 2 * AIM) aim = r.data;
    }
    const char *missing = !configured ? "config" : !sys32_board.maincpu ? "maincpu" : !sys32_board.soundcpu ? "soundcpu" : sys32_graphics.tiles_bytes < 128 ? "tiles"
                          : !sys32_graphics.sprites ? "sprites" : config.kind == SYS32_V25 && !sys32_board.mcu ? "v25_program" : config.guns && !aim ? "aim" : nullptr;
    if (missing) {
        std::snprintf(error, error_bytes, "System 32: the game's « %s » is missing or has another size.", missing);
        return false;
    }
    if (sys32_board.maincpu_bytes != sys32_v60_game.rom_bytes) {
        std::snprintf(error, error_bytes, "System 32: the program is not the one this game was translated from.");
        return false;
    }
    sys32_board.kind = config.kind;
    sys32_board.extra.module = config.module;
    sys32_board.mcu_table = config.v25_table;
    sys32_board.link = config.link;
    sys32_board.at_vblank = at_vblank;
    sys32_v60_note_interpreted = note_interpreted;
    analog_fed = 0;
    for (int i = 0; i < arcade_game.analog_count; ++i)
        if (arcade_game.analogs[i].slot < TRACKBALLS) analog_fed |= uint8_t(1 << arcade_game.analogs[i].slot);
    std::memset(&sys32_board.inputs, 0xff, sizeof(sys32_board.inputs));
    sys32_v60_native(&sys32_v60_game, sys32_board.maincpu);
    sys32_board_start();
    if (eeprom) sys32_eeprom_put(eeprom->data);
    return true;
}

/* A saved EEPROM coming back (the save file, a match's host): a gun set's empty limits are set (sys32_gun_save.c). */
void eeprom_load(const uint8_t *in) {
    uint8_t image[128];
    std::memcpy(image, in, sizeof image);
    if (config.guns) sys32_eeprom_set_empty_guns(image);
    sys32_eeprom_put(image);
}

/* The EEPROM keeps its contents (sys32_eeprom_power_on). */
void reset() { sys32_board_start(); }

/* A pixel of a picture `shown` pixels long as the place in a table of `size`. */
int gun_place(int at, int shown, int size) { return at < 0 ? 0 : at >= shown ? size - 1 : at * (size - 1) / (shown - 1); }

void run_frame(const ArcadeInputs *in) {
    Sys32Inputs &to = sys32_board.inputs;
    to.p1 = uint8_t(in->port[P1]);
    to.p2 = uint8_t(in->port[P2]);
    to.portc = uint8_t(in->port[PORTC]);
    to.service12 = uint8_t(in->port[SERVICE12]);
    to.service34 = uint8_t(in->port[SERVICE34]);
    to.extra1 = uint8_t(in->port[EXTRA1]);
    to.extra2 = uint8_t(in->port[EXTRA2]);
    to.extra3 = uint8_t(in->port[EXTRA3]);
    for (int i = 0; i < 4; ++i) to.analog[i] = analog_fed >> i & 1 ? uint8_t(in->analog[CONVERTER + i]) : config.analog_rest[i];
    for (int i = 0; i < 6; ++i) to.track[i] = uint16_t(in->analog[TRACKBALLS + i] & 0xfff);
    /* The width the game shows now, from its register: `width` is the last picture's, which a state does not hold. */
    int shown = sys32_board.videoram[0x1ff00 / 2] & 0x8000 ? 416 : 320;
    for (int i = 0; i < config.guns; ++i) {
        to.analog[2 * i] = aim[i * AIM + gun_place(arcade_gun_x(&in->gun[i], shown), shown, AIM_WIDTH)];
        to.analog[2 * i + 1] = aim[i * AIM + AIM_WIDTH + gun_place(arcade_gun_y(&in->gun[i], SYS32_HEIGHT), SYS32_HEIGHT, AIM_HEIGHT)];
    }
    sys32_board_frame();
    samples = sys32_sound_take(&sample_frames);
}

void picture(int, ArcadePicture *out) { *out = {pixels, width, SYS32_HEIGHT, SYS32_WIDTH}; }

const int16_t *audio(size_t *frames) {
    *frames = sample_frames;
    return samples;
}

int cpus(ArcadeCpu *out) {
    out[0] = {ARCADE_MAIN, "V60", sys32_v60_counts.native, sys32_v60_counts.interpreted, sys32_v60_register(SYS32_V60_PC)};
    out[1] = {ARCADE_SOUND, "Z80", *rr_bz0_ops.native_instructions, *rr_bz0_ops.interpreted_instructions, rr_bz0_ops.reg(7)};
    if (config.kind != SYS32_V25) return 2;
    out[2] = {ARCADE_DEVICE, "V25", 0, sys32_v25_instructions, 0};
    return 3;
}

/* The reference runs the V60 on MAME's core through the same loop, so its instructions are counted as interpreted. */
void force_reference(bool on) {
    static const Sys32V60Native none = {nullptr, nullptr, 0};
    sys32_v60_native(on ? &none : &sys32_v60_game, sys32_board.maincpu);
    *rr_bz0_ops.force_reference = on;
}

void observe(bool on) {
    observing = on;
    *rr_bz0_ops.observe = on;
}

void write_observed(FILE *file) {
    std::fputs("{\"v60\":[", file);
    for (unsigned i = 0; i < seen_count; ++i) std::fprintf(file, "%s%lu", i ? "," : "", (unsigned long)seen[i]);
    std::fprintf(file, "],\"v60_more\":%llu,\"z80\":{", (unsigned long long)seen_more);
    rr_bz0_ops.report_seen(file);
    std::fputs("}}", file);
}

/* What a play teaches: the sound Z80's places in a sample bank or in the RAM shared with the V60. The V60 gives none: its whole program ROM has its steps, and the
 * translation has no form for an instruction in RAM, so that no row of it could change the next conversion. */
ArcadeNote noted;
void note_sound_rom(uint32_t offset) {
    static const uint8_t none[1] = {0};
    noted(1, ARCADE_HINT_ROM, offset, 0, none, 1);
}
void note_sound_ram(uint16_t address, const uint8_t bytes[4]) { noted(1, ARCADE_HINT_SOUND_RAM, address, 0, bytes, 4); }
void each_observed(ArcadeNote note) {
    noted = note;
    rr_bz0_ops.each_seen(note_sound_rom, note_sound_ram);
}

}

extern "C" const ArcadeBoard *arcade_board(void) {
    static ArcadeBoard board;
    board.name = "System 32";
    board.ini_section = L"System32";
    board.init = init;
    board.reset = reset;
    board.run_frame = run_frame;
    board.frames_numerator = 60;
    board.frames_denominator = 1;
    board.screens = 1;
    board.max_width = SYS32_WIDTH;
    board.max_height = SYS32_HEIGHT;
    board.picture = picture;
    board.audio_numerator = SYS32_YM_HERTZ;
    board.audio_denominator = 144;
    board.audio_channels = 2;
    board.audio = audio;
    board.state_bytes = sys32_state_bytes;
    board.state_save = sys32_state_save;
    board.state_load = sys32_state_load;
    board.cpu_hash = sys32_state_cpu_hash;
    board.ram_hash = sys32_state_ram_hash;
    board.cpus = cpus;
    board.force_reference = force_reference;
    board.observe = observe;
    board.write_observed = write_observed;
    board.each_observed = each_observed;
    board.stopped = sys32_v60_stop_reason;
    board.saves[0] = {"eeprom", "93C46 EEPROM", 128, sys32_eeprom_get, eeprom_load};
    board.save_count = 1;
    return &board;
}
