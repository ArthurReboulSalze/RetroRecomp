// The machine: see amiga.h (MIT).
#include "amiga.h"

#include <algorithm>
#include <utility>

// Everything a colour clock calls becomes one function, but for what it does once a line: it is run 3.5 million times a second.
#if defined(__GNUC__)
#define RR_FLATTEN __attribute__((flatten))
#define RR_APART __attribute__((noinline))
#else
#define RR_FLATTEN
#define RR_APART
#endif

namespace rr_chips {
namespace {

constexpr uint32_t PICTURE_LINES = 313;
// The colour clock at which a row of the picture starts when a line of it is not PAL_CLOCKS long, and the clocks such a row has: those of
// the longest NTSC line.
constexpr uint32_t ROW_START = 0x12, ROW_CLOCKS = PAL_CLOCKS + 1;

constexpr uint32_t FAST_BASE = 0x200000, SLOW_BASE = 0xc00000;
// The event counters' pulses: CIA A's once a frame, CIA B's once a line.
constexpr uint16_t FRAME_PULSE_LINE = 5, FRAME_PULSE = 0x54, LINE_PULSE = 0x66;
// Where a caller's frame ends, on line 0: the last line's borders are drawn by then. It is where vAmiga ends one, so that frames compare.
constexpr uint16_t FRAME_END = 0x12;
// Where a line's display window is noted: in the middle of its picture, away from the changes a Copper makes between two lines.
constexpr uint16_t WINDOW_NOTED = 0x74;
// Colour clocks of an E clock.
constexpr uint8_t E_CLOCK = 5;

}  // namespace

Machine::Machine(uint16_t v, uint16_t h, uint8_t first_tick, uint32_t rate) : has_sound(rate != 0), tick(first_tick), sound(rate, true) {
    agnus.v = v, agnus.h = h;
}

void Machine::model(bool ecs, bool ntsc) {
    denise.ecs = ecs;
    if (ntsc) agnus.make_ntsc(), sound = sound.at_clock_rate(CLOCK_RATE_NTSC);
    clocks_drawn = ecs || ntsc ? ROW_CLOCKS : PAL_CLOCKS;
}

// The present colour clock is over: no write can count in it any more.
void Machine::remember(const RrMemory &memory) {
    if (std::exchange(remembered, true)) return;
    if (Denise::hears(bus.reg)) hear(memory, bus.reg, bus.data, true);
    if (undrawn++ == 0) undrawn_from = agnus.h, undrawn_line = agnus.v;
}

// A write for Denise in the present colour clock.
void Machine::hear(const RrMemory &memory, uint16_t reg, uint16_t value, bool by_bus) {
    if (heard == WRITES) draw(memory);
    writes[heard++] = {agnus.h, reg, value, by_bus};
}

// Denise draws the clocks that are over, and hears the CPU's writes in the present one.
RR_APART void Machine::draw(const RrMemory &memory) {
    uint16_t line[MOST_CLOCKS * FINE_PIXELS];
    int now = 0;
    if (undrawn) {
        const uint16_t end = undrawn_from + undrawn;
        while (now < heard && writes[now].h < end) now++;
        if (denise.ecs)
            denise.run<FINE_PIXELS>(undrawn_from, undrawn, writes, now, line);
        else
            denise.run<PIXELS>(undrawn_from, undrawn, writes, now, line);
        put_in_picture(memory, line);
        undrawn = 0;
    }
    for (; now < heard; now++) denise.write(writes[now].reg, writes[now].value);
    heard = 0;
}

// The clocks just drawn. With lines of more than one length each starts its own row, where the screen's blanking ends: what comes before is still on the
// row above, whose last clock is `row_end`.
void Machine::put_in_picture(const RrMemory &memory, const uint16_t *line) {
    const uint32_t from = undrawn_from, end = from + undrawn, row = undrawn_line;
    if (clocks_drawn == PAL_CLOCKS) return copy_to_row(memory, row, frames, from, undrawn, line);
    const uint32_t before = from < ROW_START ? std::min(end, ROW_START) - from : 0;
    if (before) copy_to_row(memory, row ? row - 1 : last_line, row ? frames : frames - 1, from + row_end - ROW_START, before, line);
    if (before == undrawn) return;
    copy_to_row(memory, row, frames, from + before - ROW_START, undrawn - before, line + before * pixels());
    row_end = end, last_line = row;
}

// A programmed beam may leave the picture.
void Machine::copy_to_row(const RrMemory &memory, uint32_t row, uint32_t frame, uint32_t column, uint32_t clocks, const uint16_t *line) const {
    if (!memory.picture || column >= clocks_drawn || row >= PICTURE_LINES) return;
    if (memory.pictures >= 2 && (frame & 1)) row += PICTURE_LINES;
    std::copy_n(line, std::min(clocks, clocks_drawn - column) * pixels(), memory.picture + (size_t{row} * clocks_drawn + column) * pixels());
}

RR_FLATTEN void Machine::clock(const RrMemory &memory) {
    remember(memory);
    bus = agnus.clock({memory.chip, memory.chip_size});
    remembered = false;
    // Once a line, and once more where the screen's blanking ends: what comes before still belongs to the line above.
    if (agnus.h == 0 || agnus.h == ROW_START) draw(memory);
    if (bus.owner != OWNER_FREE) data = bus.data;
    const uint16_t v = agnus.v, h = agnus.h;
    owners[h] = bus.owner;
    if (v == 0) {
        frames += h == 0;
        if (h == FRAME_END) draw(memory), frame_over = true;
    }
    if (tick == 0) {
        tick = E_CLOCK;
        cia[0].tick(), cia[1].tick();
    }
    tick--;
    if (h == FRAME_PULSE && v == FRAME_PULSE_LINE && frames > 0) cia[0].count_event();
    if (h == WINDOW_NOTED && agnus.window_is_open()) draw(memory), note_window(v);
    if (h == LINE_PULSE) cia[1].count_event();
    if (const int bit = keyboard.clock(cia[0].holds_serial_line()); bit >= 0) cia[0].serial_bit(bit);
    const int lines = cia[0].interrupts() << 3 | cia[1].interrupts() << 13;
    sound_requests(paula.clock(h, bus.reg, bus.data, static_cast<uint16_t>(agnus.interrupts() | lines)));
    if (has_sound) {
        int16_t sample[2];
        const bool bright = !(cia[0].pins(0) & 2);
        if (sound.clock(paula.sound(0) + paula.sound(3), paula.sound(1) + paula.sound(2), bright, sample) && memory.samples &&
            samples < memory.sample_room)
            std::copy_n(sample, 2, memory.samples[samples++]);
    }
}

RR_APART void Machine::note_window(uint16_t v) {
    const uint16_t start = denise.window_start(), stop = denise.window_stop(), after = v + 1;
    // The beam's columns begin at 2: a lower start, as before the first write, opens nothing.
    if (start < 2) return;
    if (window[3] == 0) {
        window[0] = start, window[1] = v, window[2] = stop, window[3] = after;
    } else {
        window[0] = std::min(window[0], start), window[1] = std::min(window[1], v);
        window[2] = std::max(window[2], stop), window[3] = std::max(window[3], after);
    }
}

// ---- the memory map

Machine::Place Machine::place(const RrMemory &memory, uint32_t address) const {
    if (address < 0x200000) {
        const bool overlay = address < 0x100000 && memory.rom_size && !overlay_over && (cia[0].pins(0) & 1);
        return overlay ? Place::Rom : Place::Chip;
    }
    if (address >= 0xf80000) return memory.rom_size ? Place::Rom : Place::Nowhere;
    if (address >= 0xa00000 && address < 0xc00000) return Place::Cia;
    if (address - FAST_BASE < memory.fast_size) return Place::Fast;
    if (address >= SLOW_BASE && address - SLOW_BASE < memory.slow_size) return Place::Slow;
    if ((address >= 0xc00000 && address < 0xd80000) || address >> 16 == 0xdf) return Place::Custom;
    return Place::Nowhere;
}

uint32_t Machine::wait(const RrMemory &memory, Place where) {
    switch (where) {
    case Place::Chip: case Place::Slow: case Place::Custom: return wait_for_bus(memory);
    case Place::Cia: return wait_for_cia(memory);
    default: return 0;
    }
}

// Waits for a slot of the chips' bus. Returns the colour clocks that took.
uint32_t Machine::wait_for_bus(const RrMemory &memory) {
    uint32_t waited = 0;
    for (; bus.owner != OWNER_FREE; waited++) {
        if (missed < 3) missed++;
        agnus.hold_blitter = missed >= 3;
        clock(memory);
    }
    owners[agnus.h] = OWNER_CPU;
    missed = 0;
    agnus.hold_blitter = false;
    return waited;
}

// Waits for the part of the E clock in which a CIA answers: the clock after a tick, and three clocks at least.
uint32_t Machine::wait_for_cia(const RrMemory &memory) {
    uint32_t waited = 0;
    for (; waited < 3 || tick != E_CLOCK - 2; waited++) clock(memory);
    return waited;
}

uint16_t Machine::read(const RrMemory &memory, uint32_t address, bool byte, uint32_t &waited) {
    address &= 0xffffff;
    const Place where = place(memory, address);
    waited = wait(memory, where);
    const auto from = [](const uint8_t *ram, uint32_t at) { return static_cast<uint16_t>(ram[at & ~1u] << 8 | ram[at | 1]); };
    uint16_t word = data;
    // Chip RAM and the ROM repeat over their window; the others end where they end.
    switch (where) {
    case Place::Chip: data = word = from(memory.chip, address & (memory.chip_size - 1)); break;
    case Place::Slow: data = word = from(memory.slow, address - SLOW_BASE); break;
    case Place::Fast: word = from(memory.fast, address - FAST_BASE); break;
    case Place::Rom: word = from(memory.rom, address & (memory.rom_size - 1)); break;
    case Place::Cia: word = cia_read(address, byte); break;
    case Place::Custom: data = word = custom_read(memory, address & 0x1fe); break;
    case Place::Nowhere: break;
    }
    return !byte ? word : address & 1 ? word & 0xff : word >> 8;
}

uint32_t Machine::write(const RrMemory &memory, uint32_t address, uint16_t value, bool byte) {
    address &= 0xffffff;
    const Place where = place(memory, address);
    const uint32_t waited = wait(memory, where);
    if (byte) value = static_cast<uint16_t>((value & 0xff) * 0x101);
    const auto to = [=](uint8_t *ram, uint32_t at) {
        if (byte)
            ram[at] = static_cast<uint8_t>(value);
        else
            ram[at & ~1u] = static_cast<uint8_t>(value >> 8), ram[at | 1] = static_cast<uint8_t>(value);
    };
    switch (where) {
    case Place::Chip: to(memory.chip, address & (memory.chip_size - 1)), data = value; break;
    case Place::Slow: to(memory.slow, address - SLOW_BASE), data = value; break;
    case Place::Fast: to(memory.fast, address - FAST_BASE); break;
    case Place::Cia: cia_write(address, value); break;
    case Place::Custom: custom_write(memory, address & 0x1fe, value), data = value; break;
    case Place::Rom: case Place::Nowhere: break;
    }
    return waited;
}

// CIA A sits on the low half of the bus and answers when A12 is 0, CIA B on the high half when A13 is 0.
uint16_t Machine::cia_read(uint32_t address, bool byte) {
    const auto reg = static_cast<uint8_t>(address >> 8 & 15);
    const bool low = !byte || (address & 1), high = !byte || !(address & 1);
    uint16_t word = data;
    if (!(address & 0x1000) && low) word = static_cast<uint16_t>((word & 0xff00) | cia[0].read(reg));
    if (!(address & 0x2000) && high) word = static_cast<uint16_t>((word & 0x00ff) | cia[1].read(reg) << 8);
    return word;
}

void Machine::cia_write(uint32_t address, uint16_t value) {
    const auto reg = static_cast<uint8_t>(address >> 8 & 15);
    if (!(address & 0x1000)) cia[0].write(reg, static_cast<uint8_t>(value));
    if (!(address & 0x2000)) cia[1].write(reg, static_cast<uint8_t>(value >> 8));
}

// ---- the custom registers

// What VPOSR and VHPOSR show. Observed on vAmiga: five clocks ahead of the beam, the line two clocks later than the clock's return to 0.
void Machine::beam_ahead(uint16_t &v, uint16_t &h) const {
    const uint16_t clocks = agnus.clocks();
    v = agnus.v, h = agnus.h + 5;
    if (h < clocks) return;
    h -= clocks;
    if (h >= 2) v = v + 1 < agnus.lines() ? v + 1 : 0;
}

uint16_t Machine::custom_read(const RrMemory &memory, uint16_t reg) {
    uint16_t v, h;
    switch (reg) {
    case 0x002: return dmaconr();
    case 0x004: beam_ahead(v, h); return static_cast<uint16_t>(agnus.long_frame() << 15 | 0x2000 | agnus.long_line() << 7 | v >> 8);
    case 0x006: beam_ahead(v, h); return static_cast<uint16_t>(v << 8 | h);
    case 0x00a: return position(ports[0]);
    case 0x00c: return position(ports[1]);
    case 0x00e: draw(memory); return denise.collisions();
    case 0x010: case 0x016: case 0x01c: case 0x01e: return paula.read(reg);
    case 0x018: return 0x3000;
    case 0x008: case 0x012: case 0x014: case 0x01a: return 0;
    // DENISEID: the first Denise has none.
    case 0x07c: return denise.ecs ? 0xfffc : 0xffff;
    // A register that only takes writes gives what the last owner of the bus left on it, and takes that as a write: strobes such as
    // COPJMP1 are often read.
    default: custom_write(memory, reg, data); return data;
    }
}

void Machine::custom_write(const RrMemory &memory, uint16_t reg, uint16_t value) {
    agnus.write(reg, value);
    if (Denise::hears(reg)) hear(memory, reg, value, false);
    sound_requests(paula.write(reg, value));
    if (reg == 0x036) preset(ports[0], value), preset(ports[1], value);
}

}  // namespace rr_chips
