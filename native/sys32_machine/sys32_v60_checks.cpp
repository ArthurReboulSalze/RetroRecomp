/* One instruction at a time through the staged V60 core (tools/sys32_v60_selftest.py; never in a game). Original RetroRecomp code: MIT.
 *
 * stdin: one case a line, « <bytes in hex> [register=value]... »; registers r0 to r31 (hexadecimal), psw for the PSW. The bytes sit at
 * 100000; every register starts at 200000 + 100 * its number, the memory is a 2 MiB RAM whose bytes are a fixed function of the address.
 * stdout: « ok <pc advance> <r0> <r1> <r2> <r3> <psw flags ZSOC> » or « stop <reason> ». */
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>

#include "sys32_v60.h"

namespace {
const uint32_t CODE = 0x100000;
uint8_t memory[0x1000000];

uint16_t read16(void *, uint32_t a, uint16_t) { a &= 0xfffffe; return uint16_t(memory[a] | memory[a + 1] << 8); }
void write16(void *, uint32_t a, uint16_t d, uint16_t mask) {
    a &= 0xfffffe;
    if (mask & 0xff) memory[a] = uint8_t(d);
    if (mask & 0xff00) memory[a + 1] = uint8_t(d >> 8);
}
uint16_t fetch16(void *c, uint32_t a) { return read16(c, a, 0xffff); }
void fill(uint32_t from, uint32_t to) { for (uint32_t i = from; i < to; ++i) memory[i] = uint8_t(i * 7 + (i >> 8) * 13 + 1); }
uint8_t acknowledge(void *) { return 0; }
}

extern "C" void sys32_v60_stopped(const char *reason) { throw std::runtime_error(reason); }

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
        uint32_t at = CODE;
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
            uint32_t value = uint32_t(std::strtoul(std::strchr(word, '=') + 1, nullptr, 16));
            if (word[0] == 'r') state.reg[std::atoi(word + 1)] = value;
            else if (!std::strncmp(word, "psw=", 4)) state.reg[SYS32_V60_PSW] = value;
            else if (word[0] == '@') {              /* @address=value: a 32-bit word of memory */
                uint32_t a = uint32_t(std::strtoul(word + 1, nullptr, 16));
                for (int i = 0; i < 4; ++i) memory[(a + i) & 0xffffff] = uint8_t(value >> 8 * i);
            }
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
