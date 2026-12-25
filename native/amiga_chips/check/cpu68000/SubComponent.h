// Stands in for vAmiga's header of the same name, so that Moira (MIT) is built here without vAmiga: the CPU's only neighbour is our machine.
#pragma once
#include <cstdint>
namespace vamiga {
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int8_t i8;
typedef int16_t i16;
typedef int32_t i32;
typedef int64_t i64;
typedef long isize;
typedef unsigned long usize;
struct Amiga;
class SubComponent {
protected:
    Amiga &amiga;
    explicit SubComponent(Amiga &ref) : amiga(ref) {}
};
} // namespace vamiga
