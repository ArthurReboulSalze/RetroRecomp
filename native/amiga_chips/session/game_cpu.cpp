// The CPU of a game session (MIT, ours): the bus functions Moira leaves to its host.
#include "game_cpu.h"
#include <array>

namespace vamiga::moira {
static inline void look(Moira *cpu, Amiga &amiga, u32 state) {
    if ((state & 7) != cpu->getIPL()) cpu->setIPL((u8)(state & 7));
    amiga.pending |= state >> 3 & 1; // RrGameCpu::FRAME_OVER
}
// Apart from what calls it, which is short and runs all the time.
#ifdef __GNUC__
#define RR_APART __attribute__((noinline))
#else
#define RR_APART
#endif
RR_APART static void run(Moira *cpu, Amiga &amiga, u32 owed) {
    const u32 state = rr_machine_run(amiga.machine, amiga.memory, owed);
    amiga.clocks += owed, amiga.allow(state >> 8);
    look(cpu, amiga, state);
}
void Moira::sync(int cycles) {
    // While nothing the CPU sees can change, the machine need not hear of every clock.
    clock += cycles;
    if (clock < amiga.alarm) [[likely]] return;
    // The first cycle after the 68EC020's access to the chips' bus takes the whole colour clock.
    if (amiga.held && cycles > 0) amiga.hold(false), clock += 3;
    if (clock >= amiga.limit) run(this, amiga, amiga.owed(clock));
}

// ROM and fast RAM are the 68EC020's alone; the chips and slow RAM, or the CIAs, are met at the start of a colour clock.
enum Place : u8 { ALONE, CHIPS, CIAS, CLOCK };
static constexpr auto PLACES = [] {
    std::array<Place, 256> of{};        // by the address's bits 16 to 23
    for (int n = 0; n < 256; n++) of[n] = n >= 0xa0 && n < 0xc0 ? CIAS : n == 0xdc ? CLOCK : n == 0xdd || n == 0xde ? ALONE : n < 0x20 || (n >= 0xc0 && n < 0xe0) ? CHIPS : ALONE;
    return of;
}();
static Place place(u32 address) { return PLACES[address >> 16 & 0xff]; }
// One function for each size, to read and to write: `kind` is rr_machine_access's.
enum { WRITE = 8 };
// A 68000's have one copy of the machine's part for all of them: it has its words of RAM from `read16`, and the processor's cache more room for the rest.
RR_APART static u32 any_access(Amiga &amiga, u32 address, u32 owed, u32 kind, RrAccess *with) {
    return rr_machine_access(amiga.machine, amiga.memory, address, owed, kind, with);
}
template <u32 kind> static u32 access(Moira *cpu, i64 &clock, Amiga &amiga, u32 address, u32 value) {
    const bool quick = amiga.pace == 2; // the 68EC020, which waits for the start of a colour clock
    Place where = place(address);
    if (where == CLOCK) where = kind & WRITE ? CHIPS : ALONE;
    i64 now = clock;
    if (quick && where != ALONE) now += -now & 3;
    const u32 owed = amiga.owed(now);
    RrAccess with{value, 0};
    const u32 waited = quick ? rr_machine_access(amiga.machine, amiga.memory, address, owed, kind, &with) : any_access(amiga, address, owed, kind, &with);
    clock = now += (i64)waited << amiga.pace;
    if (quick && where == CHIPS) amiga.hold(true);
    if (with.state != UINT32_MAX) {
        amiga.clocks += owed + waited, amiga.allow(with.state >> 8);
        look(cpu, amiga, with.state);
    } else if (now >= amiga.limit) [[unlikely]] {
        run(cpu, amiga, owed + waited);
    }
    return with.value;
}
#define RR_ACCESS(kind, address, value) access<kind>(const_cast<Moira *>(this), const_cast<Moira *>(this)->clock, amiga, address, value)
u8 Moira::read8(u32 addr) const { return (u8)RR_ACCESS(1, addr, 0); }
// What is left of `read16` when it is not the usual case: calls at its very end, so that the usual one keeps no register for later.
RR_APART static u16 word_now(Moira *cpu, i64 &clock, Amiga &amiga, u32 address) { return (u16)access<2>(cpu, clock, amiga, address, 0); }
RR_APART static u16 word_and_run(Moira *cpu, Amiga &amiga, u32 owed, u16 word) { return run(cpu, amiga, owed), word; }
u16 Moira::read16(u32 addr) const {
    Moira *const cpu = const_cast<Moira *>(this);
    // Nearly all of a 68000's are words of RAM on a bus that is known ahead.
    if (amiga.pace != 1) return word_now(cpu, cpu->clock, amiga, addr);
    const u32 owed = amiga.owed(clock);
    const i32 got = rr_machine_word_ahead(amiga.machine, amiga.memory, addr, owed);
    if (got < 0) return word_now(cpu, cpu->clock, amiga, addr);
    const u32 waited = (u32)got >> 16;
    cpu->clock += 2 * waited;
    if (clock >= amiga.limit) [[unlikely]] return word_and_run(cpu, amiga, owed + waited, (u16)got);
    return (u16)got;
}
u32 Moira::read32(u32 addr) const {
    if (amiga.pace == 2) return RR_ACCESS(4, addr, 0);
    const u32 high = read16(addr);
    return high << 16 | read16(addr + 2);
}
u16 Moira::read16OnReset(u32 addr) const { return read16(addr); }
u16 Moira::read16Dasm(u32) const { return 0; }
void Moira::write8(u32 addr, u8 val) const { RR_ACCESS(1 | WRITE, addr, val); }
void Moira::write16(u32 addr, u16 val) const { RR_ACCESS(2 | WRITE, addr, val); }
void Moira::write32(u32 addr, u32 val) const {
    if (amiga.pace == 2) RR_ACCESS(4 | WRITE, addr, val);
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
void Moira::didExecute(const char *, Instr instruction, Mode, Size, u16) {
    if (instruction != Instr::RESET) return;
    if (const u32 owed = amiga.owed(clock)) run(this, amiga, owed);
    rr_machine_restart(amiga.machine, amiga.memory), amiga.allow(0);
    look(this, amiga, rr_machine_state(amiga.machine));
}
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
void RrGameCpu::switch_on() {
    // The chips are awake a moment before it, as observed from outside in vAmiga.
    const int64_t LATER = pace == 1 ? 30 : 56;
    clock = LATER, clocks = 0, held = false, pending = 0, allow(0);
    reset();
}
void RrGameCpu::save(State &s) const {
    s = {clock, clocks, reg, queue, exception, loopModeDelay, flags, readBuffer, writeBuffer, ipl, fcl, fcSource, held, pending, iCache, budget};
}
void RrGameCpu::load(const State &s) {
    clock = s.clock, clocks = s.clocks, reg = s.reg, queue = s.queue, exception = s.exception, loopModeDelay = s.loop_delay, flags = s.flags;
    readBuffer = s.read_buffer, writeBuffer = s.write_buffer, ipl = s.ipl, fcl = s.fcl, fcSource = s.fc_source, pending = s.pending;
    held = s.held, iCache = s.cache, budget = s.budget, allow(0);
}
