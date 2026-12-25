// The Rust CIA against vAmiga's, tick by tick of the E clock, on random accesses (MIT). vAmiga is only driven and observed.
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
struct Access {
    uint32_t at;
    enum { READ, WRITE, EVENT, FLAG, BIT } what;
    uint8_t reg, value;
};
static Oracle o;
static RrCia *rust;
static CIA *vamigas;
static uint64_t ticks, reads, interrupts, quirks;
static bool verbose, fault;

static std::string run(const std::vector<Access> &list, uint32_t length) {
    CIA &x = *vamigas;
    size_t n = 0;
    std::string moves, old;
    char s[500];
    bool stuck = false, line = false;
    int b_was = 0xffff, b_is = 0xffff; // port B and the event counter are compared where they are read: vAmiga's look does not show what a program sees
    for (uint32_t t = 0; t < length; t++) {
        for (const Cycle was = x.getClock(); x.getClock() == was;)
            o.clock();
        const int fell = rr_cia_tick(rust);
        ticks++;
        u8 theirs[16], ours[16];
        for (int r = 0; r < 16; r++)
            theirs[r] = x.spypeek((u16)r), ours[r] = rr_cia_look(rust, (u8)r);
        b_was = b_is, b_is = theirs[7] << 8 | theirs[6];
        const bool low = !x.getIrq();
        interrupts += low && !line;
        const char *bad = nullptr;
        if (low != (rr_cia_lines(rust) & 1) || fell != (low && !line)) bad = "interrupt line";
        line = low;
        for (int r = 0; r < 16 && !bad; r++)
            if (theirs[r] != ours[r] && r != 1 && (r < 8 || r > 11)) bad = CIARegEnum::key((CIAReg)r);
        auto show = [&](const u8 *v, char *to) {
            snprintf(to, 120, "A %02x%02x/%02x B %02x%02x/%02x event %02x%02x%02x icr %02x sdr %02x pins %02x %02x", v[5], v[4], v[14], v[7], v[6], v[15],
                     v[10], v[9], v[8], v[13], v[12], v[0], v[1]);
        };
        char a[120], b[120];
        if (verbose || bad) show(theirs, a), show(ours, b);
        if (verbose && old != a) {
            old = a;
            snprintf(s, sizeof s, "\n   %u %s line %d", t, a, low);
            moves += s;
        }
        if (bad) {
            snprintf(s, sizeof s, "%s at tick %u: vAmiga %s line %d, rust %s line %d", bad, t, a, low, b, rr_cia_lines(rust) & 1);
            return (moves.size() > 200000 ? moves.substr(moves.size() - 200000) : moves) + (verbose ? "\n" : "") + s;
        }
        for (; n < list.size() && list[n].at <= t; n++) {
            const Access &q = list[n];
            if (verbose) {
                static const char *names[] = {"read", "write", "event", "flag", "bit"};
                snprintf(s, sizeof s, " [%s %x %02x]", names[q.what], q.reg, q.value);
                moves += s;
            }
            if (q.what == Access::READ) {
                const u8 p = x.peek(q.reg), m = rr_cia_read(rust, q.reg);
                reads++;
                // vAmiga: bit 6 stays high when CRA is written, for pulses, in the tick timer B runs out (it asks the other timer's pulse).
                const u8 loose = q.reg == 1 && stuck ? 0x40 : 0;
                quirks += ((p ^ m) & loose) != 0;
                if ((p ^ m) & ~loose) {
                    snprintf(s, sizeof s, "read of %x at tick %u: vAmiga %02x, rust %02x", q.reg, t, p, m);
                    return moves + "\n" + s;
                }
            } else if (q.what == Access::WRITE) {
                x.poke(q.reg, q.value);
                if (q.reg == 14) stuck = (q.value & 6) == 2 && b_was <= 1;
                rr_cia_write(rust, q.reg, fault && q.reg == 4 ? q.value ^ 1 : q.value);
            } else if (q.what == Access::EVENT) {
                x.tod.increment();
                rr_cia_count_event(rust);
            } else if (q.what == Access::FLAG) {
                x.emulateFallingEdgeOnFlagPin();
                rr_cia_flag(rust);
            } else {
                x.emulateFallingEdgeOnCntPin();
                x.setSP(q.value);
                x.emulateRisingEdgeOnCntPin();
                rr_cia_serial_bit(rust, q.value);
            }
        }
    }
    return "";
}
// Kind 0: the timers, steady. 1: and written again while they run. 2: and interrupts read and masked. 3: the event counter and its alarm.
// 4: bits on the serial line. 5: everything. 6: the serial line as a program uses it for the keyboard's handshake, timers that count its clock, bytes sent.
static std::vector<Access> scene(int kind, Rnd &r, uint32_t &length) {
    std::vector<Access> list;
    uint32_t t = 2;
    auto put = [&](decltype(Access::what) what, int reg, int value) {
        list.push_back({t, what, (uint8_t)reg, (uint8_t)value});
        t += 1 + (r(3) ? 0 : r(3));
    };
    auto write = [&](int reg, int value) { put(Access::WRITE, reg, value); };
    auto start = [&](int at) {
        const int mode = r(8) << 1;
        write(at, at == 14 ? mode | (r(5) != 0) | (r(4) == 0) << 4 : mode | (r(5) != 0) | (r(4) == 0) << 4 | (r(3) == 0) << 6);
    };
    auto latch = [&](int at) {
        // vAmiga sends a second byte one turn of the clock short when timer A runs out every other tick: not asked for.
        const int least = kind == 6 && at == 4 ? 2 : 0;
        write(at, std::max(least, (int)(r(3) ? r(20) : r(256))));
        write(at + 1, r(4) ? 0 : r(3));
    };
    auto event = [&](int alarm, int value) {
        if (kind == 5 && !r(3)) return;
        write(15, alarm << 7);
        write(10, value >> 16);
        write(9, value >> 8);
        write(8, value);
    };
    if (kind == 6) write(14, 0x40), write(14, 0); // CIA B starts in the middle of a byte in vAmiga
    write(13, 0x80 | r(32));
    write(3, r(256));
    if (kind != 3) {
        latch(4);
        latch(6);
        start(14);
        start(15);
    }
    if (kind == 3 || kind == 5) {
        const int now = r(3) ? r(0x1000) << 12 | (0xff0 + r(16)) : r(0x1000000);
        event(0, now);
        event(1, r(5) ? now + 1 + r(20) : now & 0xfff000);
    }
    const auto serial = [&] { return kind == 6 ? (r(3) ? 0 : 0x40) | (r(6) ? 0 : 0x20) : 0; };
    const int n = kind == 0 ? 0 : 30 + r(150);
    for (int k = 0; k < n; k++) {
        t += r(r(4) ? 12 : 200);
        const int g = r(16);
        if (kind == 3) {
            if (g < 11) put(Access::EVENT, 0, 0);
            else if (g < 14) put(Access::READ, 8 + r(3), 0);
            else if (g == 14) put(Access::READ, 13, 0);
            else if (r(2)) write(8 + r(3), r(256));
            else write(15, r(2) << 7);
        } else if (kind == 4) {
            if (g < 13) put(Access::BIT, 0, r(2));
            else if (g == 13) put(Access::READ, 12, 0);
            else if (g == 14) put(Access::READ, 13, 0);
            else write(13, r(2) << 7 | r(32));
        } else if (kind == 6) {
            if (g < 9) put(Access::BIT, 0, r(2));
            else if (g == 9) put(Access::READ, 12, 0);
            else if (g == 10) put(Access::READ, 13, 0);
            else if (g == 11) write(13, r(2) << 7 | r(32));
            else if (g == 12) write(12, r(256));
            else if (g == 13) latch(r(2) ? 4 : 6);
            else if (g == 14) write(14, r(8) << 1 | (r(5) != 0) | serial());
            else write(15, r(8) << 1 | (r(5) != 0) | (r(3) ? 0 : 0x20));
        } else if (kind == 5 && r(3) == 0) {
            if (g < 4) put(Access::EVENT, 0, 0);
            else if (g < 7) put(Access::BIT, 0, r(2));
            else if (g == 7) put(Access::FLAG, 0, 0);
            else if (g < 12) put(Access::READ, r(16), 0);
            else if (g < 14) write(r(4), r(256));
            else write(8 + r(3), r(256));
        } else if (g < 4) latch(r(2) ? 4 : 6);
        else if (g < 6) write(4 + r(4), r(5) ? r(12) : r(256));
        else if (g < 10) start(14 + r(2));
        else if (kind >= 2 && g < 13) put(Access::READ, 13, 0);
        else if (kind >= 2 && g == 13) write(13, r(2) << 7 | r(32));
        else put(Access::READ, r(2) ? 1 : 4 + r(4), 0);
    }
    length = t + 300;
    return list;
}
int main(int argc, char **argv) {
    const int kind = argc > 1 ? atoi(argv[1]) : 0;
    const uint64_t n = argc > 2 ? strtoull(argv[2], 0, 10) : 50, first = argc > 3 ? strtoull(argv[3], 0, 10) : 0;
    verbose = getenv("V") != nullptr;
    fault = argc > 4; // any fourth argument: the Rust side gets a wrong latch, to see that the check notices
    o.start();
    o.emu.set(Opt::CIA_IDLE_SLEEP, false);
    o.emu.set(Opt::CIA_ECLOCK_SYNCING, false);
    rust = (RrCia *)calloc(1, rr_cia_size());
    uint64_t differ = 0;
    for (uint64_t i = first; i < first + n; i++) {
        Rnd r{(i + 1) * 0x9e3779b97f4a7c15ull + kind};
        for (int k = 0; k < 4; k++)
            r();
        o.restart();
        rr_cia_init(rust, kind == 6);
        // Kind 6 has CIA B, whose serial line nobody else drives: the keyboard would answer on CIA A's.
        vamigas = kind == 6 ? (CIA *)&o.amiga->ciaB : (CIA *)&o.amiga->ciaA;
        vamigas->poke(2, 0); // its ports are worked out again
        rr_cia_outside(rust, vamigas->getPA(), vamigas->getPB());
        uint32_t length = 0;
        const auto list = scene(kind, r, length);
        const std::string bad = run(list, length);
        if (!bad.empty() && differ++ < 8) printf("%llu: %s\n", (unsigned long long)i, bad.c_str());
    }
    printf("{\"kind\":%d,\"scenes\":%llu,\"differ\":%llu,\"ticks\":%llu,\"reads\":%llu,\"interrupts\":%llu,\"port_b_quirks\":%llu}\n", kind, (unsigned long long)n,
           (unsigned long long)differ, (unsigned long long)ticks, (unsigned long long)reads, (unsigned long long)interrupts, (unsigned long long)quirks);
    fflush(stdout);
    std::_Exit(differ ? 1 : 0);
}
