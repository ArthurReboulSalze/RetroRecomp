/* programs: small random programs (programs.h, written by tools/psxr_translator_selftest.py), each run from several states through PSXRecomp's translated code and through its interpreter. Loads,
 * additions and branches alone, no store and no interrupt. Prints for each run that differs the program, the state, the registers apart (translated, interpreted) and the words the
 * interpreter ran, in order. Retro-Recomp's own code (MIT). */
#include "../src/dirty_ram_interp.c"
#include <stdio.h>
#include <string.h>
#include "programs.h"           /* COUNT, WORDS, programs[COUNT][WORDS], code[COUNT] */
unsigned called;
enum { STATES = 12, DATA = 64, START = 0x80010000, STOP = 0xBFC01230 };
static uint8_t data[DATA];
uint8_t psx_read_byte(uint32_t a) { return data[a % DATA]; }
uint16_t psx_read_half(uint32_t a) { return (uint16_t)(psx_read_byte(a) | psx_read_byte(a + 1) << 8); }
uint32_t psx_read_word(uint32_t a) { return psx_read_half(a) | (uint32_t)psx_read_half(a + 2) << 16; }
void psx_write_byte(uint32_t a, uint8_t v) { (void)a; (void)v; }
void psx_write_half(uint32_t a, uint16_t v) { (void)a; (void)v; }
void psx_write_word(uint32_t a, uint32_t v) { (void)a; (void)v; }
int psx_syscall(CPUState *cpu, uint32_t kind) { (void)kind; cpu->pc = 0; return 0; }
static uint32_t seed;
static uint32_t any(void) { seed = seed * 1664525u + 1013904223u; return seed >> 7; }
static void begin(CPUState *cpu, uint32_t with) {
    static const uint32_t edges[] = {0, 1, 0xFFFFFFFFu, 0x80000000u, 2, 0x7FFFFFFFu};
    memset(cpu, 0, sizeof *cpu);
    seed = with;
    for (int i = 0; i < DATA; ++i) data[i] = any() & 3 ? 0 : (uint8_t)any();
    for (int r = 1; r < 32; ++r) cpu->gpr[r] = any() & 1 ? edges[any() % 6] : any() << 8 ^ any();
    cpu->gpr[4] = 0x80100000u; cpu->gpr[31] = STOP;
    cpu->read_byte = psx_read_byte; cpu->read_half = psx_read_half; cpu->read_word = psx_read_word;
    cpu->write_byte = psx_write_byte; cpu->write_half = psx_write_half; cpu->write_word = psx_write_word;
}
int main(void) {
    static CPUState translated, interpreted;
    uint8_t *const memory = memory_get_ram_ptr();
    unsigned apart = 0;
    memcpy(memory + (START & 0x1FFFFF), programs, sizeof programs);
    g_precise_mode = 1;
    for (unsigned n = 0; n < COUNT; ++n) for (unsigned s = 0; s < STATES; ++s) {
        const uint32_t base = START + 4u * WORDS * n;
        begin(&translated, n * 131 + s + 1);
        dirty_ram_ld_delay_discard(); code[n](&translated); dirty_ram_ld_delay_flush(&translated);
        begin(&interpreted, n * 131 + s + 1);
        dirty_ram_ld_delay_discard(); uint32_t pc = base, next = 0, ran[256], steps = 0;
        while (pc != STOP && steps < 256) {
            if (pc - base >= 4u * WORDS) { printf("lost %u %08x\n", n, pc); return 1; }
            ran[steps++] = (pc - base) / 4;
            interpreted.pc = 0;
            pc = exec_one_fetched(&interpreted, pc, programs[n][(pc - base) / 4], &next) ? interpreted.pc : pc + 4;       /* a branch runs its slot with it */
        }
        dirty_ram_ld_delay_flush(&interpreted);
        if (!memcmp(translated.gpr, interpreted.gpr, sizeof translated.gpr)) continue;
        ++apart;
        printf("apart %u %u ;", n, s);
        for (int r = 0; r < 32; ++r) if (translated.gpr[r] != interpreted.gpr[r]) printf(" r%d=%08x,%08x", r, translated.gpr[r], interpreted.gpr[r]);
        printf(" ;");
        for (uint32_t i = 0; i < steps; ++i) printf(" %u", ran[i]);
        printf("\n");
    }
    printf("done %u runs, %u apart\n", (unsigned)COUNT * STATES, apart);
    return 0;
}
