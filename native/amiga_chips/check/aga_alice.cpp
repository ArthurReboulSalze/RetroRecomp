// Our Alice against vAmiga's, colour clock by colour clock, on random screens (MIT). vAmiga is only driven and observed.
#include "aga_oracle.h"
#include "rr_amiga_chipset.h"
#include <algorithm>
using namespace vamiga;
struct Rnd {
    uint64_t s;
    uint32_t operator()() {
        s ^= s << 13;
        s ^= s >> 7;
        s ^= s << 17;
        return (uint32_t)(s >> 16);
    }
    uint32_t operator()(uint32_t n) { return (*this)() % n; }
};
struct Write {
    uint64_t at;
    uint16_t reg, value;
};
constexpr size_t RAM = 2048 * 1024;
static Oracle o;
static RrAgnus *ours;
static std::vector<u8> ram(RAM);
static uint64_t clocks, used;
static int verbose;
static uint64_t odd, outside, early, long_line;
static bool fault, blits, switches;
static std::string run(const std::vector<Write> &w, uint64_t length) {
    Agnus &a = *o.agnus;
    size_t n = 0;
    char why[400];
    struct Rec {
        int v, h, o1, o2;
        u32 a1, a2;
        u16 d1, d2;
    };
    Rec hist[16] = {};
    std::vector<std::string> moves;
    int last = 0;
    bool second = false;
    for (uint64_t t = 0; t < length; t++) {
        while (n < w.size() && w[n].at == t) {
            if (verbose) {
                snprintf(why, sizeof why, " c%d:%x %03x=%04x", (int)a.pos.v, (int)a.pos.h, w[n].reg, w[n].value);
                moves.push_back(why);
            }
            o.poke(w[n].reg, w[n].value);
            rr_agnus_write(ours, w[n].reg, fault && w[n].reg == 0x92 && t < 227 ? w[n].value ^ 8 : w[n].value);
            n++;
        }
        // The reference clears a line's record at its end: this clock's place is emptied first.
        o.clock();
        RrBus m;
        rr_agnus_clock(ours, ram.data(), RAM, &m);
        clocks++;
        const int h = (int)a.pos.h, v = (int)a.pos.v, own = (int)a.busOwner[h];
        const u32 beam = rr_agnus_beam(ours);
        Rec r{v, h, own, (int)m.owner, own ? a.busAddr[h] : 0, m.address, own ? a.busData[h] : (u16)0, m.data};
        memmove(hist, hist + 1, sizeof hist - sizeof *hist);
        hist[15] = r;
        if (own == 24 && m.owner == 24 && m.address != 0xffffffff) {
            if (second && !(last & 1)) {
                snprintf(why, sizeof why, " %d:%x %03x=%04x", v, h, last & 0x1fe, r.d1);
                if ((last & 0x1fe) < 0x180) moves.push_back(why);
            }
            last = r.d1;
            second = !second;
        }
        if (own == 24 && m.address == 0xffffffff) second = false;
        const char *bad = nullptr;
        if (own) used++;
        if ((int)(beam >> 16) != v || (int)(beam & 0xffff) != h)
            bad = "beam";
        else if (own == 26 && h == 0xe1 && a.pos.lol) {
            // vAmiga blocks an odd clock near the end of a long NTSC line after a jump of the Copper: the hardware has no reason to. A Blitter
            // that would have used it goes another way from there.
            long_line++;
            if (blits) return "";
        } else if (switches && own == 0 && m.owner == 2 && h == 0xe2) {
            // In a long line that a program cuts short by going to 50 Hz, vAmiga leaves out the last refresh.
        } else if (own != (int)m.owner)
            bad = "owner";
        else if (own > 2 && own != 26 && m.address != 0xffffffff && !(own == 24 && r.a1 < 0x200) && ((r.a1 ^ r.a2) & (RAM - 2)))
            bad = "address";
        else if (own > 2 && own != 26 && m.address != 0xffffffff && r.d1 != r.d2)
            bad = "data";
        if (bad && own == 24 && (h & 1) && h < 0xe0) {
            odd++;
            return "";
        } // vAmiga's Copper on an odd clock: the hardware has none
        if (bad && (rr_agnus_flags(ours) & 3) != 3 &&
            ((own >= 8 && own < 16) || ((own < 16 || own > 23) && m.owner >= 16 && m.owner < 24))) {
            outside++;
            return "";
        } // fetches, or bars sprites, outside the vertical window or with bitplane DMA off
        if (bad && own >= 16 && own < 24 && v < 25) {
            early++;
            return "";
        } // sprites in the vertical blanking
        if (bad) {
            snprintf(why, sizeof why, "%s at clock %llu line %d (%x) h %x: vA %s %x %04x, ours %u %x %04x [beam %x]", bad,
                     (unsigned long long)t, v, v, h, BusOwnerEnum::key((BusOwner)own), r.a1, r.d1, m.owner, m.address, m.data, beam);
            std::string s = why;
            if (verbose)
                for (auto &x : hist) {
                    snprintf(why, sizeof why, "\n    %d:%x  %s %x %04x | %d %x %04x", x.v, x.h, BusOwnerEnum::key((BusOwner)x.o1), x.a1,
                             x.d1, x.o2, x.a2, x.d2);
                    s += why;
                }
            if (verbose) {
                s += "\n    moves";
                for (size_t k = (int)moves.size() > 26 ? moves.size() - 26 : 0; k < moves.size(); k++)
                    s += moves[k];
            }
            return s;
        }
    }
    if (memcmp(ram.data(), o.ram(), RAM)) return "memory";
    return "";
}
#include "aga_scenes.h"
int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t n = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    verbose = getenv("V") != nullptr;
    fault = argc > 4; // any fourth argument: our side gets a wrong first DDFSTRT, to see that the check notices
    o.ntsc = kind >= 10; // kinds 10 to 16: the same at 60 Hz
    blits = kind % 10 >= 4, switches = kind % 10 == 6;
    o.start();
    ours = (RrAgnus *)calloc(1, rr_agnus_size());
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + n; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + kind};
        for (int k = 0; k < 4; k++)
            r();
        o.restart();
        rr_alice_init(ours, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h);
        if (o.ntsc) rr_agnus_write(ours, 0x1dc, 0);
        std::string note;
        uint64_t length = 0;
        auto w = scene(switches ? 0 : kind % 10, r, length, note);
        if (switches) { // bitplanes alone; the program goes to 50 or 60 Hz and back, at any clock
            const uint64_t there = r(130000), back = there + 1 + r(130000);
            w.push_back({there, 0x1dc, (uint16_t)(o.ntsc ? 0x20 : 0)}), w.push_back({back, 0x1dc, (uint16_t)(o.ntsc ? 0 : 0x20)});
            std::stable_sort(w.begin(), w.end(), [](const Write &a, const Write &b) { return a.at < b.at; });
            length = 330000;
        }
        memcpy(o.ram(), ram.data(), RAM);
        std::string bad = run(w, length);
        if (!bad.empty() && differ++ < 8) printf("%llu: %s\n    %s\n", (unsigned long long)i, bad.c_str(), note.c_str());
    }
    printf("{\"kind\":%d,\"scenes\":%llu,\"differ\":%llu,\"clocks\":%llu,\"bus_used\":%llu,\"stopped_odd_copper\":%llu,\"stopped_outside_"
           "window\":%llu,\"stopped_early_sprite\":%llu,\"long_line\":%llu}\n",
           kind, (unsigned long long)n, (unsigned long long)differ, (unsigned long long)clocks, (unsigned long long)used,
           (unsigned long long)odd, (unsigned long long)outside, (unsigned long long)early, (unsigned long long)long_line);
    fflush(stdout);
    std::_Exit(differ ? 1 : 0);
}
