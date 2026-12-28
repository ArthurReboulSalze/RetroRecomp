// A 68EC020 (Moira, MIT) on our Amiga 1200, with no vAmiga in it (MIT, ours).
#pragma once
#include "rr_amiga_chipset.h"
#include <cstdint>
struct RrCpu1200;
// Told every access: address, value, bytes, write, the CPU's clock when it is over, colour clocks waited.
typedef void RrCpu1200Trace(uint32_t address, uint32_t value, int bytes, bool write, int64_t clock, uint32_t waited);
RrCpu1200 *rr_cpu_1200_new(RrMachine *machine, const RrMemory *memory);
// The state of another Moira 68EC020, taken as it is: Moira's own Registers, PrefetchQueue, InstructionCache, CycleBudget.
struct RrCpu1200State {
    const void *registers, *queue, *cache, *budget;
    int flags;
    uint8_t ipl, fcl;
    int64_t clock; // of 14 MHz: four are a colour clock
    bool held;     // the last access has its colour clock to finish
};
void rr_cpu_1200_set(RrCpu1200 *cpu, const RrCpu1200State &state);
struct RrCpu1200Registers {
    uint32_t r[16], usp, isp, msp, vbr, pc;
    uint16_t sr, ird, irc;
    int64_t clock;
};
void rr_cpu_1200_get(const RrCpu1200 *cpu, RrCpu1200Registers &out);
void rr_cpu_1200_trace(RrCpu1200 *cpu, RrCpu1200Trace *trace, void (*level)(uint32_t level, int64_t clock));
void rr_cpu_1200_step(RrCpu1200 *cpu); // one instruction, or one interrupt's entry
