// A 68000 (Moira, MIT) on our machine, with no vAmiga in it (MIT, ours): the bus functions Moira leaves to its host.
#include "host.h"
#include "Moira.h"

namespace vamiga {
struct Amiga {
    RrMachine *machine;
    const RrMemory *memory;
    RrCpuTrace *trace;
    int64_t clocks; // colour clocks the machine has run, in the CPU's count
};
namespace moira {
void Moira::sync(int cycles) {
    clock += cycles;
    // Two CPU cycles are one colour clock.
    for (; amiga.clocks < clock >> 1; amiga.clocks++) {
        rr_machine_clock(amiga.machine, amiga.memory);
        const u8 level = (u8)rr_machine_interrupt_level(amiga.machine);
        if (level != ipl) setIPL(level);
    }
}
static u16 access(Moira *moira, i64 &clock, Amiga &amiga, u32 address, u16 value, bool byte, bool write) {
    u32 waited = 0;
    if (write)
        waited = rr_machine_write(amiga.machine, amiga.memory, address, value, byte);
    else
        value = rr_machine_read(amiga.machine, amiga.memory, address, byte, &waited);
    if (waited) {
        amiga.clocks += waited;
        clock += 2 * waited;
        const u8 level = (u8)rr_machine_interrupt_level(amiga.machine);
        if (level != moira->getIPL()) moira->setIPL(level);
    }
    if (amiga.trace) amiga.trace(address, value, byte, write, clock, waited);
    return value;
}
#define RR_ACCESS(address, value, byte, write) access(const_cast<Moira *>(this), const_cast<Moira *>(this)->clock, amiga, address, value, byte, write)
u8 Moira::read8(u32 addr) const { return (u8)RR_ACCESS(addr, 0, true, false); }
u16 Moira::read16(u32 addr) const { return RR_ACCESS(addr, 0, false, false); }
u32 Moira::read32(u32 addr) const { return (u32)read16(addr) << 16 | read16(addr + 2); }
u16 Moira::read16OnReset(u32 addr) const { return read16(addr); }
u16 Moira::read16Dasm(u32) const { return 0; }
void Moira::write8(u32 addr, u8 val) const { RR_ACCESS(addr, val, true, true); }
void Moira::write16(u32 addr, u16 val) const { RR_ACCESS(addr, val, false, true); }
void Moira::write32(u32 addr, u32 val) const { write16(addr, (u16)(val >> 16)), write16(addr + 2, (u16)val); }
u8 Moira::dsack(u32) const { return 0; }
u16 Moira::readIrqUserVector(u8) const { return 0; }
void Moira::cpuDidReset() {}
void Moira::cpuDidHalt() {}
void Moira::willExecute(const char *, Instr, Mode, Size, u16) {}
void Moira::didExecute(const char *, Instr, Mode, Size, u16) {}
void Moira::willExecute(M68kException, u16) {}
void Moira::didExecute(M68kException, u16) {}
void Moira::willInterrupt(u8) {}
void Moira::didJumpToVector(int, u32) {}
void Moira::didChangeCACR(u32) {}
void Moira::didChangeCAAR(u32) {}
void Moira::didReachSoftstop(u32) {}
void Moira::didReachBreakpoint(u32) {}
void Moira::didReachWatchpoint(u32) {}
void Moira::didReachCatchpoint(u8) {}
void Moira::didReachSoftwareTrap(u32) {}
void Moira::didLogInstruction(const Registers &) {}
} // namespace moira
} // namespace vamiga

struct RrCpu : vamiga::Amiga, vamiga::moira::Moira {
    RrCpu(RrMachine *machine, const RrMemory *memory) : Amiga{machine, memory, nullptr, 0}, Moira(static_cast<Amiga &>(*this)) {}
    void set(const RrCpuState &s) {
        setSR(s.sr | 0x2000);
        setUSP(s.usp), setISP(s.ssp);
        for (int i = 0; i < 7; i++) setA(i, s.a[i]);
        for (int i = 0; i < 8; i++) setD(i, s.d[i]);
        setSR(s.sr);
        setPC(s.pc), setPC0(s.pc), setIRD(s.ird), setIRC(s.irc);
        clock = s.clock;
        clocks = clock >> 1;
        ipl = (vamiga::u8)rr_machine_interrupt_level(machine);
        reg.ipl = ipl;
        flags = 0;
    }
};
RrCpu *rr_cpu_new(RrMachine *machine, const RrMemory *memory) { return new RrCpu(machine, memory); }
void rr_cpu_set(RrCpu *cpu, const RrCpuState &state) { cpu->set(state); }
void rr_cpu_get(const RrCpu *cpu, RrCpuState &s) {
    for (int i = 0; i < 8; i++) s.d[i] = cpu->getD(i), s.a[i] = cpu->getA(i);
    s.usp = cpu->getUSP(), s.ssp = cpu->getISP(), s.pc = cpu->getPC(), s.sr = cpu->getSR();
    s.ird = cpu->getIRD(), s.irc = cpu->getIRC(), s.clock = cpu->getClock();
}
void rr_cpu_trace(RrCpu *cpu, RrCpuTrace *trace) { cpu->trace = trace; }
void rr_cpu_step(RrCpu *cpu) { cpu->execute(); }
