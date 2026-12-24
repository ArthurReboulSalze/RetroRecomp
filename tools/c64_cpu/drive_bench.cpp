// Bare-bus bench of the drive's 6502 (drive_ops.inc, written by retrorecomp/c64_drive_forms.py) against Peddle as a MOS 6502. The generated code can stop before
// any cycle and go on later, so it is stopped at random (often after every single cycle) and its WHOLE state (the step it is at, the registers, the latches
// adl, adh, idl, d, the polled interrupts) must be Peddle's at that cycle, with the same bus accesses at the same clocks. The IRQ and NMI lines and the
// SO pin (the V flag the disk's bytes set) change at random. Peddle is the real one, from the staged core (MIT). Run by tools/c64_cpu_selftest.py.
//   drive_bench [runs] [cycles per run] [seed] [focus]        focus 1: the runs start on each of the 256 opcodes in turn
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <tuple>
#include <vector>

#include "PeddleConfig.h"
#include "Peddle.h"

namespace vc64 { class C64 { }; }
using namespace vc64;
using namespace vc64::peddle;
static constexpr CPURevision MODEL = CPURevision::MOS_6502;

struct Change { int64_t clock; int kind; uint8_t mask; };           // 0 IRQ down, 1 IRQ up, 2 NMI down, 3 NMI up, 4 V set
using Access = std::tuple<int64_t, uint16_t, uint8_t, bool>;
using State = std::tuple<int64_t, int, uint16_t, uint16_t, uint8_t, uint8_t, uint8_t, uint8_t, uint8_t, uint8_t, uint8_t, uint8_t, uint8_t, bool, uint8_t, bool, bool, bool>;
static uint64_t generated, by_peddle, entries, stops;

struct Machine;
static void drive(Machine &m);

struct Machine : vc64::peddle::Peddle {
    Machine(C64 &c) : vc64::peddle::Peddle(c) { }
    uint8_t ram[65536];
    std::vector<Access> bus;
    const std::vector<Change> *changes = nullptr;
    size_t at = 0;
    int64_t limit = 0;

    uint8_t read(uint16_t a) override { bus.push_back({clock, a, ram[a], false}); return ram[a]; }
    void write(uint16_t a, uint8_t v) override { ram[a] = v; bus.push_back({clock, a, v, true}); }
    uint8_t readDasm(uint16_t a) const override { return ram[a]; }
    void after()                                                    // where the VIAs run in the machine: after the CPU, in the same cycle
    {
        for (; at < changes->size() && (*changes)[at].clock <= clock; at++) {
            auto &c = (*changes)[at];
            switch (c.kind) { case 0: pullDownIrqLine(c.mask); break; case 1: releaseIrqLine(c.mask); break; case 2: pullDownNmiLine(c.mask); break; case 3: releaseNmiLine(c.mask); break; default: setV(true); }
        }
    }
    State state() const
    {
        return {clock, int(next), reg.pc, reg.pc0, reg.ir, reg.sp, reg.a, reg.x, reg.y, reg.adl, reg.adh, reg.idl, reg.d, bool(reg.ovl), getP(), bool(reg.sr.b), doIrq, doNmi};
    }
    void oracle() { ++clock; execute<MODEL>(); after(); }

    // the side of the generated code
    bool open() { if (clock >= limit) return false; ++clock; return true; }
    void close() { after(); }
    uint8_t rd(uint16_t a) { return read(a); }
    void wr(uint16_t a, uint8_t v) { write(a, v); }
    void poll() { doIrq = (levelDetector.delayed() && !reg.sr.i); doNmi = edgeDetector.delayed(); }
    void poll_again() { doIrq |= (levelDetector.delayed() != 0 && !reg.sr.i); doNmi |= (edgeDetector.delayed() != 0); }
    void poll_irq() { doIrq = (levelDetector.delayed() && !reg.sr.i); }
    void poll_nmi() { doNmi = edgeDetector.delayed(); }
    bool nmi() const { return doNmi; }
    bool irq() const { return doIrq; }
    void taken_nmi() { edgeDetector.clear(); doNmi = false; doIrq = false; }
    void taken_irq() { doIrq = false; }
    bool hijack() { bool edge = edgeDetector.current(); if (edge) edgeDetector.clear(); return edge; }
    void drop_nmi() { doNmi = false; }
    uint8_t p() const { return getP(); }
    void count(uint8_t op, uint16_t pc);
    void entry() { entries++; }
    void peddle() { execute<MODEL>(); }
    void go(int64_t to);
};

#include "helpers.inc"
#include "drive_ops.inc"
void Machine::count(uint8_t op, uint16_t) { (GENERATED[op] ? generated : by_peddle)++; }
void Machine::go(int64_t to) { limit = to; run(*this, reg, next); }

static uint64_t seed_;
static uint32_t rnd() { seed_ ^= seed_ << 13; seed_ ^= seed_ >> 7; seed_ ^= seed_ << 17; return uint32_t(seed_ >> 16); }

int main(int argc, char **argv)
{
    int runs = argc > 1 ? atoi(argv[1]) : 1000, bad = 0;
    int64_t cycles = argc > 2 ? atoll(argv[2]) : 60;
    seed_ = 0x9E3779B97F4A7C15ull ^ (uint64_t(argc > 3 ? atoll(argv[3]) : 1) * 0x2545F4914F6CDD1Dull);
    bool focus = argc > 4 && atoi(argv[4]);
    static C64 c64;
    static Machine peddle(c64), native(c64);
    static uint8_t memory[65536];
    std::vector<int> failing(256);
    for (int number = 0; number < runs && bad < 200; number++) {
        for (auto &byte : memory) byte = uint8_t(rnd());
        if (rnd() & 1) for (auto &byte : memory) if (rnd() % 3) byte = uint8_t((rnd() & 0xFB) | 1);     // mostly documented opcodes: the programs go far
        uint16_t pc = uint16_t(rnd());
        if (focus) memory[pc] = uint8_t(number);
        std::vector<Change> changes;
        if (rnd() % 4) for (int source = 0; source < 3; source++)
            for (int64_t t = 1 + rnd() % 20; t < cycles;) {
                int64_t end = t + 1 + rnd() % (source == 2 ? 12 : 60);
                changes.push_back({t, source == 2 ? 2 : 0, uint8_t(1 << source)});
                changes.push_back({end, source == 2 ? 3 : 1, uint8_t(1 << source)});
                if (rnd() & 1) changes.push_back({t + rnd() % 9, 4, 0});
                t = end + 1 + rnd() % (focus ? 20 : 300);
            }
        std::stable_sort(changes.begin(), changes.end(), [](auto &a, auto &b) { return a.clock < b.clock; });
        uint8_t a = uint8_t(rnd()), x = uint8_t(rnd()), y = uint8_t(rnd()), sp = uint8_t(rnd()), p = uint8_t(rnd());
        for (auto *m : {&peddle, &native}) {
            m->setModel(MODEL); m->reset(); memcpy(m->ram, memory, sizeof memory);
            m->bus.clear(); m->changes = &changes; m->at = 0;
            m->reg.a = a; m->reg.x = x; m->reg.y = y; m->reg.sp = sp; m->reg.pc = m->reg.pc0 = pc; m->setP(p | 0x10); m->clock = 0;
        }
        bool each = rnd() & 1, same = true;
        while (same && native.clock < cycles) {
            native.go(native.clock + (each ? 1 : 1 + rnd() % 14));
            stops++;
            while (peddle.clock < native.clock) peddle.oracle();
            same = peddle.state() == native.state();
        }
        same = same && peddle.bus == native.bus && !memcmp(peddle.ram, native.ram, sizeof memory);
        if (!same) {
            bad++;
            failing[memory[pc]]++;
            if (bad <= 3) {
                auto s = [](const Machine &m) { printf("    step %d clock %lld pc %04X pc0 %04X ir %02X a %02X x %02X y %02X sp %02X p %02X adl %02X adh %02X idl %02X d %02X ovl %d irq %d nmi %d\n", int(std::get<1>(m.state())), (long long)m.clock,
                    m.reg.pc, m.reg.pc0, m.reg.ir, m.reg.a, m.reg.x, m.reg.y, m.reg.sp, m.getP(), m.reg.adl, m.reg.adh, m.reg.idl, m.reg.d, int(m.reg.ovl), int(m.irq()), int(m.nmi())); };
                printf("MISMATCH run %d, first opcode %02X\n", number, memory[pc]); s(peddle); s(native);
            }
        }
    }
    printf("opcodes with a difference:"); for (int op = 0; op < 256; op++) if (failing[op]) printf(" %02X(%d)", op, failing[op]);
    printf("\n%d runs of %lld cycles: %d mismatches; the state compared at %llu stops; generated instructions %llu, interrupt entries %llu, left to Peddle %llu\n", runs, (long long)cycles, bad,
           (unsigned long long)stops, (unsigned long long)generated, (unsigned long long)entries, (unsigned long long)by_peddle);
    return bad != 0;
}
