// The Amiga keyboard, seen from the plug: codes sent bit by bit to CIA A, and the handshake a program answers with.
//
// Original code (MIT), from the published description of the keyboard's protocol; the length of its waits was settled by observing vAmiga's
// keyboard from outside. All times are in colour clocks (PAL, 3.55 MHz).
#pragma once
#include "bus.h"
#include <cstdint>

namespace rr_chips {

class Keyboard {
public:
    // A code nobody answered makes it start again, as in vAmiga, and the code is lost; it remembers nine codes, and does not tell when there
    // were more; and an answer ends its self-test (Kickstart 3.1 gives one before anything was said): for comparisons with it only.
    // An answer in the middle of a code loses that code there; and, idle, it sends a key's code while the computer holds the line,
    // whose release then loses it.
    bool like_vamiga = false;

    // `awake`: its start is long over and it waits for a key; otherwise it has just got power.
    explicit Keyboard(bool awake = false) : state(awake ? State::Idle : State::SelfTest), starts(!awake) {}

    // A key (its raw code, 0 to $77) goes down or up. Caps Lock has a light: it reports each press, as down when the light goes on.
    void key(uint8_t code, bool is_down);
    bool caps_light() const { return light; }
    // Control and both Amiga keys are held: the keyboard resets the computer.
    bool resets() const { return down.has(0x63) && down.has(0x66) && down.has(0x67); }
    // One colour clock. `line_held`: CIA A holds the serial line. A bit to give to CIA A when its clock line rises, else -1.
    int clock(bool line_held) {
        // Awake and with nothing to say: only the count of the line's clocks goes on.
        if (state == State::Idle && still(line_held)) {
            held = line_held ? held + 1 : 0;
            return -1;
        }
        // Nor does anything happen in the middle of a long wait.
        if (state != State::Idle && wait > BIT && !line_held && !held) {
            wait--;
            return -1;
        }
        return work(line_held);
    }

    // How many clocks from now on do nothing but count, and those clocks at once.
    uint32_t quiet_clocks(bool line_held) const {
        if (state == State::Idle) return still(line_held) ? UINT32_MAX : 0;
        return wait > BIT && !line_held && !held ? wait - BIT : 0;
    }
    void pass(uint32_t clocks, bool line_held) {
        if (state == State::Idle)
            held = line_held ? held + clocks : 0;
        else
            wait -= clocks;
    }
    // Whether this one, which comes from outside, may be run in the place of `now`: fits.cpp.
    bool fits(const Keyboard &now) const;

private:
    static constexpr uint32_t SELF_TEST = 3499966;
    // One bit: the data line is set, the clock line falls 20 microseconds later, rises after 20 more, and 20 more pass.
    static constexpr uint32_t BIT = 210, RISE = 140;
    static constexpr uint8_t FIRST_HELD = 0xfd;
    enum class State : uint8_t {
        SelfTest,       // until `wait` is over
        Lost,           // single bits go out until the computer answers one
        Sending,
        Asking,         // the code is out; the answer is not in
        Idle,
    };
    struct Keys {
        uint64_t bits[2]{};
        bool has(int key) const { return bits[key >> 6] >> (key & 63) & 1; }
        bool any() const { return bits[0] | bits[1]; }
        void set(int key, bool on);
        int take_first();
    };

    State state;
    bool starts;                // the start is not over: it reports the keys held, those of `starting` still to come
    bool overflow = false, light = false, is_bad = false;
    uint8_t bad = 0;            // a code nobody answered: it comes again
    uint8_t code = FIRST_HELD, bits = 0;        // the code on its way, and its bits still to go
    uint8_t typed[10]{};
    RR_HOLE(1);
    int count = 0;
    uint32_t wait = SELF_TEST;
    uint32_t held = 0;          // clocks the computer has held the data line
    Keys starting, down;

    // Idle, it stays so: nothing to say, or the line is not free.
    bool still(bool line_held) const { return (line_held && !like_vamiga) || !(count | starts | overflow | is_bad); }
    int work(bool line_held);
    void say(uint8_t what);
    void next();
};

static_assert(ALL_NAMED<Keyboard>);

}  // namespace rr_chips
