/* Added at the end of the engine's cdi.c, whose machine structure is private (Retro-Recomp's own code, MIT; declared in cdi_machine.h). */

#include "cdi_steps.h"

void rr_cdi_start(cdi *m, int64_t start) {
    m->clock_start = start;
    rr_cdi_steps_start();
}

void rr_cdi_counts(const cdi *m, unsigned long long *native, unsigned long long *interpreted) {
    *native = m->cpu.rr_native;
    *interpreted = m->cpu.rr_interpreted;
}

const uint8_t *rr_cdi_code(void *machine, uint32_t address) {
    const cdi *m = machine;
    const uint32_t a = address & 0xffffff, within = a & 0x7ffff;
    if (within > 0x7ffff - 9) return NULL;
    if (a < 0x80000) return m->ram[0] + within;
    if (a >= 0x200000 && a < 0x280000) return m->ram[1] + within;
    if (a >= 0x400000 && a < 0x4ffc00) return m->rom + within;
    return NULL;
}

uint8_t *rr_cdi_nvram(cdi *m) { return m->nvram; }

static uint64_t fnv(uint64_t hash, const void *data, size_t size) {
    const uint8_t *byte = data;
    for (size_t i = 0; i < size; i++) hash = (hash ^ byte[i]) * 0x100000001b3ull;
    return hash;
}

void rr_cdi_hashes(const cdi *m, RrCdiHashes *out) {
    const uint64_t basis = 0xcbf29ce484222325ull;
    out->ram = fnv(fnv(basis, m->ram[0], RAM_SIZE), m->ram[1], RAM_SIZE);
    const m68k *c = &m->cpu;
    uint64_t cpu = fnv(fnv(basis, c->d, sizeof c->d), c->a, sizeof c->a);
    const uint32_t rest[6] = {m68k_get_usp(c), m68k_get_ssp(c), c->pc, c->sr, (uint32_t)c->stopped, (uint32_t)c->halted};
    cpu = fnv(cpu, rest, sizeof rest);
    out->cpu = fnv(cpu, &m->clock, sizeof m->clock);
    uint64_t picture = basis;
    for (int y = 0; y < m->vdsc.height; y++) picture = fnv(picture, m->vdsc.fb[y], (size_t)m->vdsc.width * 4);
    out->picture = picture;
    out->clock = m->clock;
    out->pc = c->pc;
    out->halted = c->halted;
}
