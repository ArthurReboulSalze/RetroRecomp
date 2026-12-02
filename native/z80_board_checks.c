/* Checks of native/z80_board_cpu.c, built by tools/z80_boards_selftest.py. Not part of any game. MIT, Retro-Recomp.
 *
 *   checks vectors <file>                 the SingleStepTests/z80 sample on both paths (instance 0, a flat 64 KiB bus)
 *   checks board <rom file> <seed> <clocks>   a small board run by both instances: reference, native, and native cut in random slices
 *
 * The board of the second check: 32 KiB of fixed ROM, 8 KiB pages at 8000-9FFF chosen by port 10h, RAM at E000-FFFF that also runs code, ports that answer
 * from a counter, and a list of pulses and levels at pseudo-random clocks. Instance 1 fetches its instructions through a view of their own (every byte
 * exclusive-ored): its ROM file holds both images. The ROM is random bytes: no game. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "z80_board_cpu.h"
RR_BOARD_Z80(0)
RR_BOARD_Z80_OPCODES(1)

/* --- the board --------------------------------------------------------------------------------------------------------------- */
static int flat;                        /* 1: the vectors' 64 KiB of RAM */
static uint8_t memory[65536];
static uint32_t flat_slot = UINT32_MAX, flat_pc;
static struct { uint32_t address, value, direction; } ports[8];
static unsigned port_count, port_used;
static int port_error;

#define PAGES 4u
#define ROM_BYTES (0x8000u + PAGES * 0x2000u)
typedef struct { uint8_t ram[0x2000], page; uint32_t counter; uint64_t trace; int level; uint32_t random; } Machine;
static Machine machines[2];
static uint8_t rom[ROM_BYTES], rom_opcodes[ROM_BYTES];
static int cutting;                     /* board functions call end_slice now and then: it must change nothing */
static uint32_t cut_random = 12345;
static const RrBoardZ80Ops *const OPS[2] = {&rr_bz0_ops, &rr_bz1_ops};

static uint32_t next_random(uint32_t *state) { *state ^= *state << 13; *state ^= *state >> 17; return *state ^= *state << 5; }
static void trace(int n, uint32_t what, uint32_t value)
{
    Machine *m = &machines[n];
    const uint64_t words[3] = {what, value, OPS[n]->now()};
    for (unsigned i = 0; i < 3; ++i) { m->trace ^= words[i]; m->trace *= 1099511628211ull; }
    if (cutting && !(next_random(&cut_random) & 7)) OPS[n]->end_slice();
}
static int rom_offset(int n, uint16_t address, uint32_t *offset)
{
    if (address < 0x8000) *offset = address;
    else if (address < 0xa000) *offset = 0x8000u + machines[n].page * 0x2000u + (address - 0x8000u);
    else return 0;
    return 1;
}
static int byte_at(int n, uint16_t address, int m1, uint8_t *byte)
{
    uint32_t offset;
    if (flat) { *byte = memory[address]; return 1; }
    if (rom_offset(n, address, &offset)) { *byte = m1 && n == 1 ? rom_opcodes[offset] : rom[offset]; return 1; }
    if (address >= 0xe000) { *byte = machines[n].ram[address - 0xe000]; return 1; }
    return 0;
}
static uint8_t board_read(int n, uint16_t address)
{
    uint8_t value = (uint8_t)(address >> 3 ^ 0x2f);
    byte_at(n, address, 0, &value);
    return value;
}
static void board_write(int n, uint16_t address, uint8_t value)
{
    if (flat) { memory[address] = value; return; }
    trace(n, 1u << 16 | address, value);
    if (address >= 0xe000) machines[n].ram[address - 0xe000] = value;
    else if (address == 0xc000) OPS[n]->wait(value & 7);
}
static uint8_t board_in(int n, uint16_t port)
{
    if (flat) {
        if (port_used >= port_count || ports[port_used].direction != 'r' || ports[port_used].address != port) { port_error = 1; return 0; }
        return (uint8_t)ports[port_used++].value;
    }
    Machine *m = &machines[n];
    m->counter = m->counter * 1103515245u + 12345u;
    trace(n, 2u << 16 | port, m->counter >> 24);
    return (uint8_t)(m->counter >> 24);
}
static void board_out(int n, uint16_t port, uint8_t value)
{
    if (flat) {
        if (port_used >= port_count || ports[port_used].direction != 'w' || ports[port_used].address != port || ports[port_used].value != value) { port_error = 1; return; }
        ++port_used;
        return;
    }
    trace(n, 3u << 16 | port, value);
    if (!(port & 1)) machines[n].page = value % PAGES;
    if ((port & 3) == 3) { machines[n].level = 0; OPS[n]->set_irq(0); }
}
static uint8_t board_acknowledge(int n)
{
    if (flat) return 0xff;
    trace(n, 4u << 16, (uint32_t)machines[n].level);
    if (machines[n].counter & 1) { machines[n].level = 0; OPS[n]->set_irq(0); }
    return (uint8_t)(machines[n].counter >> 8);
}
#define BOARD(n) \
    uint8_t rr_bz##n##_read(uint16_t a) { return board_read(n, a); } \
    void rr_bz##n##_write(uint16_t a, uint8_t v) { board_write(n, a, v); } \
    uint8_t rr_bz##n##_port_in(uint16_t p) { return board_in(n, p); } \
    void rr_bz##n##_port_out(uint16_t p, uint8_t v) { board_out(n, p, v); } \
    int rr_bz##n##_code_location(uint16_t a, uint32_t *o) { \
        if (flat) { *o = flat_slot; return flat_slot != UINT32_MAX && a == flat_pc; } \
        return rom_offset(n, a, o); } \
    int rr_bz##n##_code_byte(uint16_t a, int m1, uint8_t *b) { return byte_at(n, a, m1, b); } \
    uint8_t rr_bz##n##_irq_acknowledge(void) { return board_acknowledge(n); }
BOARD(0)
BOARD(1)
uint8_t rr_bz1_fetch(uint16_t a) { uint8_t value = (uint8_t)(a >> 3 ^ 0x2f); byte_at(1, a, 1, &value); return value; }

/* --- vectors ------------------------------------------------------------------------------------------------------------------ */
#define FIELDS 22                       /* pc sp a f b c d e h l i r ix iy wz af_ bc_ de_ hl_ im iff1 iff2 */
static uint32_t word(FILE *file) { uint32_t v; if (fread(&v, 4, 1, file) != 1) { fprintf(stderr, "truncated vectors\n"); exit(2); } return v; }
static void half(uint8_t *at, uint32_t v) { at[0] = (uint8_t)v; at[1] = (uint8_t)(v >> 8); }
static void to_block(const uint32_t *r, uint8_t *block)
{
    memset(block, 0, RR_BOARD_Z80_STATE_BYTES);
    block[0] = 1;
    const uint32_t words[13] = {r[2] << 8 | r[3], r[4] << 8 | r[5], r[6] << 8 | r[7], r[8] << 8 | r[9], r[12], r[13], r[1], r[0], r[15], r[16], r[17], r[18], r[14]};
    for (unsigned n = 0; n < 13; ++n) half(block + 12 + 2 * n, words[n]);
    uint8_t *f = block + 38;
    f[0] = (uint8_t)r[10]; f[1] = (uint8_t)r[11]; f[3] = (uint8_t)r[19]; f[7] = r[20] != 0; f[8] = r[21] != 0;
}
static void from_block(const uint8_t *block, uint32_t *r)
{
    uint32_t w[13];
    for (unsigned n = 0; n < 13; ++n) w[n] = block[12 + 2 * n] | (uint32_t)block[13 + 2 * n] << 8;
    const uint8_t *f = block + 38;
    r[0] = w[7]; r[1] = w[6]; r[12] = w[4]; r[13] = w[5]; r[14] = w[12];
    for (unsigned n = 0; n < 4; ++n) { r[2 + 2 * n] = w[n] >> 8; r[3 + 2 * n] = w[n] & 255; r[15 + n] = w[8 + n]; }
    r[10] = f[0]; r[11] = f[1]; r[19] = f[3]; r[20] = f[7]; r[21] = f[8];
    /* After EI the core holds the delay (f[2]) and sets both bits at the head of the next step, before anything can read them: the chip's bits are set. */
    if (f[2]) r[20] = r[21] = 1;
}
/* What the line above takes for granted: EI, then LD A,I sees IFF2 set and runs although a request waits, and the request comes right after it. The same with an
 * NMI, as in the pinned core. Control: without EI the request is never taken. */
static int ei_delay(void)
{
    const RrBoardZ80Ops *cpu = &rr_bz0_ops;
    int wrong = 0;
    for (int kind = 0; kind < 3; ++kind) {                              /* 0: /INT, 1: NMI, 2: /INT without EI */
        uint32_t r[FIELDS] = {0};
        uint8_t block[RR_BOARD_Z80_STATE_BYTES];
        memset(memory, 0, sizeof memory);
        memory[0x1000] = kind == 2 ? 0x00 : 0xfb; memory[0x1001] = 0xed; memory[0x1002] = 0x57;
        r[0] = 0x1000; r[1] = 0x4000; r[10] = 0x12; r[19] = 1;
        flat_slot = UINT32_MAX; flat_pc = 0x1000;
        to_block(r, block);
        cpu->init();
        if (!cpu->state_set(block)) return 0;
        if (kind != 1) cpu->set_irq(1);                                 /* waits with the bits clear */
        wrong |= cpu->step() != 4;
        if (kind == 1) cpu->pulse_nmi();
        wrong |= cpu->step() != 9;
        cpu->state_get(block); from_block(block, r);
        wrong |= r[0] != 0x1003 || r[2] != 0x12 || !!(r[3] & 4) != (kind != 2);
        const unsigned used = cpu->step();
        cpu->state_get(block); from_block(block, r);
        wrong |= kind == 0 ? used != 13 || r[0] != 0x38 || r[20] || r[21] : kind == 1 ? used != 11 || r[0] != 0x66 || r[20] || !r[21] : used != 4 || r[0] != 0x1004;
    }
    return !wrong;
}
static int vectors(const char *path)
{
    FILE *file = fopen(path, "rb");
    if (!file) return 2;
    flat = 1;
    static uint8_t start[65536], expected[65536];
    const RrBoardZ80Ops *cpu = &rr_bz0_ops;
    unsigned state[2] = {0}, clock[2] = {0}, equal = 0, equal_clock = 0, native = 0, mapped = 0, only_f = 0, missed = 0;
    const int ei = ei_delay();
    const uint32_t count = word(file);
    for (uint32_t n = 0; n < count; ++n) {
        const uint32_t slot = word(file), cycles = word(file);
        for (unsigned k = 0; k < 3; ++k) word(file);                     /* the family name */
        uint32_t initial[FIELDS], final[FIELDS], after[2][FIELDS];
        unsigned used[2];
        for (unsigned i = 0; i < FIELDS; ++i) initial[i] = word(file);
        for (unsigned i = 0; i < FIELDS; ++i) final[i] = word(file);
        memset(start, 0xA5, sizeof start);
        for (unsigned k = word(file); k; --k) { const uint32_t a = word(file); start[a & 0xffff] = (uint8_t)word(file); }
        memcpy(expected, start, sizeof expected);
        for (unsigned k = word(file); k; --k) { const uint32_t a = word(file); expected[a & 0xffff] = (uint8_t)word(file); }
        port_count = word(file);
        if (port_count > 8) return 2;
        for (unsigned k = 0; k < port_count; ++k) { ports[k].address = word(file); ports[k].value = word(file); ports[k].direction = word(file); }
        for (int reference = 0; reference < 2; ++reference) {
            memcpy(memory, start, sizeof memory);
            port_used = 0; port_error = 0;
            *cpu->force_reference = reference;
            flat_pc = initial[0]; flat_slot = slot;
            uint8_t block[RR_BOARD_Z80_STATE_BYTES];
            to_block(initial, block);
            cpu->init();
            if (!cpu->state_set(block)) { fprintf(stderr, "state refused\n"); return 2; }
            const uint64_t before = *cpu->native_instructions;
            used[reference] = cpu->step();
            if (!reference) {
                const int ran = *cpu->native_instructions - before == 1, wanted = slot != UINT32_MAX || (initial[0] >= 0xd000 && initial[0] < 0xd800);
                native += ran; mapped += wanted; missed += ran != wanted;
            }
            cpu->state_get(block);
            from_block(block, after[reference]);
            const int rest = !memcmp(memory, expected, sizeof memory) && !port_error && port_used == port_count;
            unsigned wrong = 0, flag = 0;
            for (unsigned i = 0; i < FIELDS; ++i) if (after[reference][i] != final[i]) { ++wrong; flag += i == 3; }
            state[reference] += !wrong && rest;
            if (!reference && wrong == 1 && flag && rest) ++only_f;
            clock[reference] += used[reference] == cycles;
        }
        equal += !memcmp(after[0], after[1], sizeof after[0]);
        equal_clock += used[0] == used[1];
    }
    fclose(file);
    printf("{\"cases\":%u,\"native\":%u,\"mapped\":%u,\"wrong_path\":%u,\"native_state\":%u,\"reference_state\":%u,\"native_clock\":%u,\"reference_clock\":%u,"
           "\"only_flags_differ\":%u,\"paths_equal\":%u,\"paths_clock_equal\":%u,\"ei_delay\":%d}\n", count, native, mapped, missed, state[0], state[1], clock[0], clock[1],
           only_f, equal, equal_clock, ei);
    return 0;
}

/* --- the board run ------------------------------------------------------------------------------------------------------------- */
typedef struct { uint8_t block[RR_BOARD_Z80_STATE_BYTES]; Machine machine; } Moment;
enum { REFERENCE = 1, CUT = 2, STATES = 4, LATE = 8 };    /* LATE: the control, one request given one T-state late */

static uint64_t hash(const void *data, size_t bytes, uint64_t h) { const uint8_t *p = data; while (bytes--) { h ^= *p++; h *= 1099511628211ull; } return h; }

/* One run; the events are the same for every mode. Returns a hash of the CPU, the board and every access, taken after each event. */
static uint64_t play(int n, uint32_t seed, uint64_t clocks, int mode, uint64_t *native, uint64_t *interpreted)
{
    const RrBoardZ80Ops *cpu = OPS[n];
    Machine *m = &machines[n];
    memset(m, 0, sizeof *m);
    m->counter = seed; m->random = seed | 1u;
    cutting = (mode & CUT) != 0;
    uint32_t events = seed * 2654435761u | 1u, cuts = 99991;
    uint64_t result = 1469598103934665603ull;
    int late = 0;
    cpu->init();
    *cpu->force_reference = (mode & REFERENCE) != 0;
    const uint64_t n0 = *cpu->native_instructions, i0 = *cpu->interpreted_instructions;
    for (uint64_t at = 0; at < clocks;) {
        at += 40 + next_random(&events) % 900;
        if ((mode & LATE) && at > clocks / 2 && !late) { late = 1; cpu->run_until(at); cpu->run_until(cpu->now() + 1); }
        while (cpu->now() < at) {
            uint64_t target = at;
            if ((mode & CUT) && !(next_random(&cuts) & 1)) { target = cpu->now() + 1 + next_random(&cuts) % 64; if (target > at) target = at; }
            cpu->run_until(target);
        }
        switch (next_random(&events) % 12) {
        case 0: case 1: cpu->pulse_nmi(); break;
        case 2: case 3: case 4: cpu->pulse_irq(); break;
        case 5: case 6: m->level = 1; cpu->set_irq(1); break;
        case 7: m->level = 0; cpu->set_irq(0); break;
        case 8: cpu->hold(1); break;
        case 9: cpu->hold(0); if (next_random(&events) & 1) cpu->reset(); break;
        default: cpu->hold(0); m->ram[next_random(&events) & 0x1fff] ^= 0x41; break;      /* another CPU writes the shared RAM */
        }
        Moment moment;
        memset(&moment, 0, sizeof moment);
        cpu->state_get(moment.block);
        memcpy(&moment.machine, m, sizeof *m);
        if (mode & STATES) {                                             /* through a saved state and a scrambled CPU */
            cpu->init(); cpu->pulse_nmi(); cpu->run_until(37);
            memcpy(m, &moment.machine, sizeof *m);
            if (!cpu->state_set(moment.block)) { fprintf(stderr, "state refused\n"); exit(2); }
        }
        result = hash(moment.block, sizeof moment.block, result);
        result = hash(m->ram, sizeof m->ram, result);
        const uint64_t rest[4] = {m->page, m->counter, m->trace, (uint64_t)m->level};
        result = hash(rest, sizeof rest, result);
    }
    *native = *cpu->native_instructions - n0; *interpreted = *cpu->interpreted_instructions - i0;
    cutting = 0;
    return result;
}
static int board(const char *path, uint32_t seed, uint64_t clocks)
{
    FILE *file = fopen(path, "rb");
    if (!file || fread(rom, 1, sizeof rom, file) != sizeof rom || fread(rom_opcodes, 1, sizeof rom_opcodes, file) != sizeof rom_opcodes) return 2;
    fclose(file);
    static const int modes[] = {REFERENCE, 0, CUT, REFERENCE | CUT, STATES, REFERENCE | STATES, LATE};
    printf("{");
    for (int n = 0; n < 2; ++n) {
        printf("%s\"cpu%d\":{\"runs\":[", n ? "," : "", n);
        for (unsigned k = 0; k < sizeof modes / sizeof modes[0]; ++k) {
            uint64_t native, interpreted;
            *OPS[n]->observe = modes[k] == 0;
            const uint64_t h = play(n, seed, clocks, modes[k], &native, &interpreted);
            printf("%s{\"mode\":%d,\"hash\":\"%016llx\",\"native\":%llu,\"interpreted\":%llu}", k ? "," : "", modes[k], (unsigned long long)h,
                   (unsigned long long)native, (unsigned long long)interpreted);
        }
        printf("],\"seen\":{");
        fflush(stdout);
        OPS[n]->report_seen(stdout);
        printf("}}");
    }
    printf("}\n");
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "vectors")) return vectors(argv[2]);
    if (argc == 5 && !strcmp(argv[1], "board")) return board(argv[2], (uint32_t)strtoul(argv[3], NULL, 10), strtoull(argv[4], NULL, 10));
    return 2;
}
