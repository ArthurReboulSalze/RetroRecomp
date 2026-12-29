// The Copper: see copper.h (MIT).
#include "copper.h"

#include "agnus.h"

#include <algorithm>

namespace rr_chips {

void Copper::dma_on(uint16_t odd_clock) {
    active = true;
    // A jump made without DMA waits for an even clock even there.
    odd = state == State::Restart ? 0 : odd_clock;
}

void Copper::vertical_blank(bool dma) {
    odd = 0, which = 0, active = dma, counter = list[0], skip = false;
    state = dma ? State::DummyAtTop : State::First;
}

void Copper::jump(int number, bool by_copper) {
    odd = 0, which = number, counter = list[number], skip = false;
    state = by_copper ? State::DummyOfJump : State::Restart;
}

// Has the beam reached the position of a WAIT or SKIP? The comparator looks two clocks ahead
// (observed on vAmiga, at the end of a line: 0 of the next line for a SKIP, of the same line for a WAIT, and in a long line one use earlier); it has no vertical bit 8.
bool Copper::beam_reached(const Agnus &agnus) const {
    const unsigned mask = (words[1] & 0x7ffe) | 0x8000;
    const bool skips = words[1] & 1;
    const unsigned clocks = agnus.clocks(), at = agnus.h;
    const bool even = !(clocks & 1);
    unsigned v = agnus.v, h = at + (skips ? 4 : 2);
    // The last clock the Copper uses in this line, and the one before.
    if (at == clocks - 2) {
        if (skips)
            v++, h = 2;
        else
            h = even && state == State::Waiting ? 2 : 0;
    } else if (at == (clocks & ~1u) - 4 && (skips || even)) {
        h = 0;
    }
    const unsigned beam = (v & 0xff) << 8 | (h & 0xfe);
    return (beam & mask) >= (words[0] & 0xfffe & mask);
}

int Copper::sleeps_until(const Agnus &agnus) const {
    const int soon = agnus.h + 1, never = agnus.clocks();
    switch (state) {
    case State::Stopped: return never;
    case State::First: case State::Second: case State::Restart: case State::Lost: case State::Compare: return agnus.copper_dma() ? soon : never;
    case State::Waiting: {
        const unsigned mask = (words[1] & 0x7ffe) | 0x8000, line = agnus.v & 0xff;
        const unsigned here = line << 8 & mask, wanted = words[0] & 0xfffe & mask;
        if (here >> 8 != wanted >> 8) return here > wanted ? soon : never;
        // The comparator looks two clocks ahead. With bits of the position left out it can find it anywhere.
        return (mask & 0xfe) == 0xfe ? std::max(soon, static_cast<int>(wanted & 0xfe) - 2) : soon;
    }
    default: return soon;
    }
}

bool Copper::blitter_done(const Agnus &agnus) const { return (words[1] & 0x8000) || !agnus.blitter_works(); }

// A WAIT whose beam has come and whose Blitter has not.
bool Copper::waits_for_blitter(const Agnus &agnus) const { return !(words[1] & 1) && beam_reached(agnus) && !blitter_done(agnus); }

void Copper::passed_over(const Agnus &agnus, uint16_t h) {
    const uint16_t blocked = agnus.copper_blocked(), last = agnus.copper_last();
    // The line's last clock after a Blitter done at $E0. The comparator, back at 0, may find the beam before its place again.
    if (h == last && state == State::NextLine) state = after_the_line(agnus);
    if ((h & 1) != odd || h > blocked) return;
    // vAmiga's Copper in odd clocks (Agnus::like_vamiga) goes over to the even ones at the first it finds taken.
    if (odd && h < blocked && state != State::Waiting && agnus.copper_dma()) {
        odd = 0;
        return;
    }
    if (in_dummy())
        after_dummy();
    else if (state == State::Waiting && h < blocked && reached(agnus))
        state = State::Compared;
    else if (state == State::Compared && waits_for_blitter(agnus))
        state = State::ForBlitter;
}

Bus Copper::slot(const Agnus &agnus, ChipRam ram) {
    const uint16_t h = agnus.h;
    if (state == State::Stopped) return {};
    const uint16_t blocked = agnus.copper_blocked(), last = agnus.copper_last();
    if (((h & 1) != odd && h != last) || h > last) return {};
    // Without DMA only the word nobody uses and the end of a wait go on.
    const bool dma = agnus.copper_dma();
    if (!dma && !in_dummy() && state != State::ForBlitter) {
        passed_over(agnus, h);
        return {};
    }
    if (h >= blocked && !in_dummy()) {
        if (state == State::Waiting) return {};
        if (state == State::ForBlitter) {
            if (h != blocked) return {};
        } else if (state == State::Restart && h == last) {
            return {};
        } else if (h == blocked && dma) {
            Bus bus;
            bus.owner = OWNER_BLOCKED;
            return bus;
        }
    }
    switch (state) {
    case State::Stopped: break;
    case State::Restart: case State::Lost: state = State::First; break;
    case State::NextLine: state = after_the_line(agnus); break;
    case State::DummyAtTop: case State::DummyOfJump: {
        after_dummy();
        Bus bus;
        bus.owner = OWNER_COPPER, bus.address = NO_ADDRESS;
        return bus;
    }
    case State::First: {
        const Bus bus = fetch(ram);
        words[0] = bus.data;
        state = State::Second;
        return bus;
    }
    case State::Second: {
        const Bus bus = fetch(ram);
        words[1] = bus.data;
        decode();
        return bus;
    }
    case State::Compare:
        if ((words[1] & 0x8001) || !agnus.blitter.busy())
            state = State::Compared;
        else
            state = beam_reached(agnus) ? State::ForBlitter : State::Waiting;
        break;
    case State::ForBlitter:
        if (!beam_reached(agnus))
            state = State::Waiting;     // the beam's low eight bits of line went round meanwhile
        else if (blitter_done(agnus))
            state = h == blocked ? State::NextLine : State::First;      // a Blitter done at $E0 gives the next word at 0, not in the line's last clock
        break;
    case State::Compared: case State::Waiting: {
        const bool there = reached(agnus);
        if (words[1] & 1)
            skip = there, state = State::First;
        else if (there)
            state = State::First;
        else
            state = beam_reached(agnus) ? State::ForBlitter : State::Waiting;
        break;
    }
    }
    return {};
}

Bus Copper::fetch(ChipRam ram) {
    Bus bus;
    bus.owner = OWNER_COPPER, bus.address = counter, bus.data = ram.read(counter);
    counter = (counter + 2) & POINTER_MASK;
    return bus;
}

void Copper::decode() {
    const bool skipped = skip;
    skip = false;
    state = State::First;
    if (words[0] & 1) {
        state = State::Compare;
        return;
    }
    const uint16_t reg = words[0] & 0x1fe;
    // Registers below $80 stop the Copper unless its danger bit is set, which on the ECS opens them all.
    if (reg < 0x80 && !danger)
        state = State::Stopped;
    else if (!skipped)
        moved = true, moved_to = reg, moved_value = words[1];
}

}  // namespace rr_chips
