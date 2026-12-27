// The CPU of a game session (MIT, ours): the bus functions Moira leaves to its host.
#include "game_cpu.h"

namespace vamiga::moira {
static inline void look(Moira *cpu, Amiga &amiga, u32 state) {
    if ((state & 7) != cpu->getIPL()) cpu->setIPL((u8)(state & 7));
    amiga.pending |= state >> 3 & 1; // RrGameCpu::FRAME_OVER
}
static inline void run(Moira *cpu, Amiga &amiga, u32 owed) {
    const u32 state = rr_machine_run(amiga.machine, amiga.memory, owed);
    amiga.clocks += owed, amiga.allow(state >> 8);
    look(cpu, amiga, state);
}
void Moira::sync(int cycles) {
    // The first cycle after the 68EC020's access to the chips' bus takes the whole colour clock.
    if (amiga.held && cycles > 0) amiga.held = false, cycles += 3;
    clock += cycles;
    // While nothing the CPU sees can change, the machine need not hear of every clock.
    if (clock >= amiga.limit) run(this, amiga, amiga.owed(clock));
}

// ROM and fast RAM are the 68EC020's alone; the chips and slow RAM, or the CIAs, are met at the start of a colour clock.
enum Place { ALONE, CHIPS, CIAS };
static Place place(u32 address) {
    address &= 0xffffff;
    if (address >= 0xa00000 && address < 0xc00000) return CIAS;
    return address < 0x200000 || (address >= 0xc00000 && address < 0xe00000) ? CHIPS : ALONE;
}
static u32 access(Moira *cpu, i64 &clock, Amiga &amiga, u32 address, u32 value, int bytes, bool write) {
    const bool quick = amiga.pace == 2; // the 68EC020, which waits for the start of a colour clock
    const Place where = place(address);
    if (quick && where != ALONE) clock += -clock & 3;
    const u32 owed = amiga.owed(clock);
    RrAccess with{value, 0};
    const u32 waited = rr_machine_access(amiga.machine, amiga.memory, address, owed, bytes | write << 3, &with);
    clock += (i64)waited << amiga.pace, amiga.held |= quick && where == CHIPS;
    if (with.state != UINT32_MAX) {
        amiga.clocks += owed + waited, amiga.allow(with.state >> 8);
        look(cpu, amiga, with.state);
    } else if (clock >= amiga.limit) {
        run(cpu, amiga, owed + waited);
    }
    return with.value;
}
#define RR_ACCESS(address, value, bytes, write) access(const_cast<Moira *>(this), const_cast<Moira *>(this)->clock, amiga, address, value, bytes, write)
u8 Moira::read8(u32 addr) const { return (u8)RR_ACCESS(addr, 0, 1, false); }
u16 Moira::read16(u32 addr) const { return (u16)RR_ACCESS(addr, 0, 2, false); }
u32 Moira::read32(u32 addr) const {
    if (amiga.pace == 2) return RR_ACCESS(addr, 0, 4, false);
    const u32 high = read16(addr);
    return high << 16 | read16(addr + 2);
}
u16 Moira::read16OnReset(u32 addr) const { return read16(addr); }
u16 Moira::read16Dasm(u32) const { return 0; }
void Moira::write8(u32 addr, u8 val) const { RR_ACCESS(addr, val, 1, true); }
void Moira::write16(u32 addr, u16 val) const { RR_ACCESS(addr, val, 2, true); }
void Moira::write32(u32 addr, u32 val) const {
    if (amiga.pace == 2) RR_ACCESS(addr, val, 4, true);
    else write16(addr, (u16)(val >> 16)), write16(addr + 2, (u16)val);
}
// How wide the 68EC020 finds what it talks to: 0 for 32 bits, 1 for 16, 2 for 8.
u8 Moira::dsack(u32 addr) const {
    if (amiga.narrow_kick && (addr & 0xffffff) >= 0xf80000) return 1;
    const Place where = place(addr);
    return where == CIAS ? 2 : where == CHIPS && (addr & 0xffffff) >= 0xc00000 ? 1 : 0;
}
u16 Moira::readIrqUserVector(u8) const { return 0; }
void Moira::cpuDidReset() {}
void Moira::cpuDidHalt() {}
void Moira::willExecute(const char *, Instr, Mode, Size, u16) {}
void Moira::didExecute(const char *, Instr, Mode, Size, u16) {}
void Moira::willExecute(M68kException, u16) {}
void Moira::didExecute(M68kException, u16) {}
void Moira::willInterrupt(u8 level) {
    if (!amiga.whdload_keyboard || level > 3) return;
    clock += -clock & 3;
    if (const u32 owed = amiga.owed(clock)) run(this, amiga, owed);
    const u32 waited = rr_machine_wait_for_cia(amiga.machine, amiga.memory);
    amiga.clocks += waited, clock += 4 * waited;
    look(this, amiga, rr_machine_state(amiga.machine)), amiga.allow(0);
}
void Moira::didJumpToVector(int, u32) {}
void Moira::didChangeCACR(u32) {}
void Moira::didChangeCAAR(u32) {}
void Moira::didReachSoftstop(u32) {}
// A trap of the resload table: the instruction before it is over.
void Moira::didReachBreakpoint(u32) { amiga.pending |= RrGameCpu::TRAPPED; }
void Moira::didReachWatchpoint(u32) {}
void Moira::didReachCatchpoint(u8) {}
void Moira::didReachSoftwareTrap(u32) {}
void Moira::didLogInstruction(const Registers &) {}
} // namespace vamiga::moira

void RrGameCpu::catch_up() {
    if (const uint32_t some = owed(clock)) vamiga::moira::run(this, *this, some);
    vamiga::moira::run(this, *this, 0); // the sound of the last clocks
    allow(0);                           // who comes in now can change anything
}
void RrGameCpu::start(int64_t at, int cycles) {
    clock = (at << pace) + cycles, clocks = at, held = false, allow(0);
    flags = 0, exception = 0, fcl = 2;
    ipl = (vamiga::u8)rr_machine_interrupt_level(machine), reg.ipl = ipl;
}
void RrGameCpu::save(State &s) const {
    s = {clock, clocks, reg, queue, exception, loopModeDelay, flags, readBuffer, writeBuffer, ipl, fcl, fcSource, held, pending, iCache, budget};
}
void RrGameCpu::load(const State &s) {
    clock = s.clock, clocks = s.clocks, reg = s.reg, queue = s.queue, exception = s.exception, loopModeDelay = s.loop_delay, flags = s.flags;
    readBuffer = s.read_buffer, writeBuffer = s.write_buffer, ipl = s.ipl, fcl = s.fcl, fcSource = s.fc_source, pending = s.pending;
    held = s.held, iCache = s.cache, budget = s.budget, allow(0);
}
