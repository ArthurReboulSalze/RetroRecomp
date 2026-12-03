/* Checks of the decryption of the encrypted processors (native/sega_arcade/fd1089, fd1094, mc8123) and of the 8051 and the 8048 (native/mcs51, native/mcs48), built by
 * tools/sega_protection_selftest.py. Not part of any game. MIT, Retro-Recomp.
 *
 * The keys here are invented and belong to no game. What is checked by itself is what any such cipher must be: for one address, one key and one kind of read, two
 * different words never read the same. The pinned sums only hold the modules where they are: real sets were compared with MAME for the FD1094 and the
 * MC-8123, never for the FD1089 (docs/SEGA_SYSTEM16.md).
 * The 8051 and 8048 programs are written by hand for this file. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fd1089.h"
#include "fd1094.h"
#include "mc8123.h"
#include "mcs48.h"
#include "mcs51.h"

static int failures;
static void check(int right, const char *what) { if (!right) { printf("FAIL %s\n", what); ++failures; } }
static uint32_t sum(const uint8_t *data, size_t bytes) { uint32_t h = 2166136261u; while (bytes--) h = (h ^ *data++) * 16777619u; return h; }
static uint32_t random_state = 88172645u;
static uint8_t random_byte(void) { random_state ^= random_state << 13; random_state ^= random_state >> 17; random_state ^= random_state << 5; return (uint8_t)(random_state >> 11); }

static uint8_t key[8192], rom[0x8000], one[0x8000], two[0x8000], three[0x8000], four[0x8000];

static void fd1094(void)
{
    static uint8_t seen[65536];
    unsigned refused = 0, twice = 0;
    for (unsigned word = 0; word < 65536; ++word) {
        const uint8_t in[2] = {(uint8_t)(word >> 8), (uint8_t)word};
        uint8_t out[2];
        fd1094_decrypt(key, 0x5a, 0x2468, in, 2, out);
        const unsigned value = (unsigned)out[0] << 8 | out[1];
        if (value == 0xffff) ++refused;
        else if (seen[value]++) ++twice;
    }
    check(!twice, "FD1094: two words never read the same");
    /* 387 refused words of the table, each with and without its low bit at most, or the larger table; FFFF itself may be read too. */
    check(refused > 387 && refused < 5000, "FD1094: the refused instructions read FFFF");
    fd1094_decrypt(key, 0, 0, rom, sizeof rom, one);
    fd1094_decrypt(key, 1, 0, rom, sizeof rom, two);
    check(memcmp(one, two, sizeof one) != 0, "FD1094: the state changes what is read");
    memcpy(two, rom, sizeof two);
    fd1094_decrypt(key, 0, 0, two, sizeof two, two);
    check(!memcmp(one, two, sizeof one), "FD1094: in place");
    /* The same eight bytes as reset vectors and as instructions at the same place of another 64 KiB. */
    fd1094_decrypt(key, 0, 0x10000, rom, 16, two);
    check(memcmp(one, two, 8) && !memcmp(one + 8, two + 8, 8), "FD1094: the reset vectors have a rule of their own");
    printf("  fd1094 %08x\n", (unsigned)sum(one, sizeof one));
    check(sum(one, sizeof one) == FD1094_SUM, "FD1094: the pinned sum");
}

static void fd1089(void)
{
    static uint8_t flat[8192];
    for (int b = 0; b < 2; ++b) {
        unsigned twice = 0;
        for (unsigned k = 0; k < 256; ++k) {
            uint8_t in[2], opcode[2], data[2], seen[2][256] = {{0}};
            memset(flat, (int)k, sizeof flat);
            for (unsigned value = 0; value < 256; ++value) {
                const unsigned word = (value & 1) << 3 | (value & 2) << 5 | (value & 0xfc) << 8 | 0x0203;          /* the eight bits the chip changes, the others still */
                in[0] = (uint8_t)(word >> 8); in[1] = (uint8_t)word;
                fd1089_decrypt(flat, b, 0, in, 2, opcode, data);
                const uint8_t *const out[2] = {opcode, data};
                for (int n = 0; n < 2; ++n) {
                    const unsigned w = (unsigned)out[n][0] << 8 | out[n][1];
                    if ((w & 0x03b7) != 0x0203 || seen[n][(w >> 3 & 1) | (w >> 5 & 2) | (w >> 8 & 0xfc)]++) ++twice;
                    if (!k && w != word) ++twice;                                                                   /* key 0: not encrypted */
                }
            }
        }
        check(!twice, b ? "FD1089B: a permutation of eight bits for every key byte" : "FD1089A: a permutation of eight bits for every key byte");
        fd1089_decrypt(key, b, 0, rom, sizeof rom, one, two);
        check(memcmp(one, two, sizeof one) != 0, "FD1089: instructions and data read differently");
        fd1089_decrypt(key, b, 0x10000, rom, sizeof rom, three, four);
        check(memcmp(one, three, sizeof one) && memcmp(two, four, sizeof two), "FD1089: the same ROM reads otherwise 64 KiB further");
        printf("  fd1089%c %08x %08x\n", b ? 'b' : 'a', (unsigned)sum(one, sizeof one), (unsigned)sum(two, sizeof two));
        check(sum(one, sizeof one) == (b ? FD1089B_OPCODES : FD1089A_OPCODES) && sum(two, sizeof two) == (b ? FD1089B_DATA : FD1089A_DATA), "FD1089: the pinned sums");
    }
}

static void mc8123(void)
{
    static uint8_t flat[8192];
    unsigned twice = 0;
    for (unsigned k = 0; k < 256; ++k) {
        uint8_t seen[2][256] = {{0}};
        memset(flat, (int)k, sizeof flat);
        for (unsigned value = 0; value < 256; ++value) {
            uint8_t in = (uint8_t)value, opcode, data;
            mc8123_decrypt(flat, &in, 1, &opcode, &data);
            if (seen[0][opcode]++ || seen[1][data]++ || (k == 255 && (opcode != value || data != value))) ++twice;     /* key ff: not encrypted */
        }
    }
    check(!twice, "MC-8123: a permutation for every key byte");
    mc8123_decrypt(key, rom, sizeof rom, one, two);
    printf("  mc8123 %08x %08x\n", (unsigned)sum(one, sizeof one), (unsigned)sum(two, sizeof two));
    check(sum(one, sizeof one) == MC8123_OPCODES && sum(two, sizeof two) == MC8123_DATA, "MC-8123: the pinned sums");
}

/* --- the 8051 -------------------------------------------------------------------------------------------------------------------------- */
static uint8_t outside[256], pins = 0xff, code[4096];
static unsigned port_writes;
static uint64_t last_write;
static mcs51 cpu;
static uint8_t x_read(void *context, uint16_t address) { (void)context; return outside[address & 255]; }
static void x_write(void *context, uint16_t address, uint8_t value) { (void)context; outside[address & 255] = value; last_write = cpu.cycles; }
static uint8_t port_in(void *context, unsigned port) { (void)context; return port == 1 ? pins : 0xff; }
static void port_out(void *context, unsigned port, uint8_t value) { (void)context; (void)port; (void)value; ++port_writes; }
static const mcs51_board board = {x_read, x_write, port_in, port_out, NULL, NULL};
static void start(const uint8_t *program, size_t bytes)
{
    memset(code, 0, sizeof code);
    memcpy(code, program, bytes);
    mcs51_init(&cpu, &board, code);
    mcs51_reset(&cpu);
}
static void steps(unsigned count) { while (count--) mcs51_step(&cpu); }

static void arithmetic(void)
{
    static const uint8_t program[] = {
        0x74, 0x7f, 0x24, 0x01,                 /* MOV A,#7f  ADD A,#1: 80, overflow and half carry, no carry */
        0x34, 0x80,                             /* ADDC A,#80: 00, carry and overflow */
        0x94, 0x00,                             /* SUBB A,#0: ff, carry */
        0x74, 0x59, 0x24, 0x68, 0xd4,           /* BCD 59 + 68 = 127 */
        0x75, 0xf0, 0x0b, 0x74, 0xfb, 0x84,     /* 251 / 11 = 22, 9 */
        0x75, 0xf0, 0x40, 0x74, 0x10, 0xa4,     /* 16 x 64 = 400h */
        0x78, 0x30, 0x76, 0x0c, 0x74, 0xa5, 0xd6, 0xc4};        /* MOV R0,#30  MOV @R0,#0c  MOV A,#a5  XCHD A,@R0  SWAP A */
    start(program, sizeof program);
    steps(2); check(cpu.a == 0x80 && (cpu.psw & 0xc4) == 0x44 && (cpu.psw & 1), "8051: ADD");
    steps(1); check(cpu.a == 0x00 && (cpu.psw & 0xc4) == 0x84 && !(cpu.psw & 1), "8051: ADDC");
    steps(1); check(cpu.a == 0xff && (cpu.psw & 0x80), "8051: SUBB");
    steps(3); check(cpu.a == 0x27 && (cpu.psw & 0x80), "8051: DA A");
    steps(3); check(cpu.a == 22 && cpu.b == 9 && !(cpu.psw & 0x84), "8051: DIV");
    steps(3); check(cpu.a == 0x00 && cpu.b == 4 && (cpu.psw & 0x84) == 4, "8051: MUL");
    steps(5); check(cpu.ram[0x30] == 0x05 && cpu.a == 0xca, "8051: XCHD and SWAP");
}

static void bits_and_outside(void)
{
    static const uint8_t program[] = {
        0xd2, 0x03, 0x20, 0x03, 0x02, 0x00, 0x00,               /* SETB 20.3  JB 20.3,+2 */
        0xa2, 0x92, 0xb2, 0x97,                                 /* MOV C,P1.2  CPL P1.7: the latch is read, not the pins */
        0x90, 0x12, 0x34, 0x74, 0x99, 0xf0, 0x79, 0x34, 0xe3,   /* MOV DPTR  MOV A  MOVX @DPTR,A  MOV R1,#34  MOVX A,@R1 */
        0xc0, 0xe0, 0xd0, 0x40, 0x12, 0x00, 0x1e, 0x00, 0x80, 0xfe, 0x22};      /* PUSH A  POP 40  LCALL 1e  ... RET */
    start(program, sizeof program);
    pins = 0xfb;
    steps(2); check(cpu.ram[0x20] == 8 && cpu.pc == 7, "8051: a bit of the RAM, a jump on it");
    steps(2); check(!(cpu.psw & 0x80) && cpu.port[1] == 0x7f, "8051: pins for a read, the latch for a change");
    steps(3); check(outside[0x34] == 0x99, "8051: MOVX write");
    outside[0x34] = 0x55;
    steps(2); check(cpu.a == 0x55, "8051: MOVX read");
    steps(2); check(cpu.ram[0x40] == 0x55 && cpu.sp == 7, "8051: PUSH and POP");
    steps(1); check(cpu.pc == 0x1e && cpu.sp == 9, "8051: LCALL");
    steps(1); check(cpu.pc == 0x1b && cpu.sp == 7, "8051: RET");
}

static void interrupts(void)
{
    static uint8_t program[0x60];
    static const uint8_t main_part[] = {0x75, 0x88, 0x01, 0x75, 0xa8, 0x83, 0x75, 0x89, 0x01, 0x75, 0x8c, 0xff, 0x75, 0x8a, 0xf0, 0xd2, 0x8c, 0x80, 0xfe};
    /* /INT0 on its edge, both interrupts on, timer 0 in 16 bits from fff0, TR0, then a loop. Each handler counts in the RAM. */
    program[0] = 0x80; program[1] = 0x3e;
    program[3] = 0x05; program[4] = 0x30; program[5] = 0x32;
    program[0x0b] = 0x05; program[0x0c] = 0x31; program[0x0d] = 0x32;
    memcpy(program + 0x40, main_part, sizeof main_part);
    start(program, sizeof program);
    steps(7);                                                   /* up to SETB TR0, whose own cycle counts already */
    const uint64_t from = cpu.cycles;
    while (!cpu.ram[0x31] && cpu.cycles < from + 100) mcs51_step(&cpu);
    check(cpu.ram[0x31] == 1 && cpu.cycles - from >= 15 && cpu.cycles - from <= 21, "8051: timer 0 asks after its sixteen counts");
    mcs51_set_int(&cpu, 0, 1);
    steps(20); check(cpu.ram[0x30] == 1 && !cpu.active, "8051: an edge is one interrupt");
    mcs51_set_int(&cpu, 0, 0); steps(5); check(cpu.ram[0x30] == 1, "8051: the line's end is none");
    mcs51_set_int(&cpu, 0, 1);
    static uint8_t block[MCS51_STATE_BYTES], again[MCS51_STATE_BYTES];
    mcs51_state_get(&cpu, block);
    steps(50);
    mcs51 ended = cpu;
    memset(&cpu, 0x5a, sizeof cpu); cpu.board = &board; cpu.rom = code;
    check(mcs51_state_set(&cpu, block), "8051: the state is taken");
    steps(50);
    mcs51_state_get(&cpu, block); mcs51_state_get(&ended, again);
    check(!memcmp(block, again, sizeof block) && cpu.ram[0x30] == 2, "8051: a restored controller goes on like the saved one");
    block[24 + 128 + 22] = 9; check(!mcs51_state_set(&cpu, block), "8051: a damaged state is refused");
}

/* --- the 8048 -------------------------------------------------------------------------------------------------------------------------- */
static uint8_t small[1024], converter, expanded[4];
static mcs48 chip;
static uint8_t bus(void *context) { (void)context; return 0x5c; }
static uint8_t test1(void *context) { (void)context; return 0; }
static uint8_t port2(void *context) { (void)context; return 0xd7; }
static void port1(void *context, uint8_t value) { (void)context; converter = value; }
static void expander(void *context, unsigned port, uint8_t value) { (void)context; expanded[port] = value; }
static const mcs48_board small_board = {bus, test1, port2, port1, expander, NULL};
static void eight(unsigned count) { while (count--) mcs48_step(&chip); }
static void the_8048(void)
{
    static const uint8_t program[] = {
        0x04, 0x10, 0, 0x64, 0x00, 0, 0, 0x64, 0x08,            /* JMP 010; the interrupts jump to 300 and 308 */
        0, 0, 0, 0, 0, 0, 0,
        0x23, 0x8f, 0x03, 0x92,                                 /* 10: MOV A,#8f  ADD A,#92: 21, both carries */
        0x57,                                                   /* DA A: 87 */
        0x39, 0x08,                                             /* OUTL P1,A  INS A,BUS */
        0x3d, 0x8d, 0x0a,                                       /* MOVD P5,A (c)  ORLD P5,A  IN A,P2 (its latch still reads the data sent: 0c) */
        0xb8, 0x20, 0xb0, 0x55, 0x10, 0xf0,                     /* MOV R0,#20  MOV @R0,#55  INC @R0  MOV A,@R0 */
        0xbb, 0x03, 0xeb, 0x22,                                 /* MOV R3,#3  22: DJNZ R3,22 */
        0x14, 0x30, 0x04, 0x26,                                 /* CALL 030  26: JMP 026 */
        0, 0, 0, 0, 0, 0, 0, 0,
        0x05, 0x23, 0xff, 0x62, 0x55, 0x25, 0x83};              /* 30: EN I  MOV A,#ff  MOV T,A  STRT T  EN TCNTI  RET */
    memset(small, 0, sizeof small);
    memcpy(small, program, sizeof program);
    small[0x300] = 0x18; small[0x301] = 0x93;                   /* INC R0  RETR */
    small[0x308] = 0x19; small[0x309] = 0x93;                   /* INC R1  RETR */
    mcs48_init(&chip, &small_board, small);
    check(converter == 0xff, "8048: the reset lets port 1 go high");
    eight(3); check(chip.a == 0x21 && (chip.psw & 0xc0) == 0xc0, "8048: ADD");
    eight(1); check(chip.a == 0x87 && chip.psw & 0x80, "8048: DA A");
    eight(2); check(converter == 0x87 && chip.a == 0x5c, "8048: port 1 and the bus");
    eight(2); check(expanded[1] == 0x0c, "8048: the expander");
    eight(1); check((chip.a & 0xf0) == 0xd0, "8048: the high pins of port 2");
    eight(4); check(chip.ram[0x20] == 0x56 && chip.a == 0x56, "8048: the RAM through a register");
    eight(4); check(chip.ram[3] == 0, "8048: DJNZ");
    eight(1); check(chip.pc == 0x30 && (chip.psw & 7) == 1, "8048: CALL");
    chip.ram[0] = chip.ram[1] = 0;
    eight(6); check(!(chip.psw & 7), "8048: RET");
    const uint64_t from = chip.cycles;
    while (!chip.ram[1] && chip.cycles < from + 100) mcs48_step(&chip);
    check(chip.ram[1] == 1 && chip.cycles - from > 20 && chip.cycles - from < 40, "8048: the timer counts one for 32 cycles and interrupts");
    eight(2);
    mcs48_set_irq(&chip, 1); eight(2); mcs48_set_irq(&chip, 0); eight(3);
    check(chip.ram[0] == 1 && !chip.serving, "8048: the interrupt pin");
    static uint8_t block[MCS48_STATE_BYTES], again[MCS48_STATE_BYTES];
    mcs48_state_get(&chip, block);
    eight(200);
    mcs48 ended = chip;
    memset(&chip, 0x5a, sizeof chip); chip.board = &small_board; chip.rom = small;
    check(mcs48_state_set(&chip, block), "8048: the state is taken");
    eight(200);
    mcs48_state_get(&chip, block); mcs48_state_get(&ended, again);
    check(!memcmp(block, again, sizeof block), "8048: a restored controller goes on like the saved one");
    mcs48_set_reset(&chip, 1);
    const uint64_t held = chip.instructions;
    eight(5); check(chip.instructions == held && !chip.pc, "8048: nothing runs in reset");
}

int main(void)
{
    for (size_t n = 0; n < sizeof key; ++n) key[n] = random_byte();
    for (size_t n = 0; n < sizeof rom; ++n) rom[n] = random_byte();
    fd1094(); fd1089(); mc8123();
    arithmetic(); bits_and_outside(); interrupts(); the_8048();
    printf(failures ? "%d failures\nFAIL\n" : "PASS\n", failures);
    return failures != 0;
}
