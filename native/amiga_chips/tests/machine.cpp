// The whole machine as the CPU sees it: memory map, waits, interrupts (MIT). The comparison with vAmiga is check/machine.cpp.
#include "test.h"

#include "../src/amiga.h"

#include <algorithm>

using namespace rr_chips;

namespace {

constexpr uint32_t CHIP = 0x80000;
constexpr size_t PICTURE_WIDTH = PAL_CLOCKS * PIXELS;

struct Board {
    Bytes chip = Bytes(CHIP), slow = Bytes(0x80000), fast = Bytes(0x100000), rom = Bytes(0x40000);
    Words picture = Words(228 * 8 * 313);
    Machine machine{0, 0, 4, 0};

    // Switched on; `overlay` false: the ROM's overlay already off.
    explicit Board(bool overlay = false) {
        put(rom, 0, {0x1111, 0x4ef9});
        if (!overlay) end_overlay();
    }
    void end_overlay() { write(0xbfe201, 3, true), write(0xbfe001, 2, true); }
    RrMemory memory() {
        return {chip.data(), slow.data(), fast.data(), rom.data(), CHIP, 0x80000, 0x100000, 0x40000, picture.data(), nullptr, 0, 1};
    }
    uint16_t read(uint32_t address) {
        uint32_t waited;
        return machine.read(memory(), address, false, waited);
    }
    uint32_t wait_of(uint32_t address) {
        uint32_t waited;
        machine.read(memory(), address, false, waited);
        return waited;
    }
    void write(uint32_t address, uint16_t value, bool byte = false) { machine.write(memory(), address, value, byte); }
    void custom(uint32_t reg, uint16_t value) { write(0xdff000 + reg, value), clocks(2); }
    void clocks(int count) {
        const RrMemory all = memory();
        while (count--) machine.clock(all);
    }
    void beam_to(uint16_t v, uint16_t h) {
        while (machine.agnus.v != v || machine.agnus.h != h) clocks(1);
    }
    bool window_is(const Words &wanted) const { return std::equal(wanted.begin(), wanted.end(), machine.window); }
};

}  // namespace

TEST(machine_rom_answers_at_0_until_the_overlay_is_off) {
    Board board(true);
    SAME(board.read(0), 0x1111);
    board.end_overlay();
    SAME(board.read(0), 0);
    SAME(board.read(0xfc0002), 0x4ef9);
}

TEST(machine_overlay_that_is_over_never_comes_back) {
    Board board(true);
    board.machine.overlay_over = true;
    SAME(board.read(0), 0);
    // The port's line as an input: high.
    board.write(0xbfe201, 0, true);
    SAME(board.read(0), 0);
    SAME(board.read(0xfc0002), 0x4ef9);
}

TEST(machine_every_memory_keeps_its_words_and_bytes) {
    Board board;
    for (const uint32_t address : {0x1000u, 0x201000u, 0xc01000u}) {
        board.write(address, 0x1234);
        board.write(address + 1, 0x56, true);
        SAME(board.read(address), 0x1256);
    }
    SAME(word(board.chip, 0x1000), 0x1256);
    // Chip RAM is seen again above its end, and a write to the ROM does nothing.
    SAME(board.read(0x1000 + CHIP), 0x1256);
    board.write(0xfc0000, 0);
    SAME(board.read(0xfc0000), 0x1111);
}

TEST(machine_cpu_waits_for_a_slot_of_the_chips_but_not_for_fast_ram) {
    Board board;
    // The memory refresh has clocks 1, 3 and 5 of every line.
    board.beam_to(40, 1);
    SAME(board.wait_of(0x200000), 0);
    SAME(board.wait_of(0x1000), 1);
    SAME(board.machine.owners[2], OWNER_CPU);
    SAME(board.wait_of(0xc00000), 0);
    board.beam_to(40, 3);
    SAME(board.wait_of(0xc00000), 1);
}

TEST(machine_cia_answers_once_every_five_clocks) {
    Board board;
    board.wait_of(0xbfe001);
    // From a clock after an answer to the next one.
    for (int n = 0; n < 4; n++) board.clocks(1), SAME(board.wait_of(0xbfe001), 4);
}

TEST(machine_blit_gives_the_cpu_a_slot_after_three_unless_it_is_greedy) {
    uint32_t longest[2] = {0, 0};
    for (int greedy = 0; greedy < 2; greedy++) {
        Board board;
        board.custom(0x096, static_cast<uint16_t>(0x8240 | greedy << 10));
        board.beam_to(40, 0x20);
        board.custom(0x040, 0x0ff0);
        for (const uint32_t pointer : {0x048, 0x04c, 0x050, 0x054}) board.custom(pointer, 1);
        board.custom(0x058, 4 << 6 | 4);
        for (int n = 0; n < 20; n++) board.clocks(1), longest[greedy] = std::max(longest[greedy], board.wait_of(0x1000));
    }
    CHECK(longest[0] == 3 || longest[0] == 4);
    CHECK(longest[1] > 20);
}

TEST(machine_timer_interrupts_the_cpu_and_its_reading_ends_that) {
    Board board;
    board.custom(0x09a, 0xc008);
    board.write(0xbfed01, 0x81, true);
    board.write(0xbfe401, 10, true), board.write(0xbfe501, 0, true), board.write(0xbfee01, 0x09, true);
    SAME(board.machine.interrupt_level(), 0);
    board.clocks(100);
    SAME(board.machine.interrupt_level(), 2);
    SAME(board.read(0xbfed00) & 0xff, 0x81);
    board.clocks(10);
    board.custom(0x09c, 0x0008);
    board.clocks(8);
    SAME(board.machine.interrupt_level(), 0);
}

TEST(machine_colour_written_by_the_cpu_is_in_the_picture_and_a_copy_is_a_snapshot) {
    Board board;
    board.custom(0x180, 0x0f00);
    board.beam_to(100, 0x80);
    board.custom(0x180, 0x000f);
    const Machine saved = board.machine;
    board.beam_to(102, 0);
    SAME(board.picture[100 * PICTURE_WIDTH + 0x60 * PIXELS], 0xf00);
    SAME(board.picture[100 * PICTURE_WIDTH + 0x90 * PIXELS], 0x00f);
    const Words first = board.picture;
    const Machine after = board.machine;
    board.machine = saved;
    board.beam_to(102, 0);
    CHECK(first == board.picture && std::equal(after.owners, after.owners + MOST_CLOCKS, board.machine.owners));
}

TEST(machine_reading_a_register_that_only_takes_writes_writes_it) {
    Board board;
    board.custom(0x180, 0x0fff);
    // The word last seen on the chips' bus goes into the colour: here the zero read from chip RAM.
    board.read(0x1000);
    board.read(0xdff180);
    board.beam_to(100, 200);
    SAME(board.picture[100 * PICTURE_WIDTH + 400] & 0xfff, 0);
}

TEST(machine_ecs_and_sixty_hertz_show_in_the_registers_and_the_picture) {
    Board first;
    SAME(first.read(0xdff07c), 0xffff);
    SAME(first.machine.picture_width(), PICTURE_WIDTH);
    Board board(true);
    board.machine.model(true, true);
    SAME(board.machine.picture_width(), 228 * 8);
    // DENISEID tells the ECS Denise; VPOSR's bit 7 is up in every other line.
    SAME(board.read(0xdff07c), 0xfffc);
    int is_long[2] = {0, 0};
    for (int n = 0; n < 20; n++) is_long[board.read(0xdff004) >> 7 & 1]++, board.clocks(227);
    CHECK(is_long[0] > 5 && is_long[1] > 5);
    // A frame of 263 lines, half of them a clock longer.
    std::vector<int> frames;
    for (int clock = 0; clock < 4 * 60000; clock++) {
        if (std::exchange(board.machine.frame_over, false)) frames.push_back(clock);
        board.clocks(1);
    }
    const int length = frames[2] - frames[1];
    CHECK(length == 263 * 227 + 131 || length == 263 * 227 + 132);
}

TEST(machine_window_of_a_frame_is_the_box_around_those_of_its_lines) {
    Board board;
    board.custom(0x08e, 0x2c81), board.custom(0x090, 0x2cc1);
    board.beam_to(100, 10);
    board.custom(0x08e, 0x2c71);
    board.beam_to(150, 10);
    board.custom(0x090, 0x2cd1), board.custom(0x08e, 0x2c81);
    board.beam_to(310, 0);
    CHECK(board.window_is({0x71, 0x2c, 0x1d1, 0x12c}));
}

TEST(machine_closed_window_is_not_noted) {
    Board board;
    board.beam_to(310, 0);
    CHECK(board.window_is({0, 0, 0, 0}));
}

TEST(machine_diwhigh_widens_the_window_noted) {
    Board board;
    board.machine.model(true, false);
    board.custom(0x08e, 0x2c81), board.custom(0x090, 0x2c40);
    // The window's start keeps its high bit clear; its stop loses the one DIWSTOP implies, then has it again.
    board.custom(0x1e4, 0x0100);
    board.beam_to(100, 10);
    CHECK(board.window_is({0x81, 0x2c, 0x1ff}));
    std::fill_n(board.machine.window, 4, uint16_t{0});
    board.custom(0x1e4, 0x2100);
    board.beam_to(150, 0);
    CHECK(board.window_is({0x81, 100, 0x140, 150}));
}
