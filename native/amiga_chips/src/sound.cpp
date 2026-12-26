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
constexpr double FIXED = 1.0 / (2.0 * pi * 360.0 * 0.1e-6);
// The filter of the power light: two times 10 kilohms, 6800 and 3900 picofarads. Its corner is `1 / (2 pi R sqrt(C1 C2))`.
constexpr double LIGHT_R = 10000.0, LIGHT_C1 = 6800.0e-12, LIGHT_C2 = 3900.0e-12;
// The capacitor at the output, which keeps a steady level out: 22 microfarads and about 1390 ohms.
constexpr double OUTPUT = 1.0 / (2.0 * pi * 1390.0 * 22.0e-6);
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
    fixed_step = step(FIXED, per_clock), output_step = step(OUTPUT, per_clock);
    // The angles are so small that a tangent is its angle. 1/Q is 2 sqrt(C2 / C1).
    const double g = per_clock / (2.0 * LIGHT_R * std::sqrt(LIGHT_C1 * LIGHT_C2));
    const double a1 = 1.0 / (1.0 + g * (g + 2.0 * std::sqrt(LIGHT_C2 / LIGHT_C1)));
    light[0] = a1, light[1] = g * a1, light[2] = g * g * a1;
}

// The clocks not seen yet, all with the same input, go through the filters.
void Sound::catch_up() {
    const uint32_t count = std::exchange(unseen, 0u);
    if (silent && !(given[0] | given[1])) return;
    silent = false;
    Filters f = at;
    const double input[2] = {static_cast<double>(given[0]), static_cast<double>(given[1])};
    for (uint32_t clock = 0; clock < count; clock++) {
        double level[2] = {input[0], input[1]};
        if (fixed_filter)
            for (int n = 0; n < 2; n++) level[n] = f.fixed[n] += fixed_step * (level[n] - f.fixed[n]);
        if (with_light) {
            for (int n = 0; n < 2; n++) {
                const double band = f.band[n], low = f.low[n], v3 = level[n] - low;
                const double v1 = light[0] * band + light[1] * v3, v2 = low + light[1] * band + light[2] * v3;
                f.band[n] = 2.0 * v1 - band, f.low[n] = 2.0 * v2 - low;
                level[n] = v2;
            }
        } else {
            for (int n = 0; n < 2; n++) f.band[n] = 0.0, f.low[n] = level[n];
        }
        for (int n = 0; n < 2; n++) {
            f.steady[n] += output_step * (level[n] - f.steady[n]);
            f.sum[n] += level[n] - f.steady[n];
        }
    }
    at = f;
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
    phase -= clock_rate;
    catch_up();
    for (int n = 0; n < 2; n++) {
        out[n] = static_cast<int16_t>(std::clamp(std::round(at.sum[n] / clocks * LOUDNESS), -32768.0, 32767.0));
        at.sum[n] = 0.0;
    }
    clocks = 0;
    if (!silent && !(left | right)) rest_if_quiet();
    return true;
}

// What is left of a sound long over is no sound: without this the filters would work on it, ever more slowly, for ever.
void Sound::rest_if_quiet() {
    constexpr double QUIET = 1e-12;
    for (int n = 0; n < 2; n++)
        for (const double left : {at.fixed[n], at.band[n], at.low[n], at.steady[n]})
            if (std::abs(left) > QUIET) return;
    at = {}, silent = true;
}

}  // namespace rr_chips
