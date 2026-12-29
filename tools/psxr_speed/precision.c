/* precision <thousands of instructions> <seed>: random instructions of a small console, each told to PGXP as translated code tells it (the PGXP_ names of
 * psxr_translated.h; built with RR_REFERENCE, the engine's own calls). A line for every thousand: a digest of all that PGXP's readers answer, after each
 * instruction for one word, and for every word and register at the end of the line. The two builds must say the same. tools/psxr_speed_selftest.py. */
#include "psxr_translated.h"
#include "pgxp.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
uint32_t g_psx_ram_mask = 0x1FFFFFu, g_psx_ram_size = 0x200000u;
uint32_t psx_host_read_word(uint32_t addr) { (void)addr; return 0; }                       /* asked for by parts of the file that nothing here calls */
int psx_mod_gpu_dma_memory_contains(uint32_t address, uint32_t bytes) { (void)address; (void)bytes; return 0; }
/* The engine's guess by position: answers for some words, so that « no place » and « a known place » are told apart. */
static int guess(uint32_t packed, int32_t *x, int32_t *y) {
    if (packed * 2654435761u >> 30) return 0;
    *x = (int32_t)((uint32_t)(int16_t)packed << 16) + 0x3000; *y = (int32_t)(packed & 0xFFFF0000u) + 0x5000;
    return 1;
}
int gte_geometry_correction_lookup(uint32_t packed, int32_t *x, int32_t *y) { return guess(packed, x, y); }
int gte_geometry_correction_lookup_probe(uint32_t packed, int32_t *x, int32_t *y) { return guess(packed, x, y); }

static uint64_t s = 0x9E3779B97F4A7C15ull, h = 1;
static uint32_t R(uint32_t n) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)((s >> 20) % n); }
static void put(uint64_t v) { h = (h ^ v) * 0x100000001B3ull; h ^= h >> 29; }
enum { REGISTERS = 7, WORDS = 20 };
static uint32_t r[34], gte[32], control[32], memory[WORDS];
static CPUState console, *const cpu = &console;
static uint32_t address(unsigned i) { return i < 14 ? 0x80010000u + 4u * i : i < 18 ? 0x1F800020u + 4u * i : 0x1F000100u + 4u * i; }     /* the last: neither memory nor scratchpad */
static void ask(unsigned i) {
    const uint32_t w = memory[i], a = address(i);
    const int32_t x = (int32_t)(w << 21) >> 21, y = (int32_t)(w << 5) >> 21;
    int32_t px = 0, py = 0; uint16_t z = 0;
    put((uint64_t)pgxp_get_precise_vertex(a, w, x, y, &px, &py, &z)); put((uint32_t)px); put((uint32_t)py); put(z);
    px = py = 0; z = 0;
    if (pgxp_load_precise_word(a, w, &px, &py, &z)) { put(1); put((uint32_t)px); put((uint32_t)py); put(z); }
}
static uint32_t extended(unsigned op, uint32_t v) { return op == 0x20 ? (uint32_t)(int8_t)v : op == 0x21 ? (uint32_t)(int16_t)v : op == 0x24 ? (v & 0xFF) : op == 0x25 ? (v & 0xFFFF) : v; }
static int in;                          /* within a render pass, which puts everything back at its end */
static void step(void) {
    const uint32_t rs = R(REGISTERS), rt = R(REGISTERS), rd = R(REGISTERS), a = r[rs], b = r[rt];
    switch (R(12)) {
    case 0: case 1: {                                               /* a load; an unaligned one of a whole word too */
        static const uint8_t ops[] = {0x23, 0x23, 0x23, 0x21, 0x25, 0x20, 0x24, 0x22, 0x26};
        const unsigned op = ops[R(9)], i = R(WORDS), at = op == 0x22 ? 3 : op == 0x26 || op == 0x23 ? 0 : op == 0x21 || op == 0x25 ? 2 * R(2) : R(4);
        const uint32_t v = extended(op, op == 0x22 || op == 0x26 ? memory[i] : memory[i] >> 8 * at);
        if (rt) r[rt] = v;
        PGXP_LOAD(op << 26 | rs << 21 | rt << 16, address(i) + at, v);
    } break;
    case 2: case 3: {                                               /* a store */
        static const uint8_t ops[] = {0x2B, 0x2B, 0x2B, 0x29, 0x29, 0x28, 0x2A, 0x2E};
        const unsigned op = ops[R(8)], i = R(WORDS), at = op == 0x2A ? 3 : op == 0x29 ? 2 * R(2) : op == 0x28 ? R(4) : 0;
        const uint32_t mask = op == 0x29 ? 0xFFFFu << 8 * at : op == 0x28 ? 0xFFu << 8 * at : ~0u;
        memory[i] = (memory[i] & ~mask) | ((op == 0x29 || op == 0x28 ? b << 8 * at : b) & mask);
        PGXP_STORE(op << 26 | rs << 21 | rt << 16, address(i) + at, b);
        ask(i);
    } break;
    case 4: case 5: {                                               /* two registers */
        static const uint8_t functs[] = {0x21, 0x21, 0x23, 0x25, 0x25, 0x25, 0x24, 0x26, 0x27, 0x2A, 0x10, 0x12, 0x11, 0x13};
        const unsigned f = functs[R(14)]; uint32_t v = f == 0x21 ? a + b : f == 0x23 ? a - b : f == 0x25 ? a | b : f == 0x24 ? a & b : f == 0x26 ? a ^ b : f == 0x27 ? ~(a | b) : (uint32_t)((int32_t)a < (int32_t)b);
        if (f == 0x10) v = r[32]; else if (f == 0x12) v = r[33]; else if (f == 0x11) v = r[32] = a; else if (f == 0x13) v = r[33] = a;
        if (rd && (f & 0x3D) != 0x11) r[rd] = v;
        PGXP_ALU(rs << 21 | rt << 16 | rd << 11 | f, v, f < 0x20 ? v : a, f < 0x20 ? 0 : b);
    } break;
    case 6: {                                                       /* a shift */
        static const uint8_t functs[] = {0, 2, 3, 4, 6, 7};
        const unsigned f = functs[R(6)], by = R(2) ? 16 : R(32); const uint32_t v = (f & 3) == 0 ? b << by : (f & 3) == 2 ? b >> by : (uint32_t)((int32_t)b >> by);
        if (rd) r[rd] = v;
        PGXP_ALU(rt << 16 | rd << 11 | (f < 4 ? by << 6 : 0) | f, v, b, by);
    } break;
    case 7: case 8: {                                               /* an immediate */
        static const uint8_t ops[] = {0x09, 0x09, 0x0F, 0x0C, 0x0D, 0x0E, 0x0A, 0x10};
        const unsigned op = ops[R(8)]; const uint32_t imm = R(3) ? R(4) : R(65536), wide = (uint32_t)(int16_t)imm;
        const uint32_t v = op == 9 ? a + wide : op == 0x0F ? imm << 16 : op == 0x0C ? a & imm : op == 0x0D ? a | imm : op == 0x0E ? a ^ imm : op == 0x0A ? (uint32_t)((int32_t)a < (int32_t)wide) : imm;
        if (rt) r[rt] = v;
        PGXP_ALU(op << 26 | rs << 21 | rt << 16 | imm, v, op == 0x0F || op == 0x10 ? 0 : a, op == 9 || op == 0x0A ? wide : imm);
    } break;
    case 9: {                                                       /* a product or a quotient */
        const unsigned f = 0x18 + R(4); r[33] = a * (b & 255); r[32] = R(3) ? 0 : a;
        PGXP_MULDIV(rs << 21 | rt << 16 | f, r[32], r[33], a, b);
    } break;
    case 10: {                                                      /* the GTE: moves, and now and then a point it projected */
        const unsigned g = R(3) ? 12 + R(4) : R(32), i = R(WORDS);
        switch (R(8)) {
        case 0: case 1: case 2: {
            const uint32_t packed = (R(200) & 0x7FF) | (R(200) & 0x7FF) << 16;
            gte[12] = gte[13]; gte[13] = gte[14]; gte[14] = gte[15] = packed;
            pgxp_gte_push_sxy((int32_t)((packed & 0xFFFFu) << 16 | R(65536)), (int32_t)((packed & 0xFFFF0000u) | R(65536)), (uint16_t)R(4000), packed);
        } break;
        case 3: if (rt) r[rt] = gte[g]; PGXP_COP2(0x12u << 26 | rt << 16 | g << 11, gte[g], 0); break;
        case 4: gte[g] = b; if (g == 15 || g == 14) gte[14] = gte[15] = b; PGXP_COP2(0x12u << 26 | 4u << 21 | rt << 16 | g << 11, b, 0); break;
        case 5: gte[g] = memory[i]; if (g == 15 || g == 14) gte[14] = gte[15] = gte[g]; PGXP_COP2(0x32u << 26 | g << 16, gte[g], address(i)); break;
        case 6: memory[i] = gte[g]; PGXP_COP2(0x3Au << 26 | g << 16, gte[g], address(i)); ask(i); break;
        default: if (R(2)) { control[g] = b; PGXP_COP2(0x12u << 26 | 6u << 21 | rt << 16 | g << 11, b, 0); } else { if (rt) r[rt] = control[g]; PGXP_COP2(0x12u << 26 | 2u << 21 | rt << 16 | g << 11, control[g], 0); }
        }
    } break;
    default:                                                        /* what is not an instruction */
        if (!R(40)) { const unsigned i = R(WORDS); memory[i] = R(2) ? memory[i] : R(1u << 27); pgxp_invalidate_word(address(i)); }
        else if (!R(4000)) pgxp_invalidate_all();
        else if (!R(4000)) { if (!in) { pgxp_set_cpu_mode(!pgxp_cpu_mode()); if (pgxp_cpu_mode()) pgxp_invalidate_all(); } }      /* as ours does by itself; never within a pass */
        else if (!R(4000)) { static int off; off = !off; if (off) pgxp_suppress_begin(); else pgxp_suppress_end(); }
        else if (!R(4000)) { static uint32_t kr[34], kg[32], kc[32], km[WORDS]; in = !in;
            if (in) { memcpy(kr, r, sizeof r); memcpy(kg, gte, sizeof gte); memcpy(kc, control, sizeof control); memcpy(km, memory, sizeof memory); pgxp_checkpoint_begin(); }
            else { memcpy(r, kr, sizeof r); memcpy(gte, kg, sizeof gte); memcpy(control, kc, sizeof control); memcpy(memory, km, sizeof memory); pgxp_checkpoint_rollback(); } }
    }
}
int main(int argc, char **argv) {
    const int total = argc > 1 ? atoi(argv[1]) : 1000;
    unsigned placed = 0;
    if (argc > 2) s ^= strtoull(argv[2], 0, 0) * 0xBF58476D1CE4E5B9ull;
    pgxp_set_enabled(1);
    for (int k = 0; k < total; ++k) {
        for (int i = 0; i < 1000; ++i) { __attribute__((unused)) int _psx_cyc_bb_guard = 1; step(); }
        for (unsigned i = 0; i < WORDS; ++i) {
            int32_t x, y; uint16_t z; ask(i);
            placed += pgxp_load_precise_word(address(i), memory[i], &x, &y, &z) != 0;
        }
        for (unsigned i = 0; i < 3; ++i) { int32_t x = 0, y = 0; put((uint64_t)pgxp_get_gte_sxy_checked(i, gte[12 + i], 1, &x, &y)); put((uint32_t)x); put((uint32_t)y); }
        printf("%d %016llx\n", k, (unsigned long long)h);
    }
    fprintf(stderr, "%u places\n", placed);
    return 0;
}
