// One colour clock of the chips' bus (MIT).
#pragma once
#include <cstdint>
#include <type_traits>

// Everything a colour clock calls becomes one function, but for what it does once a line: it is run 3.5 million times a second.
// What many such functions call stays apart too: a copy in each of them, and the processor's cache no longer holds the code a line needs.
#if defined(__GNUC__)
#define RR_FLATTEN __attribute__((flatten))
#define RR_APART __attribute__((noinline))
#else
#define RR_FLATTEN
#define RR_APART
#endif
// Where fewer copies pay on the Amiga 500 only, whose games then fit that cache. A game built for the Amiga 1200 takes longer with the calls (Super Stardust
// 4 to 5 %, 29 December 2026): there each caller keeps its own copy.
#if defined(RR_CHIPS_MODEL) && RR_CHIPS_MODEL == 1200
#define RR_APART_500
#define RR_WHOLE_1200 RR_FLATTEN
#else
#define RR_APART_500 RR_APART
#define RR_WHOLE_1200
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

// A snapshot is the machine's bytes, and two PCs compare theirs, whatever compiler made their games. What a compiler leaves between two fields for their
// alignment holds whatever was there before, so the machine has no such byte: RR_HOLE is one line for each place, 0 for ever, and every chip is asked for it.
// (__builtin_clear_padding would do it in one word: clang 22 does not have it, and GCC 13.3's puts fields of Agnus at 0.)
template <class T> constexpr bool ALL_NAMED = std::has_unique_object_representations_v<T>;
#define RR_HOLE_AT(line) hole_##line
#define RR_HOLE_NAME(line) RR_HOLE_AT(line)
#define RR_HOLE(bytes) [[maybe_unused]] uint8_t RR_HOLE_NAME(__LINE__)[bytes]{}
// The same question for a class with a `double` in it, of which ALL_NAMED is never true: the compiler's own warning, as an error. It looks only at what is
// declared between the two marks: a structure with a `double` that becomes a part of the machine is declared between them too, or nobody asks it.
#ifdef __GNUC__
#define RR_ALL_NAMED_FROM_HERE _Pragma("GCC diagnostic push") _Pragma("GCC diagnostic error \"-Wpadded\"")
#define RR_ALL_NAMED_TO_HERE _Pragma("GCC diagnostic pop")
#else
#define RR_ALL_NAMED_FROM_HERE
#define RR_ALL_NAMED_TO_HERE
#endif

struct Bus {
    uint32_t address = 0;
    uint16_t data = 0;
    uint16_t reg = NO_REGISTER;     // the custom register the word goes to (what the other chips listen to)
    uint8_t owner = OWNER_FREE;
    // Alice's wide fetches: how many words came in all, and `data` with those after it, the first one on top.
    uint8_t words = 1;
    uint8_t unused[6]{};
    uint64_t all = 0;
};
static_assert(ALL_NAMED<Bus>);

// A word on the register bus, for the chips that listen: at clock `h` of the line, before that clock is drawn; from the chips' own bus, or by the CPU.
struct Word {
    uint16_t h, reg, value;
    bool by_bus;
    bool fetched = false;           // Agnus or Alice fetched it; neither the CPU nor the Copper wrote it
    uint64_t all = 0;               // a fetch's: as in Bus
};
static_assert(ALL_NAMED<Word>);

}  // namespace rr_chips
