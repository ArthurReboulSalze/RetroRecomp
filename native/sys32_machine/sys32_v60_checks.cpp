/* One instruction at a time through the staged V60 core (tools/sys32_v60_selftest.py; never in a game). Original RetroRecomp code: MIT.
 *
 * stdin: one case a line, « <bytes in hex> [register=value]... »; registers r0 to r31 (hexadecimal), psw for the PSW. The bytes sit at
 * 100000; every register starts at 200000 + 100 * its number, the memory is a 2 MiB RAM whose bytes are a fixed function of the address.
 * stdout: « ok <pc advance> <r0> <r1> <r2> <r3> <psw flags ZSOC> » or « stop <reason> ».
 *
 * With « seed=<n> step=<form number> » the registers and the flags are random and the case runs twice, on the core and on its native step:
 * « same », or « differ » with what did. Every bus cycle counts, in its order: address, byte lanes, data.
 * With « step=<form number> show » (tools/sys32_v60_vectors.py) the two runs take the registers and the PSW of the line instead, and the
 * same verdict is followed by the core's run, then by the step's: « |<stop or empty>|<pc advance>|<psw>|<r0 to r31> » each. */
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>

#include "sys32_v60.h"

namespace {
const uint32_t CODE = 0x100000;
uint8_t memory[0x1000000];

uint64_t cycles_hash;
unsigned writes, written[4096];

uint16_t peek16(uint32_t a) { a &= 0xfffffe; return uint16_t(memory[a] | memory[a + 1] << 8); }
void note(uint64_t v) { cycles_hash = (cycles_hash ^ v) * 1099511628211u; }
uint16_t read16(void *, uint32_t a, uint16_t mask) {
    note(uint64_t(a) << 16 | mask);
    return peek16(a);
}
void write16(void *, uint32_t a, uint16_t d, uint16_t mask) {
    note(uint64_t(1) << 63 | uint64_t(a) << 16 | mask);
    note(d & mask);
    a &= 0xfffffe;
    if (writes < 4096) written[writes++] = a;
    if (mask & 0xff) memory[a] = uint8_t(d);
    if (mask & 0xff00) memory[a + 1] = uint8_t(d >> 8);
}
uint16_t fetch16(void *, uint32_t a) { return peek16(a); }
void fill(uint32_t from, uint32_t to) { for (uint32_t i = from; i < to; ++i) memory[i] = uint8_t(i * 7 + (i >> 8) * 13 + 1); }
uint8_t acknowledge(void *) { return 0; }
}

extern "C" const Sys32V60Native sys32_v60_game;

extern "C" uint16_t sys32_read16(void *c, uint32_t a, uint16_t mask) { return read16(c, a, mask); }
extern "C" void sys32_write16(void *c, uint32_t a, uint16_t d, uint16_t mask) { write16(c, a, d, mask); }
extern "C" void sys32_v60_stopped(const char *reason) { throw std::runtime_error(reason); }

/* Puts back what a run wrote, so that the second one finds the same memory. */
void undo() {
    for (unsigned i = 0; i < writes; ++i) fill(written[i], written[i] + 2);
    writes = 0;
}

struct Result { Sys32V60State state; uint64_t cycles; std::string stop; };

Result run_once(const Sys32V60State &state, const uint8_t *bytes, unsigned count) {
    Result result;
    for (unsigned i = 0; i < count; ++i) memory[CODE + i] = bytes[i];
    cycles_hash = 14695981039346656037u;
    writes = 0;
    sys32_v60_set(&state);
    try { sys32_v60_run(1); } catch (const std::exception &error) { result.stop = error.what(); }
    sys32_v60_get(&result.state);
    result.cycles = cycles_hash;
    undo();
    return result;
}

void verdict(const Result &core, const Result &step) {
    if (core.stop != step.stop) { std::printf("differ: core « %s » step « %s »", core.stop.c_str(), step.stop.c_str()); return; }
    if (!core.stop.empty()) { std::printf("same (both stop)"); return; }
    for (int i = 0; i < SYS32_V60_REGISTERS; ++i)
        if (core.state.reg[i] != step.state.reg[i]) { std::printf("differ: register %d core %08x step %08x", i, core.state.reg[i], step.state.reg[i]); return; }
    std::printf("%s", core.cycles == step.cycles ? "same" : "differ: the bus cycles");
}

/* One run's state, for « show ». */
void show_run(const Result &result) {
    std::string stop = result.stop;
    for (char &c : stop) if (c == '\n' || c == '|') c = ' ';
    std::printf("|%s|%d|%08x|", stop.c_str(), int(result.state.reg[SYS32_V60_PC] - CODE), result.state.reg[SYS32_V60_PSW]);
    for (int i = 0; i < 32; ++i) std::printf(i ? " %08x" : "%08x", result.state.reg[i]);
}

void compare(Sys32V60State state, uint32_t seed, uint32_t lengths, unsigned form, const uint8_t *bytes, unsigned count, bool show) {
    static uint16_t page[0x10000];
    static const uint16_t *pages[0x20];
    uint64_t random = seed * 0x9e3779b97f4a7c15u + 1;
    auto next = [&random] { random ^= random << 13; random ^= random >> 7; random ^= random << 17; return uint32_t(random >> 16); };
    static const uint32_t special[] = {0, 1, 0xffffffff, 0x80000000, 0x7fffffff, 0x80, 0x7f, 0xff, 0x8000, 0xffff, 32, 8};
    for (int i = 0; !show && i < 32; ++i) {
        uint32_t r = lengths >> i & 1 ? 2 : next();
        state.reg[i] = r % 4 == 0 ? special[next() % 12] : r % 4 == 1 ? next() : r % 4 == 2 ? next() % 40 : 0x200000 + (next() & 0xffff);
    }
    if (!show) state.reg[SYS32_V60_PSW] = 0x10000000 | (next() & 15);
    pages[CODE >> 16] = page;
    page[0] = uint16_t(form);
    Sys32V60Native native = {sys32_v60_game.steps, pages, 0x200000};
    sys32_v60_native(nullptr, nullptr);
    Result core = run_once(state, bytes, count);
    sys32_v60_native(&native, memory);
    uint64_t before = sys32_v60_counts.native;
    Result step = run_once(state, bytes, count);
    sys32_v60_native(nullptr, nullptr);
    if (sys32_v60_counts.native != before + 1) { std::puts("differ: the step did not run"); return; }
    verdict(core, step);
    if (show) { show_run(core); show_run(step); }
    std::puts("");
}

int main() {
    static const Sys32V60Bus bus = {nullptr, read16, write16, fetch16, read16, write16, acknowledge, nullptr};
    static char line[1024];
    std::setvbuf(stdout, nullptr, _IONBF, 0);
    fill(0, sizeof(memory));
    sys32_v60_start(&bus);
    while (std::fgets(line, sizeof(line), stdin)) {
        fill(0x0f0000, 0x120000);
        fill(0x1f0000, 0x210000);
        char *word = std::strtok(line, " \r\n");
        if (!word) continue;
        uint32_t at = CODE, seed = 0, lengths = 0;
        unsigned form = 0;
        bool show = false;
        for (const char *p = word; p[0] && p[1]; p += 2) {
            char pair[3] = {p[0], p[1], 0};
            memory[at++] = uint8_t(std::strtoul(pair, nullptr, 16));
        }
        Sys32V60State state;
        std::memset(&state, 0, sizeof(state));
        sys32_v60_reset();
        for (int i = 0; i < 32; ++i) state.reg[i] = 0x200000 + 0x100 * i;
        state.reg[SYS32_V60_PC] = CODE;
        state.reg[SYS32_V60_PSW] = 0x10000000;
        state.reg[43] = 0x70;                       /* SYCW */
        while ((word = std::strtok(nullptr, " \r\n")) != nullptr) {
            if (!std::strcmp(word, "show")) { show = true; continue; }
            uint32_t value = uint32_t(std::strtoul(std::strchr(word, '=') + 1, nullptr, 16));
            if (word[0] == 'r') state.reg[std::atoi(word + 1)] = value;
            else if (!std::strncmp(word, "seed=", 5)) seed = value;
            else if (!std::strncmp(word, "lengths=", 8)) lengths = value;        /* the registers that hold a length: below 40 */
            else if (!std::strncmp(word, "step=", 5)) form = value;
            else if (!std::strncmp(word, "psw=", 4)) state.reg[SYS32_V60_PSW] = value;
            else if (word[0] == '@') {              /* @address=value: a 32-bit word of memory */
                uint32_t a = uint32_t(std::strtoul(word + 1, nullptr, 16));
                for (int i = 0; i < 4; ++i) memory[(a + i) & 0xffffff] = uint8_t(value >> 8 * i);
            }
        }
        if (form) {
            uint8_t bytes[64];
            unsigned count = at - CODE < 64 ? at - CODE : 64;
            std::memcpy(bytes, memory + CODE, count);
            compare(state, seed, lengths, form, bytes, count, show);
            continue;
        }
        sys32_v60_set(&state);
        try {
            sys32_v60_run(1);
            uint32_t psw = sys32_v60_psw();
            std::printf("ok %d %08x %08x %08x %08x %d%d%d%d\n", int(sys32_v60_register(SYS32_V60_PC) - CODE), sys32_v60_register(0),
                        sys32_v60_register(1), sys32_v60_register(2), sys32_v60_register(3), psw & 1, psw >> 1 & 1, psw >> 2 & 1, psw >> 3 & 1);
        } catch (const std::exception &error) {
            std::string text(error.what());
            while (!text.empty() && text.back() == '\n') text.pop_back();
            std::printf("stop %s\n", text.c_str());
        }
    }
    return 0;
}
