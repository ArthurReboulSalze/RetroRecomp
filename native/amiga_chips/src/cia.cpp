// The CIAs: see cia.h (MIT).
#include "cia.h"

#include <utility>

namespace rr_chips {
namespace {

// Interrupt sources, the bits of ICR.
constexpr uint8_t TIMER_A = 0x01, TIMER_B = 0x02, ALARM = 0x04, SERIAL = 0x08;
// Control registers, bits both timers have.
constexpr uint8_t START = 0x01, SHOWN = 0x02, TOGGLE = 0x04, ONE_SHOT = 0x08, LOAD = 0x10;
// CRA: count the CNT line, serial port as an output. CRB: what it counts; the alarm is written, not the counter.
constexpr uint8_t A_COUNTS_CNT = 0x20, SERIAL_OUT = 0x40, B_COUNTS = 0x60, WRITE_ALARM = 0x80;

void one_less(uint8_t &count) {
    if (count) count--;
}
void set_low(uint16_t &word, uint8_t value) { word = (word & 0xff00) | value; }
void set_high(uint16_t &word, uint8_t value) { word = static_cast<uint16_t>((word & 0xff) | value << 8); }

}  // namespace

bool Cia::Timer::tick(bool counts_clock) {
    // Most ticks: it stands still, or counts and is not near its end.
    if (!load && !falls && single == (control & ONE_SHOT ? 3 : 0)) {
        const bool counting = counts_clock && (control & START);
        if (!counting && count == 0) return false;
        if (counting && count == 15 && counter > 1) {
            counter--;
            return false;
        }
    }
    if (count & 8) counter--;
    const bool out = counter == 0 && (count & 4);
    const bool fell = std::exchange(falls, false);
    if (out) {
        if ((single & 1) || (control & ONE_SHOT)) control &= ~START, count &= ~7;
        toggled = !toggled;
        falls = (control & (SHOWN | TOGGLE)) == SHOWN;
        pin = !pin;
        load |= 2;
    }
    pin = falls || (pin && !fell);
    if (load & 2) {
        counter = latch;
        count &= ~4;        // the clock after a load does not count
    }
    count = static_cast<uint8_t>((count << 1 & 15) | (counts_clock && (control & START)));
    load = load << 1 & 7;
    single = static_cast<uint8_t>((single << 1 & 3) | ((control & ONE_SHOT) != 0));
    return out;
}

void Cia::Timer::write_low(uint8_t value) {
    set_low(latch, value);
    if (load & 4) set_low(counter, value);      // a counter that has just been loaded still follows its latch
}

// The high byte loads a timer that stands still, and in single runs starts it (the 8520's own rule): true then.
bool Cia::Timer::write_high(uint8_t value, bool counts_clock) {
    set_high(latch, value);
    if (load & 4) set_high(counter, value);
    if (!(control & START) || ((control & ONE_SHOT) && counts_clock)) load |= 1;
    return control & ONE_SHOT;
}

void Cia::Timer::run(bool counts_clock) {
    toggled |= !(control & START);
    control |= START;
    count_two(counts_clock);
}

void Cia::Timer::write_control(uint8_t value, bool counts_clock) {
    toggled |= (value & START) && !(control & START);
    pin = (value & TOGGLE) && toggled;
    control = value & ~LOAD;
    count_two((value & START) && counts_clock);
    if (value & LOAD) load |= 1;
}

bool Cia::tick() {
    one_less(events.settles);
    // Nothing is on its way: only the timers can bring news.
    const bool quiet = !(coming[0] | coming[1] | serial_coming | sent | icr_read | waits);
    const uint8_t came = coming[0];
    // An alarm or a FLAG edge since the last tick.
    const uint8_t arrives = std::exchange(coming[1], uint8_t{0});
    pending |= arrives;
    coming[0] = arrives & mask;
    // The eighth bit of a byte: ICR three ticks later (four for one sent), then the byte and the line.
    if ((serial_coming & 4) || sent == 1) pending |= SERIAL, coming[0] = SERIAL & mask;
    one_less(sent);
    if ((serial_coming & 8) && !holds_serial_line()) serial = shift;
    serial_coming = serial_coming << 1 & 15;
    // An ICR read some ticks ago.
    if (icr_read & 2) {
        pending &= ~seen;
        seen = 0;
        marked = line || (came & (TIMER_A | TIMER_B));
    }
    const bool rises = icr_read & 1;
    if (rises) line = false;
    icr_read = icr_read << 1 & 3;
    const bool a_out = a.tick(!(a.control & A_COUNTS_CNT));
    if (a_out && (b.control & 0x40) && (b.control & START)) b.count |= 2;     // CNT, which mode 3 also asks for, is high
    send(a_out);
    const bool b_out = b.tick(!(b.control & B_COUNTS));
    // What came from outside is in ICR already; the line follows now.
    const uint8_t raised = static_cast<uint8_t>((a_out ? TIMER_A : 0) | (b_out ? TIMER_B : 0));
    if (quiet && !raised && told == line) return false;
    pending |= raised;
    seen &= ~raised;
    if (rises) {
        // The line is busy going up: a timer pulls it down again a tick later, and what came from outside is lost on it.
        coming[0] |= raised & mask;
        marked |= came != 0;
    } else if ((raised & mask) || came) {
        line = marked = true;
    }
    return !std::exchange(told, line) && line;
}

// The serial port as an output: timer A turns the clock line, sixteen times for a byte.
void Cia::send(bool turn) {
    if (turn && holds_serial_line()) {
        if (turns == 0 && waits == 1) turns = 16, waits = 0;
        if (turns > 0 && --turns == 1) sent = 4;
    }
    if (waits > 1) waits = 1;
}

uint8_t Cia::pins(int number) const {
    int pins = (port[number] & direction[number]) | (outside[number] & ~direction[number]);
    if (number == 1) {
        if (a.control & SHOWN) pins = (pins & ~0x40) | (a.pin ? 0x40 : 0);
        if (b.control & SHOWN) pins = (pins & ~0x80) | (b.pin ? 0x80 : 0);
    } else if (like_vamiga) {
        pins = (pins & ~0x40) | (outside[0] & 0x40);
    }
    // A joystick's button ties its pin to ground, whatever the program drives there.
    if (number == 0) pins &= outside[0] | 0x3f;
    return static_cast<uint8_t>(pins);
}

void Cia::count_event() {
    if (events.stopped) return;
    events.before = events.counter;
    events.settles = settling;
    // The upper half counts after the lower one: in between, the alarm can match a number that is not there.
    if ((events.counter & 0xfff) == 0xfff) {
        events.counter &= 0xfff000;
        check_alarm();
        events.counter += 0x1000 - 1;
    }
    events.counter = (events.counter + 1) & 0xffffff;
    check_alarm();
}

void Cia::serial_bit(bool bit) {
    if ((a.control & (START | A_COUNTS_CNT)) == (START | A_COUNTS_CNT)) a.count |= 2;
    if ((b.control & (START | B_COUNTS)) == (START | 0x20)) b.count |= 2;
    if (holds_serial_line()) return;
    shift = static_cast<uint8_t>(shift << 1 | bit);
    if (++bits == 8) bits = 0, serial_coming |= 1;
}

void Cia::check_alarm() {
    const bool matching = events.counter == events.alarm;
    if (matching && !events.matching) coming[1] |= ALARM;
    events.matching = matching;
}

uint8_t Cia::read(uint8_t reg) {
    reg &= 15;
    // The high byte holds the count for the reads that follow, unless the alarm is being set.
    if (reg == 10 && !(b.control & WRITE_ALARM) && !events.is_held) events.is_held = true, events.held = events.counter;
    uint8_t value = look(reg);
    if (reg == 8) events.is_held = false;
    if (reg == 13) {
        if (coming[0] & pending) value |= 0x80;
        icr_read |= 1;
        marked = value & 0x80;
        seen = pending;
    }
    return value;
}

uint8_t Cia::look(uint8_t reg) const {
    const uint32_t count = events.is_held ? events.held : events.settles > 0 ? events.before : events.counter;
    switch (reg & 15) {
    case 0: return pins(0);
    case 1: return pins(1);
    case 2: return direction[0];
    case 3: return direction[1];
    case 4: return static_cast<uint8_t>(a.counter);
    case 5: return static_cast<uint8_t>(a.counter >> 8);
    case 6: return static_cast<uint8_t>(b.counter);
    case 7: return static_cast<uint8_t>(b.counter >> 8);
    case 8: return static_cast<uint8_t>(count);
    case 9: return static_cast<uint8_t>(count >> 8);
    case 10: return static_cast<uint8_t>(count >> 16);
    case 12: return serial;
    case 13: return static_cast<uint8_t>(pending | marked << 7);
    case 14: return a.control;
    case 15: return b.control;
    default: return 0xff;
    }
}

void Cia::write(uint8_t reg, uint8_t value) {
    reg &= 15;
    switch (reg) {
    case 0: case 1: port[reg] = value; break;
    case 2: case 3: direction[reg - 2] = value; break;
    case 4: a.write_low(value); break;
    case 5: {
        const bool counts_clock = !(a.control & A_COUNTS_CNT);
        if (a.write_high(value, counts_clock)) a.run(counts_clock);
        break;
    }
    case 6: b.write_low(value); break;
    case 7: {
        const bool counts_clock = !(b.control & B_COUNTS);
        if (b.write_high(value, counts_clock)) b.run(counts_clock);
        break;
    }
    case 8: case 9: case 10: {
        const int at = (reg - 8) * 8;
        uint32_t &number = b.control & WRITE_ALARM ? events.alarm : events.counter;
        number = (number & ~(0xffu << at)) | uint32_t{value} << at;
        if (!(b.control & WRITE_ALARM) && reg != 9) events.stopped = reg == 10;
        check_alarm();
        break;
    }
    case 12:
        serial = value;
        if (holds_serial_line() && waits == 0) waits = 2;
        break;
    case 13:
        if (value & 0x80)
            mask |= value & 0x1f;
        else
            mask &= ~value;
        // A source that waited behind the mask pulls the line in the next tick.
        if (!(icr_read & 2)) coming[0] |= pending & ~seen & mask;
        break;
    case 14:
        if ((a.control ^ value) & SERIAL_OUT) {
            bits = waits = turns = 0;
            if (sent > 2) sent = 0;
        }
        a.write_control(value, !(value & A_COUNTS_CNT));
        break;
    case 15: b.write_control(value, !(value & B_COUNTS)); break;
    default: break;
    }
}

}  // namespace rr_chips
