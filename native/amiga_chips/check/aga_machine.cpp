// The whole Amiga 1200 with a 68EC020 on its bus, against vAmiga: the same random program runs on both, and after every instruction the CPU's
// registers and its clock, to one cycle of 14 MHz, must be the same; then who had the bus, the picture line by line, and the RAM at the end.
// The 68EC020 is the same on both sides (Moira, MIT), each on its own bus; vAmiga is only driven and observed.
#include "aga_colours.h"
#include "cpu68000/host1200.h"
#include "programs.h"
#include "disks.h"

#include <utility>
constexpr size_t RAM = 2048 * 1024, SLOW = 1536 * 1024;
static Oracle o;
static std::vector<u8> chip(RAM), slow(SLOW);
static uint64_t outside, odd, lines, pixels, past_the_end;
static std::vector<uint32_t> picture((LINE + 8) * 313);
static size_t width; // of a line of `picture`
// Planted on our side, to see that the check notices: the CIAs' clock starts late, or a few dots of the screen are others.
static bool fault, dots, verbose;
static uint64_t instructions, colour_clocks, interrupts;
static std::vector<std::string> trail;

// The clocks in which the interrupt level changed.
static void traced_level(uint32_t level, int64_t clock) { trail.push_back("      level " + std::to_string(level) + " at " + std::to_string(clock)); }

static void traced(uint32_t address, uint32_t value, int bytes, bool write, int64_t clock, uint32_t waited) {
    char s[120];
    snprintf(s, sizeof s, "      %s %d %06x %08x clock %lld (%lld/%d) waited %u", write ? "write" : "read", bytes, address, value, (long long)clock, (long long)clock >> 2, (int)(clock & 3), waited);
    trail.push_back(s);
    if (trail.size() > 4000) trail.erase(trail.begin(), trail.begin() + 2000);
}

// Moira's state is for its heirs: this one only looks.
struct Look : moira::Moira {
    static RrCpu1200State of(const CPU &c) {
        const Moira &m = c;
        return {&(m.*(&Look::reg)), &(m.*(&Look::queue)), &(m.*(&Look::iCache)), &(m.*(&Look::budget)), m.*(&Look::flags), m.*(&Look::ipl), m.*(&Look::fcl), c.getClock() * 2 + c.debt, c.slowCycles != 0};
    }
};
static RrCpu1200Registers theirs() {
    const auto &c = o.amiga->cpu;
    RrCpu1200Registers s;
    for (int i = 0; i < 8; i++) s.r[i] = c.getD(i), s.r[8 + i] = c.getA(i);
    s.usp = c.getUSP(), s.isp = c.getISP(), s.msp = c.getMSP(), s.vbr = c.getVBR(), s.pc = c.getPC0(), s.sr = c.getSR(), s.ird = c.getIRD(), s.irc = c.getIRC();
    s.clock = c.getClock() * 2 + c.debt;
    return s;
}

// One finished line of the picture. Empty when they are the same.
static std::string picture_line(int line) {
    const u32 *p = (const u32 *)o.amiga->denise.pixelEngine.workingPtr(line);
    int first = 0, bad = 0;
    for (int c = FIRST; c < END; c++, pixels++)
        if (!same(o, p[c], picture[line * width + (width == LINE ? c + SHIFT : c)]) && !bad++) first = c;
    lines++;
    if (!bad) return "";
    if (first >= WRAPPED) {
        past_the_end++; // sprites there, which vAmiga never draws
        return "";
    }
    char s[100];
    snprintf(s, sizeof s, "picture: line %d column %d: %d pixels", line, first, bad);
    return s;
}

static std::string run(const Program &program, uint64_t length, bool pictures, bool floppy) {
    o.restart();
    memcpy(o.ram(), program.chip.data(), RAM), chip = program.chip;
    memcpy(o.amiga->mem.slow, program.slow.data(), SLOW), slow = program.slow;
    if (dots)
        for (int n = 0; n < 12; n++) chip[SCREEN + 0x2000 * n + 0x800] ^= 0x18;
    static RrMachine *machine = (RrMachine *)calloc(1, rr_machine_size());
    static RrMemory held;
    held = {chip.data(), slow.data(), nullptr, o.rom.data(), RAM, SLOW, 0, (uint32_t)o.rom.size(), nullptr, nullptr, 0, 1, nullptr, picture.data()};
    static RrCpu1200 *cpu = rr_cpu_1200_new(machine, &held);
    rr_machine_init_1200(machine, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h, fault ? TICK + 1 : TICK, 0);
    rr_machine_model(machine, o.ntsc << 1); // at 60 Hz the picture's rows start at clock $12
    width = rr_machine_picture_width(machine);
    rr_machine_like_vamiga(machine, 1, 1);
    rr_lisa_habits(rr_machine_lisa(machine), 0xff);
    if (const int bad = floppy ? put_disk(o, machine, held) : -1; bad >= 0) return "track " + std::to_string(bad) + " of the new disk";
    RrCpu1200Registers was = theirs();
    rr_cpu_1200_set(cpu, Look::of(o.amiga->cpu));
    rr_cpu_1200_trace(cpu, verbose ? traced : nullptr, verbose ? traced_level : nullptr);
    trail.clear();
    const int64_t start = was.clock;
    char s[900];
    int drawn = 0;
    bool opened = false; // vAmiga's window starts open: the first line with bitplanes ($2C in every program) shows it, and is not compared
    for (; was.clock - start < (int64_t)length * 4; instructions++) {
        const int level = o.amiga->cpu.getIPL();
        if (verbose) trail.push_back("   -- " + std::to_string(was.clock - start) + " ipl " + std::to_string(level) + " " + std::to_string(rr_machine_interrupt_level(machine)));
        o.amiga->cpu.execute();
        rr_cpu_1200_step(cpu);
        const RrCpu1200Registers a = theirs();
        RrCpu1200Registers b;
        rr_cpu_1200_get(cpu, b);
        // DSKBYTR's bit 13, as in machine.cpp.
        for (int i = 0; floppy && i < 8; i++)
            if ((a.r[i] ^ b.r[i]) == 0x2000 || (a.r[i] ^ b.r[i]) == 0x20000000) b.r[i] = a.r[i], b.sr = a.sr, rr_cpu_1200_set(cpu, Look::of(o.amiga->cpu));
        const char *bad = nullptr;
        for (int i = 0; i < 16; i++)
            if (a.r[i] != b.r[i]) bad = "register";
        if (a.sr != b.sr) bad = "SR";
        if (a.pc != b.pc || a.ird != b.ird || a.irc != b.irc) bad = "PC";
        if (a.clock != b.clock) bad = "clock";
        if ((!bad || a.clock != b.clock) && was.clock - start > 1000)
            for (int h = 0; h <= (int)o.agnus->pos.h && h < 228; h++) {
                const int one = (int)o.agnus->busOwner[h], two = rr_machine_owners(machine)[h];
                if (one == two) continue;
                // As in the check of Alice alone: vAmiga fetches, or bars sprites, outside the vertical window or with bitplane DMA off.
                if ((rr_agnus_flags(rr_machine_agnus(machine)) & 3) != 3 && ((one >= 8 && one < 16) || ((one < 16 || one > 23) && two >= 16 && two < 24))) {
                    outside++;
                    return "";
                }
                if (one == 24 && (h & 1) && h < 0xe0) {
                    odd++; // vAmiga's Copper on an odd clock: the hardware has none
                    return "";
                }
                if (!bad) bad = "the bus";
                break;
            }
        interrupts += (a.sr & 0x0700) > (was.sr & 0x0700) && a.r[15] == was.r[15] - 8;
        if (bad) {
            int n = snprintf(s, sizeof s, "%s after clock %lld, pc %06x opcode %04x, level %d: line %d h %x (ours %x) sr %04x %04x pc %06x %06x irc %04x %04x took %lld %lld ipl %d %d", bad,
                             (long long)(was.clock - start), was.pc, was.ird, level, (int)o.agnus->pos.v, (int)o.agnus->pos.h, rr_agnus_beam(rr_machine_agnus(machine)) & 0xff,
                             a.sr, b.sr, a.pc, b.pc, a.irc, b.irc, (long long)(a.clock - was.clock), (long long)(b.clock - was.clock), o.amiga->cpu.getIPL(), rr_machine_interrupt_level(machine));
            for (int i = 0; i < 16; i++)
                if (a.r[i] != b.r[i]) n += snprintf(s + n, sizeof s - n, " %c%d %08x %08x (was %08x)", i < 8 ? 'd' : 'a', i & 7, a.r[i], b.r[i], was.r[i]);
            std::string all = s;
            if (verbose) {
                all += "\n   owners, vAmiga and ours, up to this clock:";
                for (int line = 0; line < 2; line++) {
                    all += "\n   ";
                    const int to = (int)o.agnus->pos.h;
                    for (int h = to > 110 ? to - 110 : 0; h <= to; h++) snprintf(s, sizeof s, "%2x ", line ? rr_machine_owners(machine)[h] : (int)o.agnus->busOwner[h]), all += s;
                }
            }
            for (size_t i = trail.size() > 24 ? trail.size() - 24 : 0; i < trail.size(); i++) all += "\n" + trail[i];
            return all;
        }
        was = a;
        const int v = (int)o.agnus->pos.v;
        if (v < drawn) drawn = v;
        if (o.agnus->pos.h < 0x20 || drawn == v) continue;
        drawn = v;
        if (!pictures || v < 29 || (v == 0x2d && !std::exchange(opened, true))) continue;
        const std::string wrong = picture_line(v - 1);
        if (!wrong.empty()) return wrong;
    }
    colour_clocks += (was.clock - start) / 4;
    if (const int bad = floppy ? other_track(o) : -1; bad >= 0) return "track " + std::to_string(bad);
    if (memcmp(chip.data(), o.ram(), RAM)) return "chip RAM";
    if (memcmp(slow.data(), o.amiga->mem.slow, SLOW)) return "slow RAM";
    return "";
}

int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t n = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    verbose = getenv("V") != nullptr;
    amiga_1200 = true;
    o.ntsc = kind >= 10; // kinds 10 to 17: the same at 60 Hz
    o.start(boot_code(), 1536);
    o.emu.set(Opt::CIA_IDLE_SLEEP, false);
    o.zero = o.amiga->takeSnapshot(utl::Compressor::NONE);
    fault = argc > 4 && !strcmp(argv[4], "fault"), dots = argc > 4 && !strcmp(argv[4], "dots");
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + n; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + (uint64_t)kind};
        for (int k = 0; k < 4; k++) r();
        const Program program = make_program(kind % 10, r, RAM, SLOW);
        const std::string bad = run(program, kind % 10 == 7 ? 800000 : 100000, kind % 10 < 6 && !getenv("BLIND"), kind % 10 == 7);
        if (!bad.empty() && differ++ < 6) printf("%llu: %s\n", (unsigned long long)i, bad.c_str());
    }
    printf("{\"kind\":%d,\"programs\":%llu,\"differ\":%llu,\"instructions\":%llu,\"clocks\":%llu,\"interrupts\":%llu,\"picture_lines\":%llu,\"pixels\":%llu,\"lines_past_the_end\":%llu,\"stopped_outside_window\":%llu,\"stopped_odd_copper\":%llu}\n", kind, (unsigned long long)n, (unsigned long long)differ,
           (unsigned long long)instructions, (unsigned long long)colour_clocks, (unsigned long long)interrupts, (unsigned long long)lines, (unsigned long long)pixels, (unsigned long long)past_the_end, (unsigned long long)outside, (unsigned long long)odd);
    fflush(stdout);
    std::_Exit(differ ? 1 : 0);
}
