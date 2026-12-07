/* Checks of native/arcade_player/arcade_core.c with a small board of its own, built by tools/arcade_player_selftest.py. Not part of any game. MIT, Retro-Recomp.
 * The controls and switches are those of a made-up set that the test writes through retrorecomp/arcade_game.py. */
#include <stdio.h>
#include <string.h>
#include "arcade_core.h"
#include "arcade_hints.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }

/* A board whose whole state is four numbers: what it was given decides them. */
static uint32_t memory[4];
static ArcadeInputs last;
static int started;
static bool refuse_load;
static bool init(const ArcadeRegion *regions, int count, char *error, size_t bytes)
{
    if (count != 1 || strcmp(regions[0].name, "rom")) { snprintf(error, bytes, "no rom"); return false; }
    ++started; memset(memory, 0, sizeof memory);
    return true;
}
static void reset(void) { memset(memory, 0, sizeof memory); }
static void run_frame(const ArcadeInputs *inputs)
{
    last = *inputs;
    memory[0] = memory[0] * 1664525u + 1013904223u + inputs->port[0];
    memory[1] += inputs->port[1]; memory[2] ^= (uint32_t)inputs->analog[0] * 7u; memory[3] += (uint32_t)inputs->gun[0].x;
}
static void picture(int screen, ArcadePicture *out) { (void)screen; static uint32_t pixel; pixel = memory[0] & 0xffffff; *out = (ArcadePicture){&pixel, 1, 1, 1}; }
static const int16_t *audio(size_t *frames) { *frames = 0; return (const int16_t *)memory; }
static size_t state_bytes(void) { return sizeof memory; }
static void state_save(uint8_t *block) { memcpy(block, memory, sizeof memory); }
static bool state_load(const uint8_t *block, size_t size) { if (size != sizeof memory || refuse_load) return false; memcpy(memory, block, size); return true; }
static uint64_t cpu_hash(void) { return memory[0]; }
static uint64_t ram_hash(void) { return (uint64_t)memory[1] << 32 ^ memory[2] ^ (uint64_t)memory[3] << 16; }
static int cpus(ArcadeCpu *out) { out[0] = (ArcadeCpu){ARCADE_MAIN, "none", 0, 0, 0}; return 1; }
static void nothing(bool on) { (void)on; }
/* The hints: a recorder that only remembers the last record, and a board with one row. */
static int recording, notes, observing;
static uint32_t noted_address, noted_auxiliary;
int rr_feedback_enabled(void) { return recording; }
void rr_feedback_note(unsigned kind, uint32_t address, uint32_t auxiliary, const uint8_t *bytes, unsigned length)
{
    if (recording && kind == ARCADE_HINT_PLACE && length == 2 && bytes[0] == 0x4e) { ++notes; noted_address = address; noted_auxiliary = auxiliary; }
}
static void observe(bool on) { observing = on; }
static void each_observed(ArcadeNote note) { note(1, ARCADE_HINT_PLACE, 0x1234, 2, (const uint8_t[]){0x4e, 0x71}, 2); note(ARCADE_CPUS, ARCADE_HINT_PLACE, 0, 2, (const uint8_t[]){0x4e, 0x71}, 2); }
static const char *reason;
static const char *stopped(void) { return reason; }
static ArcadeBoard table = {.name = "Check", .ini_section = L"Check", .init = init, .reset = reset, .run_frame = run_frame, .frames_numerator = 60, .frames_denominator = 1, .screens = 1,
    .max_width = 1, .max_height = 1, .picture = picture, .audio_numerator = 48000, .audio_denominator = 1, .audio_channels = 1, .audio = audio, .state_bytes = state_bytes,
    .state_save = state_save, .state_load = state_load, .cpu_hash = cpu_hash, .ram_hash = ram_hash, .cpus = cpus, .force_reference = nothing, .observe = observe, .each_observed = each_observed, .stopped = stopped};
const ArcadeBoard *arcade_board(void) { return &table; }

#ifdef ARCADE_CHECK_SPRINGS
/* A made-up set without pedals: slot 0 a swing (0 to 3, at 0, one notch a frame, the right stick's X), slot 1 a height (1 to 5, at 3, reversed, its Y). Button 1 is the game's. */
int main(void)
{
    static const uint8_t rom[1];
    const ArcadeRegion right = {"rom", rom, 1};
    char error[64];
    ArcadeHeld held;
    memset(&held, 0, sizeof held);
    check(arcade_start(&right, 1, error, sizeof error) && !arcade_has_pedals(), "the board starts");
    held.live = true;
    arcade_frame(&held); check(last.analog[0] == 0 && last.analog[1] == 3, "at rest");
    held.axis[0][2] = 32767; held.axis[0][3] = -32767;
    int32_t swing[4], height[4];
    for (int n = 0; n < 4; ++n) { arcade_frame(&held); swing[n] = last.analog[0]; height[n] = last.analog[1]; }
    check(swing[0] == 1 && swing[1] == 2 && swing[2] == 3 && swing[3] == 3, "a stick thrown to its end passes every notch");
    check(height[0] == 4 && height[1] == 5 && height[3] == 5, "reversed: up is the high end");
    held.axis[0][2] = 0; held.axis[0][3] = 0; arcade_frame(&held); check(last.analog[0] == 2 && last.analog[1] == 4, "let go, it comes back as fast");
    for (int n = 0; n < 4; ++n) arcade_frame(&held);
    check(last.analog[0] == 0 && last.analog[1] == 3, "to its centre exactly");
    held.axis[0][2] = -32767; arcade_frame(&held); check(last.analog[0] == 0, "nothing on the side it does not have"); held.axis[0][2] = 0;
    held.pad[0] = 1 << ARCADE_B2 | 1 << ARCADE_B3; arcade_frame(&held); arcade_frame(&held); check(last.analog[0] == 2 && last.analog[1] == 1, "the free buttons push them too");
    held.pad[0] = 1 << ARCADE_B4; for (int n = 0; n < 6; ++n) arcade_frame(&held);
    check(last.analog[0] == 0 && last.analog[1] == 5, "and the other way with the next one");
    held.live = false; held.pad[0] = 0; held.analog_given = 1; held.analog[0] = 3; arcade_frame(&held); check(last.analog[0] == 3, "a script puts it where it wants");
    arcade_stop();
    printf(failures ? "FAIL %d\n" : "PASS\n", failures);
    return failures ? 1 : 0;
}
#else
int main(void)
{
    static const uint8_t rom[1];
    const ArcadeRegion right = {"rom", rom, 1}, wrong = {"other", rom, 1};
    char error[64], text[128];
    ArcadeHeld held;
    memset(&held, 0, sizeof held);
    uint8_t block[256], again[256];
    check(!arcade_start(&wrong, 1, error, sizeof error) && !strcmp(error, "no rom"), "a board that refuses says why");
    check(arcade_start(&right, 1, error, sizeof error) && started == 1, "the board starts");
    /* The made-up set: port 0 active low (ff) with Up, Button 1 and a 2-bit switch, port 1 active high (0) with player 2's Start, port 2 the switches of one condition. */
    arcade_frame(&held);
    check(last.port[0] == 0xfd && last.port[1] == 0 && last.port[2] == 0x01, "at rest: the defaults, with the switches' bits");
    held.pad[0] = 1 << ARCADE_B1 | 1 << ARCADE_UP | 1 << ARCADE_B6; held.pad[1] = 1 << ARCADE_START;
    arcade_frame(&held);
    check(last.port[0] == (0xfdu & ~0x30u) && last.port[1] == 0x80, "pressed: an active low bit falls, an active high one rises, an unmapped button does nothing");
    held.pad[0] |= 1 << ARCADE_TEST; arcade_frame(&held); check(last.port[1] == 0xc0, "the cabinet's test button"); held.pad[0] &= (uint16_t)~(1 << ARCADE_TEST);
    held.pad[0] |= (uint16_t)(1 << ARCADE_SERVICE); arcade_frame(&held); check(last.port[1] == 0x90, "and its service button"); held.pad[0] &= (uint16_t)~(1 << ARCADE_SERVICE);
    held.pad[2] = 1 << ARCADE_COIN; arcade_frame(&held); check(!(last.port[0] & 0x40), "a control whose switch is there");
    arcade_dip_set(1, 0); arcade_frame(&held); check(last.port[0] & 0x40, "and no longer when the switch moves"); arcade_dip_set(1, 1); held.pad[2] = 0;
    check(arcade_dip_setting(0) == 1 && arcade_dip_visible(0) && arcade_dip_visible(1), "the default settings");
    arcade_dip_set(0, 2); arcade_dip_set(1, 0); arcade_dip_set(1, 99); arcade_dip_set(-1, 0);
    arcade_frame(&held);
    check((last.port[0] & 3) == 2 && last.port[2] == 0 && arcade_dip_bits(0) == 2, "a switch counts from the next frame and leaves the rest of a mixed port alone");
    check(!arcade_dip_visible(0) && arcade_dip_setting(1) == 0, "a switch hidden by another one");
    check(arcade_dips_text(text, sizeof text) && !strcmp(text, "0:2,2:0"), "the switches as text");
    check(!arcade_dips_text(text, 4), "a buffer too short gives nothing");
    check(arcade_dips_parse("0:1,2:1") && arcade_dip_bits(0) == 1 && arcade_dip_bits(2) == 1, "and back");
    check(!arcade_dips_parse("0:4") && !arcade_dips_parse("0=1") && !arcade_dips_parse("99:0") && !arcade_dips_parse("0:1x") && arcade_dip_bits(0) == 1, "a bit no switch has, or another form, changes nothing");
    /* The analogue slot 0 is a wheel between 20h and e0h, at 80h; slot 1 a dial. */
    check(last.analog[0] == 0x80 && last.analog[1] == 0, "the positions at rest");
    held.analog_given = 3; held.analog[0] = 5000; held.analog[1] = 0x12345;
    arcade_frame(&held);
    held.analog_given = 0; held.analog[0] = 0;
    arcade_frame(&held);
    check(last.analog[0] == 0xe0 && last.analog[1] == 0x2345, "limited or wrapped, and kept while nothing new is given");
    /* A window's frame. The wheel (20h, 80h at rest, e0h, 10 a frame by the keys), the dial (4 a frame). */
    arcade_restart(); memset(&held, 0, sizeof held); held.live = true;
    held.pad[0] = 1 << ARCADE_RIGHT; arcade_frame(&held); arcade_frame(&held);
    check(last.analog[0] == 0x80 + 20 && last.analog[1] == 8, "the keys turn a wheel and a dial");
    for (int n = 0; n < 20; ++n) arcade_frame(&held);
    check(last.analog[0] == 0xe0, "not past the end"); held.pad[0] = 0; arcade_frame(&held); check(last.analog[0] == 0xe0 - 10, "let go, it comes back");
    for (int n = 0; n < 20; ++n) arcade_frame(&held);
    const int32_t dial = last.analog[1];
    check(last.analog[0] == 0x80 && dial == 88, "to the centre exactly; the dial stays");
    held.axis[0][0] = -32767; arcade_frame(&held); check(last.analog[0] == 0x20 && last.analog[1] == dial - 4, "a stick at its end");
    held.axis[0][0] = 16384; arcade_frame(&held); check(last.analog[0] == 0x80 + 48, "and half way");
    held.axis[0][0] = -32767; for (int n = 0; n < 30; ++n) arcade_frame(&held);
    check(last.analog[1] == ((dial - 4 + 2 - 120) & 0xffff), "a dial wraps");
    /* A stick resting a little off its centre (a DualShock 4 gives -643; the dead zone may be 0) leaves the keys and the free buttons their say. */
    const int32_t turned = last.analog[1];
    held.axis[0][0] = -643; held.axis[0][2] = 643; held.pad[0] = 1 << ARCADE_RIGHT | 1 << ARCADE_B2; arcade_frame(&held);
    check(last.analog[0] == 0x20 + 10 && last.analog[1] == ((turned + 4) & 0xffff) && last.analog[2] == 10, "a stick resting off its centre leaves the keys and the buttons their say");
    held.axis[0][0] = -32767; held.axis[0][2] = 0; held.pad[0] = 0; arcade_frame(&held); arcade_frame(&held);
    check(last.analog[0] == 0x20 && last.analog[2] == 0, "and takes the wheel back when they are let go");
    /* The pedal (0 at rest, ffh, 10 a frame) and the throttle (0 to ffh, at 80h, 8 a frame): the made-up game reads Button 1, so they take Buttons 2, 3 and 4. */
    const uint16_t before = held.pad[0];
    held.pad[0] = 1 << ARCADE_B2 | 1 << ARCADE_B3; arcade_frame(&held); arcade_frame(&held);
    check(last.analog[2] == 20 && last.analog[3] == 0x90 && (last.port[0] & 0x20), "the free buttons press a pedal and move a throttle, the game's own stays up");
    held.pad[0] = 1 << ARCADE_B4; arcade_frame(&held); check(last.analog[2] == 10 && last.analog[3] == 0x88, "let go, the pedal falls and the throttle goes down by its other button");
    held.pad[0] = 1 << ARCADE_B1; arcade_frame(&held); check(last.analog[2] == 0 && last.analog[3] == 0x88, "a button of the game moves neither, and the throttle stays");
    /* One word for each pedal: the accelerator (word 2, slot 2) and the brake (word 3, slot 4, ffh at rest and 0 pressed) at the same time. */
    held.axis[0][2] = 16384; held.axis[0][3] = 32767; held.pad[0] = 0; arcade_frame(&held);
    check(last.analog[2] == 127 && last.analog[4] == 0 && last.analog[3] == 0x88, "both pedals at once, and the throttle is not moved by them");
    held.axis[0][2] = 32766; held.axis[0][3] = 0; arcade_frame(&held); check(last.analog[2] == 255 && last.analog[4] == 10, "a session's full travel is full, the other pedal comes back");
    held.axis[0][2] = 0; held.pad[0] = before;
    check(arcade_has_pedals(), "the set has pedals");
    held.live = false; arcade_frame(&held); check(last.analog[0] == 0x20, "a script's frame moves nothing");
    held.axis[0][0] = 0; held.analog_given = 3; held.analog[0] = 5000; held.analog[1] = 0x2345; arcade_frame(&held); held.analog_given = 0;
    held.pad[0] = 1 << ARCADE_UP;
    /* States: the same frames again from the block, whatever happened in between. */
    arcade_state_save(block);
    const uint64_t at = arcade_digest();
    const uint32_t frame = arcade_frame_index();
    for (int n = 0; n < 5; ++n) arcade_frame(&held);
    const uint64_t end = arcade_digest();
    check(end != at, "the digest moves (control)");
    check(!arcade_state_load(block, arcade_state_bytes() - 1) && !arcade_state_load(NULL, arcade_state_bytes()), "a wrong size is refused");
    memcpy(again, block, sizeof again); again[2] ^= 1;
    check(!arcade_state_load(again, arcade_state_bytes()), "a wrong mark is refused");
    memcpy(again, block, sizeof again); again[12] = 0x01;
    check(!arcade_state_load(again, arcade_state_bytes()), "a position out of its limits is refused");
    refuse_load = true;
    check(!arcade_state_load(block, arcade_state_bytes()) && arcade_digest() == end, "the board's refusal leaves everything as it was");
    refuse_load = false;
    check(arcade_state_load(block, arcade_state_bytes()) && arcade_digest() == at && arcade_frame_index() == frame, "the block comes back");
    for (int n = 0; n < 5; ++n) arcade_frame(&held);
    check(arcade_digest() == end, "and the same frames give the same digest");
    arcade_snap_save(again);
    check(arcade_snap_bytes() == arcade_state_bytes() && arcade_snap_load(again, arcade_snap_bytes()), "without a faster pair a snapshot is the state");
    /* A gun off the picture keeps its place, and a frame run again from a snapshot has the place of that moment, not a later one. */
    held.gun[0] = (ArcadeGun){100, 50, 0}; arcade_frame(&held);
    arcade_snap_save(again);
    const uint64_t pointing = arcade_digest();
    held.gun[0] = (ArcadeGun){0, 0, 1}; arcade_frame(&held);
    const uint64_t off = arcade_digest();
    check(last.gun[0].x == 100 && last.gun[0].y == 50 && last.gun[0].offscreen, "off the picture a gun keeps its place, and the board is told");
    held.gun[0] = (ArcadeGun){7, 9, 0}; arcade_frame(&held);
    check(arcade_snap_load(again, arcade_snap_bytes()) && arcade_digest() == pointing, "the snapshot comes back with the guns");
    held.gun[0] = (ArcadeGun){0, 0, 1}; arcade_frame(&held);
    check(last.gun[0].x == 100 && last.gun[0].y == 50 && arcade_digest() == off, "and the frame run again has that place");
    /* The window's place: 299 x 224 units of a picture whose pixels are 320 (or 416) x 224, its four edges, turned or not; it comes back from a snapshot as a share. */
    {
        ArcadeGun at = arcade_gun_shown(298, 223, 299, 224, 0);
        check(arcade_gun_x(&at, 320) == 319 && arcade_gun_x(&at, 416) == 415 && arcade_gun_y(&at, 224) == 223, "the last unit of the window is the last pixel of any width");
        at = arcade_gun_shown(0, 0, 299, 224, 0); check(!arcade_gun_x(&at, 416) && !arcade_gun_y(&at, 224), "the first is the first");
        at = arcade_gun_shown(149, 112, 299, 224, 0); check(arcade_gun_x(&at, 320) == 160 && arcade_gun_y(&at, 224) == 112, "the middle is the middle");
        at = arcade_gun_shown(0, 0, 168, 224, 90); check(!arcade_gun_x(&at, 224) && arcade_gun_y(&at, 168) == 167, "turned a quarter");
        at = arcade_gun_shown(0, 0, 168, 224, 270); check(arcade_gun_x(&at, 224) == 223 && !arcade_gun_y(&at, 168), "turned three quarters");
        at = arcade_gun_shown(0, 0, 299, 224, 180); check(arcade_gun_x(&at, 320) == 319 && arcade_gun_y(&at, 224) == 223, "upside down");
        held.gun[0] = arcade_gun_shown(298, 0, 299, 224, 0); arcade_frame(&held); arcade_snap_save(again);
        held.gun[0] = (ArcadeGun){7, 9, 0, 0}; arcade_frame(&held); arcade_snap_load(again, arcade_snap_bytes());
        held.gun[0] = (ArcadeGun){0, 0, 1, 0}; arcade_frame(&held); check(arcade_gun_x(&last.gun[0], 320) == 319, "a share stays one through a snapshot");
    }
    memset(&held.gun[0], 0, sizeof held.gun[0]);
    arcade_dip_set(0, 2);
    arcade_restart();
    check(!arcade_frame_index() && arcade_dip_bits(0) == 2 && !memory[0], "a restart keeps the switches");
    /* Player 2's Button 3 keeps its place (port 1, bit 0). */
    memset(&held, 0, sizeof held);
    held.pad[1] = 1 << ARCADE_B3; arcade_frame(&held); arcade_frame(&held); check(last.port[1] & 1, "a press puts the lever up, held or not");
    held.pad[1] = 0; arcade_frame(&held); check(last.port[1] & 1, "it stays there");
    arcade_state_save(block);
    const uint64_t up_there = arcade_digest();
    held.pad[1] = 1 << ARCADE_B3; arcade_frame(&held); check(!(last.port[1] & 1), "the next press brings it down");
    held.pad[1] = 0;
    check(arcade_state_load(block, arcade_state_bytes()) && arcade_digest() == up_there, "its place is in a state and in the digest");
    arcade_frame(&held); check(last.port[1] & 1, "and comes back with it");
    held.pad[1] = 1 << ARCADE_B3; arcade_restart(); arcade_frame(&held); held.pad[1] = 0; check(last.port[1] & 1, "a restart puts it down: this press puts it up");
    check(!arcade_stopped(), "a board that goes on"); reason = "an opcode it does not have"; check(arcade_stopped() == reason, "a board that stopped says why");
    /* F12, a match, a conversion's run. */
    observing = 1; arcade_hints_begin(false); check(!observing, "a play without F12 observes nothing");
    arcade_hints_keep(); check(!notes, "and notes nothing");
    recording = 1; arcade_hints_frame(); check(observing, "F12 on: the board observes from the next frame");
    arcade_hints_side_effects(false); arcade_hints_frame(); check(!observing, "a match teaches nothing");
    arcade_hints_side_effects(true); check(observing, "and the play goes on after it");
    arcade_hints_keep(); check(notes == 1 && noted_address == 0x1234 && noted_auxiliary == (1u << 24 | 2), "the board's row, with its processor and region; an unknown processor is left out");
    recording = 0; arcade_hints_frame(); check(!observing, "F12 off");
    arcade_hints_begin(true); check(observing, "a conversion's run observes without it");
    table.each_observed = NULL; recording = 1; arcade_hints_begin(false); check(!observing, "a board that gives no rows keeps none"); arcade_hints_keep(); check(notes == 1, "and is not asked");
    arcade_stop();
    printf(failures ? "FAIL %d\n" : "PASS\n", failures);
    return failures ? 1 : 0;
}
#endif
