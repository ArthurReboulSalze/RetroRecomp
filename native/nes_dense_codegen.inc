/* Private NESRecomp generator extension, included by nes_codegen.py.
 *
 * Compile every physical PRG byte, irrespective of the CPU slot in which a
 * mapper exposes it: each position runs the native body of the opcode it
 * holds, one body per opcode the ROM contains (256 at most), with the opcode
 * fixed and the operands read on the live bus with their own cycles. There is
 * no opcode decoder or interpreter call in this generated path. Bus cycles
 * still run through the normal CPU/PPU/APU helpers (docs/UPGRADES.md has the
 * measurements against the former per-operand bodies).
 *
 * A body ends after one instruction. Dispatch rechecks the live bank, so a
 * mapper write, interrupt, or jump cannot continue in an obsolete mapping.
 * Discovered hot paths retain the upstream multi-instruction native blocks.
 */

/* The per-opcode bodies' bus cycles, one out-of-line copy shared by every
 * body instead of one inlined copy per access (the same calls in the same
 * order): measured a little faster than inlined on Super Mario Bros. The hot
 * blocks keep theirs inlined (shared, they ran 1.5 % slower for 29 KB).
 * The interpreter-mode bodies only read and write (cpu_read_rom and
 * cpu_fetch_rom are compiled-block helpers). */
#define DENSE_BUS_DECLARATIONS \
    "#if defined(_MSC_VER) && !defined(__clang__)\n" \
    "#define RR_NES_DENSE_BUS __declspec(noinline)\n" \
    "#else\n" \
    "#define RR_NES_DENSE_BUS __attribute__((noinline))\n" \
    "#endif\n" \
    "RR_NES_DENSE_BUS uint8_t rr_nes_dense_read(uint16_t addr, unsigned f);\n" \
    "RR_NES_DENSE_BUS void rr_nes_dense_write(uint16_t addr, uint8_t value, unsigned f);\n"
/* Written after `#include "cyc_recomp.h"` in the file of the per-opcode bodies
 * (nes_live_codegen.inc), so that they call the shared copies. */
#define DENSE_BUS_REMAP \
    DENSE_BUS_DECLARATIONS \
    "#define cpu_read rr_nes_dense_read\n" \
    "#define cpu_write rr_nes_dense_write\n"

/* The physical PRG position i (bank << 12 | offset) of the ROM. */
static uint8_t prg_at(const Program *p, uint32_t i) {
    return prg_byte(p, i >> SLOT_SHIFT, i & (SLOT_SIZE - 1));
}

/* The opcodes the PRG holds (one body each); returns how many. */
static unsigned rom_opcodes_used(const Program *p, bool used[256]) {
    unsigned count = 0;
    for (uint32_t i = 0; i < p->banks * SLOT_SIZE; i++) {
        uint8_t op = prg_at(p, i);
        count += !used[op];
        used[op] = true;
    }
    return count;
}

static void emit_dense_rom(const Program *p, FILE *main_file, const char *prefix) {
    fprintf(main_file, "static void live_step(uint16_t pc);\n");
    uint32_t positions = p->banks * SLOT_SIZE;
    bool used[256] = {0};
    unsigned count = rom_opcodes_used(p, used);

    /* The shared bus cycles, and the entry of a ROM position: its opcode
     * fetch, then the body of that opcode (emit_live_native writes one per
     * opcode the PRG holds, from the same template as for RAM entries). */
    char path[512];
    snprintf(path, sizeof(path), "generated/%s_cyc_dense_000.c", prefix);
    FILE *f = open_out(path);
    fprintf(f, "/* Shared bus cycles and the ROM entry of the native bodies. Generated, do not edit. */\n"
               "#include \"cyc_recomp.h\"\n\n" DENSE_BUS_DECLARATIONS
               "uint8_t rr_nes_dense_read(uint16_t addr, unsigned f) { return cpu_read(addr, f); }\n"
               "void rr_nes_dense_write(uint16_t addr, uint8_t value, unsigned f) { cpu_write(addr, value, f); }\n"
               "\n"
               "extern void (*const cyc_live_bodies[256])(void);\n"
               "void rr_nes_dense_run(uint8_t opcode) {\n"
               "    if (cpu_fetch_rom(cpu.pc, opcode)) { cpu_interrupt(false); return; }\n"
               "    cyc_live_bodies[opcode]();\n"
               "}\n");
    fclose(f);

    /* The opcode byte of every physical position, read by the conversion:
     * it selects the body (never decoded at run time); shared with live_step. */
    fprintf(main_file, "void rr_nes_dense_run(uint8_t opcode);\n"
                       "static const uint8_t rr_nes_rom_opcodes[%u] = {", positions);
    for (uint32_t i = 0; i < positions; i++)
        fprintf(main_file, "%s%u,", i % 32 ? "" : "\n    ", prg_at(p, i));
    fprintf(main_file,
        "\n};\n\n"
        "static bool dense_has(uint16_t pc) {\n"
        "    unsigned bank; return rr_nes_rom_bank4(pc, &bank) && bank < %uu;\n"
        "}\n"
        "static void dense_step(uint16_t pc) {\n"
        "    if (pc < 0x8000) { live_step(pc); return; }\n"
        "    rr_nes_dense_run(rr_nes_rom_opcodes[(hw_prg_bank4(pc) << 12) | (pc & 0xFFF)]);\n"
        "}\n\n", p->banks);
    printf("[NESRecomp] Native PRG ROM positions: %u/%u; %u shared native bodies\n",
           p->prg_len, p->prg_len, count);
}
