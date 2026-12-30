// From Paula's four converters to a PC's stereo sound: the analogue end of an Amiga, and the change of rate.
//
// Original code (MIT). The filters are the circuit's, from its published component values, and run at the colour clock's own rate,
// where the converters change; an output sample is the average of its stretch of colour clocks. No emulator's code or tables.
#pragma once
#include "bus.h"
#include <cstdint>

namespace rr_chips {

// Colour clocks per second, PAL and NTSC.
constexpr uint32_t CLOCK_RATE = 3546895, CLOCK_RATE_NTSC = 3579545;

RR_ALL_NAMED_FROM_HERE
class Sound {
public:
    Sound() = default;
    // `with_fixed_filter`: the Amiga 500 has the fixed filter; the Amiga 1200 does not.
    Sound(uint32_t rate, bool with_fixed_filter, uint32_t clocks_per_second = CLOCK_RATE);
    // The same in an Amiga 1200, from silence.
    Sound without_fixed_filter() const { return {rate, false, clock_rate}; }
    // The same in an Amiga of another clock, from silence.
    Sound at_clock_rate(uint32_t clocks_per_second) const { return {rate, fixed_filter, clocks_per_second}; }

    // The samples come as at this clock from here on, one of the two above; the filters stay what they are. Nothing may be owed.
    uint32_t clocks_in_a_second() const { return counted; }
    void clocks_in_a_second(uint32_t clocks) { counted = clocks, phase = phase < clocks ? phase : clocks - 1; }

    // One colour clock. `left` and `right`: the sums of Paula's converters on that side; `light_filter`: the power light is bright.
    // True when a sample was due and written to `out`.
    bool clock(int left, int right, bool light_filter, int16_t out[2]);
    // Clocks in which the converters and the light stay as they were at the last `clock`; `owes`: they have not been worked out yet, which
    // `next_sample` does, up to a sample each time it says true.
    void pass(uint32_t count) { owed += count; }
    bool owes() const { return owed; }
    bool next_sample(int16_t out[2]);
    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Sound &now) const;

private:
    // The state of the filters on one side: the fixed filter, the two of the power light, the output's capacitor, and what has come out of
    // them since the last sample. The input makes it six.
    enum { FIXED, BAND, LOW, STEADY, SUM, INPUT, STATES };
    struct Filters {
        double of[STATES];
    };
    // Many clocks with the same input at once: what each state before them, and the input, adds to every state after them.
    struct Clocks {
        Filters adds[STATES];
    };
    static constexpr uint32_t FEW = 32, LOTS = 8;
    uint32_t rate = 1, clock_rate = CLOCK_RATE;
    uint32_t phase = 0, clocks = 0;
    bool fixed_filter = false;
    bool silent = true;         // the filters are at rest
    [[maybe_unused]] uint8_t unused[6]{};        // see bus.h, ALL_NAMED
    double fixed_step = 0, output_step = 0;
    double light[3]{};
    // 0 to FEW - 1 clocks, and FEW clocks 0 to LOTS - 1 times; without and with the filter of the power light.
    Clocks few[2][FEW]{}, lots[2][LOTS]{};
    Filters at[2]{};
    // What the converters have given in the clocks the filters have not seen yet, and how many those are.
    int given[2]{};
    bool with_light = false;
    [[maybe_unused]] uint8_t unused_too[3]{};
    uint32_t unseen = 0;
    uint32_t owed = 0;
    uint32_t counted = clock_rate;      // `clocks_in_a_second`

    void one_clock(Filters &f, bool with_light) const;
    static Filters after(const Clocks &clocks, const Filters &before);
    void sample(int16_t out[2]);
    void catch_up();
    void rest_if_quiet();
};
RR_ALL_NAMED_TO_HERE

}  // namespace rr_chips
