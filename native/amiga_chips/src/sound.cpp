// The sound's way out: see sound.h (MIT).
#include "sound.h"

#include <algorithm>
#include <cmath>
#include <numbers>
#include <utility>

namespace rr_chips {
namespace {

using std::numbers::pi;

// The Amiga 500's fixed filter: 360 ohms and 0.1 microfarads.
constexpr double FIXED_CORNER = 1.0 / (2.0 * pi * 360.0 * 0.1e-6);
// The filter of the power light: two times 10 kilohms, 6800 and 3900 picofarads. Its corner is `1 / (2 pi R sqrt(C1 C2))`.
constexpr double LIGHT_R = 10000.0, LIGHT_C1 = 6800.0e-12, LIGHT_C2 = 3900.0e-12;
// The capacitor at the output, which keeps a steady level out: 22 microfarads and about 1390 ohms.
constexpr double OUTPUT_CORNER = 1.0 / (2.0 * pi * 1390.0 * 22.0e-6);
// Steps of a sample for one of Paula's converters: two channels at their loudest stay within 16 bits, whatever the filters add.
constexpr double LOUDNESS = 0.708;

// What a filter of one resistor and one capacitor moves by in one clock.
double step(double corner, double per_clock) {
    const double angle = pi * corner * per_clock;
    return 2.0 * angle / (1.0 + angle);
}

}  // namespace

Sound::Sound(uint32_t samples_per_second, bool with_fixed_filter, uint32_t clocks_per_second)
    : rate(std::clamp<uint32_t>(samples_per_second, 1, clocks_per_second)), clock_rate(clocks_per_second), fixed_filter(with_fixed_filter) {
    const double per_clock = 1.0 / clock_rate;
    fixed_step = step(FIXED_CORNER, per_clock), output_step = step(OUTPUT_CORNER, per_clock);
    // The angles are so small that a tangent is its angle. 1/Q is 2 sqrt(C2 / C1).
    const double g = per_clock / (2.0 * LIGHT_R * std::sqrt(LIGHT_C1 * LIGHT_C2));
    const double a1 = 1.0 / (1.0 + g * (g + 2.0 * std::sqrt(LIGHT_C2 / LIGHT_C1)));
    light[0] = a1, light[1] = g * a1, light[2] = g * g * a1;
    // What a clock more makes of each state alone.
    for (int lit = 0; lit < 2; lit++)
        for (int state = 0; state < STATES; state++) {
            Filters f{};
            f.of[state] = 1.0;
            for (uint32_t count = 0; count < FEW * LOTS; count++, one_clock(f, lit)) {
                if (count < FEW) few[lit][count].adds[state] = f;
                if (count % FEW == 0) lots[lit][count / FEW].adds[state] = f;
            }
        }
}

// One clock of one side, with what the converters give.
void Sound::one_clock(Filters &f, bool lit) const {
    double level = f.of[INPUT];
    if (fixed_filter) level = f.of[FIXED] += fixed_step * (level - f.of[FIXED]);
    if (lit) {
        const double band = f.of[BAND], low = f.of[LOW], v3 = level - low;
        const double v1 = light[0] * band + light[1] * v3, v2 = low + light[1] * band + light[2] * v3;
        f.of[BAND] = 2.0 * v1 - band, f.of[LOW] = 2.0 * v2 - low;
        level = v2;
    } else {
        f.of[BAND] = 0.0, f.of[LOW] = level;
    }
    f.of[STEADY] += output_step * (level - f.of[STEADY]);
    f.of[SUM] += level - f.of[STEADY];
}

Sound::Filters Sound::after(const Clocks &clocks, const Filters &before) {
    Filters sum{};
    for (int state = 0; state < STATES; state++)
        for (int n = 0; n < STATES; n++) sum.of[n] += clocks.adds[state].of[n] * before.of[state];
    return sum;
}

// The clocks not seen yet, all with the same input, go through the filters.
void Sound::catch_up() {
    uint32_t count = std::exchange(unseen, 0u);
    if (silent && !(given[0] | given[1])) return;
    silent = false;
    for (int side = 0; side < 2; side++) at[side].of[INPUT] = given[side];
    while (count > 0) {
        const uint32_t some = std::min(count, FEW * LOTS - 1);
        count -= some;
        for (Filters &f : at) {
            if (some >= FEW) f = after(lots[with_light][some / FEW], f);
            if (some % FEW) f = after(few[with_light][some % FEW], f);
        }
    }
}

bool Sound::clock(int left, int right, bool light_filter, int16_t out[2]) {
    if (left != given[0] || right != given[1] || light_filter != with_light) {
        catch_up();
        given[0] = left, given[1] = right, with_light = light_filter;
    }
    unseen++;
    clocks++;
    phase += rate;
    if (phase < clock_rate) return false;
    sample(out);
    return true;
}

bool Sound::next_sample(int16_t out[2]) {
    const uint32_t due = (clock_rate - phase + rate - 1) / rate, count = std::min(owed, due);
    owed -= count, unseen += count, clocks += count, phase += count * rate;
    if (count < due) return false;
    sample(out);
    return true;
}

void Sound::sample(int16_t out[2]) {
    phase -= clock_rate;
    catch_up();
    for (int n = 0; n < 2; n++) {
        out[n] = static_cast<int16_t>(std::clamp(std::round(at[n].of[SUM] / clocks * LOUDNESS), -32768.0, 32767.0));
        at[n].of[SUM] = 0.0;
    }
    clocks = 0;
    if (!silent && !(given[0] | given[1])) rest_if_quiet();
}

// What is left of a sound long over is no sound: without this the filters would work on it, ever more slowly, for ever.
void Sound::rest_if_quiet() {
    constexpr double QUIET = 1e-12;
    for (int n = 0; n < 2; n++)
        for (const double left : {at[n].of[FIXED], at[n].of[BAND], at[n].of[LOW], at[n].of[STEADY]})
            if (std::abs(left) > QUIET) return;
    at[0] = at[1] = {}, silent = true;
}

}  // namespace rr_chips
