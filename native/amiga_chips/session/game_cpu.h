// The CPU of a game session (MIT, ours): Moira (MIT) on our machine, with the native routines RR generates for a game in front of it. A 68000 at
// 7 MHz in the Amiga 500, a 68EC020 at 14 MHz in the Amiga 1200, whose way to the bus is the one of check/cpu68000/host1200.cpp. Either at two or
// four times that when the player asks for it (`speed`): its own cycles are shorter, and it meets the chips as the 68EC020 does.
#pragma once
#include "rr_amiga_chipset.h"
#include "Moira.h"

namespace vamiga {
struct Amiga {
    RrMachine *machine = nullptr;
    const RrMemory *memory = nullptr;
    int64_t clocks = 0;      // colour clocks the machine has run, in the CPU's count: it is owed those since
    int64_t limit = 0;       // the CPU's cycle at which it has to run them at last (rr_machine_run)
    int64_t alarm = 0;       // the one at which `sync` has something to do: the same, or its next one while `held`
    uint32_t pending = 0;    // what the run loop has to see: FRAME_OVER, TRAPPED
    int pace = 1;            // the CPU's cycles in a colour clock, as a power of two: 2 for the 68000, 4 for the 68EC020, twice or four times as many when it is faster
    bool held = false;       // the last access of a CPU with more than 2 has its colour clock to finish
#ifdef RR_CHIPS_MODEL
    static constexpr bool wide = RR_CHIPS_MODEL == 1200; // the 68EC020, with 32 lines to its memory
#else
    bool wide = false;
#endif
    int64_t part() const { return ((int64_t)1 << pace) - 1; }                        // the cycles of a colour clock but one
    int64_t to_clock(int64_t cycle) const { return cycle + (-cycle & part()); }      // the start of a colour clock, now or next
    bool whdload_keyboard = false; // WHDLoad reads CIA A before the program's handler on levels 1 to 3 (amiga_vamiga.py has the reason)
    bool narrow_kick = false; // the Kickstart over 16 bits, as in RR's vAmiga (an Amiga 1200's ROM has 32); for comparisons
    uint32_t owed(int64_t cycle) const { return (uint32_t)((cycle >> pace) - clocks); }
    void allow(uint32_t still) { limit = (clocks + still + 1) << pace, alarm = held ? INT64_MIN : limit; }
    void hold(bool on) { held = on, alarm = on ? INT64_MIN : limit; }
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
        uint8_t ipl, fcl, fc_source, held, pace;
        uint32_t pending;
        vamiga::moira::InstructionCache cache; // the 68EC020's
        vamiga::moira::CycleBudget budget;
    };
    explicit RrGameCpu(bool ec020) : Amiga{}, Moira(static_cast<vamiga::Amiga &>(*this)) {
        if (!ec020) return;
#ifndef RR_CHIPS_MODEL
        wide = true;
#endif
        pace = 2, setModel(vamiga::moira::Model::M68EC020, vamiga::moira::Model::M68EC020);
    }
    void speed(int factor); // 1: the CPU's own; 2 or 4 times that, the chips' clock staying as it is
    void start(int64_t at, int cycles); // the machine's colour clocks when it takes over, and the CPU's cycles since; the registers are set with Moira's own functions
    void switch_on();       // the 68000 gets its power with the machine: it takes its stack and its first instruction from the ROM
    void run() {            // instructions, until something is pending
        while (!pending) execute();
        catch_up();
    }
    void catch_up(); // the machine runs the clocks it is owed
    void jump(uint32_t pc, uint16_t first, uint16_t second) { setPC(pc), setPC0(pc), setIRD(first), setIRC(second); }
    void save(State &s) const;
    void load(const State &s);  // a state saved at another speed goes on at this one
    bool fits(const State &s) const; // one that comes from outside may be loaded: see src/fits.cpp

private:
    void set_pace(int to);
};
