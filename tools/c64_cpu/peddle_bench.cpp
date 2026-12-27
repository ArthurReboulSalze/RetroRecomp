// Bare-bus bench: the generated instruction code (ops.inc) with Peddle's own interrupt sequence and its own fallback for the 20 opcodes it does not
// generate, against Peddle alone. Same 64 KiB, same registers, same random schedule of RDY / IRQ / NMI line changes (applied where the machine applies them:
// after the clock tick, before the CPU step). Compared: every bus access with its clock, and the registers at the end of every instruction.
// Peddle is the real one, from the staged core (MIT); the machine around it is replaced by a stub (stub/SubComponent.h).
// Run by tools/c64_cpu_selftest.py, which writes helpers.inc and ops.inc from retrorecomp/c64_cpu_forms.py.
//   peddle_bench [runs] [cycles per run] [seed] [mode]
// mode: 0 = RDY, IRQ and NMI random, 1 = interrupts only, 2 = RDY only, 3 = none of them (only the code against Peddle)
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>

#include "PeddleConfig.h"
#include "Peddle.h"

namespace vc64 { class C64 { }; }
using namespace vc64;
using namespace vc64::peddle;
using Peddle_ = vc64::peddle::Peddle;
static constexpr CPURevision MODEL = CPURevision::MOS_6510;

struct Ev { uint8_t kind; uint8_t mask; };           // 0 rdy down, 1 rdy up, 2 irq down, 3 irq up, 4 nmi down, 5 nmi up
struct Sched { std::vector<std::pair<int64_t, Ev>> list; };

struct Access { int64_t clock; uint16_t addr; uint8_t val; bool write; };
static bool operator==(const Access &a, const Access &b) { return a.clock == b.clock && a.addr == b.addr && a.val == b.val && a.write == b.write; }

struct Snap { int64_t clock; uint16_t pc; uint8_t a, x, y, sp, p; bool b, doIrq, doNmi; uint8_t pdata, pdir; };
static bool operator==(const Snap &a, const Snap &b)
{
    return a.clock == b.clock && a.pc == b.pc && a.a == b.a && a.x == b.x && a.y == b.y && a.sp == b.sp && a.p == b.p && a.b == b.b && a.doIrq == b.doIrq
           && a.doNmi == b.doNmi && a.pdata == b.pdata && a.pdir == b.pdir;
}

struct Bench : Peddle_ {
    Bench(C64 &c) : Peddle_(c) { }
    uint8_t *ram = nullptr;
    std::vector<Access> trace;
    std::vector<Snap> snaps;
    std::vector<std::pair<uint16_t, uint8_t>> undo;
    const Sched *sched = nullptr;
    size_t at = 0;

    // Peddle's bus
    uint8_t read(uint16_t a) override { uint8_t v = ram[a]; trace.push_back({clock, a, v, false}); return v; }
    void write(uint16_t a, uint8_t v) override { undo.push_back({a, ram[a]}); ram[a] = v; trace.push_back({clock, a, v, true}); }
    uint8_t readDasm(uint16_t a) const override { return ram[a]; }

    // the machine's before of a cycle: clock, then the other chips' changes of the lines
    void tick()
    {
        ++clock;
        while (at < sched->list.size() && sched->list[at].first <= clock) {
            auto &e = sched->list[at++].second;
            switch (e.kind) {
                case 0: pullDownRdyLine(e.mask); break;
                case 1: releaseRdyLine(e.mask); break;
                case 2: pullDownIrqLine(e.mask); break;
                case 3: releaseIrqLine(e.mask); break;
                case 4: pullDownNmiLine(e.mask); break;
                default: releaseNmiLine(e.mask); break;
            }
        }
    }
    void snapshot()
    {
        snaps.push_back({clock, reg.pc, reg.a, reg.x, reg.y, reg.sp, getP(), reg.sr.b, doIrq, doNmi, reg.pport.data, reg.pport.direction});
    }

    // oracle: Peddle alone
    void run_peddle(int64_t cycles)
    {
        while (clock < cycles) {
            tick();
            bool was_fetch = next == fetch;
            execute<MODEL>();
            if (!was_fetch && next == fetch) snapshot();
        }
    }

    // ---- the native side: the bus protocol of the generated code ----
    void begin() { tick(); }
    void end() { }
    void idle() { begin(); end(); }
    bool rdy() { return rdyLine != 0; }
    uint8_t rd(uint16_t a)
    {
        if (a < 2) return a ? readPort() : readPortDir();
        return read(a);
    }
    void wr(uint16_t a, uint8_t v)
    {
        if (a < 2) { a ? writePort(v) : writePortDir(v); return; }      // the port: the bench's has no banking
        write(a, v);
    }
    uint8_t rdc(uint16_t a)                                             // one read cycle with its stall loop
    {
        for (;;) {
            begin();
            if (!rdy()) { uint8_t v = rd(a); end(); return v; }
            end();
        }
    }
    uint8_t read_(uint16_t a) { return rdc(a); }
    uint8_t read_poll(uint16_t a)
    {
        for (;;) {
            begin();
            poll();
            if (!rdy()) { uint8_t v = rd(a); end(); return v; }
            end();
        }
    }
    void write_(uint16_t a, uint8_t v) { begin(); wr(a, v); end(); }
    void poll() { doIrq = (levelDetector.delayed() && !reg.sr.i); doNmi = edgeDetector.delayed(); }
    void poll_again() { doIrq |= (levelDetector.delayed() != 0 && !reg.sr.i); doNmi |= (edgeDetector.delayed() != 0); }
    void poll_irq() { doIrq = (levelDetector.delayed() && !reg.sr.i); }
    void poll_nmi() { doNmi = edgeDetector.delayed(); }
    bool write_hijack(uint16_t a, uint8_t v) { begin(); wr(a, v); bool edge = edgeDetector.current(); if (edge) edgeDetector.clear(); end(); return edge; }
    void clear_nmi() { doNmi = false; }

    void run_native(int64_t cycles);
};

// The generated code calls b.read / b.write: give it the native names through a thin adapter
struct NativeBus {
    Bench &B;
    void begin() { B.begin(); }
    void end() { B.end(); }
    bool rdy() { return B.rdy(); }
    void idle() { B.idle(); }
    uint8_t rd(uint16_t a) { return B.rd(a); }
    void wr(uint16_t a, uint8_t v) { B.wr(a, v); }
    uint8_t read(uint16_t a) { return B.rdc(a); }
    void write(uint16_t a, uint8_t v) { B.write_(a, v); }
    uint8_t read_poll(uint16_t a) { return B.read_poll(a); }
    void poll() { B.poll(); }
    void poll_again() { B.poll_again(); }
    void poll_irq() { B.poll_irq(); }
    void poll_nmi() { B.poll_nmi(); }
    bool write_hijack(uint16_t a, uint8_t v) { return B.write_hijack(a, v); }
    void clear_nmi() { B.clear_nmi(); }
};

#include "helpers.inc"              // get_p / set_p / adc / sbc / cmp / arr over Peddle's Registers (written by tools/c64_cpu_selftest.py)
#ifndef OPS_FILE
#define OPS_FILE "ops.inc"
#endif
#include OPS_FILE

long native_instructions = 0, fallback_instructions = 0, interrupt_entries = 0;

void Bench::run_native(int64_t cycles)
{
    NativeBus nb{*this};
    while (clock < cycles) {
        // instruction boundary
        if (doNmi || doIrq) {
            // as the machine's side does it: an idle fetch with its RDY stall, then the generated entry
            const bool nmi = doNmi;
            for (;;) {
                begin();
                if (!rdy()) { rd(reg.pc); if (nmi) { edgeDetector.clear(); doNmi = false; } doIrq = false; end(); break; }
                end();
            }
            exec_entry(reg, nb, nmi);
            interrupt_entries++;
            reg.pc0 = reg.pc;
            next = fetch;
            snapshot();
            continue;
        }
        // cycle 1: the opcode fetch, with its RDY stall
        uint8_t op;
        for (;;) {
            begin();
            if (!rdy()) { op = rd(reg.pc); end(); break; }
            end();
        }
        reg.ir = op;
        reg.pc++;
        if (exec_op(reg, nb, op)) {
            native_instructions++;
            reg.pc0 = reg.pc;
            next = fetch;
        } else {
            fallback_instructions++;
            next = actionFunc[op];
            do {
                tick();
                execute<MODEL>();
            } while (next != fetch);
        }
        snapshot();
    }
}

static uint64_t rng_state;
static uint32_t rnd() { rng_state ^= rng_state << 13; rng_state ^= rng_state >> 7; rng_state ^= rng_state << 17; return (uint32_t)(rng_state >> 16); }
static uint32_t below(uint32_t n) { return rnd() % n; }

static void make_schedule(Sched &s, int64_t cycles, int mode, bool dense)
{
    s.list.clear();
    auto lines = [&](uint8_t down, uint8_t up, int sources, int on_chance, int min_len, int max_len) {
        for (int src = 0; src < sources; src++) {
            int64_t t = 1 + below(dense ? 24 : 400);
            while (t < cycles) {
                int64_t len = min_len + below(max_len - min_len + 1);
                s.list.push_back({t, {down, (uint8_t)(1 << src)}});
                s.list.push_back({t + len, {up, (uint8_t)(1 << src)}});
                t += len + 1 + below(dense ? on_chance / 12 + 1 : on_chance);
            }
        }
    };
    if (mode == 0 || mode == 2) lines(0, 1, 2, 300, 1, 45);        // RDY: windows up to a bad line's length
    if (mode == 0 || mode == 1) { lines(2, 3, 3, 250, 1, 200); lines(4, 5, 2, 600, 1, 30); }
    std::stable_sort(s.list.begin(), s.list.end(), [](auto &a, auto &b) { return a.first < b.first; });
}

int main(int argc, char **argv)
{
    int runs = argc > 1 ? atoi(argv[1]) : 100;
    int64_t cycles = argc > 2 ? atoll(argv[2]) : 3000;
    uint64_t seed = argc > 3 ? (uint64_t)atoll(argv[3]) : 1;
    int mode = argc > 4 ? atoi(argv[4]) : 0;
    bool focus = argc > 5 && atoi(argv[5]) != 0;      // 1: one chosen opcode first at every run, the runs go over all 256 opcodes in turn, 24 cycles each
    if (focus) cycles = 90;
    std::vector<int> failing(256, 0), seen(256, 0);
    rng_state = 0x9E3779B97F4A7C15ull ^ (seed * 0x2545F4914F6CDD1Dull);
    static C64 theC64;
    static uint8_t ram0[65536], ramA[65536], ramB[65536];
    int bad = 0;
    for (int run = 0; run < runs && (focus || bad < 5); run++) {
        for (int i = 0; i < 65536; i++) ram0[i] = (uint8_t)rnd();
        if (below(2)) {        // sometimes a mostly-code memory: low opcodes of the documented set, so the programs go far
            for (int i = 0; i < 65536; i++) if (below(3)) ram0[i] = (uint8_t)(rnd() & 0xFB | 0x01);
        }
        uint16_t pcx = rnd();
        int op_focus = run % 256;
        if (focus) ram0[pcx] = (uint8_t)op_focus;
        Sched sched;
        make_schedule(sched, cycles, mode, focus);
        Bench O(theC64), N(theC64);
        memcpy(ramA, ram0, 65536); memcpy(ramB, ram0, 65536);
        O.ram = ramA; N.ram = ramB; O.sched = N.sched = &sched;
        uint8_t a = rnd(), x = rnd(), y = rnd(), sp = rnd(), p = rnd();
        uint16_t pc = focus ? pcx : (uint16_t)rnd();
        uint8_t pdata = rnd(), pdir = rnd();
        for (Bench *c : {&O, &N}) {
            c->setModel(MODEL);
            c->reset();
            c->trace.clear();
            c->reg.a = a; c->reg.x = x; c->reg.y = y; c->reg.sp = sp; c->reg.pc = c->reg.pc0 = pc;
            c->setP(p & ~0x10 | 0x10);
            c->reg.pport.data = pdata; c->reg.pport.direction = pdir;
            c->clock = 0; c->at = 0;
        }
        O.run_peddle(cycles);
        N.run_native(cycles);
        // compare up to the shorter prefix of clocks both reached (the last instruction may overrun the budget differently)
        int64_t limit = std::min(O.clock, N.clock);
        if (focus && !O.snaps.empty()) limit = std::min(limit, O.snaps[0].clock);        // focused: the first instruction only
        auto cut = [&](auto &v) { while (!v.empty() && v.back().clock > limit) v.pop_back(); };
        cut(O.trace); cut(N.trace); cut(O.snaps); cut(N.snaps);
        bool same = O.trace == N.trace && O.snaps == N.snaps;
        if (focus) { seen[op_focus]++; if (!same) failing[op_focus]++; }
        if (!same && focus && failing[op_focus] > 1) { bad++; continue; }
        if (!same) {
            bad++;
            printf("MISMATCH run %d (seed %llu, mode %d): start pc %04X a %02X x %02X y %02X sp %02X p %02X\n", run, (unsigned long long)seed, mode, pc, a, x, y, sp, p);
            size_t n = std::min(O.trace.size(), N.trace.size()), i = 0;
            while (i < n && O.trace[i] == N.trace[i]) i++;
            printf("  first bus difference at access %zu of %zu/%zu:\n", i, O.trace.size(), N.trace.size());
            if (i < n) {
                int64_t c = O.trace[i].clock;
                for (size_t q = 0; q < O.snaps.size(); q++) if (O.snaps[q].clock >= c) { uint16_t spc = q ? O.snaps[q - 1].pc : pc; printf("  instruction at %04X: opcode %02X %02X %02X (ending at c%lld)\n", spc, ram0[spc], ram0[(uint16_t)(spc + 1)], ram0[(uint16_t)(spc + 2)], (long long)O.snaps[q].clock); break; }
            }
            for (size_t k = i > 4 ? i - 4 : 0; k < std::min(n, i + 3); k++)
                printf("    #%zu  peddle c%lld %c%04X=%02X    native c%lld %c%04X=%02X\n", k, (long long)O.trace[k].clock, O.trace[k].write ? 'w' : 'r', O.trace[k].addr, O.trace[k].val,
                       (long long)N.trace[k].clock, N.trace[k].write ? 'w' : 'r', N.trace[k].addr, N.trace[k].val);
            size_t m = std::min(O.snaps.size(), N.snaps.size()), j = 0;
            while (j < m && O.snaps[j] == N.snaps[j]) j++;
            if (j < m) {
                auto &s = O.snaps[j]; auto &t = N.snaps[j];
                printf("  first register difference at instruction end #%zu:\n    peddle c%lld pc %04X a %02X x %02X y %02X sp %02X p %02X irq %d nmi %d\n    native c%lld pc %04X a %02X x %02X y %02X sp %02X p %02X irq %d nmi %d\n",
                       j, (long long)s.clock, s.pc, s.a, s.x, s.y, s.sp, s.p, s.doIrq, s.doNmi, (long long)t.clock, t.pc, t.a, t.x, t.y, t.sp, t.p, t.doIrq, t.doNmi);
                if (j > 0) { auto &q = O.snaps[j - 1]; printf("    previous end: c%lld pc %04X (opcode %02X)\n", (long long)q.clock, q.pc, ram0[q.pc]); }
            }
        }
    }
    if (focus) { printf("opcodes with a difference:"); for (int o = 0; o < 256; o++) if (failing[o]) printf(" %02X(%d/%d)", o, failing[o], seen[o]); printf("\n"); }
    printf("%d runs of %lld cycles, mode %d: %d mismatches; native instructions %ld, fallback to Peddle %ld, interrupt entries %ld\n", runs, (long long)cycles, mode, bad,
           native_instructions, fallback_instructions, interrupt_entries);
    return bad ? 1 : 0;
}
