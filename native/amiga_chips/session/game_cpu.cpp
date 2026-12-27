// The 68000 of a game session (MIT, ours): the bus functions Moira leaves to its host.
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
    clock += cycles;
    // While nothing the CPU sees can change, the machine need not hear of every clock.
    if (clock >= amiga.limit) run(this, amiga, amiga.owed(clock));
}
static u16 access(Moira *cpu, i64 &clock, Amiga &amiga, u32 address, u16 value, bool byte, bool write) {
    if (const u32 owed = amiga.owed(clock)) {
        const i32 more = rr_machine_ahead(amiga.machine, amiga.memory, address, owed, byte | write << 1, &value);
        if (more >= 0) {
            clock += 2 * more;
            if (clock >= amiga.limit) run(cpu, amiga, owed + more);
            return value;
        }
        run(cpu, amiga, owed);
    }
    u32 waited = 0;
    if (write)
        waited = rr_machine_write(amiga.machine, amiga.memory, address, value, byte);
    else
        value = rr_machine_read(amiga.machine, amiga.memory, address, byte, &waited);
    if (waited) {
        amiga.clocks += waited, clock += 2 * waited;
        look(cpu, amiga, rr_machine_state(amiga.machine));
    }
    // A register can change what comes next.
    if (waited || (address & 0xFFFFFF) >= 0xA00000) amiga.allow(0);
    return value;
}
#define RR_ACCESS(address, value, byte, write) access(const_cast<Moira *>(this), const_cast<Moira *>(this)->clock, amiga, address, value, byte, write)
u8 Moira::read8(u32 addr) const { return (u8)RR_ACCESS(addr, 0, true, false); }
u16 Moira::read16(u32 addr) const {
    // Nearly all of them are words of RAM on a bus that is known ahead.
    Moira *const cpu = const_cast<Moira *>(this);
    const u32 owed = amiga.owed(clock);
    const i32 got = rr_machine_word_ahead(amiga.machine, amiga.memory, addr, owed);
    if (got < 0) return RR_ACCESS(addr, 0, false, false);
    cpu->clock += 2 * (got >> 16);
    if (clock >= amiga.limit) run(cpu, amiga, owed + (u32)(got >> 16));
    return (u16)got;
}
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
void RrGameCpu::start(int64_t at) {
    clock = at, clocks = at >> 1, allow(0);
    flags = 0, exception = 0, fcl = 2;
    ipl = (vamiga::u8)rr_machine_interrupt_level(machine), reg.ipl = ipl;
}
void RrGameCpu::save(State &s) const {
    s = {clock, clocks, reg, queue, exception, loopModeDelay, flags, readBuffer, writeBuffer, ipl, fcl, fcSource, pending};
}
void RrGameCpu::load(const State &s) {
    clock = s.clock, clocks = s.clocks, reg = s.reg, queue = s.queue, exception = s.exception, loopModeDelay = s.loop_delay, flags = s.flags;
    readBuffer = s.read_buffer, writeBuffer = s.write_buffer, ipl = s.ipl, fcl = s.fcl, fcSource = s.fc_source, pending = s.pending, allow(0);
}
