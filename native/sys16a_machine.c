/* license:BSD-3-Clause
 * copyright-holders:Aaron Giles, Curt Coder
 * The System 16A board, adapted to C from MAME's src/mame/sega/segas16a.cpp at 61a222977fd29f22ce11fbea3f7c290fd7ced091, with the two modes of the 8255 it uses after
 * src/devices/machine/i8255.cpp; see sys16_machine.h.
 *
 * A fixed map, an 8255 whose handshake carries the sound commands, a Z80 at 4 MHz, a YM2151, and on some sets a uPD7751 (an 8048) with an eight-bit converter. The sets
 * with an i8751 let it hold the 68000 and write its space; the 68000 answers through /INT1, so the two take turns instruction by instruction. */
#include "cps1_opm.h"
#include "mcs48.h"
#define OPM_STATE_BYTES 4096u
#define BOARD_FILTER_BYTES 0u
#define BOARD_STATE_BYTES (64u + MCS48_STATE_BYTES + OPM_STATE_BYTES)
#include "sys16_core.inc"

enum { IO = FIRST_DEVICE };
/* The 8255: port A with its handshake (mode 2 in every game looked at, mode 1 too; /OBF and /ACK are bits 7 and 6 of port C) or plain, the others in mode 0. */
static struct { uint8_t control, output[3], full, enabled; } ppi;
static uint8_t latch, mcu_control, reads;               /* the sound latch, the i8751's port 1, Passing Shot's reads of P1 */
static uint8_t opm_register, speech_command, stance[2];         /* Major League: the last stance button of each player */
static uint32_t speech_address;
static mcs48 speech;
static cps1_opm *opm;
static size_t opm_bytes;
static uint64_t samples_made;
static int nmi_line;

/* --- time -------------------------------------------------------------------------------------------------------------------- */
/* 60 frames of 262 lines a second, in clocks of 10 MHz, rounded up from the exact value. */
static uint64_t line_clock(uint64_t line) { return START + (line * 250000 + 392) / 393; }
static int beam(uint64_t clock) { return (int)(((clock < START ? 0 : clock - START) * 393 / 250000 + SYS16_HEIGHT) % 262); }

/* --- sound ------------------------------------------------------------------------------------------------------------------- */
/* The 7751 at 6 MHz: a machine cycle is 10 clocks of the Z80. */
static void speech_until(uint64_t z)
{
    if (!config.speech) return;
    const uint64_t cycle = z / 10;
    if (speech.held) { if (speech.cycles < cycle) speech.cycles = cycle; return; }
    while (speech.cycles < cycle) { mcs48_step(&speech); ++counters.speech_instructions; }
}
static void sound_until(uint64_t z)
{
    while ((samples_made + 1) * 64 <= z) {
        int32_t left, right;
        speech_until(++samples_made * 64);
        cps1_opm_generate(opm, &left, &right);
        /* MAME's gains: 0.43 and 0.4 with the converter, 0.5 without. The converter goes from -1 to 1. */
        double out = (left + right) * (config.speech ? 0.43 : 0.5);
        if (config.speech) out += (speech.p1 - 127.5) / 127.5 * 0.4 * 32768;
        const int32_t value = (int32_t)out;
        if (sample_count < SYS16_MAX_SAMPLES) samples[sample_count++] = (int16_t)(value > 32767 ? 32767 : value < -32768 ? -32768 : value);
    }
    speech_until(z);
}
static void sound_to(uint64_t clock)
{
    const uint64_t target = clock < START ? 0 : (clock - START) * 2 / 5;
    if (Z->now() < target) Z->run_until(target);
    sound_until(Z->now());
}

static uint8_t speech_bus(void *context) { (void)context; return config.speech_data[speech_address % config.speech_data_bytes]; }
static uint8_t speech_test1(void *context) { (void)context; return 0; }
static uint8_t speech_port2(void *context) { (void)context; return (uint8_t)(0x80 | speech_command << 4); }
static void speech_port1(void *context, uint8_t value) { (void)context; (void)value; }  /* the converter: read with each sample */
static void speech_expander(void *context, unsigned port, uint8_t value)
{
    (void)context;
    const uint32_t mask = (15u << 4 * port) & 0x3fff;
    speech_address = (speech_address & ~mask) | ((uint32_t)value << 4 * port & mask);
}
static const mcs48_board speech_board = {speech_bus, speech_test1, speech_port2, speech_port1, speech_expander, NULL};

/* --- the 8255 -------------------------------------------------------------------------------------------------------------------- */
enum { MODE_2 = 0x40, MODE_1 = 0x20, A_INPUT = 0x10, C_UPPER_INPUT = 0x08, B_INPUT = 0x02, C_LOWER_INPUT = 0x01 };
static int handshake(void) { return ppi.control & MODE_2 || (ppi.control & MODE_1 && !(ppi.control & A_INPUT)); }
static uint8_t port_c(void)
{
    uint8_t data = 0;
    if (handshake()) {
        data = (uint8_t)((ppi.full ? 0 : 0x80) | (ppi.enabled && !ppi.full ? 0x08 : 0));
        if (ppi.control & MODE_2) data |= ppi.control & A_INPUT ? 0 : 0x20;             /* MAME starts with the input buffer full when the direction bit says output */
        else if (!(ppi.control & C_UPPER_INPUT)) data |= ppi.output[2] & 0x30;
        if (!(ppi.control & C_LOWER_INPUT)) data |= ppi.output[2] & 0x07;
        return data;
    }
    if (!(ppi.control & C_UPPER_INPUT)) data |= ppi.output[2] & 0xf0;
    if (!(ppi.control & C_LOWER_INPUT)) data |= ppi.output[2] & 0x0f;
    return data;
}
static void output_b(uint8_t data)                      /* the screen, the i8751's /INT1; lamps and coin counters are not shown */
{
    const uint8_t flip = data >> 7, enable = data >> 4 & 1;
    if (flip != video.flip) { draw_now(); video.flip = flip; }
    if (config.mcu) mcs51_set_int(&mcu, 1, !(data & 0x40));
    if (enable != video.enable) { draw_now(); video.enable = enable; }
}
static void output_c(void)
{
    const uint8_t data = port_c(), column = !(data & 4), row = !(data & 2);
    const int nmi = !(data & 0x80);
    if (nmi && !nmi_line) Z->pulse_nmi();
    nmi_line = nmi;
    if (column != video.column_scroll) { draw_now(); video.column_scroll = column; }
    if (row != video.row_scroll) { draw_now(); video.row_scroll = row; }
}
static void ppi_mode(uint8_t data)
{
    ppi.control = data;
    ppi.output[0] = ppi.output[1] = ppi.output[2] = ppi.full = ppi.enabled = 0;
    latch = 0;                                          /* a floating port reads 0 here, as MAME's « tri » values say */
    output_b(0);
    output_c();
}
static void ppi_write(unsigned port, uint8_t data)
{
    switch (port) {
    case 0:
        if (ppi.control & A_INPUT && !(ppi.control & MODE_2)) return;
        ppi.output[0] = latch = data;
        if (handshake()) { ppi.full = 1; output_c(); }
        return;
    case 1: if (!(ppi.control & B_INPUT)) { ppi.output[1] = data; output_b(data); } return;
    case 2: ppi.output[2] = data; output_c(); return;
    default:
        if (data & 0x80) { ppi_mode(data); return; }
        ppi.output[2] = (uint8_t)((ppi.output[2] & ~(1u << (data >> 1 & 7))) | (data & 1u) << (data >> 1 & 7));
        if (handshake()) {
            if ((data >> 1 & 7) == 6) ppi.enabled = data & 1;
            if ((data >> 1 & 7) == 7) ppi.full = !(data & 1);
        }
        output_c();
    }
}
static uint8_t ppi_read(unsigned port)
{
    switch (port) {
    case 0: return ppi.control & A_INPUT ? 0 : ppi.output[0];
    case 1: return ppi.control & B_INPUT ? 0 : ppi.output[1];
    case 2: return (uint8_t)(port_c() | (handshake() && ppi.enabled ? 0x40 : 0));
    default: return ppi.control;
    }
}
static uint8_t take_command(void)                       /* the Z80 reads the latch: /ACK */
{
    if (handshake() && ppi.full) { ppi.full = 0; output_c(); }
    return latch;
}

/* --- the Z80 --------------------------------------------------------------------------------------------------------------------- */
uint8_t rr_bz0_read(uint16_t address)
{
    if (address < 0x8000) return config.sound[address];
    if (address == 0xe800) return take_command();
    return address >= 0xf800 ? sound_ram[address - 0xf800] : 0xff;
}
void rr_bz0_write(uint16_t address, uint8_t value) { if (address >= 0xf800) sound_ram[address - 0xf800] = value; }
uint8_t rr_bz0_port_in(uint16_t port)
{
    sound_until(Z->now());
    switch (port >> 6 & 3) {
    case 0: return cps1_opm_read(opm, port & 1, Z->now());
    case 3: return take_command();
    default: return 0xff;
    }
}
void rr_bz0_port_out(uint16_t port, uint8_t value)
{
    sound_until(Z->now());
    if ((port >> 6 & 3) == 0) {
        cps1_opm_write(opm, port & 1, value, Z->now());
        if (!(port & 1)) opm_register = value;
        else if (opm_register == 0x1b && config.speech) {       /* its two output pins: /RESET and /IRQ of the 7751 */
            mcs48_set_reset(&speech, !(value & 0x40));
            mcs48_set_irq(&speech, !(value & 0x80));
        }
    } else if ((port >> 6 & 3) == 2 && config.speech) {
        const unsigned roms = (unsigned)(config.speech_data_bytes / 0x8000);
        speech_address = (speech_address & 0x3fff) | (value & 1u) << 14;
        for (unsigned n = 0; n < 4; ++n) if (!(value & 2u << n) && roms > n) speech_address |= n * 0x8000;
        speech_command = value >> 5;
    }
}
int rr_bz0_code_location(uint16_t address, uint32_t *offset) { *offset = address; return address < 0x8000; }
uint8_t rr_bz0_fetch(uint16_t address) { return rr_bz0_read(address); }
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    (void)m1;
    if (address >= 0x8000 && address < 0xf800) return 0;
    *byte = rr_bz0_read(address);
    return 1;
}
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

/* --- the map -------------------------------------------------------------------------------------------------------------------- */
static uint8_t read_kind(uint32_t address, uint32_t *offset)
{
    if (!(address >> 22)) { *offset = address & 0x3ffff; return ROM; }
    if ((address & 0x470000) == 0x400000) { *offset = address & 0x7fff; return TILE; }
    if ((address & 0x470000) == 0x410000) { *offset = address & 0xfff; return TEXT; }
    if ((address & 0xc40000) == 0x440000) { *offset = address & 0x7ff; return SPRITE; }
    if ((address & 0xc40000) == 0x840000) { *offset = address & 0xfff; return PALETTE; }
    if ((address & 0xc70000) == 0xc70000) { *offset = address & 0x3fff; return WORK; }
    if ((address & 0xc60000) == 0xc40000) { *offset = address & 0x3fff; return IO; }
    *offset = 0;
    return SEGA_5195_NOTHING;                           /* the watchdog at c60000 is here too: MAME never lets it bite, and it reads as nothing */
}
static uint8_t write_kind(uint32_t address, uint32_t *offset) { return read_kind(address, offset); }

/* Major League: the balls' counters, the bats and the buttons, after MAME's mjleague_custom_io_r. A bit of the video control chooses X or Y. P1 and P2 are its buttons. */
static uint8_t baseball(unsigned port)
{
    const int vertical = ppi.output[1] >> 2 & 1;
    switch (port) {
    case 0: return (uint8_t)(inputs.service | (inputs.ball[0][vertical] & 0x80) >> 1 | (inputs.ball[1][vertical] & 0x80));
    case 1: return (uint8_t)((inputs.p1 & 0x80) | (inputs.ball[0][vertical] & 0x7f));
    case 3: return (uint8_t)((inputs.p2 & 0x80) | (inputs.ball[1][vertical] & 0x7f));
    default: break;
    }
    if (vertical) return (uint8_t)(inputs.bat[0] >> 4 | (inputs.bat[1] & 0xf0));
    for (int player = 0; player < 2; ++player) {
        const uint8_t buttons = player ? inputs.p2 : inputs.p1;
        for (uint8_t n = 0; n < 4; ++n) if (!(buttons >> n & 1)) { stance[player] = n; break; }
    }
    return (uint8_t)(stance[0] | stance[1] << 4);
}
static uint16_t device_read(uint8_t kind, uint32_t at, uint32_t address)
{
    (void)address;
    if (kind != IO) return 0xffff;
    switch (at >> 12) {
    case 0: sound_to(rr_sched_now(&sched)); return ppi_read(at >> 1 & 3);       /* the handshake: what the Z80 has taken so far */
    case 1:
        if (config.balls) return baseball(at >> 1 & 3);
        if (config.four_players && (at >> 1 & 3) == 0) reads = 0;
        if (config.four_players && (at >> 1 & 3) == 1) return (const uint8_t[4]){inputs.p1, inputs.p2, inputs.p3, inputs.p4}[reads++ & 3];
        return (const uint8_t[4]){inputs.service, inputs.p1, 0xff, inputs.p2}[at >> 1 & 3];
    case 2: return at >> 1 & 1 ? inputs.dsw2 : inputs.dsw1;
    default: return 0xffff;
    }
}
static void device_write(uint8_t kind, uint32_t at, uint32_t address, uint16_t data, uint16_t mask)
{
    (void)address;
    if (kind != IO || at >> 12 || !(mask & 0xff)) return;
    sound_to(rr_sched_now(&sched));
    ppi_write(at >> 1 & 3, (uint8_t)data);
}

/* --- the i8751 --------------------------------------------------------------------------------------------------------------------- */
/* Its port 1: bits 0 to 2 the 68000's interrupt level (inverted), 3 to 5 what its data space reaches, 6 the 68000's reset line. */
static uint8_t mcu_space(uint16_t address, int write, uint8_t value)
{
    uint32_t at;
    switch (mcu_control >> 3 & 7) {
    case 0:
        if (address >= 0x4000 && address < 0x8000) at = 0xc70001 ^ (address & 0x3fffu);
        else if (address >= 0x8000 && address < 0xc000) at = 0xc40001 ^ (address & 0x3fffu);
        else return 0xff;
        break;
    case 1:
        if (address < 0x8000) at = 0x400001 ^ (address & 0x7fffu);
        else if (address < 0x9000) at = 0x410001 ^ (address & 0xfffu);
        else return 0xff;
        break;
    case 3: at = 0x840001 ^ address; break;
    case 5: case 6: case 7:
        at = ((mcu_control >> 3 & 7) - 5u) * 0x10000 + address;
        return write || at >= config.program_bytes ? 0xff : config.program[at ^ 1];         /* MAME reads the host's words: the other byte of the pair */
    default: return 0xff;
    }
    if (!write) return rr_bd0_bus_read8(at);
    rr_bd0_bus_write8(at, value);
    return 0;
}
static uint8_t mcu_read(void *context, uint16_t address) { (void)context; return mcu_space(address, 0, 0); }
static void mcu_write(void *context, uint16_t address, uint8_t value) { (void)context; mcu_space(address, 1, value); }
static uint8_t mcu_port_in(void *context, unsigned port) { (void)context; (void)port; return 0xff; }
static void mcu_port_out(void *context, unsigned port, uint8_t value)
{
    (void)context;
    if (port != 1) return;
    rr_sched_set_reset(&sched, 0, value >> 6 & 1);
    irq_held = (uint8_t)(1u << (~value & 7) & 0xfe);    /* a level that stays until the microcontroller changes it */
    update_level();
    if (value & 0x40 && !video.enable) { draw_now(); video.enable = 1; }
    mcu_control = value;
}
static const mcs51_board mcu_board = {mcu_read, mcu_write, mcu_port_in, mcu_port_out, NULL, NULL};
static void run_to(uint64_t clock)
{
    if (config.mcu)
        while (mcu_clock() < clock) { rr_sched_run_until(&sched, mcu_clock()); mcs51_step(&mcu); ++counters.mcu_instructions; }
    rr_sched_run_until(&sched, clock);
}
static void vblank(int starts)
{
    if (!starts) return;                                /* MAME's screen has no vertical blank time here: the line to the i8751 is an edge */
    if (config.mcu) { mcs51_set_int(&mcu, 0, 1); mcs51_set_int(&mcu, 0, 0); }
    else { irq_held |= 1u << 4; update_level(); }
}
/* --- the board ------------------------------------------------------------------------------------------------------------------ */
static int board_init(void)
{
    if (config.sound_bytes < 0x8000 || config.program_bytes != 0x40000 || (config.speech && !config.speech_data_bytes)) return 0;
    video.system_a = 1;
    irq_stays = config.mcu != NULL;
    if (!opm && !(opm = cps1_opm_create(NULL, NULL))) return 0;
    opm_bytes = cps1_opm_save(opm, NULL, 0);
    return opm_bytes <= OPM_STATE_BYTES;
}
static void board_power_on(void)
{
    samples_made = 0;
    if (config.speech) mcs48_init(&speech, &speech_board, config.speech);
    if (config.mcu) mcs51_init(&mcu, &mcu_board, config.mcu);
}
static void board_reset(void)
{
    for (unsigned n = 0; n < 16; ++n) video.sprite_bank[n] = (uint8_t)n;
    nmi_line = 1;                                       /* the first state of the line asks for nothing */
    opm_register = speech_command = reads = mcu_control = stance[0] = stance[1] = 0;
    speech_address = 0;
    Z->reset();
    cps1_opm_reset(opm);
    ppi_mode(0x9b);
    rr_sched_set_reset(&sched, 0, 1);
    if (config.mcu) mcs51_reset(&mcu);                  /* its ports go high: the 68000 stays in reset until the program lets it go */
    else rr_sched_set_reset(&sched, 0, 0);
}

static void board_state_get(uint8_t *block)
{
    memset(block, 0, BOARD_STATE_BYTES);
    uint8_t *p = put(put(block, samples_made, 8), speech_address, 4);
    const uint8_t fields[] = {ppi.control, ppi.output[0], ppi.output[1], ppi.output[2], ppi.full, ppi.enabled, latch, mcu_control, reads, opm_register, speech_command, (uint8_t)nmi_line};
    memcpy(p, fields, sizeof fields);
    p[sizeof fields] = stance[0]; p[sizeof fields + 1] = stance[1];
    mcs48_state_get(&speech, block + 64);
    cps1_opm_save(opm, block + 64 + MCS48_STATE_BYTES, opm_bytes);
}
static int board_state_check(const uint8_t *block)
{
    mcs48 copy = speech;
    return block[16] <= 1 && block[17] <= 1 && block[23] <= 1 && block[22] <= 7 && block[24] < 4 && block[25] < 4 && mcs48_state_set(&copy, block + 64);
}
static void board_state_set(const uint8_t *block)
{
    const uint8_t *p = block;
    samples_made = take(&p, 8); speech_address = (uint32_t)take(&p, 4);
    uint8_t *const fields[] = {&ppi.control, &ppi.output[0], &ppi.output[1], &ppi.output[2], &ppi.full, &ppi.enabled, &latch, &mcu_control, &reads, &opm_register, &speech_command};
    for (unsigned n = 0; n < sizeof fields / sizeof *fields; ++n) *fields[n] = *p++;
    nmi_line = *p++;
    stance[0] = p[0]; stance[1] = p[1];
    mcs48_state_set(&speech, block + 64);
    cps1_opm_load(opm, block + 64 + MCS48_STATE_BYTES, opm_bytes);
}
