/* The C interface of MAME's V60 core (sys32_v60.h). Original RetroRecomp code: MIT. */
#include "emu.h"
#include "v60.h"

Sys32V60Live sys32_v60_live;
Sys32V60Counts sys32_v60_counts;
void (*sys32_v60_note_interpreted)(uint32_t pc);

namespace {
machine_config config;
v60_device *cpu;
int stolen;
const Sys32V60Native *game;
const uint8_t *game_rom;

/* The step of the instruction at `pc`, or null. The program ROM shows at 000000-1FFFFF and, its first megabyte, at F00000-FFFFFF. */
inline Sys32V60Step step_at(uint32_t pc, const uint8_t *&code) {
    uint32_t offset = pc & 0xffffff;
    if (offset >= 0xf00000) offset &= 0xfffff;
    if (offset >= game->rom_bytes) return nullptr;
    const uint16_t *page = game->pages[offset >> 16];
    if (!page) return nullptr;
    code = game_rom + offset;
    return game->steps[page[offset & 0xffff]];
}

/* The core's own loop (v60.cpp, execute_run) with the native steps in it: the same clocks, the interrupt looked at between instructions. */
void run_native() {
    if (cpu->m_irq_line != CLEAR_LINE) cpu->v60_try_irq();
    while (cpu->m_icount > 0) {
        uint32_t pc = sys32_v60_live.reg[SYS32_V60_PC];
        cpu->m_PPC = pc;
        cpu->debugger_instruction_hook(pc);
        cpu->m_icount -= SYS32_V60_CLOCKS;
        const uint8_t *code;
        Sys32V60Step step = step_at(pc, code);
        if (step) {
            ++sys32_v60_counts.native;
            step(code);
        } else {
            ++sys32_v60_counts.interpreted;
            if (sys32_v60_note_interpreted) sys32_v60_note_interpreted(pc);
            uint32_t length = (cpu->*v60_device::s_OpCodeTable[cpu->m_pr8(pc)])();
            sys32_v60_live.reg[SYS32_V60_PC] += length;
        }
        if (cpu->m_irq_line != CLEAR_LINE) cpu->v60_try_irq();
    }
}

/* The flags live apart from the PSW in the core (its v60ReadPSW, an inline of v60.cpp). */
uint32_t read_psw() {
    uint32_t psw = cpu->m_reg[SYS32_V60_PSW] & 0xfffffff0;
    return psw | (cpu->m_flags.Z ? 1 : 0) | (cpu->m_flags.S ? 2 : 0) | (cpu->m_flags.OV ? 4 : 0) | (cpu->m_flags.CY ? 8 : 0);
}
}

extern "C" {

void sys32_v60_start(const Sys32V60Bus *bus) {
    static v60_device device(config, "maincpu", nullptr, 0);
    cpu = &device;
    cpu->program.bus = cpu->ports.bus = bus;
    cpu->ports.io = true;
    cpu->device_start();
}

void sys32_v60_native(const Sys32V60Native *native, const uint8_t *rom) {
    game = native;
    game_rom = rom;
}

void sys32_v60_reset(void) { cpu->device_reset(); }

int sys32_v60_run(int cycles) {
    stolen = 0;
    *cpu->icount = cycles;
    if (game) run_native();
    else cpu->execute_run();
    return cycles - *cpu->icount - stolen;
}

void sys32_v60_end_slice(void) {
    if (*cpu->icount > 0) {
        stolen += *cpu->icount;
        *cpu->icount = 0;
    }
}

int sys32_v60_left(void) { return *cpu->icount; }
void sys32_v60_set_irq(int asserted) { cpu->execute_set_input(0, asserted ? ASSERT_LINE : CLEAR_LINE); }

void sys32_v60_get(Sys32V60State *state) {
    for (int i = 0; i < SYS32_V60_REGISTERS; ++i) state->reg[i] = cpu->m_reg[i];
    state->reg[SYS32_V60_PSW] = read_psw();
    state->irq_line = cpu->m_irq_line;
    state->nmi_line = cpu->m_nmi_line;
}

void sys32_v60_set(const Sys32V60State *state) {
    for (int i = 0; i < SYS32_V60_REGISTERS; ++i) cpu->m_reg[i] = state->reg[i];
    uint32_t psw = state->reg[SYS32_V60_PSW];
    cpu->m_flags.Z = psw & 1;
    cpu->m_flags.S = psw & 2;
    cpu->m_flags.OV = psw & 4;
    cpu->m_flags.CY = psw & 8;
    cpu->m_irq_line = state->irq_line;
    cpu->m_nmi_line = state->nmi_line;
}

uint32_t sys32_v60_register(int index) { return cpu->m_reg[index]; }
uint32_t sys32_v60_psw(void) { return read_psw(); }

}
