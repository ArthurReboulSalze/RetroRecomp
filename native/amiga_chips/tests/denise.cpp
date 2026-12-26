// What the published hardware description says of Denise, on small lines (MIT). The comparison with vAmiga is check/denise.cpp.
#include "test.h"

#include "../src/bus.h"
#include "../src/denise.h"

#include <algorithm>

using namespace rr_chips;

namespace {

constexpr uint16_t CLOCKS = 227;

// One line: registers written from clock `from` on, two clocks apart; the pixels by low resolution position (the first of the two).
Words line(Denise &denise, const std::vector<Write> &writes, uint16_t from = 0x20) {
    Words row;
    for (uint16_t h = 0; h < CLOCKS; h++) {
        const auto n = static_cast<size_t>(h - from);
        const Write write = h >= from && n % 2 == 0 && n / 2 < writes.size() ? writes[n / 2] : Write{NO_REGISTER, 0};
        uint16_t pixels[PIXELS];
        denise.clock<PIXELS>(h, write.reg, write.value, pixels);
        row.push_back(pixels[0]), row.push_back(pixels[2]);
    }
    return row;
}

// A Denise with a window from $81 to $1C1 and colours $001, $002...
Denise denise(const std::vector<Write> &writes) {
    Denise chip;
    chip.write(0x08e, 0x2c81), chip.write(0x090, 0x2cc1);
    for (uint16_t n = 0; n < 32; n++) chip.write(0x180 + 2 * n, n + 1);
    line(chip, writes);
    return chip;
}

// Planes 2 and 1 fetched so that they show from $81 on, when written from $3D on.
std::vector<Write> fetch(uint16_t two, uint16_t one) { return {{0x112, two}, {0x110, one}}; }

bool shows(const Words &row, size_t at, const Words &wanted) { return std::equal(wanted.begin(), wanted.end(), row.begin() + static_cast<long>(at)); }
bool border_only(const Words &row) { return std::all_of(row.begin(), row.end(), [](uint16_t colour) { return colour == 1; }); }

}  // namespace

TEST(denise_word_comes_out_left_to_right_and_the_scroll_delays_it) {
    Denise chip = denise({{0x100, 0x2200}});
    CHECK(shows(line(chip, fetch(0x8001, 0xc000), 0x3d), 0x81, {4, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 1}));
    // Three pixels for the odd planes only.
    line(chip, {{0x102, 0x0003}});
    CHECK(shows(line(chip, fetch(0x8001, 0xc000), 0x3d), 0x81, {3, 1, 1, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 1}));
}

TEST(denise_half_brite_and_hold_and_modify_need_six_planes) {
    const std::vector<Write> six = {{0x11a, 0x8000}, {0x118, 0x4000}, {0x116, 0}, {0x114, 0}, {0x112, 0}, {0x110, 0xc000}};
    // Colour 1 at half strength, then colour 17 at full.
    Denise half_brite = denise({{0x100, 0x6200}});
    CHECK(shows(line(half_brite, six, 0x35), 0x81, {2 | HALF, 18, 1}));
    // Red becomes 1, then blue becomes 1, then colour 0.
    Denise hold = denise({{0x100, 0x6a00}});
    CHECK(shows(line(hold, six, 0x35), 0x81, {0x101, 0x101, 1}));
}

TEST(denise_sprite_shows_at_its_position_until_its_control_word_is_written) {
    Denise chip = denise({{0x100, 0x1200}, {0x140, 0x0050}, {0x142, 0x0001}, {0x146, 0x4000}, {0x144, 0xc000}});
    // Position $A1, one pixel after the counter: colours 17 and 19.
    CHECK(shows(line(chip, fetch(0, 0), 0x3d), 0xa1, {1, 18, 20, 1}));
    CHECK(border_only(line(chip, {{0x142, 0}, {0x112, 0}, {0x110, 0}}, 0x3d)));
}

TEST(denise_collisions_are_kept_until_they_are_read) {
    Denise chip = denise({{0x100, 0x1200}, {0x140, 0x0050}, {0x142, 0}, {0x144, 0x8000}, {0x150, 0x0050}, {0x152, 0}, {0x154, 0x8000}});
    chip.collisions();
    // Plane 1 has to be set for a playfield to count, and it is not.
    line(chip, {{0x098, 0x0041}});
    line(chip, fetch(0, 0), 0x3d);
    // Sprites 0 and 2 on each other, and both on the even planes, of which none was asked.
    SAME(chip.collisions() & 0x7fff, 1 << 9 | 1 << 5 | 1 << 6);
    SAME(chip.collisions() & 0x7fff, 0);
}

TEST(denise_shows_only_border_before_the_first_word_of_a_line) {
    Denise chip = denise({{0x100, 0x1200}, {0x140, 0x0050}, {0x142, 0}, {0x144, 0xffff}});
    CHECK(border_only(line(chip, {})));
}

// Four pixels of super high resolution to one of low; the colours are those Amiberry shows for the same registers.
TEST(denise_super_high_resolution_pixels_share_their_colour_registers) {
    Denise chip;
    chip.ecs = true;
    chip.write(0x08e, 0x2c81), chip.write(0x090, 0x2cc1);
    for (uint16_t n = 0; n < 32; n++) chip.write(0x180 + 2 * n, (n * 0x357 + 0x123) & 0xfff);
    // Pixels 1, 2, 3, 1 and again; sprite 0 with pixels 3, 1, 2, 0 further on, and once more a quarter of a pixel later.
    const std::vector<std::pair<uint16_t, Write>> writes = {{0x20, {0x100, 0x2241}}, {0x22, {0x142, 0}},      {0x24, {0x140, 0x60}},  {0x26, {0x146, 0xa000}},
                                                            {0x28, {0x144, 0xc000}}, {0x3e, {0x112, 0x6666}}, {0x3f, {0x110, 0xbbbb}}};
    Words row;
    for (uint16_t h = 0; h < CLOCKS; h++) {
        Write write = {NO_REGISTER, 0};
        for (const auto &[at, what] : writes)
            if (at == h) write = what;
        uint16_t pixels[FINE_PIXELS];
        chip.clock<FINE_PIXELS>(h, write.reg, write.value, pixels);
        row.insert(row.end(), pixels, pixels + FINE_PIXELS);
    }
    CHECK(shows(row, 4 * 0x81, {0xfaf, 0x50f, 0x00a, 0x5a5}));
    CHECK(shows(row, 4 * 0x90, {0x000, 0x000, 0x5af, 0x5af}));
    CHECK(shows(row, 4 * 0xc1, {0xff5, 0xff5, 0x5f0, 0x5f0}));
    CHECK(shows(row, 4 * 0xc2, {0xf50, 0xf50, 0x5af, 0x5af}));
}
