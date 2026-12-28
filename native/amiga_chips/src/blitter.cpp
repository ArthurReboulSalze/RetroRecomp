// The Blitter: see blitter.h (MIT).
#include "blitter.h"

#include <array>
#include <cstdlib>

namespace rr_chips {
namespace {

enum class BlitStep : uint8_t { A, B, C, D, Idle, Taken };

constexpr uint16_t USE_A = 0x0800, USE_B = 0x0400, USE_C = 0x0200, USE_D = 0x0100;
// BLTCON1.
constexpr uint16_t LINE_MODE = 0x0001, DESCENDING = 0x0002, FILL_CARRY = 0x0004, FILL_INCLUSIVE = 0x0008, FILL_EXCLUSIVE = 0x0010;
constexpr uint16_t FILL = FILL_INCLUSIVE | FILL_EXCLUSIVE;
// BLTCON1 in line mode.
constexpr uint16_t LINE_ONE_DOT = 0x0002, LINE_AUL = 0x0004, LINE_SUL = 0x0008, LINE_SUD = 0x0010, LINE_SIGN = 0x0040;

struct Sequence {
    uint8_t length;
    BlitStep steps[6];
    // A write to BLTCON0 in the middle of a blit can leave a step this sequence does not have.
    BlitStep at(unsigned step) const { return steps[step < length ? step : step % length]; }
};

using enum BlitStep;

// The slots of one word, by the channels in use (BLTCON0, bits 11 to 8). Fill adds a slot where D is used without C.
constexpr Sequence COPY[2][16] = {
    {{2, {Idle, Idle}}, {2, {Idle, D}}, {2, {Idle, C}}, {3, {Idle, C, D}}, {3, {Idle, B, Idle}}, {3, {Idle, B, D}}, {3, {Idle, B, C}},
     {4, {Idle, B, C, D}}, {2, {A, Idle}}, {2, {A, D}}, {2, {A, C}}, {3, {A, C, D}}, {3, {A, B, Idle}}, {3, {A, B, D}}, {3, {A, B, C}}, {4, {A, B, C, D}}},
    {{2, {Idle, Idle}}, {3, {Idle, D, Idle}}, {2, {Idle, C}}, {3, {Idle, C, D}}, {3, {Idle, B, Idle}}, {4, {Idle, B, D, Idle}}, {3, {Idle, B, C}},
     {4, {Idle, B, C, D}}, {2, {A, Idle}}, {3, {A, D, Idle}}, {2, {A, C}}, {3, {A, C, D}}, {3, {A, B, Idle}}, {4, {A, B, D, Idle}}, {3, {A, B, C}},
     {4, {A, B, C, D}}}};

// The slots of one dot of a line, by channels B and C (A and D follow C, whatever their bits say).
constexpr Sequence LINES[4] = {
    {4, {Idle, Idle, Idle, Idle}}, {4, {Idle, C, Idle, D}}, {6, {Idle, B, Idle, Idle, Taken, Idle}}, {6, {Idle, B, C, Idle, Taken, D}}};

// Any of the 256 functions of three inputs: bit n of the minterm answers for A, B, C = the bits of n. Each is an exclusive or of products
// of its inputs; a mask per product says whether it is in there.
struct Products {
    uint16_t of[8];
};
constexpr std::array<Products, 256> make_functions() {
    std::array<Products, 256> all{};
    for (int minterm = 0; minterm < 256; minterm++) {
        unsigned in = static_cast<unsigned>(minterm);
        in ^= in << 1 & 0xaa, in ^= in << 2 & 0xcc, in ^= in << 4 & 0xf0;
        for (int n = 0; n < 8; n++) all[minterm].of[n] = in >> n & 1 ? 0xffff : 0;
    }
    return all;
}
constexpr std::array<Products, 256> FUNCTIONS = make_functions();
uint16_t logic(unsigned a, unsigned b, unsigned c, uint8_t minterm) {
    const uint16_t(&in)[8] = FUNCTIONS[minterm].of;
    const unsigned with_a = ((in[7] & c) ^ in[6]) & b, without = ((in[3] & c) ^ in[2]) & b;
    return static_cast<uint16_t>(((with_a ^ (in[5] & c) ^ in[4]) & a) ^ without ^ (in[1] & c) ^ in[0]);
}

// Area fill, from bit 0 up: every set bit turns the fill on or off. Exclusive fill leaves out the bit that ends it.
uint16_t fill(uint16_t data, bool &carry, bool inclusive) {
    // Each bit of `after`: whether the fill is on above it, which is the parity of the bits up to there.
    unsigned after = data;
    after ^= after << 1, after ^= after << 2, after ^= after << 4, after ^= after << 8;
    if (carry) after = ~after;
    carry = after >> 15 & 1;
    return static_cast<uint16_t>(inclusive ? after | data : after);
}

// The barrel shifter: `old` is the word before `recent` in the direction of the blit.
uint16_t shifted(uint16_t recent, uint16_t old, unsigned shift, bool descending) {
    return static_cast<uint16_t>(descending ? (uint32_t{recent} << 16 | old) >> (16 - shift) : (uint32_t{old} << 16 | recent) >> shift);
}

uint16_t size_of(uint16_t value, uint16_t most) {
    const uint16_t size = value & (most - 1);
    return size ? size : most;
}

}  // namespace

void Blitter::write_b_data(uint16_t value) {
    registers.data[1] = value;
    b_old = b_new, b_new = value;
    b_hold = shifted(b_new, b_old, registers.con1 >> 12, registers.con1 & DESCENDING);
}

void Blitter::write_register(uint16_t reg, uint16_t value) {
    area_known = 0;
    // Pointers and modulos stand in the order C, B, A, D.
    static constexpr int ORDER[4] = {2, 1, 0, 3};
    RrBlitRegisters &r = registers;
    switch (reg) {
    case 0x040: r.con0 = value; break;
    case 0x042: r.con1 = value; break;
    case 0x044: r.first_mask = value; break;
    case 0x046: r.last_mask = value; break;
    case 0x048: case 0x04a: case 0x04c: case 0x04e: case 0x050: case 0x052: case 0x054: case 0x056: {
        uint32_t &pointer = r.pointer[ORDER[(reg - 0x048) >> 2]];
        pointer = (reg & 2 ? (pointer & 0xffff0000) | value : (pointer & 0xffff) | uint32_t{value} << 16) & POINTER_MASK;
        break;
    }
    case 0x058: r.width = size_of(value & 0x3f, 64), r.height = size_of(value >> 6, 1024); break;
    case 0x05a: r.con0 = (r.con0 & 0xff00) | (value & 0x00ff); break;
    case 0x05c: r.height = size_of(value & 0x7fff, 0x8000); break;
    case 0x05e: r.width = size_of(value & 0x07ff, 0x0800); break;
    case 0x060: case 0x062: case 0x064: case 0x066: r.modulo[ORDER[(reg - 0x060) >> 1]] = static_cast<int16_t>(value & 0xfffe); break;
    case 0x070: r.data[2] = value; break;
    case 0x072: write_b_data(value); break;
    case 0x074: r.data[0] = value; break;
    default: break;
    }
}

void Blitter::start() {
    area_known = 0, debt = 0;
    is_running = is_busy = true;
    is_zero = zero_shown = true;
    step = lead = tail = 0;
    x = y = 0;
    a_new = registers.data[0];
    a_old = b_new = b_old = 0;
    c_hold = registers.data[2];
    d_full = false;
    carry = registers.con1 & FILL_CARRY;
    negative = registers.con1 & LINE_SIGN;
    dot_done = false;
}

void Blitter::find_area(size_t size) {
    area_known = size, alone = true, areas++;
    const Sequence &sequence = COPY[(registers.con1 & FILL) != 0][registers.con0 >> 8 & 15];
    word_steps = sequence.length, bus_steps = 0;
    for (int n = 0; n < sequence.length; n++) bus_steps |= static_cast<uint8_t>((sequence.steps[n] <= D) << n);
    for (int n = 0; n < 4; n++) {
        area[n] = {0, 0};
        if (!uses(static_cast<uint16_t>(USE_A >> n))) continue;
        // One line more than there is, on both sides.
        const int64_t line = 2 * registers.width + registers.modulo[n], room = 2 * registers.width + std::abs(int{registers.modulo[n]}) + 2;
        const int64_t way = (registers.con1 & DESCENDING ? -line : line) * (registers.height - y), first = registers.pointer[n];
        const int64_t from = std::min(first, first + way) - room, to = std::max(first, first + way) + room;
        if (from < 0 || to > static_cast<int64_t>(size)) alone = false;
        area[n] = {static_cast<uint32_t>(from), static_cast<uint32_t>(to)};
    }
}

void Blitter::pay(ChipRam ram) {
    // Whole words at once, but the last slots one by one: the flag that shows is a slot late.
    while (debt && step) debt--, zero_shown = is_zero, copy_slot(ram);
    if (debt > word_steps) {
        const uint32_t count = (debt - 1) / word_steps;
        pay_words(ram, count), debt -= count * word_steps;
    }
    while (debt) debt--, zero_shown = is_zero, copy_slot(ram);
}

// So many words of a copy, as `copy_slot` does them.
void Blitter::pay_words(ChipRam ram, uint32_t count) {
    const uint16_t con0 = registers.con0, con1 = registers.con1;
    const bool with[4] = {(con0 & USE_A) != 0, (con0 & USE_B) != 0, (con0 & USE_C) != 0, (con0 & USE_D) != 0}, down = con1 & DESCENDING;
    const auto step_of = [&](int channel, bool line_end) {
        const int by = 2 + (line_end ? registers.modulo[channel] : 0);
        return static_cast<uint32_t>(down ? -by : by);
    };
    for (; count; count--) {
        const bool last_word = x + 1 >= registers.width;
        if (with[0]) {
            on_bus = a_new = registers.data[0] = ram.read(registers.pointer[0]);
            registers.pointer[0] = (registers.pointer[0] + step_of(0, last_word)) & POINTER_MASK;
        }
        if (with[1]) {
            on_bus = registers.data[1] = ram.read(registers.pointer[1]);
            b_old = b_new, b_new = on_bus;
            b_hold = shifted(b_new, b_old, con1 >> 12, down);
            registers.pointer[1] = (registers.pointer[1] + step_of(1, last_word)) & POINTER_MASK;
        }
        if (with[2]) {
            on_bus = c_hold = registers.data[2] = ram.read(registers.pointer[2]);
            registers.pointer[2] = (registers.pointer[2] + step_of(2, last_word)) & POINTER_MASK;
        }
        if (with[3] && d_full) {
            ram.write(registers.pointer[3], on_bus = d_hold);
            registers.pointer[3] = (registers.pointer[3] + step_of(3, x == 0)) & POINTER_MASK;
        }
        if (con0 & 0x0f00) combine();
        if (!last_word) {
            x++;
        } else {
            x = 0, y++;
            if (with[3]) carry = con1 & FILL_CARRY;
        }
    }
}

Slot Blitter::slot(ChipRam ram, bool granted) {
    if (debt) pay(ram);
    if (!is_running) return rest(), Slot{RR_BLIT_IDLE, 0, 0};
    // Once the last word is through, only its write needs the bus.
    if (!granted && !passes_without_bus()) return {RR_BLIT_WAITING, 0, 0};
    zero_shown = is_zero;
    if (lead > 0) {
        lead--;
        return {RR_BLIT_IDLE, 0, 0};
    }
    if (tail > 0) return tail_slot(ram);
    return registers.con1 & LINE_MODE ? line_slot(ram) : copy_slot(ram);
}

bool Blitter::last_write() const { return uses(USE_D) && !(registers.con1 & LINE_MODE); }

bool Blitter::passes_without_bus() const {
    // Alice's waits for the bus before a last write.
    if (tail == 2) return !(alice && last_write());
    // Without a write, only a line with B on still waits.
    return tail == 1 && !last_write() && !((registers.con1 & LINE_MODE) && uses(USE_B));
}

Slot Blitter::fetch(ChipRam ram, int channel) {
    const uint32_t address = registers.pointer[channel];
    const uint16_t data = ram.read(address);
    registers.data[channel] = on_bus = data;
    return {RR_BLIT_READ, address, data};
}

// A pointer after a word: the next one, and the modulo at the end of a line.
void Blitter::advance(int channel, bool line_end) {
    const int by = 2 + (line_end ? registers.modulo[channel] : 0);
    uint32_t &pointer = registers.pointer[channel];
    pointer = (pointer + static_cast<uint32_t>(registers.con1 & DESCENDING ? -by : by)) & POINTER_MASK;
}

Slot Blitter::copy_slot(ChipRam ram) {
    const uint16_t con0 = registers.con0, con1 = registers.con1;
    const Sequence &sequence = COPY[(con1 & FILL) != 0][con0 >> 8 & 15];
    const bool last_word = x + 1 >= registers.width;
    Slot done{RR_BLIT_IDLE, 0, 0};
    switch (sequence.at(step)) {
    case A:
        done = fetch(ram, 0), a_new = done.data;
        advance(0, last_word);
        break;
    case B:
        done = fetch(ram, 1);
        b_old = b_new, b_new = done.data;
        b_hold = shifted(b_new, b_old, con1 >> 12, con1 & DESCENDING);
        advance(1, last_word);
        break;
    case C:
        done = fetch(ram, 2), c_hold = done.data;
        advance(2, last_word);
        break;
    case D:
        // D writes the word before this one: the first word has none.
        if (d_full) done = store(ram);
        break;
    case Idle: case Taken: break;
    }
    if (++step < sequence.length) return done;
    step = 0;
    if (con0 & 0x0f00) combine();
    if (!last_word) {
        x++;
        return done;
    }
    x = 0, y++;
    // Observed on vAmiga, not documented: without D the carry runs on from line to line (only the zero flag shows it).
    if (uses(USE_D)) carry = con1 & FILL_CARRY;
    if (y >= registers.height) is_busy = false, tail = 2;
    return done;
}

// The word of this position through the masks, the shifter, the logic function and the fill.
void Blitter::combine() {
    const uint16_t con0 = registers.con0, con1 = registers.con1;
    uint16_t a = a_new;
    if (x == 0) a &= registers.first_mask;
    if (x + 1 >= registers.width) a &= registers.last_mask;
    const uint16_t a_hold = shifted(a, a_old, con0 >> 12, con1 & DESCENDING);
    a_old = a;
    uint16_t d = logic(a_hold, b_hold, c_hold, static_cast<uint8_t>(con0));
    if (con1 & FILL) d = fill(d, carry, !(con1 & FILL_EXCLUSIVE));
    // The zero flag looks at the word after the fill, whether D writes it or not.
    if (d) is_zero = false;
    d_hold = d, d_full = true;
}

Slot Blitter::store(ChipRam ram) {
    const uint32_t address = registers.pointer[3];
    ram.write(address, on_bus = d_hold);
    // The word written is the one before this position: the last of its line when this one is the first of the next.
    advance(3, x == 0);
    return {RR_BLIT_WRITE, address, d_hold};
}

Slot Blitter::tail_slot(ChipRam ram) {
    if (--tail > 0) return {RR_BLIT_IDLE, 0, 0};
    is_running = false;
    after = alice && last_write();
    return last_write() ? store(ram) : Slot{RR_BLIT_IDLE, 0, 0};
}

Slot Blitter::line_slot(ChipRam ram) {
    const int channels = registers.con0 >> 9 & 3;
    const Sequence &sequence = LINES[channels];
    Slot done{RR_BLIT_IDLE, 0, 0};
    switch (sequence.at(step)) {
    case B:
        done = fetch(ram, 1), b_new = done.data;
        registers.pointer[1] = (done.address + static_cast<uint32_t>(int32_t{registers.modulo[1]})) & POINTER_MASK;
        break;
    case C:
        done = fetch(ram, 2), c_hold = done.data;
        dot();
        break;
    case D:
        // One dot per row (BLTCON1's SING): the other dots of the row take their slot and write nothing.
        if ((registers.con1 & LINE_ONE_DOT) && dot_done) {
            done.kind = RR_BLIT_TAKEN;
        } else {
            done = {RR_BLIT_WRITE, registers.pointer[3], d_hold};
            ram.write(done.address, d_hold);
        }
        dot_done = true;
        break;
    case Taken: done.kind = RR_BLIT_TAKEN; break;
    case A: case Idle: break;
    }
    if (++step < sequence.length) return done;
    step = 0;
    if (!(channels & 1)) dot(), dot_done = true;    // a sequence without D
    next_dot();
    if (++y >= registers.height) is_busy = false, tail = 2;
    return done;
}

// The word that holds this dot: A is the dot, B the texture (one bit of it for the whole word), C what was there.
void Blitter::dot() {
    const uint16_t con0 = registers.con0, texture = registers.data[1];
    const unsigned turn = registers.con1 >> 12;
    const uint16_t a = shifted(a_new & registers.first_mask, 0, con0 >> 12, false);
    b_hold = static_cast<uint16_t>(texture >> turn | texture << (16 - turn));
    d_hold = logic(a, b_hold & 1 ? 0xffff : 0, c_hold, static_cast<uint8_t>(con0));
    if (d_hold) is_zero = false;
}

// Bresenham's step: the error term lives in A's pointer, the octant in BLTCON1.
void Blitter::next_dot() {
    const uint16_t con1 = registers.con1;
    const bool major_down = !(con1 & LINE_AUL), minor_down = !(con1 & LINE_SUL);
    if (con1 & LINE_SUD) {
        horizontal(major_down);
        if (!negative) vertical(minor_down);
    } else {
        vertical(major_down);
        if (!negative) horizontal(minor_down);
    }
    if (uses(USE_A)) registers.pointer[0] = (registers.pointer[0] + static_cast<uint32_t>(int32_t{registers.modulo[negative ? 1 : 0]})) & POINTER_MASK;
    negative = registers.pointer[0] & 0x8000;
    registers.con1 = static_cast<uint16_t>(con1 - 0x1000);
    // From the second dot on, D writes where C reads.
    registers.pointer[3] = registers.pointer[2];
}

void Blitter::horizontal(bool right) {
    const int shift = registers.con0 >> 12;
    uint32_t &pointer = registers.pointer[2];
    if (right && shift == 15) pointer = (pointer + 2) & POINTER_MASK;
    if (!right && shift == 0) pointer = (pointer - 2) & POINTER_MASK;
    registers.con0 = static_cast<uint16_t>(registers.con0 + (right ? 0x1000 : -0x1000));
}

void Blitter::vertical(bool down) {
    const int32_t modulo = registers.modulo[2];
    registers.pointer[2] = (registers.pointer[2] + static_cast<uint32_t>(down ? modulo : -modulo)) & POINTER_MASK;
    dot_done = false;
}

}  // namespace rr_chips
