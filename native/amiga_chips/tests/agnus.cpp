// What the published hardware description says of Agnus's bus, on small scenes (MIT). The comparison with vAmiga is check/agnus.cpp.
#include "test.h"

#include "../src/agnus.h"

#include <algorithm>

using namespace rr_chips;

namespace {

constexpr int LINE = 227, FRAME = LINE * 313;

struct Scene {
    Bytes ram = Bytes(0x10000);
    Agnus agnus;

    Bus clock() { return agnus.clock({ram.data(), ram.size()}); }
    // Writes the registers four clocks apart at the top of two frames (the pointers move on), and stops at the start of `line` of the second.
    void to_line(const std::vector<Write> &writes, int line) {
        for (int clock_now = 0; clock_now < FRAME + line * LINE - 1; clock_now++) {
            const auto n = static_cast<size_t>(clock_now % FRAME);
            if (n % 4 == 0 && n / 4 < writes.size()) agnus.write(writes[n / 4].reg, writes[n / 4].value);
            clock();
        }
    }
    std::vector<Bus> one_line() {
        std::vector<Bus> line;
        for (int n = 0; n < LINE; n++) line.push_back(clock());
        return line;
    }
};

std::vector<int> clocks_of(const std::vector<Bus> &line, int owner) {
    std::vector<int> clocks;
    for (int n = 0; n < LINE; n++)
        if (line[static_cast<size_t>(n)].owner == owner) clocks.push_back(n);
    return clocks;
}

const std::vector<Write> SCREEN = {{0x08e, 0x2c81}, {0x090, 0x2cc1}, {0x092, 0x0038}, {0x094, 0x00d0}, {0x100, 0x1200}, {0x096, 0x8300}};

}  // namespace

TEST(agnus_low_resolution_line_is_twenty_words_eight_clocks_apart) {
    Scene scene;
    scene.to_line(SCREEN, 100);
    const auto line = scene.one_line();
    std::vector<int> wanted;
    for (int n = 0; n < 20; n++) wanted.push_back(0x3f + 8 * n);
    CHECK(clocks_of(line, 8) == wanted);
    SAME(clocks_of(line, 2).size(), 4);
    // Outside the window nothing is fetched.
    Scene above;
    above.to_line(SCREEN, 0x2b);
    CHECK(clocks_of(above.one_line(), 8).empty());
    SAME(clocks_of(above.one_line(), 8).size(), 20);
}

TEST(agnus_sprite_has_two_words_a_line_between_its_first_and_its_last) {
    const std::vector<int> both = {0x15, 0x17}, none;
    for (const auto &[line, wanted] : {std::pair{99, none}, {100, both}, {109, both}, {111, none}}) {
        Scene scene;
        put(scene.ram, 0x2000, {100 << 8, 110 << 8});
        scene.to_line({{0x120, 0}, {0x122, 0x2000}, {0x096, 0x8220}}, line);
        CHECK(clocks_of(scene.one_line(), 16) == wanted);
    }
}

TEST(agnus_copper_waits_for_its_line_and_starts_a_blit) {
    Scene scene;
    // Line 80: a copy of four words from $3000 to $4000; line 81: nothing until the end of the frame.
    const Words blit = {0x040, 0x09f0, 0x042, 0, 0x044, 0xffff, 0x046, 0xffff, 0x050, 0, 0x052, 0x3000, 0x054, 0, 0x056, 0x4000, 0x058, 1 << 6 | 4};
    put(scene.ram, 0x1000, {80 << 8 | 1, 0xfffe});
    put(scene.ram, 0x1004, blit);
    put(scene.ram, 0x1004 + 2 * static_cast<uint32_t>(blit.size()), {0xffff, 0xfffe});
    put(scene.ram, 0x3000, {0x1111, 0x2222, 0x3333, 0x4444});
    scene.to_line({{0x02e, 2}, {0x080, 0}, {0x082, 0x1000}, {0x096, 0x82c0}}, 79);
    CHECK(clocks_of(scene.one_line(), 24).empty());
    const auto line = scene.one_line();
    const auto copper = clocks_of(line, 24);
    SAME(copper.size(), blit.size() + 2);
    CHECK(std::all_of(copper.begin(), copper.end(), [](int clock) { return clock % 2 == 0; }));
    SAME(clocks_of(line, 25).size(), 8);
    CHECK(std::equal(&scene.ram[0x3000], &scene.ram[0x3008], &scene.ram[0x4000]));
}

// Its DMA comes on in an odd clock, on a line where a sprite takes two of them ($15 and $17). The hardware's Copper works in even clocks only; vAmiga's
// starts in the odd ones and goes over to the even ones at the first it finds taken (Death Mask at x4: DMACON written in clock 21 of line 255).
TEST(agnus_copper_whose_dma_comes_on_in_an_odd_clock) {
    for (const bool like_vamiga : {false, true}) {
        Scene scene;
        scene.agnus.like_vamiga = like_vamiga;
        put(scene.ram, 0x2000, {100 << 8, 110 << 8});
        for (uint32_t n = 0; n < 40; n++) put(scene.ram, 0x1000 + 4 * n, {0x180, 0x0fff});
        scene.to_line({{0x080, 0}, {0x082, 0x1000}, {0x120, 0}, {0x122, 0x2000}, {0x096, 0x8220}}, 105);
        while (scene.agnus.h != 5) scene.clock();
        scene.agnus.write(0x096, 0x8080);
        std::vector<int> before, after;
        for (int h = 6; h < 60; h++)
            if (scene.clock().owner == 24) (h < 0x15 ? before : after).push_back(h % 2);
        CHECK(!before.empty() && !after.empty());
        CHECK(std::all_of(before.begin(), before.end(), [&](int odd) { return odd == like_vamiga; }));
        CHECK(std::all_of(after.begin(), after.end(), [](int odd) { return odd == 0; }));
    }
}

TEST(agnus_copy_of_the_state_goes_on_the_same_way) {
    Scene scene;
    for (uint32_t n = 0; n < scene.ram.size(); n++) scene.ram[n] = static_cast<uint8_t>(n * 7 >> 3);
    scene.to_line(SCREEN, 100);
    scene.clock();
    Scene copy = scene;
    int different = 0;
    for (int n = 0; n < 2 * FRAME; n++) {
        const Bus one = scene.clock(), two = copy.clock();
        different += one.owner != two.owner || one.address != two.address || one.data != two.data || one.reg != two.reg;
    }
    SAME(different, 0);
}

TEST(agnus_interlace_takes_turns_between_long_and_short_frames) {
    Scene scene;
    const auto lengths = [&](std::vector<int> wanted) {
        for (const int lines : wanted) {
            int clocks = 0;
            do scene.clock(), clocks++;
            while (scene.agnus.v || scene.agnus.h);
            if (lines) SAME(clocks / LINE, lines);
        }
    };
    lengths({313, 313, 313, 313});
    scene.agnus.write(0x100, 0x0004);
    lengths({313, 312, 313, 312});
    // VPOSW chooses the length of the frames once interlace is off.
    scene.agnus.write(0x100, 0), scene.agnus.write(0x02a, 0);
    lengths({0, 312, 312, 312});
}

TEST(agnus_blit_that_ends_with_the_frame_is_still_told) {
    // Every moment of the frame's last clocks: whenever the blit ends, both interrupts come.
    for (int start = 0; start < 40; start++) {
        Scene scene;
        scene.to_line({{0x096, 0x8240}, {0x040, 0x0100}, {0x054, 0}, {0x056, 0x1000}}, 312);
        int told = 0;
        for (int clock = 0; clock < LINE + 60; clock++) {
            if (clock == LINE - 40 + start) scene.agnus.write(0x058, 0x0041);
            scene.clock();
            told |= scene.agnus.interrupts();
        }
        SAME(told, 0x0060);
    }
}

// The numbers are those a program counts on Amiberry's ECS, for frames of the same kind.
TEST(agnus_beam_is_programmed_by_htotal_and_vtotal) {
    // Lines, and the clocks of the last two lines, of a frame after the registers were written.
    const auto frame = [](const std::vector<Write> &writes, int wanted_lines, int shorter, int longer) {
        Scene scene;
        for (const Write &write : writes) scene.agnus.write(write.reg, write.value);
        int lines = 0, last[2]{};
        for (int frames = 0; frames < 4;) {
            const int v = scene.agnus.v, h = scene.agnus.h;
            scene.clock();
            if (scene.agnus.h) continue;
            last[0] = last[1], last[1] = h + 1;
            if (scene.agnus.v == 0) lines = v + 1, frames++;
        }
        SAME(lines, wanted_lines);
        SAME(std::min(last[0], last[1]), shorter);
        SAME(std::max(last[0], last[1]), longer);
    };
    const auto vga = [](uint16_t beamcon0) { return std::vector<Write>{{0x1c0, 0x71}, {0x1c8, 0x20c}, {0x1dc, beamcon0}}; };
    frame(vga(0x00a0), 525, 114, 114);
    frame(vga(0x0080), 525, 114, 115);
    frame(vga(0x0880), 525, 114, 114);
    // Without VARBEAMEN the two registers say nothing.
    frame(vga(0x0020), 313, 227, 227);
    frame(vga(0x0000), 263, 227, 228);
}

// A program that goes to 50 Hz in a long line ends that line after 227 clocks.
TEST(agnus_has_no_long_line_at_50_hz) {
    std::vector<uint8_t> chip(1 << 20);
    Agnus agnus;
    agnus.make_ntsc();
    const auto clock = [&] { agnus.clock({chip.data(), static_cast<uint32_t>(chip.size())}); };
    while (!agnus.long_line() || agnus.h != 100) clock();
    const uint16_t line = agnus.v;
    agnus.write(0x1dc, 0x0020);
    uint16_t last = 0;
    for (; agnus.v == line; clock()) last = agnus.h;
    SAME(last, 226);
}
