// The whole machine with a 68000 on its bus, against vAmiga: the same random program runs on both, and after every instruction the CPU's
// registers and its clock must be the same. So every word the CPU read and every wait it had is compared, then who had the bus, the picture line by line, and the RAM at the end. The 68000
// is the same on both sides (Moira, MIT), each on its own bus; vAmiga is only driven and observed.
#include "cpu68000/host.h"
#include "colours.h"
#include "oracle.h"
#include "programs.h"
#include "disks.h"

#include <utility>
using namespace vamiga;
static size_t RAM = 1024 * 1024;
constexpr size_t SLOW = 512 * 1024;
static Oracle o;
static std::vector<u8> chip(RAM), slow(SLOW);
static uint64_t outside, odd, lines, pixels, past_the_end;
static std::vector<uint16_t> picture(2 * 912 * 313); // rr_machine_picture_width for each line
static uint32_t width = LINE;
// Planted on our side, to see that the check notices: the CIAs' clock starts late, or a few dots of the screen are others.
static bool fault, dots;
static uint64_t instructions, colour_clocks, interrupts;
static std::vector<std::string> trail;
static bool verbose;

static void traced(uint32_t address, uint16_t value, bool byte, bool write, int64_t clock, uint32_t waited) {
    char s[120];
    snprintf(s, sizeof s, "      %s%s %06x %04x clock %lld (%lld) waited %u", write ? "write" : "read", byte ? " byte" : "", address, value, (long long)clock, (long long)clock / 2, waited);
    trail.push_back(s);
    if (trail.size() > 4000) trail.erase(trail.begin(), trail.begin() + 2000);
}

static RrCpuState theirs() {
    const auto &c = o.amiga->cpu;
    RrCpuState s;
    for (int i = 0; i < 8; i++) s.d[i] = c.getD(i), s.a[i] = c.getA(i);
    s.usp = c.getUSP(), s.ssp = c.getISP(), s.pc = c.getPC(), s.sr = c.getSR(), s.ird = c.getIRD(), s.irc = c.getIRC(), s.clock = c.getClock();
    return s;
}

// One finished line of the picture. Empty when they are the same.
static std::string picture_line(int line) {
    const u64 *p = o.amiga->denise.pixelEngine.workingPtr(line);
    int first = 0, bad = 0;
    const int each = o.ecs ? 2 : 1;
    auto same = [&](int c) {
        const u16 *q = &picture[line * width + each * (width == LINE ? c + SHIFT : c)]; // the wider pictures' rows start at clock $12
        // The reference writes its super high resolution colours as 55, aa and ff: the high half of each gun says it all.
        return o.ecs ? !(((u32)p[c] ^ (u32)texel_of(q[0])) & 0xf0f0f0) && !(((u32)(p[c] >> 32) ^ (u32)texel_of(q[1])) & 0xf0f0f0) : p[c] == texel_of(q[0]);
    };
    for (int c = FIRST; c < END; c++, pixels++)
        if (!same(c) && !bad++) first = c;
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
    RrMemory memory{chip.data(), slow.data(), nullptr, o.rom.data(), (uint32_t)RAM, SLOW, 0, (uint32_t)o.rom.size(), picture.data(), nullptr, 0};
    static RrMachine *machine = (RrMachine *)calloc(1, rr_machine_size());
    static RrMemory held;
    held = memory;
    static RrCpu *cpu = rr_cpu_new(machine, &held);
    rr_machine_init(machine, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h, fault ? TICK + 1 : TICK, 0);
    rr_machine_model(machine, o.ecs | o.ntsc << 1);
    if (floppy) {
        rr_machine_like_vamiga(machine, 1, 0);
        const int bad = put_disk(o, machine, held);
        if (bad >= 0) return "track " + std::to_string(bad) + " of the new disk";
    }
    if (o.ecs && !held.disk) rr_machine_like_vamiga(machine, 2, 0);
    width = rr_machine_picture_width(machine);
    RrCpuState was = theirs();
    rr_cpu_set(cpu, was);
    rr_cpu_trace(cpu, verbose ? traced : nullptr);
    trail.clear();
    const int64_t start = was.clock;
    char s[900];
    int drawn = 0;
    bool opened = false; // vAmiga's window starts open: the first line with bitplanes ($2C in every program) shows it, and is not compared
    for (; was.clock - start < (int64_t)length * 2; instructions++) {
        const int level = o.amiga->cpu.getIPL();
        o.amiga->cpu.execute();
        rr_cpu_step(cpu);
        const RrCpuState a = theirs();
        RrCpuState b;
        rr_cpu_get(cpu, b);
        // DSKBYTR's bit 13 is DSKLEN's, says the manual; vAmiga's is that of the last transfer.
        for (int i = 0; floppy && i < 8; i++)
            if ((a.d[i] ^ b.d[i]) == 0x2000) b.d[i] = a.d[i], b.sr = a.sr, rr_cpu_set(cpu, b);
        const char *bad = nullptr;
        for (int i = 0; i < 8; i++)
            if (a.d[i] != b.d[i] || a.a[i] != b.a[i]) bad = "register";
        if (a.sr != b.sr) bad = "SR";
        if (a.pc != b.pc || a.ird != b.ird || a.irc != b.irc) bad = "PC";
        if (a.clock != b.clock) bad = "clock";
        if ((!bad || a.clock != b.clock) && was.clock > 500)
            for (int h = 0; h <= (int)o.agnus->pos.h && h < 228; h++) {
                const int one = (int)o.agnus->busOwner[h], two = rr_machine_owners(machine)[h];
                if (one == two) continue;
                // As in the check of Agnus alone: vAmiga fetches, or bars sprites, outside the vertical window or with bitplane DMA off.
                if ((rr_agnus_flags(rr_machine_agnus(machine)) & 3) != 3 && ((one >= 8 && one < 14) || ((one < 16 || one > 23) && two >= 16 && two < 24))) {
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
        interrupts += (a.pc ^ was.pc) > 0 && (a.sr & 0x0700) > (was.sr & 0x0700) && a.a[7] == was.a[7] - 6;
        if (bad) {
            int n = snprintf(s, sizeof s, "%s after clock %lld (%lld), pc %06x opcode %04x, level %d: line %d h %x (rr %x) sr %04x %04x pc %06x %06x irc %04x %04x clock %lld %lld ipl %d %d", bad,
                             (long long)was.clock, (long long)was.clock / 2, was.pc, was.ird, level, (int)o.agnus->pos.v, (int)o.agnus->pos.h, rr_agnus_beam(rr_machine_agnus(machine)),
                             a.sr, b.sr, a.pc, b.pc, a.irc, b.irc, (long long)a.clock, (long long)b.clock, o.amiga->cpu.getIPL(), rr_machine_interrupt_level(machine));
            for (int i = 0; i < 8; i++) {
                if (a.d[i] != b.d[i]) n += snprintf(s + n, sizeof s - n, " d%d %08x %08x (was %08x)", i, a.d[i], b.d[i], was.d[i]);
                if (a.a[i] != b.a[i]) n += snprintf(s + n, sizeof s - n, " a%d %08x %08x (was %08x)", i, a.a[i], b.a[i], was.a[i]);
            }
            std::string all = s;
            if (verbose) {
                all += "\n   owners, vAmiga and rr, up to this clock:";
                for (int line = 0; line < 2; line++) {
                    all += "\n   ";
                    const int to = (int)o.agnus->pos.h;
                    for (int h = to > 70 ? to - 70 : 0; h <= to; h++) snprintf(s, sizeof s, "%2x ", line ? rr_machine_owners(machine)[h] : (int)o.agnus->busOwner[h]), all += s;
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
    colour_clocks += (was.clock - start) / 2;
    if (const int bad = floppy ? other_track(o) : -1; bad >= 0) return "track " + std::to_string(bad);
    if (memcmp(chip.data(), o.ram(), RAM)) {
        size_t at = 0;
        while (chip[at] == o.ram()[at]) at++;
        char s[60];
        snprintf(s, sizeof s, "chip RAM at %zx", at);
        return s;
    }
    if (memcmp(slow.data(), o.amiga->mem.slow, SLOW)) return "slow RAM";
    return "";
}

int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t n = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    verbose = getenv("V") != nullptr;
    // Kinds 10 to 16: the same on the ECS; 20 to 26: on the ECS at 60 Hz; 30 to 36: at 60 Hz with the first Denise.
    o.ecs = ecs_programs = kind / 10 == 1 || kind / 10 == 2;
    o.ntsc = kind >= 20;
    if (o.ecs) RAM *= 2, chip.resize(RAM);
    o.start(boot_code(), 512);
    o.emu.set(Opt::CIA_IDLE_SLEEP, false);
    if (getenv("ESYNC")) o.emu.set(Opt::CIA_ECLOCK_SYNCING, atoi(getenv("ESYNC")) != 0);
    o.zero = o.amiga->takeSnapshot(utl::Compressor::NONE);
    calibrate(o);
    fault = argc > 4 && !strcmp(argv[4], "fault"), dots = argc > 4 && !strcmp(argv[4], "dots");
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + n; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + (uint64_t)kind};
        for (int k = 0; k < 4; k++) r();
        const Program program = make_program(kind % 10, r, RAM, SLOW);
        const std::string bad = run(program, kind % 10 == 7 ? 800000 : 100000, kind % 10 < 6, kind % 10 == 7);
        if (!bad.empty() && differ++ < 6) printf("%llu: %s\n", (unsigned long long)i, bad.c_str());
    }
    printf("{\"kind\":%d,\"programs\":%llu,\"differ\":%llu,\"instructions\":%llu,\"clocks\":%llu,\"interrupts\":%llu,\"picture_lines\":%llu,\"pixels\":%llu,\"lines_past_the_end\":%llu,\"stopped_outside_window\":%llu,\"stopped_odd_copper\":%llu}\n", kind, (unsigned long long)n, (unsigned long long)differ,
           (unsigned long long)instructions, (unsigned long long)colour_clocks, (unsigned long long)interrupts, (unsigned long long)lines, (unsigned long long)pixels, (unsigned long long)past_the_end, (unsigned long long)outside, (unsigned long long)odd);
    fflush(stdout);
    std::_Exit(differ ? 1 : 0);
}
