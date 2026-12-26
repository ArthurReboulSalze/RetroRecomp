// One colour clock of the chips' bus (MIT).
#pragma once
#include <cstdint>

namespace rr_chips {

// Who had the bus. The numbers are the C interface's.
enum Owner : uint8_t {
    OWNER_FREE = 0,
    OWNER_CPU = 1,
    OWNER_REFRESH = 2,
    OWNER_DISK = 3,
    OWNER_AUDIO = 4,        // channels 0 to 3: 4 to 7
    OWNER_BITPLANE = 8,     // bitplanes 1 to 6: 8 to 13
    OWNER_SPRITE = 16,      // sprites 0 to 7: 16 to 23
    OWNER_COPPER = 24,
    OWNER_BLITTER = 25,
    OWNER_BLOCKED = 26,     // the Copper asked for the one clock nobody may have
};

// The address of a read whose word nobody uses (the Copper's, after a jump): not known, not needed.
constexpr uint32_t NO_ADDRESS = UINT32_MAX;
// Nothing for the other chips on the register bus.
constexpr uint16_t NO_REGISTER = 0x1fe;

struct Bus {
    uint32_t address = 0;
    uint16_t data = 0;
    uint16_t reg = NO_REGISTER;     // the custom register the word goes to (what the other chips listen to)
    uint8_t owner = OWNER_FREE;
};

// A word on the register bus, for the chips that listen: at clock `h` of the line, from the chips' own bus or by the CPU.
struct Word {
    uint16_t h, reg, value;
    bool by_bus;
};

}  // namespace rr_chips
