// Stands in for RR's header of the same name (MIT): our Blitter is one, native for every shape, so a game's routines by shape are empty and never called.
#pragma once
namespace vamiga {
struct Blitter {
    template <int CON0, int CON1> void rrRun() {}
};
} // namespace vamiga
