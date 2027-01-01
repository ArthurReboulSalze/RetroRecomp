/* breaks: small programs with a BREAK of their own and a handler (breaks.h, written by tools/psxr_break_selftest.py), each run through PSXRecomp's translated code with
 * native/psxr_machine/psxr_break.h, then through its interpreter alone, under three values of the status register. Prints for each: how the translated BREAK was answered, where a
 * handler that went elsewhere was left, whether the processor and the memory end the same, how many instructions each way counted for the handler, and what an answer left behind. Retro-Recomp's own code (MIT). */
#define psx_break_enter_guest_vector rr_enter          /* the real ones below: around.c's answer no */
#define psx_rfe_mark_escape rr_mark
#include "../src/dirty_ram_interp.c"
#include "psx_break_vector.h"
#include <stdio.h>
#include <string.h>
#include "breaks.h"             /* COUNT, WORDS, BASE, programs[COUNT][WORDS], vectors[COUNT][4], code[COUNT] */
unsigned called;
enum { RAM = 1 << 21, STOP = 0xBFC01230, LIMIT = 20000 };
static uint8_t *at(uint32_t a) { return memory_get_ram_ptr() + (a & (RAM - 1)); }
uint8_t psx_read_byte(uint32_t a) { return *at(a); }
uint16_t psx_read_half(uint32_t a) { uint16_t v; memcpy(&v, at(a), 2); return v; }
uint32_t psx_read_word(uint32_t a) { uint32_t v; memcpy(&v, at(a), 4); return v; }
void psx_write_byte(uint32_t a, uint8_t v) { *at(a) = v; }
void psx_write_half(uint32_t a, uint16_t v) { memcpy(at(a), &v, 2); }
void psx_write_word(uint32_t a, uint32_t v) { memcpy(at(a), &v, 4); }
int psx_syscall(CPUState *cpu, uint32_t kind) { (void)kind; cpu->pc = STOP; return 1; }       /* a call of the system ends the program here, on both ways */
int rr_enter(CPUState *cpu, uint32_t pc) { return psx_break_vector_enter(cpu, pc, 0); }
void psx_unknown_dispatch(CPUState *cpu, uint32_t address, uint32_t place) { (void)address; (void)place; cpu->pc = STOP; called = 9; }     /* where the translator gave up: an instruction that does not exist */
void rr_mark(void) { g_rfe_escape_pending = 1; }
extern int (*g_psx_func_override_hook)(CPUState *cpu, uint32_t place);
static int given_out;                  /* a call of the handler's was handed to translated code */
static int outside(CPUState *cpu, uint32_t place) { (void)cpu; (void)place; given_out = 1; return 0; }
static int answer, answers[3], left_behind;
static uint32_t left;
int rr_own_break(CPUState *cpu, uint32_t code, uint32_t pc) {               /* as psxr_main.c has it */
    (void)code;
    answer = rr_answer_break(cpu, pc);
    if (answer == RR_BREAK_ANSWERED && (cpu->pc || g_rfe_escape_pending)) left_behind = 1;
    ++answers[answer];
    if (answer == RR_BREAK_LEFT && !left) left = cpu->pc;
    return answer == RR_BREAK_LEFT;
}
static void begin(CPUState *cpu, unsigned n, uint32_t status) {
    memset(at(0), 0, RAM);
    memcpy(at(BASE), programs, sizeof programs);
    memcpy(at(0x80), vectors[n], sizeof vectors[n]);
    memset(cpu, 0, sizeof *cpu);
    for (int r = 1; r < 32; ++r) cpu->gpr[r] = 0x01010101u * (unsigned)r;
    cpu->gpr[29] = 0x801FF000u; cpu->gpr[31] = STOP;
    cpu->cop0[12] = status; dirty_ram_ld_delay_discard();
    cpu->read_byte = psx_read_byte; cpu->read_half = psx_read_half; cpu->read_word = psx_read_word;
    cpu->write_byte = psx_write_byte; cpu->write_half = psx_write_half; cpu->write_word = psx_write_word;
}
/* The interpreter alone, from `pc` to the return of the program; 0 when it does not come to it. */
static uint64_t handled;                /* the instructions of the handler, the vector's with them */
static int interpret(CPUState *cpu, uint32_t pc) {
    for (int step = 0; pc != STOP && step < LIMIT; ++step) {
        uint32_t next = 0;
        cpu->pc = 0;
        const int in_handler = (pc & 0x1FFFFFFF) < 0x100 || (pc - BASE) / 4u % WORDS >= WORDS / 2;
        const uint64_t slots = g_dirty_ram_insns_run;
        pc = exec_one_fetched(cpu, pc, psx_read_word(pc), &next) ? cpu->pc : next;
        if (in_handler) handled += 1 + g_dirty_ram_insns_run - slots;
        if (called || (pc & 0x1FC00000) == 0x1FC00000 && pc != STOP) return 0;
    }
    dirty_ram_ld_delay_flush(cpu);
    return pc == STOP;
}
int main(void) {
    static CPUState one, other;
    static uint8_t held[RAM];
    static const uint32_t statuses[] = {0x40000401u, 0x40000405u, 0x40000404u};        /* the interrupts open, were open before too, closed */
    g_psx_func_override_hook = outside;
    for (unsigned n = 0; n < COUNT; ++n) for (unsigned s = 0; s < 3; ++s) {
        const uint32_t base = BASE + 4u * WORDS * n;
        begin(&one, n, statuses[s]);
        given_out = left_behind = 0; g_rfe_escape_pending = 0;
        called = 0; left = 0; answers[0] = answers[1] = answers[2] = 0;
        g_precise_mode = 0;                         /* as in a game: the file under test asks for what it needs */
        const uint64_t from = g_dirty_ram_insns_run;
        code[n](&one);
        g_precise_mode = 1;
        const unsigned counted = (unsigned)(g_dirty_ram_insns_run - from);
        dirty_ram_ld_delay_flush(&one);
        const int ended = answers[RR_BREAK_LEFT] ? interpret(&one, one.pc) : 1;        /* as the console's dispatcher goes on from there */
        memcpy(held, at(0), RAM);
        begin(&other, n, statuses[s]);
        called = 0; handled = 0;
        const int there = interpret(&other, base);
        const int same = !memcmp(one.gpr, other.gpr, sizeof one.gpr) && one.hi == other.hi && one.lo == other.lo && one.cop0[12] == other.cop0[12] && !memcmp(held, at(0), RAM);
        printf("%u %08X %d %d %d %08X %d %d %s %08X %u %u %d\n", n, statuses[s], answers[0], answers[1], answers[2], left - base < 4u * WORDS ? left - base : left, ended, there, same ? "same" : "apart", one.gpr[2], counted, (unsigned)handled, left_behind | given_out << 1);
    }
    printf("done\n");
    return 0;
}
