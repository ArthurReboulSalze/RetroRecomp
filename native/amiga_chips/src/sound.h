// From Paula's four converters to a PC's stereo sound: the analogue end of an Amiga, and the change of rate.
//
// Original code (MIT). The filters are the circuit's, from its published component values, and run at the colour clock's own rate,
// where the converters change; an output sample is the average of its stretch of colour clocks. No emulator's code or tables.
#pragma once
#include <cstdint>

namespace rr_chips {

// Colour clocks per second, PAL and NTSC.
constexpr uint32_t CLOCK_RATE = 3546895, CLOCK_RATE_NTSC = 3579545;

class Sound {
public:
    Sound() = default;
    // `with_fixed_filter`: the Amiga 500 has the fixed filter; the Amiga 1200 does not.
    Sound(uint32_t rate, bool with_fixed_filter, uint32_t clocks_per_second = CLOCK_RATE);
    // The same in an Amiga of another clock, from silence.
    Sound at_clock_rate(uint32_t clocks_per_second) const { return {rate, fixed_filter, clocks_per_second}; }

    // One colour clock. `left` and `right`: the sums of Paula's converters on that side; `light_filter`: the power light is bright.
    // True when a sample was due and written to `out`.
    bool clock(int left, int right, bool light_filter, int16_t out[2]);

private:
    // The state of the filters, left and right.
    struct Filters {
        double fixed[2], band[2], low[2], steady[2], sum[2];
    };
    uint32_t rate = 1, clock_rate = CLOCK_RATE;
    uint32_t phase = 0, clocks = 0;
    bool fixed_filter = false;
    bool silent = true;         // the filters are at rest
    double fixed_step = 0, output_step = 0;
    double light[3]{};
    Filters at{};
    // What the converters have given in the clocks the filters have not seen yet, and how many those are.
    int given[2]{};
    bool with_light = false;
    uint32_t unseen = 0;

    void catch_up();
    void rest_if_quiet();
};

}  // namespace rr_chips
