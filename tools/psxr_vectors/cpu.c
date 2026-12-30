/* vectors <cases>: one instruction at a time through PSXRecomp's translated code, or (RR_INTERPRETER) through its interpreter, on a simulated bus that serves the bytes
 * the vector read and keeps the bytes written. tools/psxr_vector_selftest.py writes the cases and the program the translator was given, and judges what is printed:
 * a line for each case that differs, `<number> <what>`. The clock is not here: tools/psxr_speed_selftest.py. Retro-Recomp's own code (MIT). */
#ifdef RR_INTERPRETER
#include "../src/dirty_ram_interp.c"
#else
#include "psx_runtime.h"
typedef struct { uint32_t address; void (*code)(CPUState *); } Entry;
extern const Entry rr_entries[]; extern const unsigned rr_entry_count;
void dirty_ram_ld_delay_discard(void);
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* As the tool writes it: little-endian words. */
typedef struct {
    uint32_t number, pc, before, word, reads, writes;           /* before: the load that is still on its way (0: none); word: the instruction */
    uint32_t r[32], hi, lo, want_r[32], want_hi, want_lo, want_pc, want_call;   /* want_pc 0: not looked at; want_call: 8 SYSCALL, 9 BREAK */
} Case;
typedef struct { uint32_t address, value; } Byte;
static Byte bytes[64], written[64];
static unsigned byte_count, written_count, bad_reads;
unsigned called;

/* The console's segments: the same place by its three names. */
static uint32_t place(uint32_t a) { return a < 0x80000000u ? a : a < 0xA0000000u ? a & 0x7FFFFFFFu : a < 0xC0000000u ? a & 0x1FFFFFFFu : a; }
static uint8_t get(uint32_t a) {
    a = place(a);
    for (unsigned n = written_count; n--;) if (written[n].address == a) return (uint8_t)written[n].value;
    for (unsigned n = 0; n < byte_count; ++n) if (bytes[n].address == a) return (uint8_t)bytes[n].value;
    ++bad_reads;
    return 0xEE;
}
static void put(uint32_t a, uint32_t value) {
    a = place(a);
    for (unsigned n = 0; n < written_count; ++n) if (written[n].address == a) { written[n].value = value & 255u; return; }
    if (written_count < 64) written[written_count++] = (Byte){a, value & 255u};
}
uint8_t psx_read_byte(uint32_t a) { return get(a); }
uint16_t psx_read_half(uint32_t a) { return (uint16_t)(get(a) | get(a + 1) << 8); }
uint32_t psx_read_word(uint32_t a) { return get(a) | get(a + 1) << 8 | get(a + 2) << 16 | (uint32_t)get(a + 3) << 24; }
void psx_write_byte(uint32_t a, uint8_t v) { put(a, v); }
void psx_write_half(uint32_t a, uint16_t v) { put(a, v); put(a + 1, v >> 8); }
void psx_write_word(uint32_t a, uint32_t v) { for (unsigned n = 0; n < 4; ++n) put(a + n, v >> 8 * n); }
int psx_syscall(CPUState *cpu, uint32_t code) { (void)code; called = 8; cpu->pc = 0; return 0; }

#ifdef RR_INTERPRETER
static uint32_t run(CPUState *cpu, const Case *c) {
    uint32_t next = 0;
    g_precise_mode = 1;                                                     /* a call goes to its target and no further: there is no code there */
    s_ld_pend_armed = 0;
    if (c->before) exec_one_fetched(cpu, c->pc - 4u, c->before, &next);
    cpu->pc = 0;
    const int moved = exec_one_fetched(cpu, c->pc, c->word, &next);        /* a branch runs its delay slot, a NOP here */
    const uint32_t where = moved ? cpu->pc : c->pc + 4u;
    exec_one_fetched(cpu, where, 0, &next);                                 /* a load lands */
    dirty_ram_ld_delay_flush(cpu);
    return where;
}
#else
static uint32_t run(CPUState *cpu, const Case *c) {
    unsigned low = 0, high = rr_entry_count;
    while (low < high) { const unsigned middle = (low + high) / 2; if (rr_entries[middle].address < c->pc) low = middle + 1; else high = middle; }
    if (low == rr_entry_count || rr_entries[low].address != c->pc) return 1;
    dirty_ram_ld_delay_discard();                                           /* the load on its way of the case before (runtime/src/dirty_ram_interp.c keeps it for translated code too) */
    cpu->pc = 0;
    rr_entries[low].code(cpu);
    return cpu->pc;
}
#endif

int main(int argc, char **argv) {
    FILE *f = argc == 2 ? fopen(argv[1], "rb") : NULL;
    if (!f) return 2;
    static CPUState cpu;
    Case c;
    unsigned total = 0, failed = 0;
    while (fread(&c, sizeof c, 1, f) == 1) {
        Byte wanted[64];
        if (c.reads > 64 || c.writes > 64 || fread(bytes, sizeof *bytes, c.reads, f) != c.reads || fread(wanted, sizeof *wanted, c.writes, f) != c.writes) return 3;
        byte_count = c.reads; written_count = bad_reads = called = 0;
        memset(&cpu, 0, sizeof cpu);
        memcpy(cpu.gpr, c.r, sizeof c.r);
        cpu.hi = c.hi; cpu.lo = c.lo;
        cpu.read_byte = psx_read_byte; cpu.read_half = psx_read_half; cpu.read_word = psx_read_word;
        cpu.write_byte = psx_write_byte; cpu.write_half = psx_write_half; cpu.write_word = psx_write_word;
        const uint32_t where = run(&cpu, &c);
        char what[256] = ""; size_t at = 0;
        for (int n = 0; n < 32; ++n) if (cpu.gpr[n] != c.want_r[n] && at < 200) at += (size_t)snprintf(what + at, sizeof what - at, " r%d=%08x,%08x", n, cpu.gpr[n], c.want_r[n]);
        if (cpu.hi != c.want_hi) at += (size_t)snprintf(what + at, sizeof what - at, " hi");
        if (cpu.lo != c.want_lo && at < 230) at += (size_t)snprintf(what + at, sizeof what - at, " lo");
        if (c.want_pc && where != c.want_pc && at < 230) at += (size_t)snprintf(what + at, sizeof what - at, " pc");
        if (called != c.want_call && at < 230) at += (size_t)snprintf(what + at, sizeof what - at, " call");
        /* A partial store (SWL, SWR) may read the word and write it whole: a byte given back as it was is no write. */
        unsigned stray = 0, missing = 0;
        for (unsigned n = 0; n < written_count; ++n) {
            unsigned k = 0;
            while (k < c.writes && wanted[k].address != written[n].address) ++k;
            if (k == c.writes) {
                unsigned b = 0;
                while (b < byte_count && bytes[b].address != written[n].address) ++b;
                stray += written[n].value != (b < byte_count ? bytes[b].value : 0xEEu);
            } else stray += wanted[k].value != written[n].value;
        }
        for (unsigned k = 0; k < c.writes; ++k) { unsigned n = 0; while (n < written_count && written[n].address != wanted[k].address) ++n; missing += n == written_count; }
        if ((stray || missing) && at < 230) at += (size_t)snprintf(what + at, sizeof what - at, " write");
        const uint32_t op = c.word >> 26;       /* LWL and LWR read the whole word, more than the vector tells: what they keep of it is in the register */
        if (bad_reads && !c.writes && op != 0x22u && op != 0x26u && at < 230) at += (size_t)snprintf(what + at, sizeof what - at, " read");
        if ((cpu.cop0[13] >> 2 & 31u) && at < 230) at += (size_t)snprintf(what + at, sizeof what - at, " raised=%u", cpu.cop0[13] >> 2 & 31u);
        ++total;
        if (at) { ++failed; printf("%u%s\n", c.number, what); }
    }
    printf("done %u %u\n", total, failed);
    return 0;
}
