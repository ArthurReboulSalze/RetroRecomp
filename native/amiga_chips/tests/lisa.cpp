// What the published hardware description says of the Amiga 1200's Lisa, on single lines (MIT). The comparison with vAmiga is check/aga_lisa.cpp.
#include "test.h"

#include "../src/bus.h"
#include "../src/lisa.h"

#include <utility>

using namespace rr_chips;

namespace {

constexpr uint16_t CLOCKS = 227, LOW_HALVES = 0x0200;
using Row = std::vector<uint32_t>;
using Fetched = std::vector<std::pair<uint16_t, uint64_t>>;

// One line: 64 bits for a register every two clocks from $10 on; the first super high resolution pixel of each low resolution one.
Row fetched(Lisa &lisa, const Fetched &words) {
    std::vector<Word> writes;
    uint16_t h = 0x10;
    for (const auto &[reg, bits] : words) {
        writes.push_back({h, reg, static_cast<uint16_t>(bits >> 48), true, true, bits});
        h += 2;
    }
    Row pixels(CLOCKS * Lisa::PIXELS), row;
    lisa.run(0, CLOCKS, writes.data(), static_cast<int>(writes.size()), pixels.data());
    for (size_t n = 0; n < pixels.size(); n += 4) row.push_back(pixels[n]);
    return row;
}

Row line(Lisa &lisa, const std::vector<Write> &writes) {
    Fetched words;
    for (const Write &write : writes) words.push_back({write.reg, uint64_t{write.value} << 48});
    return fetched(lisa, words);
}

// A Lisa with a window from $81 to $1C1 and the registers given.
Lisa lisa(const std::vector<Write> &writes) {
    Lisa chip;
    std::vector<Write> all = {{0x08e, 0x2c81}, {0x090, 0x2cc1}, {0x10c, 0}, {0x1fc, 0}};
    all.insert(all.end(), writes.begin(), writes.end());
    line(chip, all);
    return chip;
}

// The colours one after the other, each once, and how long they last.
std::vector<std::pair<uint32_t, int>> runs(const Row &row) {
    std::vector<std::pair<uint32_t, int>> all;
    for (const uint32_t colour : row)
        if (all.empty() || all.back().first != colour)
            all.push_back({colour, 1});
        else
            all.back().second++;
    return all;
}

// Words for planes 8 to 1, at the end of the empty clocks so that they show inside the window.
Fetched planes(const std::vector<uint64_t> &words) {
    Fetched all(34, {NO_REGISTER, 0});
    for (int n = 7; n >= 0; n--) all.push_back({static_cast<uint16_t>(0x110 + 2 * n), words[static_cast<size_t>(n)]});
    return all;
}

}  // namespace

TEST(lisa_a_colour_has_twenty_four_bits_in_two_writes) {
    Lisa chip = lisa({{0x106, 0}, {0x180, 0x123}});
    CHECK(line(chip, {})[100] == 0x112233);  // the first write sets both halves
    line(chip, {{0x106, LOW_HALVES}, {0x180, 0xabc}});
    CHECK(line(chip, {})[100] == 0x1a2b3c);  // with LOCT only the low halves
}

TEST(lisa_eight_planes_choose_among_256_colours) {
    // Colour 255: bank 7, register 31. Colour 200: bank 6, register 8.
    Lisa chip = lisa({{0x100, 0x0211}, {0x106, 7 << 13}, {0x1be, 0xf00}, {0x106, 6 << 13}, {0x190, 0x0f0}});
    std::vector<uint64_t> words;
    for (int n = 0; n < 8; n++) words.push_back(uint64_t{0xff} << 56 | uint64_t{200u >> n & 1} * (uint64_t{0xff} << 48));
    const auto shown = runs(fetched(chip, planes(words)));
    CHECK(shown.size() == 4);
    CHECK((shown[1] == std::pair{0xff0000u, 8}));
    CHECK((shown[2] == std::pair{0x00ff00u, 8}));
}

TEST(lisa_hold_and_modify_with_eight_planes_changes_six_bits) {
    Lisa chip = lisa({{0x100, 0x0a11}, {0x106, 0}, {0x182, 0xfff}});
    // Planes 1 and 2 say what: 0 a colour, 1 blue, 2 red, 3 green. Planes 3 to 8 are the value.
    const int pixels[4] = {1 << 2, 1 | 0x10 << 2, 2 | 0x20 << 2, 3 | 0x08 << 2};
    std::vector<uint64_t> words(8);
    for (int n = 0; n < 8; n++)
        for (int at = 0; at < 4; at++) words[static_cast<size_t>(n)] |= uint64_t{static_cast<unsigned>(pixels[at]) >> n & 1} << (63 - at);
    const auto shown = runs(fetched(chip, planes(words)));
    const uint32_t wanted[4] = {0xffffff, 0xffff43, 0x83ff43, 0x832343};
    CHECK(shown.size() > 4);
    for (size_t n = 0; n < 4; n++) CHECK(shown[n + 1].first == wanted[n]);
}

TEST(lisa_a_fetch_of_64_bits_shows_64_pixels) {
    Lisa chip = lisa({{0x100, 0x1201}, {0x1fc, 3}, {0x182, 0xfff}});
    std::vector<uint64_t> words(8);
    words[0] = UINT64_MAX;
    CHECK((runs(fetched(chip, planes(words)))[1] == std::pair{0xffffffu, 64}));
}

TEST(lisa_a_line_is_the_same_in_one_go_and_clock_by_clock) {
    uint32_t seed = 1;
    const auto next = [&seed](uint32_t most) { return seed = seed * 1103515245 + 12345, (seed >> 12) % most; };
    Lisa whole, single;
    Row one(CLOCKS * Lisa::PIXELS), other(CLOCKS * Lisa::PIXELS);
    for (int round = 0; round < 2000; round++) {
        std::vector<Word> writes;
        for (uint16_t h = 0; h < CLOCKS; h++) {
            if (next(3)) continue;
            uint16_t reg = static_cast<uint16_t>(next(4) ? 0x110 + 2 * next(56) : 2 * next(256));
            if (!Lisa::hears(reg)) continue;
            const uint64_t high = next(65536), low = next(65536);
            const uint64_t bits = high << 48 | low << 32 | low * high << (next(2) * 16);
            writes.push_back({h, reg, static_cast<uint16_t>(high), true, next(2) != 0, bits});
        }
        whole.run(0, CLOCKS, writes.data(), static_cast<int>(writes.size()), one.data());
        size_t at = 0;
        for (uint16_t h = 0; h < CLOCKS; h++) {
            const bool here = at < writes.size() && writes[at].h == h;
            single.run(h, 1, writes.data() + at, here, other.data() + h * Lisa::PIXELS);
            at += here;
        }
        CHECK(one == other);
        CHECK(whole.collisions() == single.collisions());
    }
}
