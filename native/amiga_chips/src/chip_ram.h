// Chip RAM as the chips see it: big-endian words, the address wrapped to the RAM's size (a power of two). MIT.
#pragma once
#include <cstddef>
#include <cstdint>

namespace rr_chips {

// Pointers hold 21 bits (2 MiB), bit 0 always clear.
constexpr uint32_t POINTER_MASK = 0x1ffffe;

struct ChipRam {
    uint8_t *bytes;
    size_t size;

    uint16_t read(uint32_t address) const {
        const uint8_t *at = bytes + (address & (size - 1) & ~size_t{1});
        return static_cast<uint16_t>(at[0] << 8 | at[1]);
    }
    void write(uint32_t address, uint16_t data) const {
        uint8_t *at = bytes + (address & (size - 1) & ~size_t{1});
        at[0] = static_cast<uint8_t>(data >> 8), at[1] = static_cast<uint8_t>(data);
    }
};

}  // namespace rr_chips
