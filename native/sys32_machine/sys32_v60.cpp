/* The C interface of MAME's V60 core (sys32_v60.h). Original RetroRecomp code: MIT. */
#include "emu.h"
#include "v60.h"

namespace {
machine_config config;
v60_device *cpu;
int stolen;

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

void sys32_v60_reset(void) { cpu->device_reset(); }

int sys32_v60_run(int cycles) {
    stolen = 0;
    *cpu->icount = cycles;
    cpu->execute_run();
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
