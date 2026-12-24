/* Mitchell's Kabuki board on authored data (tools/mitchell_board_selftest.py): never in a game. MIT, Retro-Recomp.
 *
 * Built twice. Alone, the board stands on a processor that runs nothing, written here: the checks move the clock and make the port accesses themselves, so they need a
 * C compiler only. With WITH_Z80 it stands on the real Z80, native steps and interpreter, and runs the authored program of the Python tool; the
 * two paths and a state in the middle must give the same board. The numbers expected follow MAME's mitchell.cpp (licenses/mitchell.md). */
#include "mitchell_board.h"
#include "cps1_eeprom.h"
#include "ym_opll/ym_opll.h"
#include "z80_board_cpu.h"
#include <stdlib.h>
#include <string.h>

RR_BOARD_Z80_OPCODES(0)

static int passed, failed;
static void check(int good, const char *what) { if (good) passed++; else { failed++; printf("FAILED %s\n", what); } }

static uint8_t program[MITCHELL_PROGRAM_BYTES], opcodes[MITCHELL_PROGRAM_BYTES], chars[MITCHELL_CHARS_BYTES], sprites[MITCHELL_SPRITES_BYTES], oki[0x80000];
static const mitchell_regions regions = {.program = program, .program_size = sizeof program, .opcodes = opcodes, .opcodes_size = sizeof opcodes, .chars = chars, .chars_size = sizeof chars,
                                         .sprites = sprites, .sprites_size = sizeof sprites, .oki = oki, .oki_size = sizeof oki};
static mitchell_config config_of(const char *lines)
{
    mitchell_config config;
    char text[256], error[128] = "";
    snprintf(text, sizeof text, "mitchell-board 1\nset authored\n%s", lines);
    check(mitchell_config_parse(&config, text, error, sizeof error), "a description is read");
    return config;
}
static uint8_t *state_now(void)
{
    uint8_t *state = malloc(mitchell_state_bytes());
    if (!state) exit(2);
    mitchell_state_save(state);
    return state;
}
static int same_state(const uint8_t *state) { uint8_t *now = state_now(); const int same = !memcmp(state, now, mitchell_state_bytes()); free(now); return same; }

#ifndef WITH_YM                                 /* the pinned ymfm is not here: a YM2413 that says nothing */
struct ym_opll { uint8_t address; };
static ym_opll silent;
ym_opll *ym_opll_create(void) { return &silent; }
void ym_opll_destroy(ym_opll *chip) { (void)chip; }
void ym_opll_reset(ym_opll *chip) { chip->address = 0; }
void ym_opll_write(ym_opll *chip, unsigned offset, uint8_t data) { if (!offset) chip->address = data; }
void ym_opll_generate(ym_opll *chip, int32_t *melody, int32_t *rhythm) { (void)chip; *melody = *rhythm = 0; }
size_t ym_opll_state_bytes(ym_opll *chip) { (void)chip; return 1; }
void ym_opll_state_get(ym_opll *chip, uint8_t *block) { *block = chip->address; }
int ym_opll_state_set(ym_opll *chip, const uint8_t *block, size_t bytes) { if (bytes != 1) return 0; chip->address = *block; return 1; }
#endif

#ifdef WITH_Z80
/* ------------------------------------------------------------------ the authored program on the real Z80 */

static void play(int frames) { for (int n = 0; n < frames; n++) { mitchell_set_port(MITCHELL_IN1, (uint8_t)~(n / 7)); mitchell_run_frame(); } }

static void whole_board(const char *file)
{
    FILE *in = fopen(file, "rb");
    if (!in || fread(program, 1, sizeof program, in) != sizeof program || fread(opcodes, 1, sizeof opcodes, in) != sizeof opcodes) { fprintf(stderr, "no program\n"); exit(2); }
    fclose(in);
    for (size_t n = 0; n < sizeof chars; n++) chars[n] = (uint8_t)(n * 7 >> 3);
    for (size_t n = 0; n < sizeof oki; n++) oki[n] = (uint8_t)(n * 11 >> 2);
    const uint8_t phrase[6] = {0x00, 0x04, 0x00, 0x00, 0x20, 0x00};             /* the MSM6295's phrase 1: 0x400 to 0x2000 */
    memcpy(oki + 8, phrase, sizeof phrase); memcpy(oki + 0x40008, phrase, sizeof phrase);
    const mitchell_config config = config_of("battery 1\ndials 0\ninput SYS0 255\ninput IN0 255\ninput IN1 255\ninput IN2 255\n");
    mitchell_counters before, after;
    check(mitchell_init(&config, &regions), "the board starts");
    mitchell_get_counters(&before);
    play(30);
    uint8_t *middle = state_now();
    mitchell_run_frame();
    size_t samples;
    const int16_t *sound = mitchell_audio(&samples);
    int loud = 0;
    for (size_t n = 0; n < samples; n++) loud |= sound[n] > 500 || sound[n] < -500;
    check(loud && samples >= 967 && samples <= 968, "a frame of sound: the 55,556th of a second by 57.42");
    const uint32_t *picture = mitchell_framebuffer();
    int drawn = 0;
    for (int n = 0; n < MITCHELL_WIDTH * MITCHELL_HEIGHT; n++) drawn += picture[n] != picture[0];
    check(drawn > 1000, "and a picture");
    play(29);
    mitchell_get_counters(&after);
    check(after.native - before.native > 10000 && after.interpreted == before.interpreted, "every instruction of the program is a native step");
    uint8_t *end = state_now();
    check(mitchell_state_load(middle, mitchell_state_bytes()) && same_state(middle), "a state loads and gives itself back");
    mitchell_run_frame(); play(29);
    check(same_state(end), "and leads to the same end");
    mitchell_reset();                           /* the battery RAM is kept: the program clears what it uses */
    uint8_t kept[MITCHELL_EEPROM_BYTES];
    memset(kept, 0xff, sizeof kept);
    mitchell_eeprom_put(kept);
    static uint8_t blank[MITCHELL_WORK_BYTES];
    mitchell_work_put(blank);
    mitchell_force_reference(1);
    mitchell_get_counters(&before);
    play(30); mitchell_run_frame(); play(29);
    mitchell_get_counters(&after);
    check(after.native == before.native && after.interpreted - before.interpreted > 10000, "the reference is interpreted");
    check(same_state(end), "and gives the same board");
    mitchell_eeprom_get(kept);
    check(kept[2 * 5] == 0x12 && kept[2 * 5 + 1] == 0x34, "the program wrote its EEPROM");
    free(middle); free(end);
    mitchell_shutdown();
}
int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    whole_board(argv[1]);
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return 0;
}
#else
/* ------------------------------------------------------------------ a processor that runs nothing */

static uint64_t clock_now, counted;
static int flag, pulses;
static uint64_t pulse_at[2];
static void cpu_init(void) { clock_now = 0; }
static void cpu_reset(void) {}
static uint64_t cpu_run_until(uint64_t clock) { if (clock_now < clock) clock_now = clock; return clock_now; }
static uint64_t cpu_now(void) { return clock_now; }
static void cpu_pulse_irq(void) { pulse_at[pulses++ & 1] = clock_now; }
static void cpu_state_get(uint8_t *block) { memset(block, 0, RR_BOARD_Z80_STATE_BYTES); for (int n = 0; n < 8; n++) block[n] = (uint8_t)(clock_now >> 8 * n); }
static int cpu_state_set(const uint8_t *block) { clock_now = 0; for (int n = 0; n < 8; n++) clock_now |= (uint64_t)block[n] << 8 * n; return 1; }
static uint16_t cpu_reg(unsigned index) { (void)index; return 0; }
static void cpu_report(FILE *file) { (void)file; }
static void cpu_each(void (*rom)(uint32_t), void (*ram)(uint16_t, const uint8_t[4])) { (void)rom; (void)ram; }
const RrBoardZ80Ops rr_bz0_ops = {.init = cpu_init, .reset = cpu_reset, .run_until = cpu_run_until, .now = cpu_now, .pulse_irq = cpu_pulse_irq, .state_get = cpu_state_get,
                                  .state_set = cpu_state_set, .reg = cpu_reg, .native_instructions = &counted, .interpreted_instructions = &counted, .force_reference = &flag, .observe = &flag,
                                  .report_seen = cpu_report, .each_seen = cpu_each};

static void out(unsigned port, uint8_t value) { rr_bz0_port_out((uint16_t)port, value); clock_now += 20; }
static uint8_t in(unsigned port) { return rr_bz0_port_in((uint16_t)port); }

/* ------------------------------------------------------------------ the EEPROM's three lines */

static void bits(unsigned value, int count, uint8_t raise, uint8_t one, uint8_t zero)
{
    while (count--) { out(0x18, value >> count & 1 ? one : zero); out(0x10, raise); out(0x10, 0); }
}
static unsigned read_word(unsigned address, uint8_t raise, uint8_t one, uint8_t zero)
{
    unsigned word = 0;
    out(0x08, raise); bits(0x180 | address, 9, raise, one, zero);
    for (int n = 0; n < 16; n++) { out(0x10, raise); word = word << 1 | in(5) >> 7; out(0x10, 0); }
    out(0x08, 0);
    return word;
}
static void eeprom(void)
{
    static const uint8_t raises[] = {0x01, 0x80, 0xff, 0x02};
    const mitchell_config config = config_of("battery 0\ndials 0\n");
    char what[80];
    for (unsigned n = 0; n < sizeof raises; n++) {
        const uint8_t raise = raises[n], one = n & 1 ? 0xff : 0x01, zero = n & 1 ? 0xfe : 0x80;             /* the data line is bit 0 whatever the others say */
        const unsigned word = 0x1234 + 0x1111 * n;
        uint8_t kept[MITCHELL_EEPROM_BYTES];
        check(mitchell_init(&config, &regions), "the board starts");
        clock_now += 1000;
        out(0x08, raise); bits(0x130, 9, raise, one, zero); out(0x08, 0);                                       /* writes allowed */
        out(0x08, raise); bits(0x140 | 5, 9, raise, one, zero); bits(word, 16, raise, one, zero); out(0x08, 0);
        out(0x08, raise);
        snprintf(what, sizeof what, "the EEPROM is busy after a write, lines raised with 0x%02x", raise);
        check(!(in(5) & 0x80), what);
        clock_now += 1750 * 8;
        snprintf(what, sizeof what, "and ready 1.75 ms later, lines raised with 0x%02x", raise);
        check((in(5) & 0x80) != 0, what);
        out(0x08, 0);
        mitchell_eeprom_get(kept);
        snprintf(what, sizeof what, "the word is kept, lines raised with 0x%02x", raise);
        check((unsigned)(kept[10] << 8 | kept[11]) == word, what);
        snprintf(what, sizeof what, "and read back, lines raised with 0x%02x", raise);
        check(read_word(5, raise, one, zero) == word, what);
    }
}

/* ------------------------------------------------------------------ maps, ports, time */

static void maps(void)
{
    for (unsigned n = 0; n < sizeof program; n++) { program[n] = (uint8_t)(n >> 14); opcodes[n] = (uint8_t)(0x80 | n >> 14); }
    const mitchell_config config = config_of("battery 1\ndials 0\ninput SYS0 119\ninput IN0 1\ninput IN1 2\ninput IN2 3\n");
    check(mitchell_init(&config, &regions), "the board starts");
    out(0x02, 0xf3);
    check(rr_bz0_read(0x4000) == 1 && rr_bz0_fetch(0x4000) == 0x81, "the fixed ROM, read and fetched");
    check(rr_bz0_read(0x8000) == 4 + 3 && rr_bz0_fetch(0xbfff) == (0x80 | (4 + 3)), "the bank, by the low four bits of port 2");
    rr_bz0_write(0xc000, 0x11); out(0x00, 0x20); rr_bz0_write(0xc000, 0x22);
    check(rr_bz0_read(0xc000) == 0x22, "the second half of the palette"); out(0x00, 0);
    check(rr_bz0_read(0xc000) == 0x11, "and the first");
    rr_bz0_write(0xd123, 0x33); out(0x07, 0x80); rr_bz0_write(0xd123, 0x44);
    check(rr_bz0_read(0xd123) == 0x44, "the sprites, on any value but 0 of port 7"); out(0x07, 0);
    check(rr_bz0_read(0xd123) == 0x33, "and the tiles");
    rr_bz0_write(0xe000, 0x55);
    check(rr_bz0_fetch(0xe000) == 0x55 && rr_bz0_fetch(0xd123) == 0, "code runs in the work RAM, not in the video RAMs");
    check(in(0) == 1 && in(1) == 2 && in(2) == 3, "the players' three ports");
    uint32_t place = 0;
    check(rr_bz0_code_location(0x8001, &place) && place == 0x10000 + 3 * 0x4000 + 1 && !rr_bz0_code_location(0xe000, &place), "the place of an instruction in the ROM");

    mitchell_reset();
    check(rr_bz0_read(0xe000) == 0x55, "a battery keeps the work RAM");
    check(!(in(5) & 8), "the board starts in the vertical blank");
    clock_now = 2500 * 8;
    check((in(5) & 8) != 0, "which lasts 2.5 ms");
    pulses = 0; clock_now = 0;
    mitchell_run_frame();
    check(pulses == 2 && pulse_at[0] == 8u * 1562500 / 2871 && pulse_at[1] == 248u * 1562500 / 2871 && clock_now == 256u * 1562500 / 2871, "two interrupts a frame, at lines 0 and 240");
    check((in(5) & 9) == 1, "the second frame starts in the blank, the last interrupt still told by bit 0");
    clock_now = (uint64_t)(256 + 8) * 1562500 / 2871;
    check(!(in(5) & 1), "which the interrupt of line 0 takes away");
}

static void dials(void)
{
    const mitchell_config config = config_of("battery 0\ndials 1\ninput IN1 255\ninput IN2 255\n");
    check(mitchell_init(&config, &regions), "the board starts");
    check(in(1) == 0xf7, "the buttons of a player, and no direction yet");
    mitchell_set_port(MITCHELL_DIAL1, 0xf0); out(1, 0x08); out(1, 0x01);
    mitchell_set_port(MITCHELL_DIAL1, 0xf5);
    check(in(1) == 0 && in(1) == 5 << 2, "a turn the other way is told by its direction first, then by its steps");
    mitchell_set_port(MITCHELL_DIAL1, 0x0f);
    check(in(1) == 0x1f << 2, "the counter goes round");
    mitchell_set_port(MITCHELL_DIAL1, 0x60);
    check(in(1) == 0x3f << 2, "63 steps at most");
    mitchell_set_port(MITCHELL_DIAL1, 0xec);
    check(in(1) == 0 && in(1) == 4 << 2, "back past the start");
    mitchell_set_port(MITCHELL_DIAL2, 3);
    check(in(2) == 0 && in(2) == 3 << 2, "the second player's own");
    out(1, 0x80);
    check(in(1) == 0xf7 && in(2) == 0xff, "the buttons again, with the two directions");
}

static void drawing(void)
{
    static uint8_t codes[0x1000], colors[0x800], objects[0x1000];
    static uint16_t pens[MITCHELL_WIDTH * MITCHELL_HEIGHT];
    memset(chars, 0xff, sizeof chars); memset(sprites, 0xff, sizeof sprites);
    chars[16 * 5] = 0x77;                                                                               /* tile 5: its first pixel is 12, the others are transparent */
    memset(sprites + 64 * 0x123, 0, 64); memset(sprites + 64 * 0x123 + MITCHELL_SPRITES_BYTES / 2, 0, 64);     /* sprite 0x123: a full square of colour 0 */
    mitchell_video_init(chars, sprites);
    const mitchell_picture video = {codes, colors, objects, 0};
    const int tile = 64 * 2 + 10;                                                                       /* line 2, column 10: x 80 - 64, y 16 - 8 */
    codes[2 * tile] = 5; colors[tile] = 0x43;
    mitchell_draw(&video, pens);
    check(pens[8 * MITCHELL_WIDTH + 16] == (0x43 << 4 | 12) && !pens[8 * MITCHELL_WIDTH + 17], "a tile, its palette and its transparent colour");
    colors[tile] |= 0x80;
    mitchell_draw(&video, pens);
    check(pens[8 * MITCHELL_WIDTH + 23] == (0x43 << 4 | 12) && !pens[8 * MITCHELL_WIDTH + 16], "its mirror");
    objects[0] = 0x23; objects[1] = 0x20 | 9; objects[2] = 16; objects[3] = 80;
    mitchell_draw(&video, pens);
    check(pens[8 * MITCHELL_WIDTH + 16] == 9 << 4 && pens[23 * MITCHELL_WIDTH + 31] == 9 << 4 && !pens[24 * MITCHELL_WIDTH + 31], "a sprite over it");
    const mitchell_picture turned = {codes, colors, objects, 1};
    mitchell_draw(&turned, pens);
    check(pens[231 * MITCHELL_WIDTH + 367] == 9 << 4 && !pens[8 * MITCHELL_WIDTH + 16], "the half turn");
}

static void put(uint8_t *at, uint64_t value) { for (int n = 0; n < 8; n++) at[n] = (uint8_t)(value >> 8 * n); }
static void states(void)
{
    const mitchell_config config = config_of("battery 0\ndials 0\n");
    check(mitchell_init(&config, &regions), "the board starts");
    for (int n = 0; n < 3; n++) mitchell_run_frame();
    const size_t size = mitchell_state_bytes();
    uint8_t *state = state_now(), *other = state_now();
    rr_bz0_write(0xe000, 1); out(0x02, 5); mitchell_run_frame();
    check(!same_state(state) && mitchell_state_load(state, size) && same_state(state), "a state");
    other[0] ^= 1;
    check(!mitchell_state_load(other, size) && !mitchell_state_load(state, size - 1), "another magic, another size"); other[0] ^= 1;
    other[16 + 24 + 8] = 16;
    check(!mitchell_state_load(other, size) && same_state(state), "a bank that does not exist: refused, the board is as it was");
    static const uint64_t frames[] = {UINT64_C(1) << 32, (UINT64_C(1) << 32) + 1, UINT64_C(1) << 40};
    for (int n = 0; n < 3; n++) {
        const uint64_t end = frames[n] * 256 * 1562500 / 2871;                                          /* the last one wraps, as the board's own arithmetic would */
        memcpy(other, state, size);
        put(other + 16, frames[n]); put(other + 24, end / 144); put(other + 32, end / 1056);
        check(mitchell_state_load(other, size) == !n, "a frame number past what the clock holds is refused, the last one below it is not");
    }
    /* A chip written by an instruction that starts in the frame and reaches its port after it: the sample that ends in between is made, and the state is a right one. */
    check(mitchell_state_load(state, size), "back to the third frame");
    uint64_t end = 3 * UINT64_C(256) * 1562500 / 2871;
    for (uint64_t n = 4; end % 144 < 138; n++) { mitchell_run_frame(); end = n * 256 * 1562500 / 2871; }
    clock_now = end - 1;
    out(0x03, 0); clock_now = end;
    uint8_t *late = state_now();
    check(late[24] == (uint8_t)(end / 144 + 1), "a write at the very end of a frame makes the sample it crosses");
    mitchell_run_frame();
    uint8_t *after = state_now();
    check(mitchell_state_load(late, size) && same_state(late), "and that state loads");
    mitchell_run_frame();
    check(same_state(after), "and leads to the same frame");
    put(late + 24, end / 144 + 2);
    check(!mitchell_state_load(late, size), "two samples more are refused");
    put(late + 24, end / 144 - 1);
    check(!mitchell_state_load(late, size) && same_state(after), "and one less");
    free(late); free(after);
    free(state); free(other);
}

/* The operator's menu two games open on: known by the tile numbers, left once after each start by its own button. */
static void menu(void)
{
    uint32_t hash = 0x811c9dc5u;
    char lines[128];
    for (int n = 0; n < 0x1000; n++) hash = (hash ^ (n == 0x123 ? 0x44u : 0u)) * 0x01000193u;
    snprintf(lines, sizeof lines, "battery 0\ndials 0\nmenu %lu\nleave_menu IN2 4\ninput IN1 255\ninput IN2 255\n", (unsigned long)hash);
    const mitchell_config config = config_of(lines);
    check(mitchell_init(&config, &regions), "the board starts");
    int64_t down, up;
    for (int start = 0; start < 2; start++) {
        rr_bz0_write(0xd123, 0);
        int wrong = 0;
        for (int n = 0; n < 5 + start; n++) { mitchell_run_frame(); wrong += in(2) != 0xff; }
        check(!wrong, "nothing is pressed before the menu is up");
        rr_bz0_write(0xd123, 0x44); mitchell_set_port(MITCHELL_IN2, 0xef);
        for (int n = 0; n < 8; n++) { mitchell_run_frame(); wrong += in(2) != 0xeb || in(1) != 0xff; }
        check(!wrong, "its button is down eight frames, the player's own stay");
        uint8_t *state = state_now();
        mitchell_run_frame();
        check(in(2) == 0xef && mitchell_state_load(state, mitchell_state_bytes()), "then up");
        mitchell_run_frame();
        check(in(2) == 0xef, "from a state too");
        free(state);
        rr_bz0_write(0xd123, 0); mitchell_run_frame();
        rr_bz0_write(0xd123, 0x44);
        for (int n = 0; n < 20; n++) { mitchell_run_frame(); wrong += in(2) != 0xef; }
        check(!wrong, "the menu the test switch brings back stays");
        if (!start) { mitchell_menu_frames(&down, &up); check(down == 5 && up == 13, "the two frames of the report"); }
        mitchell_reset();
    }
    rr_bz0_write(0xd123, 0x44);
    int pressed = 0;
    for (int n = 0; n < 400; n++) { mitchell_run_frame(); pressed += in(2) == 0xfb; }
    check(pressed == 64, "a menu that does not go away is left alone after two seconds");
}

int main(void)
{
    eeprom(); maps(); dials(); menu(); drawing(); states();
    mitchell_shutdown();
    printf("{\"passed\": %d, \"failed\": %d}\n", passed, failed);
    return 0;
}
#endif
