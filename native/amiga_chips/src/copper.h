// The Copper: three instructions (MOVE, WAIT, SKIP), two words each, read on every other colour clock. Original code (MIT).
#pragma once
#include "bus.h"
#include "chip_ram.h"

namespace rr_chips {

class Agnus;

class Copper {
public:
    // This clock can matter to it: every other one, and the end of the line.
    bool may_act(const Agnus &agnus) const;
    // The first clock of this line, after the present one, in which it can matter; at the most the line's end.
    int sleeps_until(const Agnus &agnus) const;
    uint32_t list[2]{};
    bool danger = false;
    // A MOVE decoded in this clock, for Agnus to carry out.
    bool moved = false;
    uint16_t moved_to = 0, moved_value = 0;

    // The address of a list has been written.
    void list_written(int number) {
        if (!active && which == number) counter = list[number];
    }
    // Two clocks after an odd one, in a line with an odd number of clocks, is an even one of the next.
    void line_ends(uint16_t clocks) { odd &= ~clocks & 1; }
    // Copper DMA comes on. `odd_clock`: see Agnus::like_vamiga.
    void dma_on(uint16_t odd_clock);
    void vertical_blank(bool dma);
    void jump(int number, bool by_copper);
    // One clock nobody before the Copper took. It uses the even ones; the line ends with $E1 in place of $E0.
    Bus slot(const Agnus &agnus, ChipRam ram);
    // A clock somebody else took. The word nobody uses does not wait for a free one, and neither does the comparator.
    void passed_over(const Agnus &agnus, uint16_t h);
    bool fits() const;          // fits.cpp

private:
    // What it does in the next clock it may use.
    enum class State : uint8_t {
        Stopped,        // no list started yet, or stopped by a forbidden register
        Restart,        // loses a clock after a jump by the CPU
        DummyAtTop,     // reads a word nobody uses, at the top of the frame
        DummyOfJump,    // the same after a jump of its own, and then loses a clock
        Lost,
        First,
        Second,
        Compare,        // loses a clock before the first comparison of a WAIT or a SKIP
        Compared,       // the first comparison
        Waiting,        // compares until the beam comes
        ForBlitter,     // the beam is there, the Blitter is not done
        NextLine,       // the Blitter was done in the line's last clocks: the next word waits for clock 0
    };

    uint16_t odd = 0;           // 1: it works in odd clocks
    // Which of the two lists it runs, and whether it has had DMA since the top of the frame. Until then a write to that list's address
    // goes through to the counter.
    int which = 0;
    bool active = false;
    bool skip = false;
    State state = State::Stopped;
    RR_HOLE(1);
    uint16_t words[2]{};
    uint32_t counter = 0;

    bool in_dummy() const { return state == State::DummyAtTop || state == State::DummyOfJump; }
    void after_dummy() { state = state == State::DummyOfJump ? State::Lost : State::First; }
    bool beam_reached(const Agnus &agnus) const;
    bool blitter_done(const Agnus &agnus) const;
    bool waits_for_blitter(const Agnus &agnus) const;
    State after_the_line(const Agnus &agnus) const { return beam_reached(agnus) ? State::First : State::Waiting; }
    bool reached(const Agnus &agnus) const { return beam_reached(agnus) && blitter_done(agnus); }
    Bus fetch(ChipRam ram);
    void decode();
};

static_assert(ALL_NAMED<Copper>);

}  // namespace rr_chips
