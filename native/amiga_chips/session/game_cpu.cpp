// The CPU of a game session (MIT, ours): the bus functions Moira leaves to its host.
#include "game_cpu.h"
#include <array>
#include <cstring>
#include <type_traits>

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
    // The first cycle after an access to the chips' bus takes the whole colour clock (but for the 68000 at its own speed, whose accesses last two).
    if (amiga.held && cycles > 0) amiga.hold(false), clock += (i64)amiga.part();
    if (clock >= amiga.limit) run(this, amiga, amiga.owed(clock));
}

// ROM and fast RAM are the CPU's alone; the chips and slow RAM, or the CIAs, are met at the start of a colour clock.
enum Place : u8 { ALONE, CHIPS, CIAS, CLOCK };
static constexpr auto PLACES = [] {
    std::array<Place, 256> of{};        // by the address's bits 16 to 23
    for (int n = 0; n < 256; n++) of[n] = n >= 0xa0 && n < 0xc0 ? CIAS : n == 0xdc ? CLOCK : n == 0xdd || n == 0xde ? ALONE : n < 0x20 || (n >= 0xc0 && n < 0xe0) ? CHIPS : ALONE;
    return of;
}();
static Place place(const Amiga &amiga, u32 address) {
    const Place where = PLACES[address >> 16 & 0xff];
    // Another board among the CIAs' addresses, or past the clock's: it answers at once.
    if (where > CHIPS && amiga.memory->board && amiga.memory->board->banks[address >> 15 & 511]) return ALONE;
    return where;
}
// One function for each size, to read and to write: `kind` is rr_machine_access's.
enum { WRITE = 8 };
// A 68000's have one copy of the machine's part for all of them: it has its words of RAM from `read16`, and the processor's cache more room for the rest.
RR_APART static u32 any_access(Amiga &amiga, u32 address, u32 owed, u32 kind, RrAccess *with) {
    return rr_machine_access(amiga.machine, amiga.memory, address, owed, kind, with);
}
// A read among the CIAs' addresses which no CIA answers finds the instruction's own word still there.
static u32 unanswered(const Moira &cpu, u32 address, u32 kind, u32 value) {
    if (kind == 2) return (address & 0x3000) == 0x3000 ? cpu.getIRD() : value;
    if (address & (address & 1 ? 0x1000 : 0x2000)) return (address & 1 ? cpu.getIRD() : cpu.getIRD() >> 8) & 0xff;
    return value;
}
template <u32 kind> static u32 access(Moira *cpu, i64 &clock, Amiga &amiga, u32 address, u32 value) {
    const bool quick = amiga.wide || amiga.pace > 1; // the 68EC020, or a faster 68000, which waits for the start of a colour clock
    Place where = place(amiga, address);
    if (where == CLOCK) where = kind & WRITE ? CHIPS : ALONE;
    i64 now = clock;
    if (quick && where != ALONE) now = amiga.to_clock(now);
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
    if constexpr (kind < 4) if (where == CIAS) return unanswered(*cpu, address, kind, with.value);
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
    if (amiga.wide) return RR_ACCESS(4, addr, 0);
    const u32 high = read16(addr);
    return high << 16 | read16(addr + 2);
}
u16 Moira::read16OnReset(u32 addr) const { return read16(addr); }
u16 Moira::read16Dasm(u32) const { return 0; }
void Moira::write8(u32 addr, u8 val) const { RR_ACCESS(1 | WRITE, addr, val); }
void Moira::write16(u32 addr, u16 val) const { RR_ACCESS(2 | WRITE, addr, val); }
void Moira::write32(u32 addr, u32 val) const {
    if (amiga.wide) RR_ACCESS(4 | WRITE, addr, val);
    else write16(addr, (u16)(val >> 16)), write16(addr + 2, (u16)val);
}
// How wide the 68EC020 finds what it talks to: 0 for 32 bits, 1 for 16. The two CIAs share one word, a half each.
u8 Moira::dsack(u32 addr) const {
    if (amiga.narrow_kick && (addr & 0xffffff) >= 0xf80000) return 1;
    if (amiga.memory->board && amiga.memory->board->banks[addr >> 15 & 511]) return amiga.memory->board->wide ? 0 : 1;
    const Place where = place(amiga, addr);
    return where == CIAS || (where == CHIPS && (addr & 0xffffff) >= 0xc00000) ? 1 : 0;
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
    clock = amiga.to_clock(clock);
    if (const u32 owed = amiga.owed(clock)) run(this, amiga, owed);
    const u32 waited = rr_machine_wait_for_cia(amiga.machine, amiga.memory);
    amiga.clocks += waited, clock += (i64)waited << amiga.pace;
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
    const int64_t LATER = wide ? 56 : 30;
    clock = LATER, clocks = 0, held = false, pending = 0, allow(0);
    reset();
}
// What the machine is owed stays owed, in whole clocks: one that has begun ends first.
void RrGameCpu::set_pace(int to) {
    if (to == pace) return;
    const int64_t at = to_clock(clock) >> pace;
    pace = to, clock = at << pace, held = held && pace > 1, allow(0);
}
void RrGameCpu::speed(int factor) { set_pace((wide ? 2 : 1) + (factor == 4 ? 2 : factor == 2)); }
// Field by field, into bytes that are 0: what lies between Moira's fields is left over from anything, and two PCs compare their states.
void RrGameCpu::save(State &s) const {
    memset((void *)&s, 0, sizeof s);
    s.clock = clock, s.clocks = clocks, s.queue = queue, s.exception = exception, s.loop_delay = loopModeDelay, s.flags = flags;
    s.read_buffer = readBuffer, s.write_buffer = writeBuffer, s.ipl = ipl, s.fcl = fcl, s.fc_source = fcSource, s.held = held, s.pace = (uint8_t)pace, s.pending = pending, s.budget = budget;
    s.reg.sr = reg.sr;
    s.reg.pc = reg.pc, s.reg.pc0 = reg.pc0, s.reg.usp = reg.usp, s.reg.isp = reg.isp, s.reg.msp = reg.msp, s.reg.ipl = reg.ipl;
    s.reg.vbr = reg.vbr, s.reg.sfc = reg.sfc, s.reg.dfc = reg.dfc, s.reg.cacr = reg.cacr, s.reg.caar = reg.caar;
    for (int n = 0; n < 16; n++) s.reg.r[n] = reg.r[n];
    for (int n = 0; n < iCache.lineCnt; n++) s.cache.cache[n].data = iCache.cache[n].data, s.cache.cache[n].tag = iCache.cache[n].tag, s.cache.cache[n].valid = iCache.cache[n].valid;
    s.cache.latch = iCache.latch;
}
static_assert(std::has_unique_object_representations_v<vamiga::moira::StatusRegister> && std::has_unique_object_representations_v<vamiga::moira::CycleBudget>);
bool RrGameCpu::fits(const State &s) const {
    using namespace vamiga::moira;
    const auto flag = [](const bool &of) { uint8_t byte; memcpy(&byte, &of, 1); return byte <= 1; };
    const auto &sr = s.reg.sr;
    if (!flag(sr.t1) || !flag(sr.t0) || !flag(sr.s) || !flag(sr.m) || !flag(sr.x) || !flag(sr.n) || !flag(sr.z) || !flag(sr.v) || !flag(sr.c)) return false;
    for (const auto &line : s.cache.cache)
        if (!flag(line.valid)) return false;
    // What is left of its flags are those of a program that runs: never the 68010's loop mode, whose jump table has gaps, nor those of a debugger.
    if (s.flags & ~(::vamiga::moira::State::HALTED | ::vamiga::moira::State::STOPPED | ::vamiga::moira::State::TRACING | ::vamiga::moira::State::TRACE_EXC | ::vamiga::moira::State::CHECK_IRQ)) return false;
    if (sr.ipl > 7 || s.reg.ipl > 7 || s.ipl > 7 || s.fcl > 7 || s.held > 1 || s.exception < 0 || s.exception > 255) return false;
    // Between two frames the machine has run the clocks it was owed; before the first one it still owes the few the CPU starts ahead.
    const int most = wide ? 4 : 3;
    if (s.pace < 1 || s.pace > most || s.pending > TRAPPED || (s.pending & FRAME_OVER) || s.clock < 0 || s.clocks < 0 || s.clock >> 60 || (s.clock >> s.pace) < s.clocks || (s.clock >> s.pace) - s.clocks > 64) return false;
    for (const int some : {s.budget.cp, s.budget.accumulated, s.budget.stalled, (int)s.loop_delay})
        if (some < -4096 || some > 4096) return false;
    return true;
}
void RrGameCpu::load(const State &s) {
    const int mine = pace;
    pace = s.pace;
    clock = s.clock, clocks = s.clocks, reg = s.reg, queue = s.queue, exception = s.exception, loopModeDelay = s.loop_delay, flags = s.flags;
    readBuffer = s.read_buffer, writeBuffer = s.write_buffer, ipl = s.ipl, fcl = s.fcl, fcSource = s.fc_source, pending = s.pending;
    held = s.held, iCache = s.cache, budget = s.budget, allow(0);
    set_pace(mine);
}
