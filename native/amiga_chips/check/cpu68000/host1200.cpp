// A 68EC020 (Moira, MIT) on our Amiga 1200, with no vAmiga in it (MIT, ours): the bus functions Moira leaves to its host.
//
// The CPU runs at 14 MHz, four of its cycles to a colour clock. Observed on vAmiga's Amiga 1200: an access to the chips' bus begins with the
// next whole colour clock and waits for a free one, and the CPU's first cycle after it takes that whole clock; chip RAM moves 32 bits in one, slow
// RAM and the custom registers 16; the ROM costs nothing beyond the instruction's own cycles.
#include "host1200.h"
#include "Moira.h"
#include <cstring>

namespace vamiga {
struct Amiga {
    RrMachine *machine;
    const RrMemory *memory;
    RrCpu1200Trace *trace;
    void (*level)(uint32_t level, int64_t clock);
    int64_t clocks; // colour clocks the machine has run, in the CPU's count
    bool held;      // the CPU's last access has its colour clock to finish
};
namespace moira {
enum Kind { FREE, CHIPS, CIA };
static Kind kind(u32 address) {
    address &= 0xffffff;
    if (address >= 0xa00000 && address < 0xc00000) return CIA;
    if (address < 0x200000 || (address >= 0xc00000 && address < 0xe00000)) return CHIPS;
    return FREE;
}
void Moira::sync(int cycles) {
    if (cycles > 0 && amiga.held) amiga.held = false, cycles += 3;
    clock += cycles;
    for (; amiga.clocks < clock >> 2; amiga.clocks++) {
        rr_machine_clock(amiga.machine, amiga.memory);
        const u8 level = (u8)rr_machine_interrupt_level(amiga.machine);
        if (level != ipl) {
            setIPL(level);
            if (amiga.level) amiga.level(level, 4 * (amiga.clocks + 1));
        }
    }
}
static u32 access(Moira *moira, i64 &clock, Amiga &amiga, u32 address, u32 value, int bytes, bool write) {
    const Kind where = kind(address);
    u32 waited = 0;
    if (write)
        waited = bytes == 4 ? rr_machine_write_long(amiga.machine, amiga.memory, address, value) : rr_machine_write(amiga.machine, amiga.memory, address, (u16)value, bytes == 1);
    else
        value = bytes == 4 ? rr_machine_read_long(amiga.machine, amiga.memory, address, &waited) : rr_machine_read(amiga.machine, amiga.memory, address, bytes == 1, &waited);
    if (waited) {
        amiga.clocks += waited;
        clock += 4 * waited;
    }
    const u8 level = (u8)rr_machine_interrupt_level(amiga.machine);
    if (level != moira->getIPL()) moira->setIPL(level);
    if (where == CHIPS) amiga.held = true;
    if (amiga.trace) amiga.trace(address, value, bytes, write, clock, waited);
    return value;
}
// The chips and the CIAs are met at the start of a colour clock, the chips in the next one if the CPU has had this.
#define RR_ACCESS(address, value, bytes, write) (kind(address) == FREE ? (void)0 : (void)(const_cast<Moira *>(this)->clock += -clock & 3), const_cast<Moira *>(this)->sync(0), access(const_cast<Moira *>(this), const_cast<Moira *>(this)->clock, amiga, address, value, bytes, write))
u8 Moira::read8(u32 addr) const { return (u8)RR_ACCESS(addr, 0, 1, false); }
u16 Moira::read16(u32 addr) const { return (u16)RR_ACCESS(addr, 0, 2, false); }
u32 Moira::read32(u32 addr) const { return RR_ACCESS(addr, 0, 4, false); }
u16 Moira::read16OnReset(u32 addr) const { return read16(addr); }
u16 Moira::read16Dasm(u32) const { return 0; }
u16 Moira::readIrqUserVector(u8) const { return 0; }
void Moira::write8(u32 addr, u8 val) const { RR_ACCESS(addr, val, 1, true); }
void Moira::write16(u32 addr, u16 val) const { RR_ACCESS(addr, val, 2, true); }
void Moira::write32(u32 addr, u32 val) const { RR_ACCESS(addr, val, 4, true); }
u8 Moira::dsack(u32 addr) const {
    addr &= 0xffffff;
    return kind(addr) == CIA ? 2 : kind(addr) == CHIPS && addr >= 0xc00000 ? 1 : 0;
}
#include "hooks.h"
} // namespace moira
} // namespace vamiga

struct RrCpu1200 : vamiga::Amiga, vamiga::moira::Moira {
    RrCpu1200(RrMachine *machine, const RrMemory *memory) : Amiga{machine, memory, nullptr, nullptr, 0, false}, Moira(static_cast<Amiga &>(*this)) {
        setModel(vamiga::moira::Model::M68EC020, vamiga::moira::Model::M68EC020);
    }
    void set(const RrCpu1200State &s) {
        memcpy(&reg, s.registers, sizeof reg), memcpy(&queue, s.queue, sizeof queue), memcpy(&iCache, s.cache, sizeof iCache), memcpy(&budget, s.budget, sizeof budget);
        flags = s.flags, ipl = s.ipl, fcl = s.fcl, clock = s.clock, clocks = clock >> 2, held = s.held;
    }
};
RrCpu1200 *rr_cpu_1200_new(RrMachine *machine, const RrMemory *memory) { return new RrCpu1200(machine, memory); }
void rr_cpu_1200_set(RrCpu1200 *cpu, const RrCpu1200State &state) { cpu->set(state); }
void rr_cpu_1200_get(const RrCpu1200 *cpu, RrCpu1200Registers &s) {
    for (int i = 0; i < 8; i++) s.r[i] = cpu->getD(i), s.r[8 + i] = cpu->getA(i);
    s.usp = cpu->getUSP(), s.isp = cpu->getISP(), s.msp = cpu->getMSP(), s.vbr = cpu->getVBR(), s.pc = cpu->getPC0(), s.sr = cpu->getSR();
    s.ird = cpu->getIRD(), s.irc = cpu->getIRC(), s.clock = cpu->getClock();
}
void rr_cpu_1200_trace(RrCpu1200 *cpu, RrCpu1200Trace *trace, void (*level)(uint32_t level, int64_t clock)) { cpu->trace = trace, cpu->level = level; }
void rr_cpu_1200_step(RrCpu1200 *cpu) { cpu->execute(); }
