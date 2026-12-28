// Paula: see paula.h (MIT).
#include "paula.h"

#include <algorithm>
#include <bit>
#include <iterator>

namespace rr_chips {
namespace {

// The lines a start of the paddles' counters empties their capacitors for.
constexpr uint8_t POT_DISCHARGE = 8;
// INTENA's master switch, the first of the four sound interrupts, the CIAs' interrupts (PORTS and EXTER).
constexpr uint16_t TBE = 0x0001;       // the serial port has room for a word
constexpr uint16_t INTEN = 0x4000, AUD0 = 0x0080, CIA_LINES = 0x2008;
constexpr uint16_t DMA_MASTER = 0x0200;

uint16_t set_or_clear(uint16_t old, uint16_t value) { return value & 0x8000 ? old | (value & 0x7fff) : old & ~value; }

// AUDxPER in colour clocks: 0 counts the longest.
uint64_t clocks_of(uint16_t period) { return period ? period : 0x10000; }

// AUDxVOL: bit 6 alone is the loudest.
uint16_t volume_of(uint16_t value) { return value & 0x40 ? uint16_t{64} : value & 0x3f; }

}  // namespace

Requests Paula::work(uint16_t h, uint16_t reg, uint16_t value, uint16_t raised) {
    now++;
    Requests out;
    if (h == 0) {
        for (int n = 0; n < 4; n++) out.words |= channel[n].wants << n, channel[n].wants = false;
        count_pots();
    }
    if (waiting > 0) apply_pending();
    intreq |= raised;
    held = raised & CIA_LINES;
    // The diagram looks at INTREQ as it was: a sound interrupt of the clock before is not there yet.
    const uint16_t now_there = coming;
    coming = 0;
    if (reg != NO_REGISTER) write_as(reg, value, true, out);
    if (serial_over && now >= serial_over) serial_over = 0, send();
    if (now == soonest) {
        soonest = UINT64_MAX;
        for (int n = 0; n < 4; n++) {
            if (channel[n].ends == now) byte_over(n);
            if (channel[n].ends > now) soonest = std::min(soonest, channel[n].ends);
        }
    }
    intreq |= now_there;
    const uint32_t asked = uint32_t{intreq} << 16 | intena;
    if (asked != level_of) level_of = asked, level_now = static_cast<uint8_t>(level());
    levels = levels << 4 | level_now;
    return out;
}

Requests Paula::write(uint16_t reg, uint16_t value) {
    Requests out;
    write_as(reg, value, false, out);
    return out;
}

void Paula::write_as(uint16_t reg, uint16_t value, bool by_bus, Requests &out) {
    if (reg >= 0x0a0 && reg <= 0x0df) {
        const int n = (reg - 0x0a0) >> 4;
        switch (reg & 0xe) {
        case 0x4: channel[n].length = value; break;
        case 0x6: channel[n].period = value; break;
        case 0x8: channel[n].volume = volume_of(value); break;
        case 0xa: word(n, value, by_bus, out); break;
        default: break;
        }
        return;
    }
    switch (reg) {
    case 0x030: serial_next = value | 0x8000, send(); break;
    case 0x032: serial_period = value & 0x7fff; break;
    case 0x034:
        potgo = value;
        if (value & 1) {
            pots_begin = POT_DISCHARGE, pots_stopped = 0;
            std::fill(std::begin(pot), std::end(pot), uint8_t{0});
        }
        for (int n = 0; n < 4; n++)
            if ((value >> (8 + 2 * n) & 3) == 3) pots_stopped |= 1 << n;
        break;
    case 0x096: later(2, reg, value); break;
    case 0x09a: case 0x09c:
        if (prompt ? reg == 0x09a : by_bus)
            later(1, reg, value);
        else
            apply(reg, value);
        break;
    case 0x09e: apply(reg, value); break;
    default: break;
    }
}

// The word that waits goes on its way if none is: a start bit, then its bits up to the last 1. There is room for another at once.
void Paula::send() {
    if (serial_over || !(serial_next & 0x8000)) return;
    const int bits = 1 + std::bit_width(static_cast<unsigned>(serial_next & 0x7fff));
    serial_over = now + static_cast<uint64_t>(bits) * (serial_period + 1u);
    serial_next = 0;
    intreq |= TBE;
}

// A start empties the capacitors for some lines, and from there on each counter counts lines until its pin is up. An output driven high
// brings it up at once. With a stick or a mouse on it, whose pins are buttons, a counter never stops by itself.
void Paula::count_pots() {
    if (pots_begin) pots_stopped = 0;
    const bool begins = pots_begin && !--pots_begin;
    for (int n = 0; n < 4; n++) {
        if ((potgo >> (8 + 2 * n) & 3) == 3) pots_stopped |= 1 << n;
        if (begins)
            pot[n] = 0;
        else if (!(pots_stopped >> n & 1))
            pot[n]++;
    }
}

void Paula::later(uint64_t clocks, uint16_t reg, uint16_t value) {
    if (waiting == static_cast<int>(std::size(pending))) {
        const Pending first = pending[0];
        std::copy(pending + 1, std::end(pending), pending);
        waiting--;
        apply(first.reg, first.value);
    }
    pending[waiting++] = {now + clocks, reg, value};
}

void Paula::apply_pending() {
    int kept = 0;
    for (int n = 0; n < waiting; n++) {
        const Pending change = pending[n];
        if (change.at <= now)
            apply(change.reg, change.value);
        else
            pending[kept++] = change;
    }
    waiting = kept;
}

void Paula::apply(uint16_t reg, uint16_t value) {
    switch (reg) {
    case 0x096: dmacon = set_or_clear(dmacon, value), switch_channels(); break;
    case 0x09a: intena = set_or_clear(intena, value); break;
    // A CIA whose line is still down asks again at once.
    case 0x09c: intreq = set_or_clear(intreq, value) | held; break;
    case 0x09e: adkcon = set_or_clear(adkcon, value); break;
    default: break;
    }
}

uint16_t Paula::read(uint16_t reg) const {
    switch (reg) {
    case 0x010: return adkcon;
    case 0x012: return static_cast<uint16_t>(pot[1] << 8 | pot[0]);
    case 0x014: return static_cast<uint16_t>(pot[3] << 8 | pot[2]);
    case 0x016: {
        // A line that is not driven is pulled up, as a mouse or a stick in the port has it in vAmiga, a start of the paddles' counters or not;
        // a button held pulls it down, driven or not.
        const int driven = like_vamiga ? 0 : (potgo & 0xaa00) >> 1;
        return static_cast<uint16_t>(((potgo & driven) | (0x5500 & ~driven)) & ~buttons);
    }
    case 0x01c: return intena;
    case 0x01e: return intreq;
    default: return 0;
    }
}

int Paula::level() const {
    static constexpr uint8_t LEVELS[14] = {1, 1, 1, 2, 3, 3, 3, 4, 4, 4, 4, 5, 5, 6};
    const uint16_t asked = intreq & intena & 0x3fff;
    if (!(intena & INTEN) || !asked) return 0;
    return LEVELS[std::bit_width(asked) - 1];
}

// ---- the state diagram. `shapes_volume`, `shapes_period`: a channel works on the next one's volume or period instead of being heard.
// `asks_with_high`: both halves of a word ask for the next one when it shapes the period; else only the high half does.

void Paula::interrupt(int n, bool late) { (late ? coming : intreq) |= AUD0 << n; }

// DMACON changed.
void Paula::switch_channels() {
    const uint16_t before = on;
    on = dmacon & DMA_MASTER ? dmacon & 15 : 0;
    for (int n = 0; n < 4; n++) {
        if (!((on ^ before) >> n & 1)) continue;
        Channel &c = channel[n];
        if (!is_on(n)) {
            if (c.state == State::FirstWord || c.state == State::SecondWord) c.state = State::Idle;
        } else if (c.state == State::Idle) {
            c.words_left = c.length;
            c.wants = true;
            c.state = State::FirstWord;
        }
    }
}

// AUDxDAT is written, by DMA or by the CPU.
void Paula::word(int n, uint16_t value, bool by_bus, Requests &out) {
    Channel &c = channel[n];
    c.data = value;
    switch (c.state) {
    case State::Idle:
        if (!is_on(n) && !(intreq & AUD0 << n)) start_word(n), interrupt(n, by_bus);
        break;
    case State::FirstWord:
        interrupt(n, by_bus);
        out.restarts |= 1 << n;
        if (c.words_left != 1) c.words_left--;
        c.wants = true;
        c.state = State::SecondWord;
        break;
    case State::SecondWord:
        start_word(n);
        c.wants |= asks_with_high(n);
        break;
    case State::High: case State::Low:
        if (is_on(n)) count_word(n, out);
        break;
    }
}

void Paula::count_word(int n, Requests &out) {
    Channel &c = channel[n];
    if (c.words_left != 1) {
        c.words_left--;
        return;
    }
    c.words_left = c.length;
    c.began_again = true;
    out.restarts |= 1 << n;
}

// The word in AUDxDAT begins: it goes to the converter, or to the next channel's volume, and its high byte is heard, at the volume of the moment.
void Paula::start_word(int n) {
    Channel &c = channel[n];
    if (!shapes_volume(n))
        c.playing = c.data;
    else if (n < 3)
        channel[n + 1].volume = volume_of(c.data);
    c.loudness = c.volume;
    c.ends = now + clocks_of(c.period);
    soonest = std::min(soonest, c.ends);
    c.state = State::High;
    c.byte = static_cast<int8_t>(c.playing >> 8);
}

// Half a word is through: the next word is asked for, and the interrupt comes when the sample began again.
void Paula::ask(int n) {
    Channel &c = channel[n];
    if (!is_on(n)) return interrupt(n, true);
    c.wants = true;
    if (c.began_again) interrupt(n, true);
    c.began_again = false;
}

void Paula::byte_over(int n) {
    Channel &c = channel[n];
    if (c.state == State::High) {
        const uint64_t next = now + clocks_of(c.period);
        if (shapes_period(n)) {
            if (n < 3) channel[n + 1].period = c.data;
            ask(n);
        }
        c.ends = next;
        c.state = State::Low;
        c.byte = static_cast<int8_t>(c.playing);
    } else if (c.state == State::Low) {
        if (!is_on(n) && (intreq & AUD0 << n)) {
            c.state = State::Idle;
            c.began_again = false;
            return;
        }
        start_word(n);
        if (asks_with_high(n)) ask(n);
    }
}

}  // namespace rr_chips
