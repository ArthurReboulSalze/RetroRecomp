/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles
 * What the boards of the System 16A, 16B and 18 share: the 68000 and its encrypted views, the work, tile, text, sprite and palette RAMs, the i8751's pace, the frame,
 * the counters and the state. Adapted to C from MAME's src/mame/sega/segas16a.cpp, segas16b.cpp and segas18.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091; see
 * sys16_machine.h.
 *
 * A board includes this file after it has defined BOARD_STATE_BYTES, and then supplies the functions declared under « what a board supplies ». */
#include "sys16_machine.h"
#include "m68000_board_sched.h"
#include "m68000_board_observe.h"
#include "z80_board_cpu.h"
#include "mcs51.h"
#include "sega_315_5195.h"
#include "sega16_video.h"
#include <stdlib.h>
#include <string.h>

RR_BOARD_CPU_ENCRYPTED(0)
RR_BOARD_Z80_OPCODES(0)
#define Z (&rr_bz0_ops)

/* What answers at an address. The first two are the mapper's own numbers (sega_315_5195.h); a board without a mapper uses NOTHING and these. */
enum { ROM = SEGA_5195_FIRST_KIND, WORK, SPRITE, TILE, TEXT, PALETTE, FIRST_DEVICE };
enum { REGION_ROM = 1, REGION_WORK = 2, REGION_IMAGE = 3 };     /* the code regions of the 68000 (retrorecomp/sys16_board.py) */
#define OBSERVED_ROWS 65536u
#define WORK_LIMIT 0x40000u

static sys16_config config;
static sys16_inputs inputs;
static RrBoardSched sched;
static sega16_video video;
static mcs51 mcu;                                       /* the i8751, when the set has one */
static uint8_t work[WORK_LIMIT], sound_ram[0x2000];     /* the 68000's work RAM as the CPU sees it: big-endian */
static uint16_t tile_ram[0x8000], text_ram[0x800], sprite_ram[0x400], palette_ram[0x800];
static uint8_t irq_held;                                /* one bit a level: requested until accepted */
static uint8_t state, interrupt_state;                  /* FD1094: the image the program chose, and whether an interrupt is being served */
static int drawn;                                       /* the next line to draw; 224 after the vertical blank */
static uint64_t line_count;                             /* lines since power-on, which starts with line 224 as in MAME */
static int16_t samples[SYS16_MAX_SAMPLES * SYS16_CHANNELS];
static unsigned sample_count;                           /* frames of SYS16_CHANNELS samples */
static uint32_t frame[SYS16_HEIGHT * SYS16_WIDTH];
static sys16_counters counters;
static int bus_recursion, observing = 1;
static int irq_stays;                                   /* the interrupt levels are the i8751's lines: the 68000 clears none */
static RrObserved seen;
static RrObservedRow seen_rows[OBSERVED_ROWS];

/* MAME's 68000 starts its first instruction 34 clocks after power-on, the scheduler's 40 clocks after the reset line is released. The line is released at
 * clock 4 and everything else of the board starts at clock 10: a whole turn of the E clock, which the autovectors wait for, so its phase is MAME's. */
#define START 10u
#define RELEASE 4u

/* --- what a board supplies ------------------------------------------------------------------------------------------------------- */
static uint64_t line_clock(uint64_t line);              /* the 68000 clock of the start of a line */
static int beam(uint64_t clock);                        /* the line at a clock, 0 to 261 */
static uint8_t read_kind(uint32_t address, uint32_t *offset);   /* 24 bits; ROM to PALETTE, or a number of the board's own */
static uint8_t write_kind(uint32_t address, uint32_t *offset);
static uint16_t device_read(uint8_t kind, uint32_t offset, uint32_t address);
static void device_write(uint8_t kind, uint32_t offset, uint32_t address, uint16_t data, uint16_t mask);
static void sound_to(uint64_t clock);                   /* the sound side up to a 68000 clock */
static void run_to(uint64_t clock);                     /* the 68000, and the i8751 in its place */
static void vblank(int line_224);                       /* 1: the vertical blank starts, its interrupt asked for; 0: line 0 */
static int board_init(void);                            /* after the configuration: the map, the chips; 0 refused */
#ifdef EVERY_LINE
static void line_starts(unsigned line);                 /* 0 to 261, at its clock */
static uint32_t extra_color(unsigned number);           /* the colours after the palette RAM's and their shades */
#endif
static void board_power_on(void);                       /* the RAMs are cleared, nothing runs yet */
static void board_reset(void);
static void board_state_get(uint8_t *block);
static int board_state_check(const uint8_t *block);     /* 0: refused. Changes nothing. */
static void board_state_set(const uint8_t *block);      /* a block that was checked */

/* --- pictures -------------------------------------------------------------------------------------------------------------------- */
static void draw_to(int line)                           /* MAME's update_partial: the lines not drawn yet, this one included */
{
    if (line < drawn) return;
    if (drawn < SYS16_HEIGHT) sega16_draw(&video, drawn, line);
    drawn = line + 1;
}
static void draw_now(void) { draw_to(beam(rr_sched_now(&sched))); }

static void update_level(void)
{
    unsigned level = 0;
    for (unsigned n = 1; n < 8; ++n) if (irq_held >> n & 1) level = n;
    rr_sched_set_level(&sched, 0, level);
}

/* --- the 68000's bus ---------------------------------------------------------------------------------------------------------- */
static uint16_t word_at(const uint8_t *bytes) { return (uint16_t)(bytes[0] << 8 | bytes[1]); }

/* What nothing answers on a board with the mapper: the word the CPU has fetched ahead, as the ROM holds it (an encrypted one stays encrypted). */
__attribute__((unused)) static uint16_t open_bus(void)
{
    if (bus_recursion) return 0xffff;
    ++counters.open_bus_reads;
    bus_recursion = 1;
    const uint16_t word = rr_bd0_bus_read16(rr_bd0_ops.reg(19) & 0xfffffe);
    bus_recursion = 0;
    return word;
}

uint16_t rr_bd0_bus_read16(uint32_t address)
{
    uint32_t at;
    address &= 0xfffffe;
    const uint8_t kind = read_kind(address, &at);
    switch (kind) {
    case ROM: return word_at(config.program + at);
    case WORK: return word_at(work + at);
    case SPRITE: return sprite_ram[at >> 1];
    case TILE: return tile_ram[at >> 1];
    case TEXT: return text_ram[at >> 1];
    case PALETTE: return palette_ram[at >> 1];
    default: return device_read(kind, at, address);
    }
}
uint8_t rr_bd0_bus_read8(uint32_t address)
{
    uint32_t at;
    address &= 0xffffff;
    const uint8_t kind = read_kind(address, &at);
    if (kind == ROM) return config.program[at];
    if (kind == WORK) return work[at];
    if (kind == SEGA_5195_MAPPER && !(address & 1)) return 0xff;         /* the mapper is on the low byte only: the high one has no effect */
    return (uint8_t)(rr_bd0_bus_read16(address) >> (address & 1 ? 0 : 8));
}

/* A write of the two bytes `mask` names. */
static void write_masked(uint32_t address, uint16_t data, uint16_t mask)
{
    uint32_t at;
    uint16_t *ram;
    const uint8_t kind = write_kind(address, &at);
    switch (kind) {
    case WORK:
        if (mask & 0xff00) work[at & ~1u] = (uint8_t)(data >> 8);
        if (mask & 0x00ff) work[at | 1u] = (uint8_t)data;
        return;
    case SPRITE: ram = &sprite_ram[at >> 1]; break;
    case TILE: ram = &tile_ram[at >> 1]; break;
    case TEXT:
        if (at >= 0xe80) draw_now();
        ram = &text_ram[at >> 1];
        break;
    case PALETTE: ram = &palette_ram[at >> 1]; break;
    case ROM: return;
    default: device_write(kind, at, address, data, mask); return;
    }
    *ram = (uint16_t)((*ram & ~mask) | (data & mask));
}
void rr_bd0_bus_write16(uint32_t address, uint16_t value) { write_masked(address & 0xfffffe, value, 0xffff); }
void rr_bd0_bus_write8(uint32_t address, uint8_t value)
{
    /* The 68000 drives a byte on both halves of its bus. */
    write_masked(address & 0xffffff, (uint16_t)(value << 8 | value), address & 1 ? 0x00ff : 0xff00);
}

/* --- the encrypted processors ---------------------------------------------------------------------------------------------------- */
/* The image the 68000 executes now; a plain processor executes the ROM. */
static unsigned image(void) { return interrupt_state ? 1 : state; }
static const uint8_t *executed(void) { return config.images ? config.opcodes + (size_t)image() * config.program_bytes : config.program; }
uint16_t rr_bd0_fetch16(uint32_t address)
{
    uint32_t at;
    if (config.images && read_kind(address & 0xfffffe, &at) == ROM) return word_at(executed() + at);
    return rr_bd0_bus_read16(address);
}
uint16_t rr_bd0_fetch_relative16(uint32_t address) { return rr_bd0_fetch16(address); }
uint8_t rr_bd0_fetch_relative8(uint32_t address)
{
    uint32_t at;
    if (config.images && read_kind(address & 0xffffff, &at) == ROM) return executed()[at];
    return rr_bd0_bus_read8(address);
}
/* MAME's fd1094.cpp: CMPI.L #xxyyFFFF,D0 is the command. xx 0: state yy; 1: the same, and out of the interrupt state; 2: in; 3: out. */
void rr_bd0_state_compare(unsigned value, unsigned reg)
{
    if (config.images < 2 || reg || (value & 0xffff) != 0xffff) return;
    const unsigned command = value >> 24, asked = value >> 16 & 0xff;
    if (command == 2 || command == 3) { interrupt_state = command == 2; return; }
    if (command > 3) return;
    for (unsigned n = 0; n < config.images; ++n)
        if (config.states[2 * n] && config.states[2 * n + 1] == asked) { state = (uint8_t)n; if (command) interrupt_state = 0; return; }
    ++counters.unknown_states;
}
void rr_bd0_state_rte(void) { interrupt_state = 0; }
void rr_bd0_state_reset(void) { state = interrupt_state = 0; }

int rr_bd0_code_location(uint32_t address, RrBoardCode *code)
{
    uint32_t at, next;
    address &= 0xfffffe;
    const uint8_t kind = read_kind(address, &at);
    if (kind != ROM && kind != WORK) return 0;
    const uint32_t page = 1u << SEGA_5195_PAGE_BITS, left = page - (address & (page - 1));
    code->available = left;
    if (left < 16 && read_kind(address + left, &next) == kind && next == at + left) code->available += page;
    code->offset = at;
    if (kind == WORK) { code->region = REGION_WORK; code->bytes = work + at; return 1; }
    /* The first four words of an image were read as the reset vectors, by another rule than instructions. */
    if (config.images > 1 && at < 8) return 0;
    code->region = config.images && image() ? REGION_IMAGE + image() - 1 : REGION_ROM;
    code->bytes = executed() + at;
    return 1;
}
int rr_bd0_live_word(uint32_t address, uint16_t *word)
{
    uint32_t at;
    const uint8_t kind = read_kind(address & 0xfffffe, &at);
    switch (kind) {
    case ROM: *word = word_at(executed() + at); return 1;
    case WORK: *word = word_at(work + at); return 1;
    case SPRITE: *word = sprite_ram[at >> 1]; return 1;
    case TILE: *word = tile_ram[at >> 1]; return 1;
    case TEXT: *word = text_ram[at >> 1]; return 1;
    case PALETTE: *word = palette_ram[at >> 1]; return 1;
    default: return 0;
    }
}
int rr_bd0_int_ack(int level)
{
    if (!irq_stays) { irq_held &= (uint8_t)~(1u << level); update_level(); }
    interrupt_state = config.images > 1;
    rr_sched_autovector_wait(&sched, 0);
    return RR_BOARD_AUTOVECTOR;
}
void rr_bd0_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen, pc, rr_bd0_code_location, rr_bd0_live_word); }
void rr_bd0_reset_instruction(void) {}                  /* nothing is wired to the pin in MAME's board */

/* --- the i8751 --------------------------------------------------------------------------------------------------------------------- */
/* At 8 MHz one of its machine cycles is 15 clocks of the 68000. It is only run between two runs of the 68000. */
static uint64_t mcu_clock(void) { return START + mcu.cycles * 15; }

/* --- the machine --------------------------------------------------------------------------------------------------------------- */
int sys16_init(const sys16_config *given)
{
    config = *given;
    if (!config.program || !config.program_bytes || config.program_bytes & 0xfff || !config.sound || !config.sound_bytes || !config.tiles || !config.sprites ||
        (config.work_bytes != 0x4000 && config.work_bytes != WORK_LIMIT)) return 0;
    if ((config.images && !config.opcodes) || (config.images > 1 && !config.states) || (config.sound_opcodes && config.sound_bytes < 0x8000)) return 0;
    video.tiles = config.tiles; video.tile_bytes = config.tile_bytes;
    video.sprites = config.sprites; video.sprite_bytes = config.sprite_bytes;
    video.tile_ram = tile_ram; video.text_ram = text_ram; video.sprite_ram = sprite_ram; video.sprite_words = 0x400;
    video.alternate = config.alternate_tiles; video.banks = 2; video.sprite_colors = 0x400;
    if (!board_init()) return 0;
    sys16_power_on();
    return 1;
}

void sys16_power_on(void)
{
    const RrBoardCpuOps *const cpus[1] = {&rr_bd0_ops};
    rr_observed_init(&seen, seen_rows, OBSERVED_ROWS);
    rr_sched_init(&sched, cpus, 1, NULL);
    rr_sched_run_until(&sched, RELEASE);
    Z->init();
    line_count = 0;
    memset(work, 0, sizeof work); memset(sound_ram, 0, sizeof sound_ram);
    memset(tile_ram, 0, sizeof tile_ram); memset(text_ram, 0, sizeof text_ram);
    memset(sprite_ram, 0, sizeof sprite_ram); memset(palette_ram, 0, sizeof palette_ram);
    memset(&counters, 0, sizeof counters);
    sega16_video_init(&video);
    drawn = SYS16_HEIGHT;
    board_power_on();
    sys16_reset();
}
void sys16_reset(void)
{
    irq_held = 0;
    update_level();
    board_reset();
}

void sys16_run_frame(const sys16_inputs *given)
{
    inputs = *given;
    sample_count = 0;
    for (;;) {
        /* The next line of interest: 0 (nothing drawn), 224 (the vertical blank), 261 (the scrolls are taken). */
        const unsigned line = (unsigned)((line_count + SYS16_HEIGHT) % 262);
#ifdef EVERY_LINE
        const unsigned next = line + 1;
#else
        const unsigned next = line < 224 ? 224 : line < 261 ? 261 : 262;
#endif
        line_count += next - line;
        const uint64_t clock = line_clock(line_count);
        run_to(clock);
        if (next == 262) { drawn = 0; vblank(0); }
        else if (next == 261) sega16_latch(&video);
#ifdef EVERY_LINE
        line_starts(next % 262);
        if (next == 224) {
#else
        else if (next == 224) {
#endif
            draw_to(SYS16_HEIGHT - 1);
            sound_to(clock);
            vblank(1);
            break;
        }
    }
    sys16_color(&video.pixels[0][0], frame);
    ++counters.frames;
}
void sys16_color(const uint16_t *numbers, uint32_t *pixels)
{
    static uint32_t colors[2 * SEGA16_COLORS];
    sega16_palette(palette_ram, SEGA16_COLORS, colors);
    for (unsigned n = 0; n < SYS16_HEIGHT * SYS16_WIDTH; ++n) {
        pixels[n] = numbers[n] < 2 * SEGA16_COLORS ? colors[numbers[n]] : 0;                        /* ffff: the display is off */
#ifdef EVERY_LINE
        if (numbers[n] >= 2 * SEGA16_COLORS && numbers[n] != 0xffff) pixels[n] = extra_color(numbers[n] - 2 * SEGA16_COLORS);
#endif
    }
}
const uint16_t *sys16_numbers(void) { return &video.pixels[0][0]; }

const uint32_t *sys16_frame(void) { return frame; }
const int16_t *sys16_samples(unsigned *count) { *count = sample_count; return samples; }
const uint8_t *sys16_work_ram(uint32_t *bytes) { *bytes = config.work_bytes; return work; }
void sys16_set_work_ram(const uint8_t *bytes) { memcpy(work, bytes, config.work_bytes); }
void sys16_observe(int on) { observing = on; *Z->observe = on; }
void sys16_force_reference(int on) { *rr_bd0_ops.force_reference = on; *Z->force_reference = on; }
uint32_t sys16_video_crc(uint32_t (*crc)(uint32_t value, const void *data, size_t bytes))
{
    return crc(crc(crc(crc(0, tile_ram, sizeof tile_ram), text_ram, sizeof text_ram), sprite_ram, sizeof sprite_ram), palette_ram, sizeof palette_ram);
}
void sys16_write_observed(FILE *file)
{
    fputs("{\"m68k\":", file); rr_observed_write(&seen, file);
    fputs(",\"z80\":{", file); Z->report_seen(file); fputs("}}\n", file);
}
void sys16_get_counters(sys16_counters *out)
{
    *out = counters;
    out->native_68k = *rr_bd0_ops.native_instructions; out->interpreted_68k = *rr_bd0_ops.interpreted_instructions;
    out->native_z80 = *Z->native_instructions; out->interpreted_z80 = *Z->interpreted_instructions;
    out->pc = rr_bd0_ops.reg(19); out->z80_pc = Z->reg(7);
    out->mcu_pc = mcu.pc;
}

/* --- state --------------------------------------------------------------------------------------------------------------------- */
#define STATE_MAGIC "RS16M004"
#define STATE_HEAD 48u
static size_t ram_bytes(void) { return config.work_bytes + sizeof sound_ram + sizeof tile_ram + sizeof text_ram + sizeof sprite_ram + sizeof palette_ram; }
static size_t fixed_bytes(void)
{
    return STATE_HEAD + ram_bytes() + SEGA16_VIDEO_STATE_BYTES + MCS51_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES;
}
size_t sys16_state_bytes(void) { return fixed_bytes() + rr_sched_state_bytes(&sched) + BOARD_STATE_BYTES; }
/* The board's part comes last, its analogue filters at its end. */
sys16_state_parts sys16_state_layout(void) { return (sys16_state_parts){STATE_HEAD, ram_bytes(), sys16_state_bytes() - BOARD_FILTER_BYTES, BOARD_FILTER_BYTES}; }

static uint8_t *put(uint8_t *at, uint64_t value, unsigned bytes) { for (unsigned n = 0; n < bytes; ++n) *at++ = (uint8_t)(value >> (8 * n)); return at; }
static uint64_t take(const uint8_t **at, unsigned bytes) { uint64_t value = 0; for (unsigned n = 0; n < bytes; ++n) value |= (uint64_t)*(*at)++ << (8 * n); return value; }
static uint8_t *put_words(uint8_t *at, const uint16_t *words, size_t count) { for (size_t n = 0; n < count; ++n) at = put(at, words[n], 2); return at; }
static void take_words(const uint8_t **at, uint16_t *words, size_t count) { for (size_t n = 0; n < count; ++n) words[n] = (uint16_t)take(at, 2); }

void sys16_state_save(uint8_t *block)
{
    memset(block, 0, STATE_HEAD);
    memcpy(block, STATE_MAGIC, 8);
    uint8_t *p = put(put(put(put(block + 8, sys16_state_bytes(), 8), SYS16_MODEL, 4), line_count, 8), (uint32_t)drawn, 4);
    *p++ = irq_held; *p++ = state; *p++ = interrupt_state;
    p = block + STATE_HEAD;
    memcpy(p, work, config.work_bytes); p += config.work_bytes;
    memcpy(p, sound_ram, sizeof sound_ram); p += sizeof sound_ram;
    p = put_words(p, tile_ram, 0x8000); p = put_words(p, text_ram, 0x800); p = put_words(p, sprite_ram, 0x400); p = put_words(p, palette_ram, 0x800);
    sega16_video_state_get(&video, p); p += SEGA16_VIDEO_STATE_BYTES;
    mcs51_state_get(&mcu, p); p += MCS51_STATE_BYTES;
    Z->state_get(p); p += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&sched, p);
    board_state_get(p + rr_sched_state_bytes(&sched));
}

/* The parts that can refuse are checked before anything is written; a refusal after the processors is put back. */
int sys16_state_load(const uint8_t *block, size_t size)
{
    const uint8_t *p = block + 8;
    if (size != sys16_state_bytes() || memcmp(block, STATE_MAGIC, 8) || take(&p, 8) != size || take(&p, 4) != SYS16_MODEL) return 0;
    const uint64_t lines = take(&p, 8);
    const uint32_t next_line = (uint32_t)take(&p, 4);
    const uint8_t held = *p++, chosen = *p++, interrupts = *p++;
    if (next_line > 262 || chosen >= (config.images ? config.images : 1) || interrupts > (config.images > 1)) return 0;
    const uint8_t *video_block = block + STATE_HEAD + ram_bytes(), *mcu_block = video_block + SEGA16_VIDEO_STATE_BYTES, *z80_block = mcu_block + MCS51_STATE_BYTES;
    const uint8_t *sched_block = z80_block + RR_BOARD_Z80_STATE_BYTES, *board_block = sched_block + rr_sched_state_bytes(&sched);
    uint8_t old_z80[RR_BOARD_Z80_STATE_BYTES], old_video[SEGA16_VIDEO_STATE_BYTES];
    mcs51 controller = mcu;
    Z->state_get(old_z80); sega16_video_state_get(&video, old_video);
    if (!board_state_check(board_block) || !mcs51_state_set(&controller, mcu_block) || !Z->state_set(z80_block)) return 0;
    if (!sega16_video_state_set(&video, video_block) || !rr_sched_state_load(&sched, sched_block, rr_sched_state_bytes(&sched))) {
        Z->state_set(old_z80); sega16_video_state_set(&video, old_video);
        return 0;
    }
    mcu = controller;
    line_count = lines; drawn = (int)next_line; irq_held = held; state = chosen; interrupt_state = interrupts;
    p = block + STATE_HEAD;
    memcpy(work, p, config.work_bytes); p += config.work_bytes;
    memcpy(sound_ram, p, sizeof sound_ram); p += sizeof sound_ram;
    take_words(&p, tile_ram, 0x8000); take_words(&p, text_ram, 0x800); take_words(&p, sprite_ram, 0x400); take_words(&p, palette_ram, 0x800);
    board_state_set(board_block);
    return 1;
}

