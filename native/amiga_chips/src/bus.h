// One colour clock of the chips' bus (MIT).
#pragma once
#include <cstdint>

// Everything a colour clock calls becomes one function, but for what it does once a line: it is run 3.5 million times a second.
// What many such functions call stays apart too: a copy in each of them, and the processor's cache no longer holds the code a line needs.
#if defined(__GNUC__)
#define RR_FLATTEN __attribute__((flatten))
#define RR_APART __attribute__((noinline))
#else
#define RR_FLATTEN
#define RR_APART
#endif

namespace rr_chips {

// Who had the bus. The numbers are the C interface's.
enum Owner : uint8_t {
    OWNER_FREE = 0,
    OWNER_CPU = 1,
    OWNER_REFRESH = 2,
    OWNER_DISK = 3,
    OWNER_AUDIO = 4,        // channels 0 to 3: 4 to 7
    OWNER_BITPLANE = 8,     // bitplanes 1 to 6: 8 to 13; Alice's 7 and 8: 14 and 15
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
    // Alice's wide fetches: how many words came in all, and `data` with those after it, the first one on top.
    uint8_t words = 1;
    uint64_t all = 0;
};

// A word on the register bus, for the chips that listen: at clock `h` of the line, before that clock is drawn; from the chips' own bus, or by the CPU.
struct Word {
    uint16_t h, reg, value;
    bool by_bus;
    bool fetched = false;           // Agnus or Alice fetched it; neither the CPU nor the Copper wrote it
    uint64_t all = 0;               // a fetch's: as in Bus
};

}  // namespace rr_chips
