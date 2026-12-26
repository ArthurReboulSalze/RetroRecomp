// A 68000 (Moira, MIT) on our machine, with no vAmiga in it (MIT, ours).
#pragma once
#include "rr_amiga_chipset.h"
#include <cstdint>
struct RrCpu;
struct RrCpuState {
    uint32_t d[8], a[8], usp, ssp, pc;
    uint16_t sr, ird, irc;
    int64_t clock;
};
// Told every access: address, value, size, write, the CPU's clock when it is over, colour clocks waited.
typedef void RrCpuTrace(uint32_t address, uint16_t value, bool byte, bool write, int64_t clock, uint32_t waited);
RrCpu *rr_cpu_new(RrMachine *machine, const RrMemory *memory);
void rr_cpu_set(RrCpu *cpu, const RrCpuState &state);
void rr_cpu_get(const RrCpu *cpu, RrCpuState &state);
void rr_cpu_trace(RrCpu *cpu, RrCpuTrace *trace);
void rr_cpu_step(RrCpu *cpu); // one instruction, or one interrupt's entry
