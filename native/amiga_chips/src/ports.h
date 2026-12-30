// The two control ports: joysticks and mice as JOY0DAT and JOY1DAT show them.
//
// Original code (MIT), from the published hardware description. Each port has two counters driven by four lines, two for each direction. A
// mouse sends pulses; a joystick's four switches sit on the same lines, so a program reads its directions from the lowest bits.
#pragma once
#include "bus.h"
#include "rr_amiga_chipset.h"

namespace rr_chips {

enum Held : uint8_t { HELD_UP = 1, HELD_DOWN = 2, HELD_LEFT = 4, HELD_RIGHT = 8 };

// The directions a joystick is held in. Its lines drive the two lowest bits; the counters above them stay.
inline void stick(RrPort &port, uint8_t held) {
    const auto lines = [held](Held first, Held second) {
        const bool one = held & first, two = held & second;
        return one << 1 | (one != two);
    };
    port.x = static_cast<uint8_t>((port.x & ~3) | lines(HELD_RIGHT, HELD_DOWN));
    port.y = static_cast<uint8_t>((port.y & ~3) | lines(HELD_LEFT, HELD_UP));
}

// A mouse moves: right and down count up.
inline void mouse(RrPort &port, int8_t x, int8_t y) { port.x = static_cast<uint8_t>(port.x + x), port.y = static_cast<uint8_t>(port.y + y); }

// A write to JOYTEST sets the six upper bits of all counters.
inline void preset(RrPort &port, uint16_t value) {
    port.x = static_cast<uint8_t>((port.x & 3) | (value & 0xfc));
    port.y = static_cast<uint8_t>((port.y & 3) | (value >> 8 & 0xfc));
}

// The CD32's pad in a port: seven buttons on a joystick's two lines. While pin 5 is high it is a joystick with a red (pin 6) and a blue button
// (pin 9). A program that drives pin 5 low through POTGO gets the buttons one by one on pin 9, a held one low, in the order below, then one high
// bit and low ones for ever, by which it knows the pad from a joystick; each fall of pin 6, now the program's to drive, brings the next one.
class Pad {
public:
    enum Button : uint8_t { BLUE = 1, RED = 2, YELLOW = 4, GREEN = 8, FORWARD = 16, REVERSE = 32, PLAY = 64 };

    bool there = false;         // else a mouse or a joystick, whose lines the pad leaves alone
    uint8_t held = 0;

    // Pin 5 and pin 6 as the program drives them. The buttons are caught when pin 5 falls; `live`: they are not, as in Retro-Recomp's vAmiga.
    void lines(bool pin5_low, bool pin6_high, bool live) {
        if (!pin5_low || !serial) place = 0, caught = held;
        else if (clock && !pin6_high && place < 8) place++;
        if (live) caught = held;
        serial = pin5_low, clock = pin6_high;
    }
    bool fits() const;          // fits.cpp
    bool pin5_low() const { return serial; }
    bool pin6_low() const { return !serial && (held & RED); }
    bool pin9_low() const { return serial ? place == 8 || (place < 7 && (caught >> place & 1)) : held & BLUE; }

private:
    bool serial = false, clock = false;
    uint8_t place = 0, caught = 0;
};

static_assert(ALL_NAMED<Pad>);

// JOY0DAT or JOY1DAT.
inline uint16_t position(const RrPort &port) { return static_cast<uint16_t>(port.y << 8 | port.x); }

}  // namespace rr_chips
