/* Mitchell's Kabuki board; see mitchell_board.h for provenance. */
#include "mitchell_board.h"
#include "cps1_eeprom.h"
#include "cps1_oki.h"
#include "ym_opll/ym_opll.h"
#include "z80_board_cpu.h"
#include <stdlib.h>
#include <string.h>

RR_BOARD_Z80_OPCODES(0)

/* The board's time is the Z80's clock: 16 MHz / 2. A frame is 256 lines of 1562500 / 2871 clocks (57.42 frames a second); it is counted from line 248, the first
 * of the vertical blank, where the picture is drawn. */
enum {
    LINES = 256, FIRST_LINE = 248, INTERRUPT_LINE = 240,
    LINE_NUMERATOR = 1562500, LINE_DENOMINATOR = 2871,
    BLANK_CLOCKS = 2500 * 8,                            /* 2.5 ms: MAME's own « not accurate » */
    CLOCKS_PER_MICROSECOND = 8,
    YM_CLOCKS = 2 * YM_OPLL_CLOCKS_PER_SAMPLE,          /* 4 MHz / 72 */
    OKI_CLOCKS = 8 * 132,                               /* 1 MHz / 132 */
    PORT_DELAY = 7,                                     /* from the start of IN A,(n) or OUT (n),A to its port access */
    AUDIO_CAPACITY = 2048,
    OKI_BANK = 0x40000,
    MENU_LEFT = 0xff, MENU_PATIENCE = 128, MENU_HOLD = 8    /* frames: down as long as up, and no longer than two seconds in all */
};

static struct {
    mitchell_config config;
    mitchell_regions rom;
    ym_opll *ym;
    /* state */
    uint8_t work[MITCHELL_WORK_BYTES], codes[0x1000], objects[0x1000], colors[0x800], palette[0x1000];
    uint8_t port[MITCHELL_PORTS];
    uint64_t frame;                                     /* since the reset */
    uint64_t ym_made, oki_made;
    int32_t oki_level, oki_previous;
    uint8_t bank, control, objects_mapped, eeprom_lines;      /* control: the last byte of port 0 */
    uint8_t dial_selected, dial[2], dial_forward[2];
    uint8_t menu;                                       /* the operator's menu: 0 not seen since the reset, the frames it has been up, MENU_LEFT */
    cps1_eeprom eeprom;
    cps1_oki oki;
    /* not state */
    uint8_t menu_pressed;                               /* during a frame: its button is down */
    int64_t menu_down, menu_up;
    size_t ym_bytes;
    uint8_t *undo;                                      /* one state, for a load that is refused half way and for the hashes */
    uint16_t pens[MITCHELL_WIDTH * MITCHELL_HEIGHT];
    uint32_t rgb[MITCHELL_WIDTH * MITCHELL_HEIGHT];
    int16_t audio[AUDIO_CAPACITY];
    size_t audio_count;
} M;

/* ------------------------------------------------------------------ description */

static const char *const port_names[MITCHELL_PORTS] = {"SYS0", "IN0", "IN1", "IN2", "DIAL1", "DIAL2"};

int mitchell_port(const char *name)
{
    for (int n = 0; n < MITCHELL_PORTS; n++) if (!strcmp(name, port_names[n])) return n;
    return -1;
}

int mitchell_config_parse(mitchell_config *config, const char *text, char *error, size_t error_size)
{
    memset(config, 0, sizeof *config);
    if (strncmp(text, "mitchell-board 1\n", 17)) { snprintf(error, error_size, "not a Mitchell board description"); return 0; }
    for (const char *line = text + 17; *line; ) {
        char key[16], value[32];
        int port = -1, number = 0;
        if (sscanf(line, "%15s %31s %i", key, value, &number) < 2) { snprintf(error, error_size, "bad line: %.40s", line); return 0; }
        if (!strcmp(key, "set")) snprintf(config->set, sizeof config->set, "%s", value);
        else if (!strcmp(key, "battery")) config->battery = value[0] == '1';
        else if (!strcmp(key, "dials")) config->dials = value[0] == '1';
        else if (!strcmp(key, "menu")) config->menu = (uint32_t)strtoul(value, NULL, 10);
        else if (!strcmp(key, "leave_menu") && (port = mitchell_port(value)) >= 0) { config->menu_port = port; config->menu_mask = (uint8_t)number; }
        else if (!strcmp(key, "input") && (port = mitchell_port(value)) >= 0) config->port_default[port] = (uint8_t)number;
        else { snprintf(error, error_size, "unknown line: %.40s", line); return 0; }
        line = strchr(line, '\n');
        if (!line) break;
        line++;
    }
    return 1;
}

/* ------------------------------------------------------------------ time and sound */

static uint64_t line_clock(uint64_t lines) { return lines * LINE_NUMERATOR / LINE_DENOMINATOR; }
static uint64_t access_time(void) { return rr_bz0_ops.now() + PORT_DELAY; }

static void push_sample(uint64_t clock)
{
    int32_t melody, rhythm;
    ym_opll_generate(M.ym, &melody, &rhythm);
    const int32_t since = (int32_t)(clock - M.oki_made * OKI_CLOCKS);                   /* straight lines between two samples of the MSM6295 */
    const int32_t oki = M.oki_previous + (int32_t)((int64_t)(M.oki_level - M.oki_previous) * since / OKI_CLOCKS);
    int32_t mixed = melody + rhythm + oki / 2 * 30 / 100;
    if (mixed > 32767) mixed = 32767;
    if (mixed < -32768) mixed = -32768;
    if (M.audio_count < AUDIO_CAPACITY) M.audio[M.audio_count++] = (int16_t)mixed;
    M.ym_made++;
}

/* Every sample that ends at a clock or before it, in the order of time: the two chips never depend on where a catch-up stopped. */
static void sound_until(uint64_t clock)
{
    for (;;) {
        const uint64_t ym = (M.ym_made + 1) * YM_CLOCKS, oki = (M.oki_made + 1) * OKI_CLOCKS;
        if (oki <= ym) {
            if (oki > clock) return;
            M.oki_previous = M.oki_level;
            M.oki_level = cps1_oki_sample(&M.oki);
            M.oki_made++;
        } else {
            if (ym > clock) return;
            push_sample(ym);
        }
    }
}

static void select_oki_bank(void)
{
    const size_t first = M.control & 0x10 ? OKI_BANK : 0;
    M.oki.rom = M.rom.oki + first; M.oki.rom_size = OKI_BANK;
}

/* ------------------------------------------------------------------ the Z80's two maps */

static uint32_t program_place(uint16_t address) { return address < 0x8000 ? address : 0x10000u + M.bank * 0x4000u + (address & 0x3fffu); }

static uint8_t peek(uint16_t address)
{
    if (address < 0xc000) return M.rom.program[program_place(address)];
    if (address >= 0xe000) return M.work[address & 0x1fff];
    if (address >= 0xd000) return (M.objects_mapped ? M.objects : M.codes)[address & 0xfff];
    if (address >= 0xc800) return M.colors[address & 0x7ff];
    return M.palette[(M.control & 0x20 ? 0x800 : 0) | (address & 0x7ff)];
}
uint8_t rr_bz0_read(uint16_t address) { return peek(address); }

void rr_bz0_write(uint16_t address, uint8_t value)
{
    if (address >= 0xe000) M.work[address & 0x1fff] = value;
    else if (address >= 0xd000) (M.objects_mapped ? M.objects : M.codes)[address & 0xfff] = value;
    else if (address >= 0xc800) M.colors[address & 0x7ff] = value;
    else if (address >= 0xc000) M.palette[(M.control & 0x20 ? 0x800 : 0) | (address & 0x7ff)] = value;
}

/* An instruction fetch sees the decoded program and the work RAM, nothing of the video RAMs. */
static uint8_t fetch(uint16_t address)
{
    return address < 0xc000 ? M.rom.opcodes[program_place(address)] : address >= 0xe000 ? M.work[address & 0x1fff] : 0;
}
uint8_t rr_bz0_fetch(uint16_t address) { return fetch(address); }
int rr_bz0_code_location(uint16_t address, uint32_t *offset)
{
    if (address >= 0xc000) return 0;
    *offset = program_place(address);
    return 1;
}
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte) { *byte = m1 ? fetch(address) : peek(address); return 1; }
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

/* ------------------------------------------------------------------ ports */

/* Block Block: how far a dial went since the counters were last zeroed, or the buttons with its direction. */
static uint8_t dial_read(int player)
{
    if (!M.dial_selected) return (uint8_t)((M.port[MITCHELL_IN1 + player] & 0xf7) | (M.dial_forward[player] ? 8 : 0));
    int delta = (uint8_t)(M.port[MITCHELL_DIAL1 + player] - M.dial[player]);
    const int forward = !(delta & 0x80);
    if (!forward) delta = 0x100 - delta;
    if (delta && forward != M.dial_forward[player]) { M.dial_forward[player] = (uint8_t)forward; delta = 0; }       /* a turn back is told by the direction alone first */
    return (uint8_t)((delta > 0x3f ? 0x3f : delta) << 2);
}

/* A players' port, active low, with the button of the operator's menu when the board holds it. */
static uint8_t buttons(int port) { return (uint8_t)(M.port[port] & ~(M.menu_pressed && port == M.config.menu_port ? M.config.menu_mask : 0)); }

uint8_t rr_bz0_port_in(uint16_t address)
{
    const unsigned port = address & 0xff;
    if (port == 0) return buttons(MITCHELL_IN0);
    if (port <= 2) return M.config.dials ? dial_read((int)port - 1) : buttons(MITCHELL_IN1 + (int)port - 1);
    if (port != 5) return 0;
    const uint64_t now = access_time();
    /* the beam as it is at the access itself, which an instruction begun before a boundary may make after it; the board starts in the blanking, as
     * MAME's does (Pang reads this port 85 clocks after the reset and starts a frame later on another answer). Bit 0 before
     * the first interrupt is not known: MAME gives 0 or 1 there from one run to the next */
    const uint64_t frame = M.frame + (now >= line_clock((M.frame + 1) * LINES)), first = frame * LINES;
    const int blanking = now < line_clock(first) + BLANK_CLOCKS;
    const int second_interrupt = now < line_clock(first + LINES - FIRST_LINE) ? frame != 0 : now >= line_clock(first + LINES - FIRST_LINE + INTERRUPT_LINE);
    return (uint8_t)((M.port[MITCHELL_SYS0] & 0x76) | (blanking ? 0 : 8) | cps1_eeprom_read_port(&M.eeprom, now) << 7 | second_interrupt);
}

/* The select and the clock rise on any value but 0, the data line is bit 0 of its own (mitchell.cpp, eeprom_cs_w, eeprom_clock_w and eeprom_serial_w). */
static void eeprom_line(unsigned bit, int level)
{
    M.eeprom_lines = (uint8_t)((M.eeprom_lines & ~(1u << bit)) | (unsigned)level << bit);
    cps1_eeprom_write_port(&M.eeprom, M.eeprom_lines, access_time());
}

void rr_bz0_port_out(uint16_t address, uint8_t value)
{
    switch (address & 0xff) {
    case 0x00:                                          /* 0x02 the coin counter, 0x04 the half turn, 0x10 the MSM6295's bank, 0x20 the palette's; the others are not known */
        if ((M.control ^ value) & 0x10) sound_until(access_time());
        M.control = value;
        select_oki_bank();
        break;
    case 0x01:
        if (!M.config.dials) break;
        if (value == 0x08) { M.dial[0] = M.port[MITCHELL_DIAL1]; M.dial[1] = M.port[MITCHELL_DIAL2]; }
        else M.dial_selected = value != 0x80;
        break;
    case 0x02: M.bank = value & 15; break;
    case 0x03: sound_until(access_time()); ym_opll_write(M.ym, 1, value); break;
    case 0x04: sound_until(access_time()); ym_opll_write(M.ym, 0, value); break;
    case 0x05: sound_until(access_time()); cps1_oki_write(&M.oki, value); break;
    case 0x07: M.objects_mapped = value != 0; break;
    case 0x08: eeprom_line(7, value != 0); break;
    case 0x10: eeprom_line(6, value != 0); break;
    case 0x18: eeprom_line(0, value & 1); break;
    default: break;                                     /* 6 starts the copy of the sprites (a 86S105): the picture reads them where they are */
    }
}

/* ------------------------------------------------------------------ frame */

static void draw_frame(void)
{
    static uint32_t colors[MITCHELL_PENS];
    const mitchell_picture video = {M.codes, M.colors, M.objects, M.control >> 2 & 1};
    mitchell_draw(&video, M.pens);
    for (int n = 0; n < MITCHELL_PENS; n++) {
        const uint32_t low = M.palette[2 * n], high = M.palette[2 * n + 1];
        colors[n] = (high & 15) * 0x110000u | (low >> 4) * 0x1100u | (low & 15) * 0x11u;
    }
    for (int n = 0; n < MITCHELL_WIDTH * MITCHELL_HEIGHT; n++) M.rgb[n] = colors[M.pens[n]];
}

/* Before a frame: the operator's menu is recognised by what the game shows, whatever the time it took to come up, and left by its own button. */
static void leave_menu(void)
{
    M.menu_pressed = 0;
    if (!M.config.menu || M.menu == MENU_LEFT) return;
    uint32_t hash = 0x811c9dc5u;
    for (size_t n = 0; n < sizeof M.codes; n++) hash = (hash ^ M.codes[n]) * 0x01000193u;
    if (hash == M.config.menu && M.menu < MENU_PATIENCE) {
        M.menu_pressed = !(M.menu++ / MENU_HOLD & 1);
        if (M.menu_down < 0) M.menu_down = (int64_t)M.frame;
    } else if (M.menu) M.menu = MENU_LEFT;
    if (!M.menu_pressed && M.menu_down >= 0 && M.menu_up < 0) M.menu_up = (int64_t)M.frame;
}
void mitchell_menu_frames(int64_t *down, int64_t *up) { *down = M.menu_down; *up = M.menu_up; }

void mitchell_run_frame(void)
{
    const uint64_t first = M.frame * LINES;
    leave_menu();
    M.audio_count = 0;
    rr_bz0_ops.run_until(line_clock(first + LINES - FIRST_LINE));                       /* line 0 */
    rr_bz0_ops.pulse_irq();
    rr_bz0_ops.run_until(line_clock(first + LINES - FIRST_LINE + INTERRUPT_LINE));
    rr_bz0_ops.pulse_irq();
    const uint64_t end = line_clock(first + LINES);
    rr_bz0_ops.run_until(end);
    sound_until(end);
    M.frame++;
    draw_frame();
}

/* ------------------------------------------------------------------ lifetime */

int mitchell_init(const mitchell_config *config, const mitchell_regions *regions)
{
    mitchell_shutdown();
    memset(&M, 0, sizeof M);
    if (regions->program_size != MITCHELL_PROGRAM_BYTES || regions->opcodes_size != MITCHELL_PROGRAM_BYTES || regions->chars_size != MITCHELL_CHARS_BYTES ||
        regions->sprites_size != MITCHELL_SPRITES_BYTES || regions->oki_size != 2 * OKI_BANK || (regions->eeprom_size && regions->eeprom_size != MITCHELL_EEPROM_BYTES)) return 0;
    M.config = *config;
    M.menu_down = M.menu_up = -1;
    M.rom = *regions;
    M.ym = ym_opll_create();
    if (!M.ym) return 0;
    M.ym_bytes = ym_opll_state_bytes(M.ym);
    mitchell_video_init(regions->chars, regions->sprites);
    memset(M.eeprom.data, 0xff, sizeof M.eeprom.data);
    if (regions->eeprom_size) memcpy(M.eeprom.data, regions->eeprom, MITCHELL_EEPROM_BYTES);
    mitchell_reset();
    M.undo = malloc(mitchell_state_bytes());
    return M.undo != NULL;
}

void mitchell_reset(void)
{
    uint8_t kept[MITCHELL_EEPROM_BYTES];
    memcpy(kept, M.eeprom.data, sizeof kept);
    cps1_eeprom_reset(&M.eeprom, CLOCKS_PER_MICROSECOND);
    cps1_eeprom_set_wide(&M.eeprom, 1);
    memcpy(M.eeprom.data, kept, sizeof kept);
    if (!M.config.battery) memset(M.work, 0, sizeof M.work);
    memset(M.codes, 0, sizeof M.codes); memset(M.objects, 0, sizeof M.objects); memset(M.colors, 0, sizeof M.colors);
    /* What a board's palette RAM holds at power-on is not known. These are the colours MAME starts with: Quiz Tonosama no Yabou shows its
     * first menu before it writes any, and nobody would see it on black. */
    for (int n = 0; n < MITCHELL_PENS; n++) {
        M.palette[2 * n] = (uint8_t)((n & 2 ? 0xf0 : 0) | (n & 4 ? 0x0f : 0));
        M.palette[2 * n + 1] = n & 1 ? 0x0f : 0;
    }
    memcpy(M.port, M.config.port_default, sizeof M.port);
    M.frame = M.ym_made = M.oki_made = 0;
    M.oki_level = M.oki_previous = 0;
    M.bank = M.control = M.objects_mapped = M.eeprom_lines = M.dial_selected = M.menu = 0;
    memset(M.dial, 0, sizeof M.dial); memset(M.dial_forward, 0, sizeof M.dial_forward);
    cps1_oki_init(&M.oki, M.rom.oki, OKI_BANK, 1);
    ym_opll_reset(M.ym);
    rr_bz0_ops.init();
    rr_bz0_ops.reset();
}

void mitchell_shutdown(void)
{
    if (M.ym) ym_opll_destroy(M.ym);
    M.ym = NULL;
    free(M.undo);
    M.undo = NULL;
}

void mitchell_set_port(int port, uint8_t value) { if (port >= 0 && port < MITCHELL_PORTS) M.port[port] = value; }
const uint32_t *mitchell_framebuffer(void) { return M.rgb; }
const int16_t *mitchell_audio(size_t *samples) { *samples = M.audio_count; return M.audio; }

void mitchell_eeprom_get(uint8_t *out) { memcpy(out, M.eeprom.data, MITCHELL_EEPROM_BYTES); }
void mitchell_eeprom_put(const uint8_t *in) { memcpy(M.eeprom.data, in, MITCHELL_EEPROM_BYTES); }
void mitchell_work_get(uint8_t *out) { memcpy(out, M.work, MITCHELL_WORK_BYTES); }
void mitchell_work_put(const uint8_t *in) { memcpy(M.work, in, MITCHELL_WORK_BYTES); }

void mitchell_observe(int on) { *rr_bz0_ops.observe = on; }
void mitchell_each_observed(void (*rom)(uint32_t), void (*ram)(uint16_t, const uint8_t[4])) { rr_bz0_ops.each_seen(rom, ram); }
void mitchell_write_observed(FILE *file) { fputs("{\"z80\":{", file); rr_bz0_ops.report_seen(file); fputs("}}\n", file); }
void mitchell_force_reference(int on) { *rr_bz0_ops.force_reference = on; }
void mitchell_get_counters(mitchell_counters *out)
{
    *out = (mitchell_counters){*rr_bz0_ops.native_instructions, *rr_bz0_ops.interpreted_instructions, rr_bz0_ops.reg(7)};
}

/* ------------------------------------------------------------------ state: a fixed order, little-endian, never a raw structure */

typedef struct { uint8_t *at; int loading; } walk;
static void field(walk *w, void *value, unsigned bytes)                        /* of an unsigned integer of 1, 4 or 8 bytes */
{
    uint64_t number = 0;
    if (w->loading) {
        for (unsigned n = 0; n < bytes; n++) number |= (uint64_t)w->at[n] << (8 * n);
        if (bytes == 1) *(uint8_t *)value = (uint8_t)number; else if (bytes == 4) *(uint32_t *)value = (uint32_t)number; else *(uint64_t *)value = number;
    } else {
        number = bytes == 1 ? *(const uint8_t *)value : bytes == 4 ? *(const uint32_t *)value : *(const uint64_t *)value;
        for (unsigned n = 0; n < bytes; n++) w->at[n] = (uint8_t)(number >> (8 * n));
    }
    w->at += bytes;
}
static void block(walk *w, uint8_t *bytes, size_t size)
{
    if (w->loading) memcpy(bytes, w->at, size); else memcpy(w->at, bytes, size);
    w->at += size;
}

#define STATE_MAGIC "RRMITCH1"
enum { HEAD_BYTES = 16, VOICE_BYTES = 1 + 6 * 4, CHIP_BYTES = 3 * 8 + 2 * 4 + 6 + 4 + MITCHELL_PORTS + 4 + 4 * VOICE_BYTES,
       MEMORY_BYTES = MITCHELL_WORK_BYTES + 0x1000 + 0x1000 + 0x800 + 0x1000 };

static void walk_board(walk *w)
{
    field(w, &M.frame, 8); field(w, &M.ym_made, 8); field(w, &M.oki_made, 8);
    field(w, &M.oki_level, 4); field(w, &M.oki_previous, 4);
    field(w, &M.bank, 1); field(w, &M.control, 1); field(w, &M.objects_mapped, 1); field(w, &M.eeprom_lines, 1);
    field(w, &M.dial_selected, 1); field(w, &M.menu, 1);
    block(w, M.dial, 2); block(w, M.dial_forward, 2); block(w, M.port, MITCHELL_PORTS);
    uint32_t command = (uint32_t)M.oki.command;                                /* -1: none */
    field(w, &command, 4);
    M.oki.command = (int)(int32_t)command;
    for (int n = 0; n < 4; n++) {
        cps1_oki_voice *voice = &M.oki.voice[n];
        field(w, &voice->playing, 1); field(w, &voice->base, 4); field(w, &voice->sample, 4); field(w, &voice->count, 4);
        field(w, &voice->signal, 4); field(w, &voice->step, 4); field(w, &voice->volume, 4);
    }
}
static void walk_memories(walk *w)
{
    block(w, M.work, sizeof M.work); block(w, M.codes, sizeof M.codes); block(w, M.objects, sizeof M.objects);
    block(w, M.colors, sizeof M.colors); block(w, M.palette, sizeof M.palette);
}

size_t mitchell_state_bytes(void) { return (size_t)HEAD_BYTES + CHIP_BYTES + CPS1_EEPROM_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES + M.ym_bytes + MEMORY_BYTES; }

void mitchell_state_save(uint8_t *out)
{
    uint64_t size = mitchell_state_bytes();
    memcpy(out, STATE_MAGIC, 8);
    walk w = {out + 8, 0};
    field(&w, &size, 8);
    walk_board(&w);
    cps1_eeprom_state_put(&M.eeprom, w.at); w.at += CPS1_EEPROM_STATE_BYTES;
    rr_bz0_ops.state_get(w.at); w.at += RR_BOARD_Z80_STATE_BYTES;
    ym_opll_state_get(M.ym, w.at); w.at += M.ym_bytes;
    walk_memories(&w);
}

/* What the code of the board and of its chips relies on; every other value is one the game could have written. */
static int plausible(void)
{
    if (M.frame > UINT64_C(1) << 32) return 0;                                  /* two years of play; line_clock() holds ten times that in 64 bits */
    const uint64_t end = line_clock(M.frame * LINES);
    /* An instruction that starts just before the end of the frame writes to a chip just after it (access_time()), and the sample that ends in between is made by then: one more at most. */
    if (M.ym_made - end / YM_CLOCKS > 1 || M.oki_made - end / OKI_CLOCKS > 1) return 0;
    if (M.bank > 15 || M.objects_mapped > 1 || M.eeprom_lines & 0x3e || M.dial_selected > 1 || M.dial_forward[0] > 1 || M.dial_forward[1] > 1 || (M.menu > MENU_PATIENCE && M.menu != MENU_LEFT)) return 0;
    if (M.oki.command < -1 || M.oki.command > 127) return 0;
    if (M.oki_level > 4 * 65536 || M.oki_level < -4 * 65536 || M.oki_previous > 4 * 65536 || M.oki_previous < -4 * 65536) return 0;
    for (int n = 0; n < 4; n++) {
        const cps1_oki_voice *voice = &M.oki.voice[n];
        if (voice->playing > 1 || voice->base >= OKI_BANK || voice->count > 2 * OKI_BANK || voice->sample > voice->count || voice->step < 0 || voice->step > 48 ||
            voice->signal > 2047 || voice->signal < -2048 || voice->volume < 0 || voice->volume > 32) return 0;
    }
    return 1;
}

static int apply(const uint8_t *in)
{
    walk w = {(uint8_t *)in + HEAD_BYTES, 1};                                   /* read only: the walk is loading */
    walk_board(&w);
    if (!plausible() || !cps1_eeprom_state_get(&M.eeprom, w.at, CLOCKS_PER_MICROSECOND)) return 0;
    w.at += CPS1_EEPROM_STATE_BYTES;
    if (!rr_bz0_ops.state_set(w.at)) return 0;
    w.at += RR_BOARD_Z80_STATE_BYTES;
    if (!ym_opll_state_set(M.ym, w.at, M.ym_bytes)) return 0;
    w.at += M.ym_bytes;
    walk_memories(&w);
    select_oki_bank();
    return 1;
}

int mitchell_state_load(const uint8_t *in, size_t size)
{
    if (size != mitchell_state_bytes()) return 0;
    mitchell_state_save(M.undo);
    if (memcmp(in, M.undo, HEAD_BYTES)) return 0;                               /* another board, another size, another version */
    if (!apply(in)) { apply(M.undo); return 0; }
    M.audio_count = 0;
    return 1;
}

/* Everything but the memories, and the memories: together the whole state. */
void mitchell_hashes(uint64_t *machine, uint64_t *memories)
{
    const size_t size = mitchell_state_bytes();
    uint64_t hash[2] = {0xcbf29ce484222325ull, 0xcbf29ce484222325ull};
    mitchell_state_save(M.undo);
    for (size_t n = 0; n < size; n++) {
        uint64_t *h = &hash[n >= size - MEMORY_BYTES];
        *h = (*h ^ M.undo[n]) * 0x100000001b3ull;
    }
    *machine = hash[0]; *memories = hash[1];
}
