// The two control ports: joysticks and mice as JOY0DAT and JOY1DAT show them.
//
// Original code (MIT), from the published hardware description. Each port has two counters driven by four lines, two for each direction. A
// mouse sends pulses; a joystick's four switches sit on the same lines, so a program reads its directions from the lowest bits.
#pragma once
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

// JOY0DAT or JOY1DAT.
inline uint16_t position(const RrPort &port) { return static_cast<uint16_t>(port.y << 8 | port.x); }

}  // namespace rr_chips
