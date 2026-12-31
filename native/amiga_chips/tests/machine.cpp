// The whole machine as the CPU sees it: memory map, waits, interrupts (MIT). The comparison with vAmiga is check/machine.cpp.
#include "test.h"

#include "../src/amiga.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <new>
#include <utility>

using namespace rr_chips;

namespace {

constexpr uint32_t CHIP = 0x80000;
constexpr uint32_t SAMPLES = 4096;
constexpr size_t PICTURE_WIDTH = PAL_CLOCKS * PIXELS;

struct Board {
    Bytes chip = Bytes(CHIP), slow = Bytes(0x80000), fast = Bytes(0x100000), rom = Bytes(0x40000);
    Words picture = Words(228 * 8 * 313);
    uint32_t *wide = nullptr;
    const RrBoard *door = nullptr;
    std::vector<int16_t> sound;     // left and right in turn, SAMPLES of each; empty: none is kept
    Machine machine;

    // Switched on; `overlay` false: the ROM's overlay already off.
    explicit Board(bool overlay = false, uint32_t rate = 0) : sound(rate ? 2 * SAMPLES : 0), machine(0, 0, 4, rate) {
        put(rom, 0, {0x1111, 0x4ef9});
        if (!overlay) end_overlay();
    }
    static Board amiga_1200() {
        Board board(true);
        board.machine.make_1200();
        board.end_overlay();
        return board;
    }
    void end_overlay() { write(0xbfe201, 3, true), write(0xbfe001, 2, true); }
    RrMemory memory() {
        return {chip.data(), slow.data(), fast.data(), rom.data(), CHIP, 0x80000, 0x100000, 0x40000, picture.data(),
                sound.empty() ? nullptr : reinterpret_cast<int16_t(*)[2]>(sound.data()), static_cast<uint32_t>(sound.size() / 2), 1, nullptr, wide, door};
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

TEST(machine_custom_chips_and_rom_answer_at_their_other_places_too) {
    Board board;
    board.custom(0x09a, 0xc008);
    for (const uint32_t base : {0xc80000u, 0xd80000u, 0xde1000u, 0xdff000u}) SAME(board.read(base + 0x01c), 0x4008);
    SAME(board.read(0xe00002), 0x4ef9);
    SAME(board.read(0xe80000), 0xffff);         // no board to configure
    SAME(board.read(0xdc0000) & 0xff, 0x40);    // no clock
}

TEST(machine_bus_keeps_its_last_word_through_a_refresh) {
    Board board;
    board.beam_to(40, 226);
    board.write(0x1000, 0x4afc);
    board.beam_to(41, 20);
    SAME(board.read(0xf00000), 0x4afc);
}

TEST(machine_reset_instruction_starts_the_chips_again) {
    Board board;
    board.write(0x0, 0x2222);
    board.custom(0x09a, 0xc008), board.custom(0x096, 0x83ff), board.custom(0x09c, 0x8008), board.clocks(8);
    SAME(board.machine.interrupt_level(), 2);
    board.beam_to(50, 10);
    board.machine.restart(board.memory());
    board.clocks(8);
    SAME(board.machine.interrupt_level(), 0);
    SAME(board.read(0xdff01c), 0);
    SAME(board.read(0xdff002) & 0x3ff, 0);
    SAME(board.read(0), 0x1111);                // the ROM again
    SAME(board.machine.agnus.v, 50);
}

TEST(machine_beam_stands_still_for_a_genlock_that_is_not_there) {
    Board board;
    board.beam_to(100, 50);
    board.custom(0x100, 0x0002);
    board.clocks(1000);
    SAME(board.read(0xdff006), 100 << 8);
    board.custom(0x100, 0);
    CHECK(board.read(0xdff006) != 100 << 8);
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

// $DC0000, the clock of the bigger Amigas: nothing answers here, but a write to it goes over the chips' bus and waits like them.
TEST(machine_write_to_the_clock_area_waits_for_the_chips) {
    Board board;
    board.beam_to(40, 1);
    uint32_t waited = board.machine.write(board.memory(), 0xdc0000, 0, true);
    SAME(waited, 1);
    board.beam_to(41, 1);
    SAME(board.wait_of(0xdc0000), 0);
}

// At 60 Hz every other line is a clock longer; VPOSW makes the line it is written on a short one.
TEST(machine_vposw_ends_a_long_line_early) {
    Board board;
    board.machine.model(true, true);
    int v = 60;
    board.beam_to(v, 100);
    if (!board.machine.agnus.long_line()) board.beam_to(++v, 100);
    CHECK(board.machine.agnus.long_line());
    board.write(0xdff02a, 0x8000);
    board.clocks(2);
    CHECK(!board.machine.agnus.long_line());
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

// Two PCs of a match compare the bytes of their machines, whose games two compilers may have made: a machine holds nothing of what was in its place before
// it, however it is used. Made over bytes of 0 and over bytes of 255, with all its chips at work.
static void holds_nothing_from_before(bool aga) {
    alignas(Board) static unsigned char room[2][sizeof(Board)];
    Board *boards[2];
    for (int n = 0; n < 2; n++) {
        std::fill(std::begin(room[n]), std::end(room[n]), static_cast<unsigned char>(n ? 0xff : 0));
        Board &board = *(boards[n] = new (room[n]) Board(true, 48000));
        if (aga) board.machine.make_1200();
        board.machine.model(!aga, false);
        board.end_overlay();
        uint32_t seed = 46;
        const auto random = [&](uint32_t below) { return (seed = seed * 1664525 + 1013904223, seed >> 8) % below; };
        for (uint8_t &byte : board.chip) byte = static_cast<uint8_t>(random(256));
        board.custom(0x08e, 0x2c81), board.custom(0x090, 0x2cc1), board.custom(0x092, 0x38), board.custom(0x094, 0xd0), board.custom(0x096, 0x83ff), board.custom(0x09a, 0xffff);
        board.write(0xbfde00, 0x11, true), board.write(0xbfee01, 0x11, true);
        for (int count = 0; count < 20000; count++) {
            // One after the other: in one expression their order would be the compiler's.
            const uint32_t reg = 0x020 + 2 * random(0xf0), value = random(0x10000), clocks = 1 + random(60), what = random(100), key = random(0x60), address = random(16) << 8;
            if (reg != 0x096 && reg != 0x1c0 && reg != 0x1c8 && reg != 0x1dc) board.custom(reg, static_cast<uint16_t>(reg == 0x100 ? value % 7 << 12 | (value & 0x0c00) : value));
            board.clocks(static_cast<int>(clocks));
            if (what < 2) board.machine.settle(), board.machine.keyboard.key(static_cast<uint8_t>(key), what);
            if (what == 2 || what == 3) board.write((what == 2 ? 0xbfd000u : 0xbfe001u) | address, value & 0xff, true);
            if (board.machine.frame_over) board.machine.frame_over = false, board.machine.samples = 0;
        }
        board.machine.run(board.memory(), 0);
    }
    static unsigned char bytes[2][sizeof(Machine)];
    for (int n = 0; n < 2; n++) std::memcpy(bytes[n], &boards[n]->machine, sizeof(Machine));
    SAME(std::mismatch(std::begin(bytes[0]), std::end(bytes[0]), std::begin(bytes[1])).first - std::begin(bytes[0]), sizeof(Machine));
    CHECK(boards[0]->chip == boards[1]->chip && boards[0]->sound == boards[1]->sound);
    if (std::getenv("RR_CHIPS_DIGEST")) {       // for a comparison of compilers: the same number whatever made this
        uint64_t digest = 1469598103934665603u;
        for (const unsigned char byte : bytes[0]) digest = (digest ^ byte) * 1099511628211u;
        std::printf("%s %016llx\n", aga ? "1200" : "500", static_cast<unsigned long long>(digest));
    }
    for (Board *board : boards) board->~Board();
}
TEST(machine_holds_nothing_of_what_was_in_its_place) { holds_nothing_from_before(false); }
TEST(machine_of_the_amiga_1200_holds_nothing_of_what_was_in_its_place) { holds_nothing_from_before(true); }

// The same accesses of the CPU on two machines: one runs clock by clock, the other in stretches, as a game's session does it, as late as it may. Bitplanes,
// sprites, blits, a Copper list, four channels of sound, the CIAs' timers, the keyboard and interlace, all by chance. `by_clock`: the first one as
// Machine::by_clock has it, `run` too, and Denise with each clock.
static void in_stretches(bool aga, bool ecs, bool ntsc, bool by_clock, uint32_t seed) {
    constexpr uint32_t LIST = 0x20000, LIST_LINES = 40;
    Board one(false, 48000), other(false, 48000);
    std::vector<uint32_t> wide[2] = {std::vector<uint32_t>(aga ? 228 * 8 * 313 : 0), std::vector<uint32_t>(aga ? 228 * 8 * 313 : 0)};
    one.wide = wide[0].data(), other.wide = wide[1].data();
    for (Board *board : {&one, &other}) {
        if (aga)
            board->machine.make_1200();
        board->machine.model(ecs, ntsc);
        board->machine.keyboard = Keyboard(true), board->machine.overlay_over = true;
    }
    one.machine.by_clock = by_clock;
    uint32_t owed = 0, still = 0, early = 0, quick = 0, sounds = 0, loud = 0, frames = 0, fields = 0, level_2 = 0, level_6 = 0, codes = 0, overtaken = 0;
    const auto random = [&](uint32_t below) { return (seed = seed * 1664525 + 1013904223, seed >> 8) % below; };
    const auto catch_up = [&] {
        if (!owed) return;
        other.machine.run(other.memory(), std::exchange(owed, 0u));
        still = other.machine.still();
    };
    const auto now = [](Board &the, uint32_t address, uint32_t bytes, uint32_t value, bool write, uint32_t &waited) {
        if (!write) return bytes == 4 ? the.machine.read_long(the.memory(), address, waited) : the.machine.read(the.memory(), address, bytes == 1, waited);
        waited = bytes == 4 ? the.machine.write_long(the.memory(), address, value) : the.machine.write(the.memory(), address, static_cast<uint16_t>(value), bytes == 1);
        return value;
    };
    const auto access = [&](uint32_t address, uint32_t value, bool write, uint32_t bytes = 2) {
        uint32_t waited[2] = {0, 0};
        uint32_t got[2] = {now(one, address, bytes, value, write, waited[0]), value};
        RrAccess with{value, 0};
        // As a session does: a 68000's word of RAM by the short way first.
        const int32_t both = aga || write || bytes != 2 ? -1 : other.machine.word_ahead(other.memory(), address, owed);
        if (both >= 0)
            with = {both & 0xffffu, UINT32_MAX}, waited[1] = static_cast<uint32_t>(both) >> 16, quick++;
        else
            waited[1] = other.machine.access(other.memory(), address, owed, bytes | (write ? 8 : 0), with);
        got[1] = with.value;
        if (with.state == UINT32_MAX)
            early += owed > 0, owed += waited[1];
        else
            owed = 0, still = with.state >> 8;
        CHECK(waited[0] == waited[1] && got[0] == got[1]);
        return got[0];
    };
    const auto custom = [&](uint32_t reg, uint32_t value) { access(0xdff000 + reg, value & 0xffff, true); };
    // `reg` 0 to 15 of CIA A or B.
    const auto cia = [&](bool second, uint32_t reg, uint32_t value) { access((second ? 0xbfd000u : 0xbfe001u) | reg << 8, value & 0xff, true, 1); };
    const auto mode = [&] { return random(aga ? 8 : 7) << 12 | (aga && !random(4) ? 0x10 : 0) | random(4) << 10 | (random(4) ? 0 : 0x8000) | (random(3) ? 0 : 4) | (ecs && !random(6) ? 0x40 : 0); };
    // A line of the Copper's list: a WAIT, at times a SKIP, and what it writes: colours, scroll, planes' and sprites' pointers, the sound's volume.
    const auto line_of_the_list = [&](uint32_t line) {
        const uint32_t v = 0x20 + line * 6 + random(4), what = random(8);
        const uint32_t reg = what < 4 ? 0x180 + 2 * random(32) : what == 4 ? 0x102 : what == 5 ? 0x0e2 + 4 * random(6) : what == 6 ? 0x122 + 4 * random(8) : 0x0a8 + 16 * random(4);
        const uint32_t value = what == 5 ? 2 * random(0x4000) : what == 7 ? random(65) : random(0x1000);
        const uint32_t words[] = {(v & 0xff) << 8 | random(0x70) << 1 | 1, random(8) ? 0xfffe : 0x7ffe | random(2), reg, value, 0x180 + 2 * random(32), random(0x1000)};
        for (uint32_t n = 0; n < std::size(words); n++) access(LIST + 2 * (line * 6 + n), words[n] & 0xffff, true);
    };
    for (uint32_t n = 0; n < 0x8000; n += 2) access(0x10000 + n, random(0x10000), true);
    for (uint32_t line = 0; line < LIST_LINES; line++) line_of_the_list(line);
    access(LIST + 12 * LIST_LINES, 0xffff, true), access(LIST + 12 * LIST_LINES + 2, 0xfffe, true);
    custom(0x080, LIST >> 16), custom(0x082, LIST & 0xffff);
    custom(0x08e, 0x2c81), custom(0x090, 0x2cc1), custom(0x092, 0x38), custom(0x094, 0xd0), custom(0x096, 0x83ef), custom(0x09a, 0xe0f8);
    custom(0x108, 0xffd8), custom(0x10a, 0xffd8);       // a line again and again, so that the CPU writes where the bitplanes read
    for (uint32_t n = 0; n < 32; n++) custom(0x180 + 2 * n, random(0x1000));
    for (uint32_t n = 0; n < 4; n++) custom(0x0a0 + 16 * n, 1), custom(0x0a2 + 16 * n, 0x1000 * n), custom(0x0a4 + 16 * n, 4), custom(0x0a6 + 16 * n, 200 + 50 * n), custom(0x0a8 + 16 * n, 40);
    for (const bool second : {false, true}) cia(second, 13, 0x8b), cia(second, 4, 0x40), cia(second, 5, 2), cia(second, 14, 0x11), cia(second, 6, 7), cia(second, 7, 1), cia(second, 15, 0x11);
    for (int n = 0; n < 150000; n++) {
        const uint32_t clocks = 1 + random(4);
        if (by_clock)
            one.machine.run(one.memory(), clocks);
        else
            one.clocks(static_cast<int>(clocks));
        owed += clocks;
        if (owed > still) catch_up();
        const int level = one.machine.interrupt_level();
        SAME(level, other.machine.interrupt_level());
        level_2 += level == 2, level_6 += level == 6;
        CHECK(one.machine.frame_over == other.machine.frame_over);
        const uint32_t what = random(400);
        if (what < 200) {
            static constexpr uint32_t PLACES[5] = {0x10000, 0x10000, 0xc00000, 0x200000, 0xf80000};
            const uint32_t place = random(5), bytes = aga && place < 2 && random(2) ? 4 : 1 + random(2), at = random(place < 2 ? random(2) ? 0x80 : 0x8000 : 0x200);
            access(PLACES[place] + (at & ~(bytes - 1)), bytes == 1 ? seed & 0xff : bytes == 2 ? seed & 0xffff : seed, what < 60, bytes);
        }
        static constexpr uint32_t READ[9] = {0x002, 0x004, 0x006, 0x006, 0x00a, 0x016, 0x018, 0x01c, 0x01e};
        if (what >= 200 && what < 230) access(0xdff000 + READ[random(9)], 0, false);
        if (what == 230) custom(0x100, mode());
        if (what == 231) custom(0x102, random(0x100));
        if (what == 232) custom(0x09c, 0x3fff);
        if (what == 233) custom(0x0a4 + 16 * random(4), 1 + random(8)), custom(0x0a6 + 16 * random(4), 124 + random(300)), custom(0x0a8 + 16 * random(4), random(65));
        if (what >= 234 && what < 242) custom(0x0e2 + 4 * random(aga ? 8 : 6), 2 * random(random(4) ? 0x20 : 0x4000)), custom(0x0e0 + 4 * random(6), 1);
        if (what >= 242 && what < 246) custom(0x140 + 2 * random(32), random(0x10000));
        // One blit in four does not wait for the one before: its registers change under that one.
        if (what == 246 && ((one.machine.dmaconr() & 0x4000) == 0 || !random(4))) {
            overtaken += (one.machine.dmaconr() & 0x4000) != 0;
            custom(0x040, random(0x10000)), custom(0x042, random(0x10000) & 0xf01e), custom(0x044, 0xffff), custom(0x046, random(0x10000));
            for (const uint32_t reg : {0x048u, 0x04cu, 0x050u, 0x054u}) custom(reg, 1), custom(reg + 2, 2 * random(0x4000));
            custom(0x058, random(40) << 6 | (1 + random(20)));
        }
        if (what == 247) access(0xbfe000 | random(16) << 8, 0, false);
        if (what == 248) line_of_the_list(random(LIST_LINES));
        if (what == 249) cia(random(2), random(4) ? 4 + random(4) : 14 + random(2), random(4) ? random(0x100) : 0x11);
        // What an interrupt's program does: the CIAs' flags read, the keyboard's code and its answer, INTREQ.
        if (what == 250) access(0xbfed01, 0, false, 1), access(0xbfdd00, 0, false, 1), custom(0x09c, 0x2008);
        if (what == 251) codes += access(0xbfec01, 0, false, 1) != 0, cia(false, 14, 0x51);
        if (what == 252) cia(false, 14, 0x11);
        if (what == 253 && !random(3)) {
            catch_up(), still = 0;
            const auto key = static_cast<uint8_t>(random(0x60));
            const bool down = random(2);
            for (Board *board : {&one, &other}) board->machine.settle(), board->machine.keyboard.key(key, down);
        }
        if (ecs && what == 254) custom(0x1e4, random(0x40) << 8 | random(8)), custom(0x106, random(4) << 5);
        if (aga && what == 255) custom(0x1fc, random(2) ? 0 : random(16) | random(4) << 14), custom(0x106, random(8) << 13 | random(2) << 9);
        if (what == 256) custom(0x030, random(0x200)), custom(0x032, random(400)), custom(0x034, random(0x10000) & 0xfe00);
        if (std::exchange(one.machine.frame_over, false)) {
            catch_up(), other.machine.frame_over = false, still = 0;
            frames++, fields += one.machine.agnus.interlaced();
            // The sound of the last clocks may still be owed: with 0 clocks all of it is there.
            for (Board *board : {&one, &other}) board->machine.run(board->memory(), 0);
            SAME(one.machine.samples, other.machine.samples);
            CHECK(one.sound == other.sound);
            sounds += one.machine.samples;
            loud += static_cast<uint32_t>(std::count_if(one.sound.begin(), one.sound.end(), [](int16_t v) { return v > 500 || v < -500; }));
            one.machine.samples = other.machine.samples = 0;
        }
    }
    // To the start of a row: what is drawn of the present one is not the same with each clock and with each line.
    catch_up();
    do one.clocks(1), other.clocks(1);
    while (one.machine.agnus.h != (ecs || ntsc ? 0x12 : 0));
    // That it was all there: accesses ahead, frames of sound, both CIAs' interrupts, the keyboard, interlace, blits that did not wait.
    CHECK(early > 5000 && (aga || quick > 1000) && frames > 4 && fields > 0 && fields < frames);
    CHECK(sounds > frames * 600 && loud > 1000 && level_2 > 10 && level_6 > 100 && codes > 5 && overtaken > 3);
    CHECK(one.chip == other.chip && one.slow == other.slow);
    CHECK(one.picture == other.picture && wide[0] == wide[1]);
}
TEST(machine_in_stretches_is_the_machine_clock_by_clock) { in_stretches(false, false, false, false, 7); }
TEST(machine_in_stretches_is_the_machine_clock_by_clock_ecs) { in_stretches(false, true, false, false, 8); }
TEST(machine_in_stretches_is_the_machine_clock_by_clock_60_hz) { in_stretches(false, false, true, true, 11); }
TEST(machine_in_stretches_is_the_machine_clock_by_clock_ecs_60_hz) { in_stretches(false, true, true, true, 10); }
TEST(machine_of_the_amiga_1200_in_stretches_is_the_machine_clock_by_clock) { in_stretches(true, false, false, false, 7); }
TEST(machine_of_the_amiga_1200_in_stretches_is_the_machine_told_to_go_clock_by_clock) { in_stretches(true, false, false, true, 12); }
TEST(machine_of_the_amiga_1200_in_stretches_is_the_machine_clock_by_clock_60_hz) { in_stretches(true, false, true, true, 13); }

// A beam that never comes to the place where a frame ends: the caller gets one all the same, at the same clock in stretches as clock by clock, and the next
// one as long after it.
static void a_frame_ends_anyway(bool aga, std::initializer_list<std::pair<uint32_t, uint16_t>> writes) {
    uint64_t ends[2][2];
    for (int n = 0; n < 2; n++) {
        Board board = aga ? Board::amiga_1200() : Board();
        Machine &machine = board.machine;
        machine.model(!aga, false);
        machine.by_clock = n;
        board.beam_to(100, 0x20);
        for (const auto &[reg, value] : writes) board.custom(reg, value);
        for (uint64_t &end : ends[n]) {
            machine.frame_over = false;
            const uint64_t from = machine.agnus.now;
            while (!machine.frame_over && machine.agnus.now - from < 1200000) {
                // What is promised to change nothing for so many clocks does not end a frame.
                const uint32_t still = std::min<uint32_t>(machine.still(), 200);
                if (still) machine.run(board.memory(), still), CHECK(!machine.frame_over);
                if (!machine.frame_over) machine.run(board.memory(), 1);
            }
            end = machine.agnus.now;
            CHECK(machine.frame_over);
        }
    }
    SAME(ends[0][0], ends[1][0]);
    SAME(ends[0][1], ends[1][1]);
    CHECK(ends[0][1] - ends[0][0] > 313 * 228 * 2 && ends[0][1] - ends[0][0] < 600000);
}
TEST(machine_with_the_ecs_gives_a_frame_of_lines_too_short_to_end_it) { a_frame_ends_anyway(false, {{0x1c0, 15}, {0x1c8, 312}, {0x1dc, 0x00a0}}); }
TEST(machine_of_the_amiga_1200_gives_a_frame_of_lines_too_short_to_end_it) { a_frame_ends_anyway(true, {{0x1c0, 15}, {0x1c8, 312}, {0x1dc, 0x00a0}}); }

// A code nobody answers: the keyboard counts 143 milliseconds, most of them in stretches, and then sends a bit.
TEST(machine_keyboard_counts_its_patience_in_stretches) {
    Board boards[2];
    int left[2] = {0, 0};
    for (int n = 0; n < 2; n++) {
        Machine &machine = boards[n].machine;
        machine.keyboard = Keyboard(true);
        machine.keyboard.key(0x20, true);
        if (n)
            machine.run(boards[n].memory(), 400000);
        else
            boards[n].clocks(400000);
        machine.settle();
        for (Keyboard keyboard = machine.keyboard; keyboard.clock(false) < 0 && left[n] < 200000;) left[n]++;
    }
    SAME(left[0], left[1]);
    CHECK(left[0] > 90000 && left[0] < 120000);
}

TEST(machine_told_to_go_clock_by_clock_owes_nothing) {
    Board board;
    board.machine.by_clock = true;
    board.beam_to(60, 0x20);
    board.machine.run(board.memory(), 3);
    SAME(board.machine.still(), 0);
    SAME(board.machine.word_ahead(board.memory(), 0x1000, 2), -1);
    // An access runs the clocks before it, and says so.
    RrAccess with{0, 0};
    const uint64_t before = board.machine.agnus.now;
    const uint32_t waited = board.machine.access(board.memory(), 0x1000, 2, 2, with);
    CHECK(with.state != UINT32_MAX);
    SAME(board.machine.agnus.now, before + 2 + waited);
}

// The Amiga 1200's promise that nothing changes for so many clocks, where it once said too many: for the `told` clocks from here on, the interrupt
// level of the same machine told to go clock by clock stays.
static void level_stays(Board &by_clock, uint32_t told) {
    const int before = by_clock.machine.interrupt_level();
    uint32_t calm = 0;
    for (; calm < told; calm++) {
        by_clock.machine.run(by_clock.memory(), 1);
        if (by_clock.machine.interrupt_level() != before) break;
    }
    SAME(calm, told);
}

// A line of 72 clocks, shorter than the places the promise looks at: the Copper's interrupt comes after its end.
TEST(machine_of_the_amiga_1200_promises_nothing_past_the_end_of_a_short_line) {
    Board boards[2] = {Board::amiga_1200(), Board::amiga_1200()};
    boards[1].machine.by_clock = true;
    for (Board &board : boards) {
        put(board.chip, 0x1000, {60 << 8 | 0xe1, 0xfffe, 0x9c, 0x8010, 0xffff, 0xfffe});
        for (const auto &[reg, value] : {std::pair<uint32_t, uint16_t>{0x080, 0}, {0x082, 0x1000}, {0x088, 0}, {0x096, 0x8280}, {0x09a, 0xc010}, {0x1c0, 0x47}, {0x1dc, 0xa0}})
            board.write(0xdff000 + reg, value);
        board.beam_to(60, 0x20);
        board.machine.run(board.memory(), 1);
    }
    level_stays(boards[1], boards[0].machine.still());
}

// BEAMCON0, or HTOTAL when BEAMCON0 has it count already, makes the line a short one behind the beam: it ends at once, and with it a promise made before.
static void a_line_cut_short(std::initializer_list<std::pair<uint32_t, uint16_t>> before, uint32_t reg, uint16_t value) {
    Board boards[2] = {Board::amiga_1200(), Board::amiga_1200()};
    boards[1].machine.by_clock = true;
    uint32_t told = 0;
    for (Board &board : boards) {
        board.write(0xdff09a, 0xc020), board.write(0xdff09c, 0x3fff);
        for (const auto &[at, what] : before) board.write(0xdff000 + at, what);
        board.beam_to(200, 0xb0);
        board.write(0xdff09c, 0x3fff);
        board.machine.run(board.memory(), 1);
        RrAccess with{value, 0};
        board.machine.access(board.memory(), 0xdff000 + reg, 2, 2 | 8, with);
        if (!board.machine.by_clock) told = with.state == UINT32_MAX ? 0 : with.state >> 8;
    }
    level_stays(boards[1], told);
}
TEST(machine_of_the_amiga_1200_forgets_its_promise_when_the_line_gets_another_length) { a_line_cut_short({{0x1c0, 0x71}, {0x1c8, 100}}, 0x1dc, 0xa0); }
TEST(machine_of_the_amiga_1200_forgets_its_promise_when_htotal_cuts_the_line) { a_line_cut_short({{0x1c0, 0xe2}, {0x1c8, 200}, {0x1dc, 0xa0}}, 0x1c0, 0x71); }

// An access answered ahead, a CIA, an access: the last one waits for the bitplanes as it does clock by clock.
TEST(machine_of_the_amiga_1200_waits_for_the_bus_after_a_cia_as_clock_by_clock) {
    for (uint32_t clocks = 0; clocks < 200; clocks++) {
        uint32_t waited[2];
        for (int n = 0; n < 2; n++) {
            Board board = Board::amiga_1200();
            const RrMemory memory = board.memory();
            Machine &machine = board.machine;
            machine.by_clock = n == 0;
            for (const auto &[reg, value] : {std::pair<uint32_t, uint16_t>{0x08e, 0x2c81}, {0x090, 0x2cc1}, {0x092, 0x18}, {0x094, 0xd8}, {0x100, 0x6201}, {0x096, 0x8300}})
                board.write(0xdff000 + reg, value);
            board.beam_to(100, 0);
            machine.run(memory, clocks);
            RrAccess with{0, 0};
            const uint32_t first = machine.access(memory, 0x30000, 0, 2, with);
            if (first && with.state == UINT32_MAX) machine.run(memory, first);
            machine.wait_for_cia(memory);
            waited[n] = machine.access(memory, 0x30000, 0, 2, with);
        }
        SAME(waited[1], waited[0]);
    }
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
    for (Board board : {Board(), Board::amiga_1200()}) {
        board.custom(0x08e, 0x2c81), board.custom(0x090, 0x2cc1);
        board.beam_to(100, 10);
        board.custom(0x08e, 0x2c71);
        board.beam_to(150, 10);
        board.custom(0x090, 0x2cd1), board.custom(0x08e, 0x2c81);
        board.beam_to(310, 0);
        CHECK(board.window_is({4 * 0x71, 0x2c, 4 * 0x1d1, 0x12c}));
    }
}

TEST(machine_closed_window_is_not_noted) {
    Board board;
    board.beam_to(310, 0);
    CHECK(board.window_is({0, 0, 0, 0}));
}

TEST(machine_diwhigh_moves_the_window_by_quarters_of_a_pixel_and_past_line_255) {
    Board board = Board::amiga_1200();
    board.custom(0x08e, 0x2c81), board.custom(0x090, 0x30c1);
    // Stop: column $1C1 and 3/4, line $130; start: column $81 and 1/4, line $2C.
    board.custom(0x1e4, 0x2000 | 3 << 11 | 1 << 8 | 1 << 3);
    board.beam_to(312, 0);
    CHECK(board.window_is({4 * 0x81 + 1, 0x2c, 4 * 0x1c1 + 3, 0x130}));
}

TEST(machine_window_that_stops_before_it_starts_is_open_to_the_end_of_the_line) {
    Board board = Board::amiga_1200();
    board.custom(0x08e, 0x2c81), board.custom(0x090, 0xf441), board.custom(0x1e4, 0);
    board.beam_to(310, 0);
    CHECK(board.window_is({4 * 0x81, 0x2c, UINT16_MAX, 0xf4}));
}

TEST(machine_window_that_starts_before_the_counter_does_never_opens) {
    Board board = Board::amiga_1200();
    board.custom(0x08e, 0x2c01), board.custom(0x090, 0x2cc1);
    board.beam_to(310, 0);
    CHECK(board.window_is({0, 0, 0, 0}));
}

TEST(machine_alice_is_busy_from_the_write_that_starts_the_blit) {
    const auto start = [](Board &board) { board.custom(0x096, 0x8240), board.custom(0x040, 0x0100), board.write(0xdff058, 0x0182); };
    Board board = Board::amiga_1200();
    start(board);
    CHECK(board.read(0xdff002) & 0x4000);
    // The Amiga 500's when the blit begins.
    board = Board{};
    start(board);
    CHECK(!(board.read(0xdff002) & 0x4000));
    board.clocks(8);
    CHECK(board.read(0xdff002) & 0x4000);
}

// BPLCON2's RDRAM. Death Mask knows an Amiga 1200 by it: it writes four colours and reads them back.
TEST(machine_of_the_amiga_1200_reads_its_colours_back) {
    Board board = Board::amiga_1200();
    // Colour 33: the high halves of its red, green and blue, then the low ones.
    board.custom(0x106, 0x2000), board.custom(0x182, 0x0d4e);
    board.custom(0x106, 0x2200), board.custom(0x182, 0x0123);
    board.custom(0x106, 0x0000), board.custom(0x182, 0x0fff);
    board.custom(0x104, 0x0100);
    SAME(board.read(0xdff182), 0x0fff);
    // They are not written then.
    board.custom(0x106, 0x2000), board.custom(0x182, 0x0777);
    SAME(board.read(0xdff182), 0x0d4e);
    board.custom(0x106, 0x2200);
    SAME(board.read(0xdff182), 0x0123);
    // Without RDRAM, and on an Amiga 500, the bus answers.
    board.custom(0x104, 0x0000);
    CHECK(board.read(0xdff182) != 0x0123);
    Board other;
    other.custom(0x182, 0x0d4e), other.custom(0x104, 0x0100);
    CHECK(other.read(0xdff182) != 0x0d4e);
}

TEST(machine_reads_and_writes_32_bits_in_one_slot_of_the_1200) {
    Board board = Board::amiga_1200();
    for (const uint32_t address : {0x1000u, 0x201000u}) {
        board.machine.write_long(board.memory(), address, 0x12345678);
        uint32_t waited;
        SAME(board.machine.read_long(board.memory(), address, waited), 0x12345678);
        SAME(board.read(address + 1), 0x3456);
    }
}

TEST(machine_of_the_1200_keeps_the_high_word_of_a_long_on_its_bus) {
    Board board = Board::amiga_1200();
    constexpr uint32_t NOBODY = 0xf0ff60;
    uint32_t waited;
    board.machine.write_long(board.memory(), 0x1000, 0x12345678);
    SAME(board.read(NOBODY), 0x1234);
    board.write(0x1008, 0xabcd);
    SAME(board.read(NOBODY), 0xabcd);
    board.machine.read_long(board.memory(), 0x1000, waited);
    SAME(board.read(NOBODY), 0x1234);
    // The same for an access some clocks ahead.
    for (const uint32_t clocks : {0u, 4u}) {
        RrAccess with{};
        board.write(0x1008, 0xabcd);
        board.machine.access(board.memory(), 0x1000, clocks, 4, with);
        SAME(with.value, 0x12345678);
        board.clocks(1);
        with = {};
        board.machine.access(board.memory(), NOBODY, 0, 2, with);
        SAME(with.value, 0x1234);
    }
}

TEST(machine_of_the_1200_tells_what_is_not_there) {
    Board board = Board::amiga_1200();
    // No expansion board, no Gayle, no clock.
    SAME(board.read(0xe80000), 0xffff), SAME(board.read(0xde1000), 0xffff), SAME(board.read(0xdc0000) & 0xff, 0x40);
}

TEST(machine_diwhigh_widens_the_window_noted) {
    Board board;
    board.machine.model(true, false);
    board.custom(0x08e, 0x2c81), board.custom(0x090, 0x2c40);
    // The window's start keeps its high bit clear; its stop loses the one DIWSTOP implies, then has it again.
    board.custom(0x1e4, 0x0100);
    board.beam_to(100, 10);
    CHECK(board.window_is({4 * 0x81, 0x2c, UINT16_MAX}));
    std::fill_n(board.machine.window, 4, uint16_t{0});
    board.custom(0x1e4, 0x2100);
    board.beam_to(150, 0);
    CHECK(board.window_is({4 * 0x81, 100, 4 * 0x140, 150}));
}

namespace {

// Another board beside the chips: a word in two banks, a ROM, and what it was asked.
struct Door : RrBoard {
    Bytes own = Bytes(0x20000);
    uint32_t held = 0, wrote_at = 0, wrote_bytes = 0;
    int lines = 0, resets = 0, pin = -1;
    bool wants = false;
    uint64_t line_at = 0;

    Door() : RrBoard{} {
        self = this, rom = own.data(), rom_at = 0xe00000, rom_size = 0x20000;
        banks[0xb80000 >> 15] = banks[0xe90000 >> 15] = 1;
        put(own, 0, {0xbeef, 0xcafe});
        RrBoard::read = [](void *it, uint32_t, uint32_t bytes, uint64_t) { return static_cast<Door *>(it)->held >> (32 - 8 * bytes); };
        RrBoard::write = [](void *it, uint32_t address, uint32_t bytes, uint32_t value, uint64_t) {
            Door &d = *static_cast<Door *>(it);
            d.held = value, d.wrote_at = address, d.wrote_bytes = bytes;
        };
        line = [](void *it, uint64_t now, int32_t up) { Door &d = *static_cast<Door *>(it); d.lines++, d.pin = up, d.line_at = now; };
        interrupt = [](void *it) -> int32_t { return static_cast<Door *>(it)->wants; };
        reset = [](void *it, uint64_t) { static_cast<Door *>(it)->resets++; };
    }
};

}  // namespace

TEST(machine_board_answers_in_its_banks_and_its_rom_repeats) {
    Door door;
    Board board;
    board.door = &door;
    door.held = 0x12345678;
    SAME(board.read(0xb80010), 0x1234);
    board.write(0xe97ffe, 0xabcd);
    CHECK(door.wrote_at == 0xe97ffe && door.wrote_bytes == 2 && door.held == 0xabcd);
    SAME(board.read(0xe00000), 0xbeef), SAME(board.read(0xe20002), 0xcafe);
    // The bank after its own is not the board's, and neither is anything once it is taken out.
    board.write(0xe98000, 0x5555);
    SAME(door.held, 0xabcd);
    board.door = nullptr;
    CHECK(board.read(0xe00000) != 0xbeef);
}

TEST(machine_board_takes_a_long_at_once_or_in_words) {
    Door door;
    Board board = Board::amiga_1200();
    board.door = &door, door.wide = 1;
    board.machine.write_long(board.memory(), 0xb80038, 0x12345678);
    CHECK(door.wrote_at == 0xb80038 && door.wrote_bytes == 4 && door.held == 0x12345678);
    uint32_t waited;
    SAME(board.machine.read_long(board.memory(), 0xb80038, waited), 0x12345678);
    SAME(waited, 0);
    SAME(board.machine.read_long(board.memory(), 0xe00000, waited), 0xbeefcafe);
}

TEST(machine_board_is_told_of_every_line_and_of_the_pin) {
    Door door;
    Board board;
    board.door = &door;
    board.beam_to(20, 0);
    const int before = door.lines;
    const uint64_t at = door.line_at;
    board.beam_to(30, 0);
    SAME(door.lines, before + 10), SAME(door.line_at - at, 10 * 227), SAME(door.pin, 0);
    board.write(0xbfe001, 3, true);
    board.beam_to(31, 0);
    SAME(door.pin, 1);
}

TEST(machine_board_holds_the_level_2_line) {
    Door door;
    Board board;
    board.door = &door;
    board.custom(0x09a, 0xc008);
    board.beam_to(20, 0);
    SAME(board.read(0xdff01e) & 8, 0);
    door.wants = true;
    board.beam_to(22, 0);
    SAME(board.read(0xdff01e) & 8, 8);
    // Put out while the board still asks: it comes back.
    board.custom(0x09c, 0x0008);
    board.beam_to(24, 0);
    SAME(board.read(0xdff01e) & 8, 8);
    door.wants = false;
    board.beam_to(26, 0);
    board.custom(0x09c, 0x0008);
    board.beam_to(28, 0);
    SAME(board.read(0xdff01e) & 8, 0);
}

TEST(machine_reset_reaches_the_board_and_brings_its_overlay_back) {
    Door door;
    Board board(true);
    board.door = &door, door.overlay_ends = 1;
    board.end_overlay();
    // The pin is the board's from now on: the ROM does not come back with it.
    board.write(0xbfe001, 3, true);
    CHECK(board.read(0) != 0x1111);
    board.machine.restart(board.memory());
    SAME(door.resets, 1);
    SAME(board.read(0), 0x1111);
}

TEST(machine_without_a_drive_hears_none) {
    Door door;
    Board board;
    board.door = &door, door.no_drive = 1;
    // Motor on, df0 selected: nobody pulls a line of the drive's low.
    board.write(0xbfd300, 0xff, true), board.write(0xbfd100, 0x77, true);
    board.clocks(2000);
    SAME(board.read(0xbfe000) & 0x3c, 0x3c);
}
