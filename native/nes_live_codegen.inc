/* AOT bodies, one per opcode the PRG holds: every ROM position outside the
 * hot blocks (after its fetch, nes_dense_codegen.inc), observed RAM entries
 * and PPU-dependent ROM mappings. Opcode fetch happens once on the real bus;
 * operand reads retain their individual bus cycles. */
static void emit_live_native(const Program *p, FILE *main_file, const char *prefix) {
    bool used[256] = {0};
    rom_opcodes_used(p, used);
    char path[512];
    snprintf(path, sizeof(path), "generated/%s_cyc_live.c", prefix);
    FILE *f = open_out(path);
    fprintf(f, "/* AOT live-operand bodies. Generated, do not edit. */\n#include \"cyc_recomp.h\"\n" DENSE_BUS_REMAP);
    for (unsigned op = 0; op < 256; op++) {
        if (!used[op]) continue;
        Emit e = {0}; e.f = f; e.opcode = (uint8_t)op; /* p NULL: operands at run time */
        fprintf(f, "static void live_%02X(void) {\n    uint16_t pc = cpu.pc;\n    uint8_t b1 = 0, b2 = 0;\n", op);
        emit_body(&e);
        fprintf(f, "    (void)pc; (void)b1; (void)b2;\n}\n");
    }
    fprintf(f, "void (*const cyc_live_bodies[256])(void) = {\n");
    for (unsigned op = 0; op < 256; op++) {
        if (used[op]) fprintf(f, "    live_%02X,\n", op);
        else fprintf(f, "    0,\n");
    }
    fprintf(f, "};\n"); fclose(f);
    fprintf(main_file, "#include \"cyc_core.h\"\nextern void (*const cyc_live_bodies[256])(void);\n"
        "/* RR_NES_RAM_GUARD_BEGIN */\n"
        "static bool ram_guard(uint16_t pc, uint8_t op) { (void)pc; (void)op; return false; }\n"
        "/* RR_NES_RAM_GUARD_END */\n");
    /* rr_nes_rom_opcodes: emitted with the dense bodies, above. */
    fprintf(main_file,
        "static bool ram_has(uint16_t pc) {\n"
        "    uint8_t op; return rr_nes_ram_peek(pc, &op) && ram_guard(pc, op) && cyc_live_bodies[op];\n"
        "}\n"
        "static void live_step(uint16_t pc) {\n"
        "    uint64_t before = cyc_cycle_count();\n"
        "    hw_cycle_start(pc, HW_READ);\n"
        "    if (cyc_trace_enabled) cpu_trace_instruction(pc);\n"
        "    unsigned bank = 0; bool rom = rr_nes_rom_bank4(pc, &bank);\n"
        "    unsigned physical = (bank << 12) | (pc & 0xFFF);\n"
        "    uint8_t ignored; bool ram = rr_nes_ram_peek(pc, &ignored);\n"
        "    uint8_t op = hw_read(pc);\n"
        "    bool known = rom ? physical < %uu && rr_nes_rom_opcodes[physical] == op : ram && ram_guard(pc, op);\n"
        "    hw_cycle_finish(false);\n"
        "    if (cpu.do_nmi | cpu.do_irq | cpu.do_reset) { cpu_interrupt(false); return; }\n"
        "    rr_nes_note_ram(pc, op);\n"
        "    if (known && cyc_live_bodies[op]) cyc_live_bodies[op]();\n"
        "    else rr_nes_interp_fetched(pc, op, before, rom, bank);\n"
        "}\n\n", p->banks * SLOT_SIZE);
}
