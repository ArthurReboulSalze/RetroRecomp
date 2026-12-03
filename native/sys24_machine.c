/* license:BSD-3-Clause
 * copyright-holders:Olivier Galibert
 * The System 24, adapted to C from MAME's src/mame/sega/segas24.cpp (and src/devices/machine/msm6253.cpp, copyright-holders:AJR, upd4701.cpp, copyright-holders:smf) at
 * 61a222977fd29f22ce11fbea3f7c290fd7ced091; see sys24_machine.h. */
#include "sys24_machine.h"
#include "m68000_board_sched.h"
#include "m68000_board_observe.h"
#include "cps1_opm.h"
#include "sega24_video.h"
#include "sega_io_5296.h"
#include "sega_encrypted_68000.h"
#include <string.h>

RR_BOARD_CPU(0)
RR_BOARD_CPU_ENCRYPTED(1)

enum { MAIN, SUB, CPUS };
enum { REGION_ROM = 1, REGION_RAM_MAIN, REGION_RAM_SUB, REGION_BOARD, REGION_IMAGE };          /* the code regions of both 68000 (retrorecomp/sys24_board.py) */
enum { IRQ_YM2151 = 1, IRQ_TIMER, IRQ_VBLANK, IRQ_SPRITE, IRQ_FRC };             /* bits of the enables; the 68000's level is one more */
#define OBSERVED_ROWS 131072u
#define RAM 0x40000u
#define OPM_STATE_LIMIT 8192u
#define SAMPLE_CLOCKS 160u
#define FRC_CLOCKS 1536u
#define NEVER UINT64_MAX

static sys24_config config;
static sys24_inputs inputs;
static RrBoardSched sched;
static uint8_t ram[CPUS][RAM], saved[0x6000];                                    /* as the CPUs see them: big-endian; the disk's first two tracks */
static uint16_t palette_ram[SEGA24_COLORS];
static sega24_video video;
static sega_io_5296 io;
static cps1_opm *opm;
static sega_encrypted_68000 encrypted;                                           /* what the second one executes */
static size_t opm_bytes;
static struct { uint8_t side, mode, status, track, sector, data, place, irq, drq; uint16_t span; uint32_t at; uint8_t index; } fdc;
static struct { uint64_t synced, vsynced, due; uint16_t data, value; uint8_t mode, allow[2], pending[2], ym, vblank, sprite, frc[2]; } irq;        /* times in quarters of a clock */
static uint64_t line_count, samples_made, frc_count, frc_start;
static uint8_t frc_mode, running, opm_held, latch, bank, dac, adc_shift[2], mahjong_line;
static uint16_t dial_last[4], dial_count[4];
static int drawn;                                       /* the next line to draw */
static uint32_t frame[SYS24_HEIGHT * SYS24_WIDTH];
static int16_t samples[2 * SYS24_MAX_SAMPLES];
static unsigned sample_count;
static sys24_counters counters;
static int observing = 1;
static RrObserved seen[CPUS];
static RrObservedRow seen_rows[CPUS][OBSERVED_ROWS];
static const RrBoardCpuOps *const ops[CPUS] = {&rr_bd0_ops, &rr_bd1_ops};

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* As on the X Board: the first instruction starts 40 clocks after the release of the reset line here, 34 in MAME, and the rest of the board one turn of the E clock later.
 * MAME starts with line 384. */
#define START 10u
#define RELEASE 4u
static uint64_t since(uint64_t clock) { return clock < START ? 0 : clock - START; }
static uint64_t now(void) { return since(rr_sched_now(&sched)); }
static int beam(uint64_t time) { return (int)((time / SYS24_LINE_CLOCKS + SYS24_HEIGHT) % SYS24_LINES); }

/* --- the picture ---------------------------------------------------------------------------------------------------------------- */
static void draw_to(int line)                           /* MAME's update_partial: the lines not drawn yet, this one included */
{
    if (line >= SYS24_HEIGHT) line = SYS24_HEIGHT - 1;
    if (line < drawn) return;
    sega24_draw(&video, drawn, line);
    drawn = line + 1;
}

/* --- interrupts ------------------------------------------------------------------------------------------------------------------- */
static void update_levels(void)
{
    for (int cpu = 0; cpu < CPUS; ++cpu) {
        const unsigned allow = irq.allow[cpu];
        unsigned level = 0;
        if (irq.ym && allow & 1u << IRQ_YM2151) level = IRQ_YM2151 + 1;
        if (irq.pending[cpu]) level = IRQ_TIMER + 1;
        if (irq.vblank >> cpu & 1) level = IRQ_VBLANK + 1;
        if (irq.sprite >> cpu & 1) level = IRQ_SPRITE + 1;
        if (irq.frc[cpu]) level = IRQ_FRC + 1;
        rr_sched_set_level(&sched, cpu, level);
    }
}
static void opm_irq(void *context, int asserted) { (void)context; irq.ym = asserted != 0; update_levels(); }

/* The 12-bit timer counts lines (mode 1) or an 8 MHz clock (mode 3), from the last of the two interrupts of the picture. Times are in quarters of a 68000 clock: a line is
 * 1,640 of them, a tick of 8 MHz is 5. */
static int64_t ticks(uint64_t time, unsigned period)
{
    const int64_t past = (int64_t)(time - irq.vsynced);
    return past >= 0 ? past / period : -((-past + (int64_t)period - 1) / period);
}
static unsigned period(void) { return irq.mode == 1 ? 4 * SYS24_LINE_CLOCKS : irq.mode == 3 ? 5 : 0; }
static void timer_sync(uint64_t time)
{
    if (period()) irq.value = (uint16_t)(irq.value + (ticks(time, period()) - ticks(irq.synced, period())));
    irq.synced = time;
}
static void timer_start(unsigned old_mode, uint64_t time)
{
    if (period()) irq.due = time + (uint64_t)(0x1000 - (int)irq.value) * period();
    else if (!irq.mode && old_mode) irq.due = ++irq.value == 0x1000 ? time : NEVER;
    else if (irq.mode == 2) irq.due = NEVER;            /* MAME stops the process there: no game uses it */
}
static void timer_fires(void)
{
    const uint64_t time = irq.due;
    irq.due = NEVER;
    timer_sync(time);
    irq.value = irq.data;
    timer_start(irq.mode, time);
    for (int cpu = 0; cpu < CPUS; ++cpu) irq.pending[cpu] = irq.pending[cpu] || irq.allow[cpu] >> IRQ_TIMER & 1;
    if (irq.mode == 1 || irq.mode == 2) draw_to(beam(time / 4));
    update_levels();
}
static uint16_t irq_read(unsigned reg)
{
    if (reg >= 2) { irq.pending[reg - 2] = 0; update_levels(); }
    timer_sync(4 * now());
    return irq.value & 0xfff;
}
static void irq_write(unsigned reg, uint16_t data, uint16_t mask)
{
    const uint64_t time = 4 * now();
    if (reg == 0) {
        timer_sync(time);
        irq.data = (uint16_t)(((irq.data & ~mask) | (data & mask)) & 0xfff);
        timer_start(irq.mode, time);
    } else if (reg == 1) {
        if (!(mask & 0xff)) return;
        const unsigned old = irq.mode;
        timer_sync(time);
        irq.mode = data & 3;
        timer_start(old, time);
    } else {
        const unsigned cpu = reg - 2, bit = 1u << cpu;
        irq.allow[cpu] = data & 0x3f;
        irq.pending[cpu] = 0;
        /* an interrupt of the picture that lasts still is given, or taken away */
        irq.vblank = (uint8_t)((irq.vblank & ~bit) | (irq.vblank & 4 && data >> IRQ_VBLANK & 1 ? bit : 0));
        irq.sprite = (uint8_t)((irq.sprite & ~bit) | (irq.sprite & 4 && data >> IRQ_SPRITE & 1 ? bit : 0));
        update_levels();
    }
}
static uint8_t given(unsigned number) { return (uint8_t)(4 | (irq.allow[0] >> number & 1) | (irq.allow[1] >> number & 1) << 1); }        /* bit 2: it lasts; 0 and 1: who has it */

/* --- the disk ------------------------------------------------------------------------------------------------------------------------ */
static uint8_t disk_byte(uint32_t at) { return at < 2 * config.track_bytes ? saved[at] : at < config.floppy_bytes ? config.floppy[at] : 0; }
static uint16_t fdc_read(unsigned reg)
{
    if (!config.track_bytes) return 0xffff;
    if (reg == 0) { fdc.irq = 0; return fdc.status; }
    if (reg == 1) return fdc.track;
    if (reg == 2) return fdc.sector;
    const uint8_t value = fdc.data;
    if (fdc.drq) {
        if (--fdc.span) fdc.data = disk_byte(++fdc.at);
        else { fdc.drq = 0; fdc.status = 0; fdc.irq = 1; }
    }
    return value;
}
static void fdc_write(unsigned reg, uint8_t data)
{
    if (!config.track_bytes) return;
    if (reg == 1) { fdc.track = data; return; }
    if (reg == 2) { fdc.sector = data; return; }
    if (reg == 3) {
        if (fdc.drq) {
            if (fdc.at < 2 * config.track_bytes) saved[fdc.at] = data; else ++counters.disk_bytes_dropped;
            ++fdc.at;
            if (!--fdc.span) { fdc.drq = 0; fdc.status = 0; fdc.irq = 1; }
        }
        fdc.data = data;
        return;
    }
    fdc.irq = 0;
    switch (data >> 4) {
    case 0x0: fdc.place = fdc.track = 0; fdc.irq = 1; fdc.status = 4; break;
    case 0x1: fdc.place = fdc.track = fdc.data; fdc.irq = 1; fdc.status = fdc.track ? 0 : 4; break;
    case 0x9: case 0xb:                                 /* a whole track, read or written */
        fdc.side = data >> 3 & 1;
        fdc.mode = data >> 4;
        fdc.at = config.track_bytes * (2u * fdc.place + fdc.side);
        fdc.span = (uint16_t)config.track_bytes;
        fdc.status = 3;
        fdc.drq = 1;
        if (fdc.mode == 9) fdc.data = disk_byte(fdc.at);
        break;
    case 0xd: fdc.mode = 13; fdc.span = 0; fdc.drq = 0; fdc.irq = data & 1; fdc.status = 0; break;
    default: break;
    }
}
static uint16_t fdc_status(void)
{
    if (!config.track_bytes) return 0xffff;
    return (uint16_t)(0x90 | fdc.irq << 1 | fdc.drq | (fdc.place ? 0x40 : 0) | (fdc.index ? 0x20 : 0));
}

/* --- sound ----------------------------------------------------------------------------------------------------------------------- */
static int16_t mix(int32_t fm)                          /* MAME's gains: 0.5 each; the DAC goes from -1 to 1 */
{
    const int32_t value = (fm + ((int32_t)dac - 128) * 256) / 2;
    return (int16_t)(value > 32767 ? 32767 : value < -32768 ? -32768 : value);
}
static void sound_until(uint64_t time)                  /* every YM2151 sample that ends by then */
{
    while ((samples_made + 1) * SAMPLE_CLOCKS <= time) {
        int32_t left, right;
        ++samples_made;
        cps1_opm_generate(opm, &left, &right);
        if (sample_count < SYS24_MAX_SAMPLES) { samples[2 * sample_count] = mix(left); samples[2 * sample_count++ + 1] = mix(right); }
    }
}
static uint64_t opm_clock(uint64_t time) { return time * 2 / 5; }                 /* 4 MHz */

/* --- inputs and outputs -------------------------------------------------------------------------------------------------------------- */
/* The golf club's position, as four lines that change one at a time (MAME's table). */
static unsigned swing(void) { static const uint8_t lines[16] = {0, 1, 3, 2, 6, 4, 12, 8, 9, 0, 0, 0}; return lines[inputs.swing >> 4]; }
static unsigned swing_far(void) { static const uint8_t lines[16] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 3, 2}; return lines[inputs.swing >> 4]; }
static uint8_t port_in(void *context, unsigned port)
{
    (void)context;
    switch (port) {
    case 0:
        if (config.cabinet & SYS24_GOLF) return (uint8_t)((inputs.p1 & 15) | (~swing() << 4 & 0xf0));
        return config.cabinet & SYS24_MAHJONG ? (uint8_t)~(1u << mahjong_line) : inputs.p1;
    case 1: return inputs.p2;
    case 2:
        if (config.cabinet & SYS24_GOLF) return (uint8_t)((~swing_far() & 3) | 0xfc);
        return config.cabinet & SYS24_MAHJONG ? inputs.mahjong[mahjong_line] : inputs.p3;
    case 4: return inputs.service;
    case 5: return inputs.coinage;
    case 6: return inputs.dsw;
    default: return 0xff;
    }
}
static void port_out(void *context, unsigned port, uint8_t data)
{
    (void)context;
    if (port == 3 && config.cabinet & SYS24_MAHJONG && data & 4) mahjong_line = (mahjong_line + 1) & 7;
    else if (port == 7) { sound_until(now()); dac = data; }
}
static void pin_out(void *context, unsigned pin, int level)
{
    (void)context;
    if (pin == 1) {                                     /* the second processor runs */
        if (level && !running) {
            ++counters.releases;
            if (!config.encrypted || config.images) { rr_sched_set_halt(&sched, SUB, 0); rr_sched_pulse_reset(&sched, SUB); }
        }
        else if (!level) rr_sched_set_halt(&sched, SUB, 1);
        running = (uint8_t)level;
    } else if (pin == 2) {                              /* the YM2151's reset */
        sound_until(now());
        if (!level && !opm_held) cps1_opm_reset(opm);
        opm_held = !level;
    }
}
static uint8_t extra_read(uint32_t address)             /* the dials and the pedals, from C00000 */
{
    const unsigned reg = address >> 1 & 15;
    if (config.cabinet & SYS24_HOTROD && reg >= 8) {
        uint8_t *shift = &adc_shift[reg & 1];
        const uint8_t bit = (uint8_t)(*shift & 0x80);
        *shift = (uint8_t)(*shift << 1);
        return bit;                                     /* the open bits read as 0 on this board */
    }
    if (config.cabinet & SYS24_HOTROD || (config.cabinet & SYS24_DIALS && reg < 4)) {
        const unsigned value = dial_count[reg >> 1 & 3] & 0xfff;
        return (uint8_t)(reg & 1 ? value >> 8 : value);
    }
    ++counters.unmapped_reads;
    return 0;
}

/* --- the buses --------------------------------------------------------------------------------------------------------------------- */
static uint16_t word_at(const uint8_t *bytes) { return (uint16_t)(bytes[0] << 8 | bytes[1]); }
static uint16_t masked(uint16_t old, uint16_t data, uint16_t mask) { return (uint16_t)((old & ~mask) | (data & mask)); }
static uint16_t unmapped(void) { ++counters.unmapped_reads; return 0; }
/* What a 68000 sees as memory, or NULL: its program or its RAM from 0, the main one's RAM, the program, the two RAMs again, the ROM board's bank. */
static const uint8_t *memory_at(int cpu, uint32_t address, uint8_t **writable)
{
    uint8_t *found = NULL;
    const uint32_t at = address & (RAM - 1);
    if (address < 0x080000 ? cpu == SUB : address >= 0xf00000 && address < 0xf80000) found = ram[SUB] + at;
    else if ((address >= 0x080000 && address < 0x100000) || address >= 0xf80000) found = ram[MAIN] + at;
    if (writable) *writable = found;
    if (found) return found;
    if (address < 0x200000) return config.program + at;
    if (config.romboard && ((address >= 0xb80000 && address < 0xbc0000) || (address >= 0xc80000 && address < 0xcc0000))) return config.romboard + (size_t)bank * RAM + at;
    return NULL;
}
static uint16_t *words_at(uint32_t address)
{
    if (address >= 0x200000 && address < 0x400000) {
        if (address & 0x080000) return &video.chars[address >> 1 & 0xffff];
        return address & 0x060000 ? NULL : &video.tiles[address >> 1 & 0x7fff];
    }
    if (address >= 0x400000 && address < 0x600000) return address & 0x4000 ? &video.mixer[address >> 1 & 15] : &palette_ram[address >> 1 & (SEGA24_COLORS - 1)];
    if (address >= 0x600000 && address < 0x800000) return address & 0x040000 ? NULL : &video.sprites[address >> 1 & 0x1ffff];
    return NULL;
}
/* The small registers of BC0000 and CC0000: the ROM board's bank, the free counter, the protection latch. */
static uint8_t small_read(unsigned reg)
{
    switch (reg) {
    case 0: if (config.romboard) return bank; return (uint8_t)unmapped();
    case 1: return frc_mode;
    case 2: return (uint8_t)((now() - frc_start) / (frc_mode ? FRC_CLOCKS : 24u) % (frc_mode ? 0x67u : 0x100u));
    default: return latch;
    }
}
static void small_write(unsigned reg, uint8_t data)
{
    switch (reg) {
    case 0: if (config.romboard) bank = data & 15; break;
    case 1: frc_start = now(); frc_mode = data & 1; break;
    case 2: irq.frc[0] = irq.frc[1] = 0; update_levels(); break;
    default:
        if (!config.latch) break;
        if (data == 0xff) latch = 0;
        else {
            uint8_t turned = 0;
            for (unsigned n = 0; n < 8; ++n) if (latch >> n & 1) turned |= (uint8_t)(1u << config.latch_table[n]);
            latch = data ^ turned;
        }
    }
}
/* The timer is on the main one's bus: an access of the second one takes eight clocks and not four, unless the main one waits in a STOP (measured on a board by Charles
 * MacDonald, as MAME's source tells). Gain Ground counts its loops on it: without the wait it finds itself too fast and forces the free play. The other things on that bus
 * surely cost the same; nobody told, and they are left alone. */
static void second_waits(int cpu) { if (cpu == SUB && !ops[MAIN]->stopped()) ops[SUB]->wait(4); }
static uint16_t read_word(int cpu, uint32_t address, uint16_t mask)
{
    address &= 0xfffffe;
    const uint8_t *memory = memory_at(cpu, address, NULL);
    const uint16_t *word;
    if (memory) return word_at(memory);
    if ((word = words_at(address)) != NULL) return *word;
    switch (address >> 20) {
    case 0x8: case 0x9: {
        const unsigned at = address & 0x1ff;
        if (at < 0x40) return mask & 0xff ? sega_io_5296_read(&io, at >> 1) : 0;
        if (at < 0x80) return 0xffff;                   /* the I/O daughterboard */
        if (at == 0x100 || at == 0x102) { if (!(mask & 0xff)) return 0; sound_until(now()); return cps1_opm_read(opm, at >> 1 & 1, opm_clock(now())); }
        return unmapped();
    }
    case 0xa: second_waits(cpu); return irq_read(address >> 1 & 3);
    case 0xb: case 0xc:
        if (address < 0xb80000) return address & 8 ? fdc_status() : fdc_read(address >> 1 & 3);
        if (address & 0x40000 && address & 0x80000) return mask & 0xff ? small_read(address >> 1 & 3) : 0;
        if (address >= 0xc00000 && address < 0xc80000) return mask & 0xff ? extra_read(address) : 0;
        return unmapped();
    default: return unmapped();
    }
}
static void write_word(int cpu, uint32_t address, uint16_t data, uint16_t mask)
{
    uint8_t *memory;
    uint16_t *word;
    address &= 0xfffffe;
    if (memory_at(cpu, address, &memory)) {
        if (memory && mask & 0xff00) memory[0] = (uint8_t)(data >> 8);
        if (memory && mask & 0x00ff) memory[1] = (uint8_t)data;
        return;
    }
    if ((word = words_at(address)) != NULL) { *word = masked(*word, data, mask); return; }
    if (address >> 20 == 0xa) { second_waits(cpu); irq_write(address >> 1 & 3, data, mask); return; }
    if (!(mask & 0xff)) return;
    switch (address >> 20) {
    case 0x8: case 0x9: {
        const unsigned at = address & 0x1ff;
        if (at < 0x40) sega_io_5296_write(&io, at >> 1, (uint8_t)data);
        else if (at == 0x100 || at == 0x102) { sound_until(now()); if (!opm_held) cps1_opm_write(opm, at >> 1 & 1, (uint8_t)data, opm_clock(now())); }
        break;
    }
    case 0xb: case 0xc:
        if (address < 0xb80000) { if (!(address & 8)) fdc_write(address >> 1 & 3, (uint8_t)data); }
        else if (address & 0x40000 && address & 0x80000) small_write(address >> 1 & 3, (uint8_t)data);
        else if (address >= 0xc00000 && address < 0xc80000 && config.cabinet & SYS24_HOTROD && address & 0x10) adc_shift[address >> 1 & 1] = address & 2 ? 0xff : inputs.pedal[data & 3];
        break;
    default: break;
    }
}
#define BUS(n) \
    uint16_t rr_bd##n##_bus_read16(uint32_t address) { return read_word(n, address, 0xffff); } \
    uint8_t rr_bd##n##_bus_read8(uint32_t address) { return (uint8_t)(address & 1 ? read_word(n, address, 0x00ff) : read_word(n, address, 0xff00) >> 8); } \
    void rr_bd##n##_bus_write16(uint32_t address, uint16_t value) { write_word(n, address, value, 0xffff); } \
    /* The 68000 drives a byte on both halves of its bus. */ \
    void rr_bd##n##_bus_write8(uint32_t address, uint8_t value) { write_word(n, address, (uint16_t)(value << 8 | value), address & 1 ? 0x00ff : 0xff00); } \
    int rr_bd##n##_code_location(uint32_t address, RrBoardCode *code) { return code_at(n, address & 0xfffffe, code); } \
    int rr_bd##n##_live_word(uint32_t address, uint16_t *word) { return live_at(n, address & 0xfffffe, word); } \
    int rr_bd##n##_int_ack(int level) { (void)level; if (n) sega_encrypted_interrupt(&encrypted); rr_sched_autovector_wait(&sched, n); return RR_BOARD_AUTOVECTOR; } \
    void rr_bd##n##_reset_instruction(void) {}          /* nothing is wired to the pin in MAME's model */ \
    void rr_bd##n##_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen[n], pc, rr_bd##n##_code_location, rr_bd##n##_live_word); }

/* --- the encrypted second 68000 ------------------------------------------------------------------------------------------------------ */
/* Its images, when the address is in its own RAM as it sees it from 0: what MAME decrypts. */
static const uint8_t *executed(uint32_t address) { return config.images && address < RAM ? sega_encrypted_executed(&encrypted, NULL) : NULL; }
uint16_t rr_bd1_fetch16(uint32_t address)
{
    address &= 0xfffffe;
    const uint8_t *image = executed(address);
    if (!image) return read_word(SUB, address, 0xffff);
    if (word_at(ram[SUB] + address) == word_at(config.loaded + address)) return word_at(image + address);
    counters.unknown_words += counters.releases != 0;    /* not the vectors read at the power-on, before anything is loaded */
    return word_at(ram[SUB] + address);
}
uint16_t rr_bd1_fetch_relative16(uint32_t address) { return rr_bd1_fetch16(address); }
uint8_t rr_bd1_fetch_relative8(uint32_t address) { return (uint8_t)(address & 1 ? rr_bd1_fetch16(address) : rr_bd1_fetch16(address) >> 8); }
void rr_bd1_state_compare(unsigned value, unsigned reg) { sega_encrypted_compare(&encrypted, value, reg); }
void rr_bd1_state_rte(void) { sega_encrypted_rte(&encrypted); }
void rr_bd1_state_reset(void) { sega_encrypted_reset(&encrypted); }

static int code_at(int cpu, uint32_t address, RrBoardCode *code)
{
    const uint8_t *memory = memory_at(cpu, address, NULL), *image = cpu == SUB ? executed(address) : NULL;
    if (!memory) return 0;
    const uint32_t at = address & (RAM - 1);
    if (image) {                                        /* as far as the RAM holds the loaded words, ten bytes at most: one instruction */
        uint32_t same = 0;
        while (same < 10 && at + same < RAM && ram[SUB][at + same] == config.loaded[at + same]) ++same;
        same &= ~1u;
        if (!same || sega_encrypted_vector(&encrypted, at)) return 0;
        *code = (RrBoardCode){REGION_IMAGE + sega_encrypted_image(&encrypted), at, same, image + at};
        return 1;
    }
    if (memory >= ram[MAIN] && memory < ram[MAIN] + RAM) *code = (RrBoardCode){REGION_RAM_MAIN, at, RAM - at, memory};
    else if (memory >= ram[SUB] && memory < ram[SUB] + RAM) *code = (RrBoardCode){REGION_RAM_SUB, at, RAM - at, memory};
    else if (address < 0x200000) *code = (RrBoardCode){REGION_ROM, at, RAM - at, memory};
    else *code = (RrBoardCode){REGION_BOARD, bank * RAM + at, RAM - at, memory};
    return 1;
}
static int live_at(int cpu, uint32_t address, uint16_t *word)
{
    const uint8_t *memory = memory_at(cpu, address, NULL), *image = cpu == SUB ? executed(address) : NULL;
    if (!memory) return 0;
    if (image && word_at(memory) != word_at(config.loaded + address)) return 0;
    *word = word_at(image ? image + address : memory);
    return 1;
}
BUS(0)
BUS(1)

/* --- the machine --------------------------------------------------------------------------------------------------------------- */
int sys24_init(const sys24_config *given_config)
{
    config = *given_config;
    if (!config.program || (config.romboard && config.romboard_bytes != 16 * RAM) || (!config.romboard && !config.floppy) ||
        (config.floppy && (config.floppy_bytes != 160 * (size_t)config.track_bytes || 2 * config.track_bytes > sizeof saved)) || (!config.floppy && config.track_bytes)) return 0;
    for (unsigned n = 0; n < 8; ++n) if (config.latch_table[n] > 7) return 0;
    if (config.images && (!config.encrypted || !config.loaded || !config.opcodes || !config.states)) return 0;
    if (!opm && !(opm = cps1_opm_create(opm_irq, NULL))) return 0;
    opm_bytes = cps1_opm_save(opm, NULL, 0);
    if (opm_bytes > OPM_STATE_LIMIT) return 0;
    if (config.floppy) memcpy(saved, config.floppy, 2 * config.track_bytes);
    sys24_power_on();
    return 1;
}
const uint8_t *sys24_saved(size_t *bytes) { *bytes = 2 * (size_t)config.track_bytes; return config.track_bytes ? saved : NULL; }
void sys24_put_saved(const uint8_t *bytes) { memcpy(saved, bytes, 2 * config.track_bytes); }

void sys24_power_on(void)
{
    memset(ram, 0, sizeof ram); memset(palette_ram, 0, sizeof palette_ram);
    memset(&counters, 0, sizeof counters); memset(&inputs, 0xff, sizeof inputs);
    memset(&fdc, 0, sizeof fdc); memset(&irq, 0, sizeof irq);
    irq.due = NEVER;
    frc_start = frc_count = samples_made = line_count = 0;
    frc_mode = latch = bank = dac = mahjong_line = opm_held = 0;
    running = 1;                                        /* so that the pin's first 0 halts it */
    memset(adc_shift, 0, sizeof adc_shift); memset(dial_last, 0, sizeof dial_last); memset(dial_count, 0, sizeof dial_count);
    encrypted = (sega_encrypted_68000){config.opcodes, config.states, config.images, RAM, 0, 0, 0};
    sega24_video_init(&video);
    for (int cpu = 0; cpu < CPUS; ++cpu) rr_observed_init(&seen[cpu], seen_rows[cpu], OBSERVED_ROWS);
    rr_sched_init(&sched, ops, CPUS, NULL);
    cps1_opm_reset(opm);
    const sega_io_5296_board board = {NULL, port_in, port_out, pin_out};
    sega_io_5296_init(&io, &board);
    drawn = SYS24_HEIGHT;                               /* line 384 is the first: nothing to draw before the first line 0 */
    sched.sample_lead = 4;                              /* as on the X Board */
    rr_sched_run_until(&sched, RELEASE);
    rr_sched_set_halt(&sched, SUB, 1);
    for (int cpu = 0; cpu < CPUS; ++cpu) rr_sched_set_reset(&sched, cpu, 0);
    sega_io_5296_reset(&io);
}

void sys24_run_frame(const sys24_inputs *given_inputs)
{
    inputs = *given_inputs;
    sample_count = 0;
    for (unsigned n = 0; n < 4; ++n) {
        const uint16_t dial = (uint16_t)((inputs.dial[n][0] | inputs.dial[n][1] << 8) & 0xfff);
        dial_count[n] = (uint16_t)((dial_count[n] + dial - dial_last[n]) & 0xfff);
        dial_last[n] = dial;
    }
    for (;;) {
        /* The next thing that happens: a line, a sample, the free counter's interrupt, the timer. */
        const uint64_t line_at = (line_count + 1) * SYS24_LINE_CLOCKS, sample_at = (samples_made + 1) * SAMPLE_CLOCKS, frc_at = (frc_count + 1) * FRC_CLOCKS;
        const uint64_t timer_at = irq.due == NEVER ? NEVER : (irq.due + 3) / 4;
        uint64_t next = line_at < sample_at ? line_at : sample_at;
        if (frc_at < next) next = frc_at;
        if (timer_at < next) next = timer_at;
        if (next + START > rr_sched_now(&sched)) rr_sched_run_until(&sched, next + START);
        if (irq.due != NEVER && (irq.due + 3) / 4 <= next) { timer_fires(); if ((irq.due == NEVER ? NEVER : (irq.due + 3) / 4) <= next) continue; }
        sound_until(next);
        if (next == frc_at) {
            ++frc_count;
            if (frc_mode) for (int cpu = 0; cpu < CPUS; ++cpu) irq.frc[cpu] = irq.frc[cpu] || irq.allow[cpu] >> IRQ_FRC & 1;
            update_levels();
        }
        if (next != line_at) continue;
        const unsigned line = (unsigned)((++line_count + SYS24_HEIGHT) % SYS24_LINES);
        if (line == 0) draw_to(SYS24_HEIGHT - 1);
        if (irq.vblank || irq.sprite) irq.vblank = irq.sprite = 0;       /* each lasts one line */
        if (line == 0 || line == SYS24_HEIGHT) {
            if (line) { irq.vblank = given(IRQ_VBLANK); fdc.index = (uint8_t)((fdc.index + 1) % 20); } else irq.sprite = given(IRQ_SPRITE);
            timer_sync(4 * next);
            irq.vsynced = 4 * next;
        }
        update_levels();
        if (line == 0) { drawn = 0; break; }
    }
    sys24_color(video.pixels[0], frame);
    ++counters.frames;
}
void sys24_color(const uint16_t *from, uint32_t *pixels)
{
    static uint32_t colors[2 * SEGA24_COLORS];
    sega24_palette(palette_ram, colors);
    for (unsigned n = 0; n < SYS24_HEIGHT * SYS24_WIDTH; ++n) pixels[n] = from[n] < 2 * SEGA24_COLORS ? colors[from[n]] : 0;
}
const uint16_t *sys24_numbers(void) { return video.pixels[0]; }
const uint32_t *sys24_frame(void) { return frame; }
const int16_t *sys24_samples(unsigned *count) { *count = sample_count; return samples; }
const uint8_t *sys24_ram(unsigned which, uint32_t *bytes) { *bytes = RAM; return ram[which & 1]; }
void sys24_observe(int on) { observing = on; }
void sys24_force_reference(int on) { for (int cpu = 0; cpu < CPUS; ++cpu) *ops[cpu]->force_reference = on; }
void sys24_write_observed(FILE *file)
{
    fputs("{\"main\":", file); rr_observed_write(&seen[MAIN], file);
    fputs(",\"sub\":", file); rr_observed_write(&seen[SUB], file);
    fputs("}\n", file);
}
static void (*offset_told)(int cpu, uint32_t region, uint32_t offset);
static void offset_only(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length)
{
    (void)bytes; (void)length;
    offset_told(*(const int *)cpu, region, offset);
}
void sys24_each_observed(void (*place)(void *cpu, uint32_t region, uint32_t offset, const uint8_t *bytes, unsigned length),
                         void (*offset)(int cpu, uint32_t region, uint32_t offset))
{
    offset_told = offset;
    for (int cpu = 0; cpu < CPUS; ++cpu) {
        rr_observed_each(&seen[cpu], REGION_RAM_MAIN, REGION_RAM_SUB, place, &cpu);
        rr_observed_each(&seen[cpu], REGION_BOARD, UINT32_MAX, offset_only, &cpu);
    }
}
void sys24_get_counters(sys24_counters *out)
{
    *out = counters;
    out->unknown_states = encrypted.unknown;
    out->native_main = *ops[MAIN]->native_instructions; out->interpreted_main = *ops[MAIN]->interpreted_instructions; out->pc_main = ops[MAIN]->reg(19);
    out->native_sub = *ops[SUB]->native_instructions; out->interpreted_sub = *ops[SUB]->interpreted_instructions; out->pc_sub = ops[SUB]->reg(19);
}

/* --- state --------------------------------------------------------------------------------------------------------------------------- */
#define STATE_MAGIC "RR240001"
#define STATE_HEAD 192u
#define WORD_BYTES (sizeof palette_ram + sizeof video.tiles + sizeof video.chars + sizeof video.sprites + sizeof video.mixer)
#define RAM_BYTES (sizeof ram + sizeof saved + WORD_BYTES)
size_t sys24_state_bytes(void) { return STATE_HEAD + RAM_BYTES + SEGA_IO_5296_STATE_BYTES + rr_sched_state_bytes(&sched) + opm_bytes; }
sys24_state_parts sys24_state_layout(void) { return (sys24_state_parts){STATE_HEAD, RAM_BYTES}; }
/* The small values, in one order for both ways. `save`: into the block; else out of it. */
static uint8_t *small_values(uint8_t *p, int save)
{
#define VALUE(variable, bytes) do { uint64_t value = 0; if (save) value = (uint64_t)(variable); else for (unsigned n_ = 0; n_ < (bytes); ++n_) value |= (uint64_t)p[n_] << (8 * n_); \
        for (unsigned n_ = 0; save && n_ < (bytes); ++n_) p[n_] = (uint8_t)(value >> (8 * n_)); \
        p += (bytes); if (!save) (variable) = (__typeof__(variable))value; } while (0)
    VALUE(line_count, 8); VALUE(samples_made, 8); VALUE(frc_count, 8); VALUE(frc_start, 8); VALUE(irq.synced, 8); VALUE(irq.vsynced, 8); VALUE(irq.due, 8); VALUE(fdc.at, 4); VALUE(drawn, 4);
    VALUE(irq.data, 2); VALUE(irq.value, 2); VALUE(fdc.span, 2);
    for (unsigned n = 0; n < 4; ++n) { VALUE(dial_last[n], 2); VALUE(dial_count[n], 2); }
    for (unsigned n = 0; n < 2; ++n) { VALUE(irq.allow[n], 1); VALUE(irq.pending[n], 1); VALUE(irq.frc[n], 1); VALUE(adc_shift[n], 1); }
    VALUE(irq.mode, 1); VALUE(irq.ym, 1); VALUE(irq.vblank, 1); VALUE(irq.sprite, 1);
    VALUE(fdc.side, 1); VALUE(fdc.mode, 1); VALUE(fdc.status, 1); VALUE(fdc.track, 1); VALUE(fdc.sector, 1); VALUE(fdc.data, 1); VALUE(fdc.place, 1); VALUE(fdc.irq, 1);
    VALUE(fdc.drq, 1); VALUE(fdc.index, 1);
    VALUE(frc_mode, 1); VALUE(running, 1); VALUE(opm_held, 1); VALUE(latch, 1); VALUE(bank, 1); VALUE(dac, 1); VALUE(mahjong_line, 1);
    VALUE(encrypted.state, 1); VALUE(encrypted.interrupt, 1);
    return p;
}
static struct { uint16_t *words; size_t count; } const word_memories[] = {{palette_ram, SEGA24_COLORS}, {video.tiles, 0x8000}, {video.chars, 0x10000}, {video.sprites, 0x20000}, {video.mixer, 16}};
#define MEMORIES (sizeof word_memories / sizeof *word_memories)

void sys24_state_save(uint8_t *block)
{
    const uint64_t size = sys24_state_bytes();
    memset(block, 0, STATE_HEAD);
    memcpy(block, STATE_MAGIC, 8);
    for (unsigned n = 0; n < 8; ++n) block[8 + n] = (uint8_t)(size >> (8 * n));
    small_values(block + 16, 1);
    uint8_t *p = block + STATE_HEAD;
    memcpy(p, ram, sizeof ram); p += sizeof ram;
    memcpy(p, saved, sizeof saved); p += sizeof saved;
    for (size_t n = 0; n < MEMORIES; ++n) for (size_t w = 0; w < word_memories[n].count; ++w) { *p++ = (uint8_t)word_memories[n].words[w]; *p++ = (uint8_t)(word_memories[n].words[w] >> 8); }
    sega_io_5296_state_get(&io, p); p += SEGA_IO_5296_STATE_BYTES;
    rr_sched_state_save(&sched, p); p += rr_sched_state_bytes(&sched);
    cps1_opm_save(opm, p, opm_bytes);
}
int sys24_state_load(const uint8_t *block, size_t size)
{
    uint64_t told = 0;
    uint8_t old[STATE_HEAD];
    if (size != sys24_state_bytes() || memcmp(block, STATE_MAGIC, 8)) return 0;
    for (unsigned n = 0; n < 8; ++n) told |= (uint64_t)block[8 + n] << (8 * n);
    if (told != size) return 0;
    memset(old, 0, sizeof old);
    small_values(old, 1);
    small_values((uint8_t *)block + 16, 0);             /* only read */
    const int right = drawn >= 0 && drawn <= SYS24_HEIGHT && irq.mode < 4 && irq.value <= 0x1000 && fdc.drq < 2 && fdc.irq < 2 && fdc.index < 20 && running < 2 && opm_held < 2 && bank < 16 &&
                      mahjong_line < 8 && frc_mode < 2 && irq.ym < 2 && irq.vblank < 8 && irq.sprite < 8 && fdc.span <= config.track_bytes && sega_encrypted_check(&encrypted, encrypted.state, encrypted.interrupt);
    const uint8_t *p = block + STATE_HEAD, *chips = p + RAM_BYTES;
    if (!right || !rr_sched_state_load(&sched, chips + SEGA_IO_5296_STATE_BYTES, rr_sched_state_bytes(&sched))) { small_values(old, 0); return 0; }
    cps1_opm_load(opm, chips + SEGA_IO_5296_STATE_BYTES + rr_sched_state_bytes(&sched), opm_bytes);
    sega_io_5296_state_set(&io, chips);
    memcpy(ram, p, sizeof ram); p += sizeof ram;
    memcpy(saved, p, sizeof saved); p += sizeof saved;
    for (size_t n = 0; n < MEMORIES; ++n) for (size_t w = 0; w < word_memories[n].count; ++w, p += 2) word_memories[n].words[w] = (uint16_t)(p[0] | p[1] << 8);
    return 1;
}
