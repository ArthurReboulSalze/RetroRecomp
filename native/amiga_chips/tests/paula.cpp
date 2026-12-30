// Paula and the sound output, against the published rules (MIT). The comparison with vAmiga is check/paula.cpp.
#include "test.h"

#include "../src/agnus.h"
#include "../src/paula.h"
#include "../src/sound.h"

#include <cmath>
#include <numbers>

using namespace rr_chips;

namespace {

struct Pair {
    Bytes ram = Bytes(0x80000);
    Agnus agnus;
    Paula paula;

    void answer(Requests asked) { agnus.sound_requests(asked.words, asked.restarts); }
    void clocks(int count) {
        while (count--) {
            const Bus bus = agnus.clock({ram.data(), ram.size()});
            answer(paula.clock(agnus.h, bus.reg, bus.data, agnus.interrupts()));
        }
    }
    void write(uint16_t reg, uint16_t value) {
        agnus.write(reg, value);
        answer(paula.write(reg, value));
        clocks(2);
    }
    // The changes of channel 0's level: the level, and how many clocks it lasted.
    std::vector<std::pair<int, int>> heard(int count) {
        std::vector<std::pair<int, int>> out = {{paula.sound(0), 0}};
        while (count--) {
            clocks(1);
            if (out.back().first == paula.sound(0))
                out.back().second++;
            else
                out.push_back({paula.sound(0), 1});
        }
        return out;
    }
};

// How loud a sine of `hertz` comes out, 1 for unchanged.
double gain(double hertz, bool fixed, bool light) {
    Sound sound(48000, fixed);
    double power = 0;
    int n = 0;
    for (uint32_t clock = 0; clock < CLOCK_RATE / 2; clock++) {
        const double level = std::sin(2.0 * std::numbers::pi * hertz * clock / CLOCK_RATE) * 8000.0;
        int16_t sample[2];
        if (sound.clock(static_cast<int>(std::lround(level)), 0, light, sample) && ++n > 16000) power += std::pow(sample[0] / (8000.0 * 0.708), 2);
    }
    return std::sqrt(2.0 * power / (n - 16000));
}

}  // namespace

TEST(paula_sample_plays_and_begins_again) {
    Pair m;
    put(m.ram, 0x1000, {10 << 8 | 20, 30 << 8 | 0x80});
    for (const Write w : std::vector<Write>{{0x0a0, 0}, {0x0a2, 0x1000}, {0x0a4, 2}, {0x0a6, 200}, {0x0a8, 64}, {0x096, 0x8201}}) m.write(w.reg, w.value);
    const auto heard = m.heard(5000);
    CHECK(heard.size() > 20);
    static constexpr int LEVELS[4] = {10, 20, 30, -128};
    for (size_t n = 1; n + 1 < heard.size(); n++) {
        SAME(heard[n].first, LEVELS[(n - 1) % 4] * 64);
        SAME(heard[n].second, 200);
    }
}

TEST(paula_first_interrupt_comes_with_the_first_word) {
    Pair m;
    for (const Write w : std::vector<Write>{{0x0a4, 100}, {0x0a6, 200}, {0x09a, 0xc080}, {0x096, 0x8201}}) m.write(w.reg, w.value);
    while (m.agnus.h != 0x0d || m.agnus.v != 1) m.clocks(1);
    SAME(m.paula.read(0x01e), 0);
    m.clocks(1);
    SAME(m.paula.read(0x01e), 0x0080);
    m.clocks(10);
    SAME(m.paula.interrupt_level(), 4);
    m.write(0x09c, 0x0080);
    m.clocks(10);
    SAME(m.paula.interrupt_level(), 0);
}

TEST(paula_word_written_by_the_cpu_plays_once) {
    Pair m;
    m.write(0x0a6, 300), m.write(0x0a8, 1), m.write(0x0aa, 0x05fb);
    SAME(m.paula.read(0x01e), 0x0080);
    const auto heard = m.heard(1000);
    SAME(heard[0].first, 5);
    SAME(heard[1].first, -5);
    // The interrupt was not cleared: nobody will bring another word.
    CHECK(m.paula.channel_is_idle(0));
}

TEST(paula_every_interrupt_has_its_level) {
    static constexpr int LEVELS[14] = {1, 1, 1, 2, 3, 3, 3, 4, 4, 4, 4, 5, 5, 6};
    for (int bit = 0; bit < 14; bit++) {
        Pair m;
        m.write(0x09a, 0xffff);
        m.write(0x09c, static_cast<uint16_t>(0x8000 | 1 << bit));
        m.clocks(6);
        SAME(m.paula.interrupt_level(), LEVELS[bit]);
    }
}

TEST(paula_right_button_pulls_its_line_down) {
    Paula paula;
    paula.write(0x034, 0xff00);
    SAME(paula.read(0x016), 0x5500);
    paula.buttons = 0x0400;
    SAME(paula.read(0x016), 0x5100);
}

TEST(paula_is_asked_again_by_a_line_still_down) {
    Paula paula;
    paula.clock(0, NO_REGISTER, 0, 0x0008);
    paula.write(0x09c, 0x0008);
    SAME(paula.intreq & 0x0008, 0x0008);
    paula.clock(1, NO_REGISTER, 0, 0);
    paula.write(0x09c, 0x0008);
    SAME(paula.intreq & 0x0008, 0);
}

TEST(sound_filters_follow_their_circuits) {
    for (const double hertz : {100.0, 1000.0, 3000.0, 6000.0}) {
        const double fixed = 1.0 / std::sqrt(1.0 + std::pow(hertz / 4420.97, 2));
        const double w = hertz / 3090.53, q = 0.5 * std::sqrt(6800.0 / 3900.0);
        const double light = 1.0 / std::sqrt(std::pow(1.0 - w * w, 2) + std::pow(w / q, 2));
        for (const bool with_fixed : {false, true})
            for (const bool with_light : {false, true})
                CHECK(std::abs(gain(hertz, with_fixed, with_light) - (with_fixed ? fixed : 1.0) * (with_light ? light : 1.0)) < 0.03);
    }
}

TEST(sound_sides_are_apart_and_samples_come_at_their_rate) {
    Sound sound(48000, true);
    int16_t sample[2] = {0, 0};
    int samples = 0;
    for (uint32_t clock = 0; clock < CLOCK_RATE / 100; clock++) samples += sound.clock(2000, 0, false, sample);
    CHECK(sample[0] > 900 && sample[1] == 0);
    CHECK(samples == 479 || samples == 480);
}

TEST(sound_can_count_as_at_the_other_clock) {
    Sound sound(48000, false, CLOCK_RATE_NTSC);
    int16_t out[2];
    const auto samples_of = [&](uint32_t clocks) {
        int samples = 0;
        while (clocks--) samples += sound.clock(0, 0, false, out);
        return samples;
    };
    CHECK(std::abs(samples_of(CLOCK_RATE_NTSC) - 48000) <= 1);
    sound.clocks_in_a_second(CLOCK_RATE);
    CHECK(std::abs(samples_of(CLOCK_RATE) - 48000) <= 1);
}

TEST(sound_comes_to_rest_and_starts_again) {
    Sound sound(48000, true);
    int16_t sample[2];
    const auto play = [&](int level, int clocks) {
        int loudest = 0;
        for (; clocks--;)
            if (sound.clock(level, level, true, sample)) loudest = std::max(loudest, std::abs(sample[0]));
        return loudest;
    };
    CHECK(play(3000, 50000) > 1000);
    play(0, 8 * static_cast<int>(CLOCK_RATE));
    SAME(play(0, 1000), 0);
    // From rest it is a new one, once the rate's phase is the same.
    Sound fresh(48000, true);
    for (int clock = 0; clock < 51000; clock++) fresh.clock(0, 0, true, sample);
    int different = 0;
    for (int clock = 0; clock < 200000; clock++) {
        int16_t other[2] = {0, 0};
        sample[0] = 0;
        const int level = clock / 400 % 2 ? 5000 : -3000;
        sound.clock(level, 0, false, sample), fresh.clock(level, 0, false, other);
        different += sample[0] != other[0];
    }
    SAME(different, 0);
}

TEST(paddle_counters_count_lines_until_their_pin_is_up) {
    Pair it;
    const auto to_line = [&](int lines) { it.clocks(227 * lines); };
    // Clocks of a line's middle, away from the one in which they count.
    it.clocks(100);
    const uint16_t first = it.paula.read(0x012);
    to_line(3);
    SAME(it.paula.read(0x012), first + 0x0303);
    SAME(it.paula.read(0x014), it.paula.read(0x012));
    // A start: from zero, and again from zero once the capacitors are empty. The pins stay up.
    it.write(0x034, 0x0001);
    SAME(it.paula.read(0x012), 0);
    SAME(it.paula.read(0x016), 0x5500);
    to_line(7);
    SAME(it.paula.read(0x012), 0x0707);
    SAME(it.paula.read(0x016), 0x5500);
    to_line(1);
    SAME(it.paula.read(0x012), 0);
    to_line(40);
    SAME(it.paula.read(0x014), 0x2828);
    // An output driven high brings its pin up: that counter stops, and stays so without a start.
    it.write(0x034, 0x0300);
    to_line(5);
    SAME(it.paula.read(0x012), 0x2d28);
    it.write(0x034, 0);
    to_line(5);
    SAME(it.paula.read(0x012), 0x3228);
    SAME(it.paula.read(0x016), 0x5500);
}
