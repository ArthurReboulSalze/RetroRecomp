// The Rust Paula (and Agnus's sound DMA) against vAmiga's, colour clock by colour clock, on random writes (MIT). vAmiga is only driven
// and observed.
#include "oracle.h"
#include "rr_amiga_chipset.h"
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
constexpr size_t RAM = 1024 * 1024;
static Oracle o;
static RrAgnus *agnus;
static RrPaula *paula;
static std::vector<u8> ram(RAM);
static uint64_t clocks, words, bytes, interrupts, odd;
static bool verbose, fault;

// One channel of vAmiga's. `sound`: what its converter gets by its state, word and volume. vAmiga's own output leaves a byte out when no
// new word came since the last byte of that half; `skipped` counts them, and `unexplained` the outputs that this rule does not give.
struct Heard {
    int state, sound, given;
    bool high, low;
};
static uint64_t skipped, unexplained;
template <class M> static void hear(Heard &was, const M &m, Sampler &out) {
    const int s = (int)m.state;
    if (s != was.state) {
        bytes++;
        if (s == 2 || s == 3) {
            was.sound = (i8)(s == 2 ? m.buffer >> 8 : m.buffer) * (int)m.audvol;
            bool &open = s == 2 ? was.high : was.low;
            if (open)
                was.given = was.sound;
            else
                skipped++;
            open = false;
            if (out.elements[Sampler::prev(out.w)] != was.given) unexplained++;
        }
    }
    was.state = s;
}
static std::string run(const std::vector<Write> &w, uint64_t length) {
    Agnus &a = *o.agnus;
    Paula &p = o.amiga->paula;
    Heard heard[4] = {};
    size_t n = 0;
    std::string moves;
    char s[400];
    u16 before = 0;
    bool taken = false;
    uint64_t next = 0;
    for (uint64_t t = 0; t < length; t++) {
        // A 68000 writes only in a clock nobody else has, and every other clock at most: a write that meets a taken one waits.
        if (n < w.size() && w[n].at <= t && !taken && t >= next) {
            next = t + 2;
            const u16 value = fault && w[n].reg >= 0xa6 && (w[n].reg & 0xf) == 6 ? w[n].value ^ 1 : w[n].value;
            if (verbose) {
                snprintf(s, sizeof s, " %llu:%x:%03x=%04x", (unsigned long long)t, (int)a.pos.h, w[n].reg, w[n].value);
                moves += s;
                if (moves.size() > 2500) moves = moves.substr(moves.size() - 2500);
            }
            if (w[n].reg >= 0xaa && w[n].reg < 0xe0 && (w[n].reg & 0xe) == 0xa) heard[(w[n].reg - 0xaa) >> 4].high = heard[(w[n].reg - 0xaa) >> 4].low = true;
            o.poke(w[n].reg, w[n].value);
            rr_agnus_write(agnus, w[n].reg, value);
            rr_agnus_sound_requests(agnus, rr_paula_write(paula, w[n].reg, value));
            n++;
        }
        o.clock();
        RrBus m;
        rr_agnus_clock(agnus, ram.data(), RAM, &m);
        const int h = (int)a.pos.h;
        rr_agnus_sound_requests(agnus, rr_paula_clock(paula, (uint16_t)h, m.reg, m.data, rr_agnus_interrupts(agnus)));
        clocks++;
        if (verbose) {
            static std::string old;
            const int c = atoi(getenv("V"));
            auto show = [&](auto &q) {
                snprintf(s, sizeof s, "\n   %d%d%d data %04x word %04x vol %02x len %d/%d per %d wants %d again %d", (int)q.state >> 2, (int)q.state >> 1 & 1,
                         (int)q.state & 1, q.auddat, q.buffer, q.audvol, q.audlen, q.audlenLatch, q.audperLatch, q.audDR, q.intreq2);
            };
            c == 0 ? show(p.channel0) : c == 1 ? show(p.channel1) : c == 2 ? show(p.channel2) : show(p.channel3);
            if (s != old) {
                old = s;
                snprintf(s, sizeof s, " @%llu:%x req%04x adk%02x dma%03x", (unsigned long long)t, (int)a.pos.h, p.intreq, p.adkcon & 255, a.dmacon);
                moves += old + s + "\n   ";
            }
        }
        // A word for AUDxDAT, by DMA or by the Copper (its second word, still on the bus).
        if (m.reg >= 0xaa && m.reg < 0xe0 && (m.reg & 0xe) == 0xa) heard[(m.reg - 0xaa) >> 4].high = heard[(m.reg - 0xaa) >> 4].low = true;
        hear(heard[0], p.channel0, o.amiga->audioPort.sampler[0]);
        hear(heard[1], p.channel1, o.amiga->audioPort.sampler[1]);
        hear(heard[2], p.channel2, o.amiga->audioPort.sampler[2]);
        hear(heard[3], p.channel3, o.amiga->audioPort.sampler[3]);
        int16_t sound[4];
        rr_paula_sound(paula, sound);
        const int own = (int)a.busOwner[h], level = (int)rr_paula_interrupt_level(paula);
        const u16 intreq = rr_paula_read(paula, 0x1e);
        if (p.intreq & ~before) interrupts++;
        before = p.intreq;
        if (own >= 4 && own < 8) words++;
        taken = own != 0;
        const char *bad = nullptr;
        int which = 0;
        if (own != (int)m.owner)
            bad = "bus owner";
        else if (own >= 4 && own < 8 && (((a.busAddr[h] ^ m.address) & (RAM - 2)) || a.busData[h] != m.data))
            bad = "sound word";
        else if (p.intreq != intreq)
            bad = "INTREQ";
        else if (p.intena != rr_paula_read(paula, 0x1c) || p.adkcon != rr_paula_read(paula, 0x10))
            bad = "INTENA or ADKCON";
        else if (o.amiga->cpu.getIPL() != level)
            bad = "interrupt level";
        else
            for (int c = 0; c < 4; c++)
                if (heard[c].sound != sound[c]) bad = "sound", which = c;
        if (bad && own == 24 && (h & 1) && h < 0xe0) {
            odd++;
            return "";
        } // vAmiga's Copper on an odd clock, as in agnus.cpp
        if (bad) {
            snprintf(s, sizeof s, "%s %d at clock %llu, line %d h %x: vAmiga own %d addr %x irq %04x ipl %d sound %d, rust %d %x %04x %d %d", bad, which,
                     (unsigned long long)t, (int)a.pos.v, h, own, own ? a.busAddr[h] : 0, p.intreq, o.amiga->cpu.getIPL(), heard[which].sound, m.owner, m.address, intreq, level, sound[which]);
            return s + (verbose ? "\n   " + moves : "");
        }
    }
    return "";
}
#include "paula_scenes.h"
int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t n = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    verbose = getenv("V") != nullptr;
    fault = argc > 4; // any fourth argument: the Rust side gets wrong periods, to see that the check notices
    o.start();
    agnus = (RrAgnus *)calloc(1, rr_agnus_size());
    paula = (RrPaula *)calloc(1, rr_paula_size());
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + n; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + kind};
        for (int k = 0; k < 4; k++)
            r();
        o.restart();
        rr_agnus_init(agnus, (uint16_t)o.agnus->pos.v, (uint16_t)o.agnus->pos.h);
        rr_paula_init(paula);
        uint64_t length = 0;
        auto w = scene(kind, r, length);
        memcpy(o.ram(), ram.data(), RAM);
        const std::string bad = run(w, length);
        if (!bad.empty() && differ++ < 8) printf("%llu: %s\n", (unsigned long long)i, bad.c_str());
    }
    printf("{\"kind\":%d,\"scenes\":%llu,\"differ\":%llu,\"clocks\":%llu,\"sound_words\":%llu,\"bytes_heard\":%llu,\"interrupts\":%llu,\"vamiga_skips\":%llu,\"unexplained_outputs\":%llu,\"stopped_odd_copper\":%llu}\n", kind,
           (unsigned long long)n, (unsigned long long)differ, (unsigned long long)clocks, (unsigned long long)words, (unsigned long long)bytes,
           (unsigned long long)interrupts, (unsigned long long)skipped, (unsigned long long)unexplained, (unsigned long long)odd);
    fflush(stdout);
    std::_Exit(differ || unexplained ? 1 : 0);
}
