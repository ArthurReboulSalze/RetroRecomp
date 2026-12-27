// The 68000 of a game session (MIT, ours): Moira (MIT) on our machine, with the native routines RR generates for a game in front of it.
#pragma once
#include "rr_amiga_chipset.h"
#include "Moira.h"

namespace vamiga {
struct Amiga {
    RrMachine *machine = nullptr;
    const RrMemory *memory = nullptr;
    int64_t clocks = 0;      // colour clocks the machine has run, in the CPU's count: it is owed those since
    int64_t limit = 0;       // the CPU's cycle at which it has to run them at last (rr_machine_run)
    uint32_t pending = 0;    // what the run loop has to see: FRAME_OVER, TRAPPED
    uint32_t owed(int64_t cycle) const { return (uint32_t)((cycle >> 1) - clocks); } // two CPU cycles are one colour clock
    void allow(uint32_t still) { limit = 2 * (clocks + still + 1); }
};
} // namespace vamiga

struct RrGameCpu : vamiga::Amiga, vamiga::moira::Moira {
    enum { FRAME_OVER = 1, TRAPPED = 2 };
    struct State {
        int64_t clock, clocks;
        vamiga::moira::Registers reg;
        vamiga::moira::PrefetchQueue queue;
        int32_t exception, loop_delay, flags;
        uint16_t read_buffer, write_buffer;
        uint8_t ipl, fcl, fc_source;
        uint32_t pending;
    };
    RrGameCpu() : Amiga{}, Moira(static_cast<vamiga::Amiga &>(*this)) {}
    void start(int64_t at); // the CPU's clock when it takes over; the registers are set with Moira's own functions
    void run() {            // instructions, until something is pending
        while (!pending) execute();
        catch_up();
    }
    void catch_up(); // the machine runs the clocks it is owed
    void jump(uint32_t pc, uint16_t first, uint16_t second) { setPC(pc), setPC0(pc), setIRD(first), setIRC(second); }
    void save(State &s) const;
    void load(const State &s);
};
