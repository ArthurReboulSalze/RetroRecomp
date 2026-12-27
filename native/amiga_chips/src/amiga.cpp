// The machine: see amiga.h (MIT).
#include "amiga.h"

#include <algorithm>
#include <utility>

namespace rr_chips {
namespace {

constexpr uint32_t PICTURE_LINES = 313;
// The colour clock at which a row of the picture starts when a line of it is not PAL_CLOCKS long, and the clocks such a row has: those of
// the longest NTSC line.
constexpr uint16_t ROW_START = 0x12;
constexpr uint32_t ROW_CLOCKS = PAL_CLOCKS + 1;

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
    if (reg == 0x08e || reg == 0x090 || reg == 0x1e4) window_news = 2;
    writes[heard++] = {agnus.h, reg, value, by_bus};
}

// Denise draws the clocks that are over, and hears the CPU's writes in the present one.
RR_APART void Machine::draw(const RrMemory &memory) {
    int now = 0;
    if (undrawn) {
        const uint32_t end = undrawn_from + undrawn;
        while (now < heard && writes[now].h < end) now++;
        // With lines of more than one length each starts its own row, where the screen's blanking ends: what comes before is still on the row above,
        // whose last clock is `row_end`.
        if (clocks_drawn == PAL_CLOCKS) {
            draw_in_row(memory, undrawn_line, frames, undrawn_from, now);
        } else if (undrawn_from >= ROW_START) {
            draw_in_row(memory, undrawn_line, frames, undrawn_from - ROW_START, now);
            row_end = end, last_line = undrawn_line;
        } else {
            const bool top = undrawn_line == 0;
            draw_in_row(memory, top ? last_line : undrawn_line - 1, top ? frames - 1 : frames, undrawn_from + row_end - ROW_START, now);
        }
        undrawn = 0;
    }
    for (; now < heard; now++) denise.write(writes[now].reg, writes[now].value);
    heard = 0;
}

// The clocks to draw, from place `column` of a row on. A programmed beam may leave the picture.
void Machine::draw_in_row(const RrMemory &memory, uint32_t row, uint32_t frame, uint32_t column, int write_count) {
    uint16_t line[MOST_CLOCKS * FINE_PIXELS];
    uint16_t *to = nullptr;
    if (memory.picture && column < clocks_drawn && row < PICTURE_LINES) {
        if (memory.pictures >= 2 && (frame & 1)) row += PICTURE_LINES;
        to = memory.picture + (size_t{row} * clocks_drawn + column) * pixels();
    }
    uint16_t *const out = to && column + undrawn <= clocks_drawn ? to : line;
    if (denise.ecs)
        denise.run<FINE_PIXELS>(undrawn_from, undrawn, writes, write_count, out);
    else
        denise.run<PIXELS>(undrawn_from, undrawn, writes, write_count, out);
    if (to && out == line) std::copy_n(line, (clocks_drawn - column) * pixels(), to);
}

void Machine::clock(const RrMemory &memory) {
    step(memory);
    settle();
    pay_sound(memory);
}

void Machine::run(const RrMemory &memory, uint32_t count) {
    if (count == 0) settle(), pay_sound(memory);
    while (count > 0) count -= advance(memory, count);
    if (const uint64_t at = std::exchange(ahead_at, 0); at > data_at) data = data_ahead;
}

// Some of the next `most` clocks, one at least. Returns how many. `cpu_waits`: none after a free one.
RR_FLATTEN uint32_t Machine::advance(const RrMemory &memory, uint32_t most, bool cpu_waits) {
    most = std::min(most, quiet - late);
    const int steady = most > 0 ? agnus.steady(static_cast<int>(most)) : 0;
    if (steady < 1) {
        step(memory);
        return 1;
    }
    remember(memory);
    if (heard + steady > WRITES) draw(memory), undrawn_from = agnus.h + 1;
    Leap leap{writes + heard, owners, cpu_waits ? &missed : nullptr, {}};
    const int done = agnus.leap({memory.chip, memory.chip_size}, steady, leap);
    bus = leap.last;
    if (leap.data_h) data = leap.data, data_at = agnus.now - (agnus.h - leap.data_h);
    heard = static_cast<uint16_t>(leap.words - writes);
    remembered = false;
    undrawn = static_cast<uint16_t>(agnus.h - undrawn_from);
    late += static_cast<uint32_t>(done);
    return static_cast<uint32_t>(done);
}

RR_FLATTEN inline void Machine::step(const RrMemory &memory) {
    remember(memory);
    bus = agnus.clock({memory.chip, memory.chip_size});
    remembered = false;
    if (bus.owner != OWNER_FREE) data = bus.data, data_at = agnus.now;
    owners[agnus.h] = bus.owner;
    if (late < quiet && agnus.h && !agnus.interrupts() && !Paula::hears(bus.reg))
        late++;
    else
        others(memory);
}

// What happens at fixed places of a line, and one clock of the chips that mostly stand still.
void Machine::others(const RrMemory &memory) {
    settle();
    pay_sound(memory);
    const uint16_t v = agnus.v, h = agnus.h;
    // Once a line, and once more where the screen's blanking ends: what comes before still belongs to the line above.
    if (h == 0) std::fill(owners + 1, std::end(owners), uint8_t{OWNER_FREE});
    if (h == 0 || (h == ROW_START && clocks_drawn != PAL_CLOCKS)) draw(memory);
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
    if (h == WINDOW_NOTED && agnus.window_is_open()) {
        // Denise has to be there only if she has heard of another window; the news take her two clocks, so once more on the next line.
        if (window_news) draw(memory), window_news--;
        note_window(v);
    }
    if (h == LINE_PULSE) cia[1].count_event();
    if (const int bit = keyboard.clock(cia[0].holds_serial_line()); bit >= 0) cia[0].serial_bit(bit);
    const auto lines = static_cast<uint16_t>(cia[0].interrupts() << 3 | cia[1].interrupts() << 13);
    sound_requests(paula.clock(h, bus.reg, bus.data, agnus.interrupts() | lines));
    if (has_sound) {
        int16_t sample[2];
        const bool bright = !(cia[0].pins(0) & 2);
        if (sound.clock(paula.sound(0) + paula.sound(3), paula.sound(1) + paula.sound(2), bright, sample)) keep_sample(memory, sample);
    }
    if (by_clock)
        draw(memory);
    else
        quiet = quiet_clocks(lines);
}

// How many clocks can go by before `others` has something to do.
uint32_t Machine::quiet_clocks(uint16_t raised) const {
    const uint64_t paulas = paula.quiet_clocks(raised);
    if (paulas == 0) return 0;
    uint32_t most = keyboard.quiet_clocks(cia[0].holds_serial_line());
    const uint32_t ticks = std::min(cia[0].quiet_ticks(), cia[1].quiet_ticks());
    most = std::min(most, tick + E_CLOCK * std::min<uint32_t>(ticks, MOST_CLOCKS));
    most = static_cast<uint32_t>(std::min<uint64_t>(most, paulas));
    const uint16_t h = agnus.h;
    const uint16_t pulse = agnus.v == FRAME_PULSE_LINE ? FRAME_PULSE : LINE_PULSE;
    for (const uint16_t place : {clocks_drawn != PAL_CLOCKS || agnus.v == 0 ? ROW_START : pulse, pulse, LINE_PULSE, WINDOW_NOTED, agnus.clocks()})
        if (place > h) return std::min<uint32_t>(most, place - h - 1);
    return 0;
}

void Machine::settle() {
    if (late > 0) {
        // The CIAs tick in the clock after `tick` more, and every fifth from there on.
        const uint32_t ticks = late > tick ? (late - tick - 1) / E_CLOCK + 1 : 0;
        if (ticks) cia[0].pass(ticks), cia[1].pass(ticks);
        tick = static_cast<uint8_t>(tick + E_CLOCK * ticks - late);
        keyboard.pass(late, cia[0].holds_serial_line());
        paula.pass(late);
        if (has_sound) sound.pass(late);
    }
    quiet = late = 0;
}

void Machine::keep_sample(const RrMemory &memory, const int16_t sample[2]) {
    if (memory.samples && samples < memory.sample_room) std::copy_n(sample, 2, memory.samples[samples++]);
}

void Machine::pay_sound(const RrMemory &memory) {
    int16_t sample[2];
    while (sound.owes())
        if (sound.next_sample(sample)) keep_sample(memory, sample);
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
    while (bus.owner != OWNER_FREE) {
        if (missed < Agnus::CPU_PATIENCE) missed++;
        agnus.hold_blitter = missed >= Agnus::CPU_PATIENCE;
        // A Blitter that works counts for itself what the CPU misses.
        const bool blits = agnus.blitter.running();
        const uint32_t clocks = advance(memory, blits ? MOST_CLOCKS : agnus.planes_in_a_row() + 1, true);
        waited += clocks;
        if (!blits) missed = static_cast<uint8_t>(std::min<uint32_t>(missed + clocks - 1, Agnus::CPU_PATIENCE));
    }
    owners[agnus.h] = OWNER_CPU;
    missed = 0;
    agnus.hold_blitter = false;
    return waited;
}

// Waits for the part of the E clock in which a CIA answers: the clock after a tick, and three clocks at least.
uint32_t Machine::wait_for_cia(const RrMemory &memory) {
    uint32_t waited = 0;
    settle();
    for (; waited < 3 || tick != E_CLOCK - 2; waited++) step(memory), settle();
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

int Machine::ahead(const RrMemory &memory, uint32_t address, uint32_t clocks, bool byte, bool write, uint16_t &value) {
    if (by_clock) return -1;
    address &= 0xffffff;
    const Place where = place(memory, address);
    if (where == Place::Fast) {
        touch(memory.fast + (address - FAST_BASE), address, byte, write, value);
        return 0;
    }
    // How far the bus is certain, and the first clock it is free in.
    const int certain = std::min(agnus.steady_left(), static_cast<int>(quiet - late));
    if (clocks == 0 || static_cast<int>(clocks) > certain || agnus.blitter.running()) return -1;
    const uint32_t waited = agnus.planes_in_a_row(clocks), at = clocks + waited;
    if (static_cast<int>(at) > certain) return -1;
    if (where == Place::Chip) {
        const uint32_t place = address & (memory.chip_size - 1);
        // A word some plane still has to fetch.
        if (write && agnus.will_fetch_from(place, at, memory.chip_size)) return -1;
        data_ahead = touch(memory.chip + place, address, byte, write, value);
    } else if (where == Place::Slow) {
        data_ahead = touch(memory.slow + (address - SLOW_BASE), address, byte, write, value);
    } else {
        // DMACONR, the beam, INTENAR and INTREQR stay as they are, or go on as the beam does.
        const uint16_t reg = address & 0x1fe;
        if (where != Place::Custom || write || !(reg == 0x002 || reg == 0x004 || reg == 0x006 || reg == 0x01c || reg == 0x01e)) return -1;
        data_ahead = value = reg == 0x002 ? dmaconr() : reg < 0x010 ? beam_ahead(reg, at) : paula.read(reg);
        if (byte) value = address & 1 ? value & 0xff : value >> 8;
    }
    owners[agnus.h + at] = OWNER_CPU;
    ahead_at = agnus.now + at;
    return static_cast<int>(waited);
}

int32_t Machine::word_ahead(const RrMemory &memory, uint32_t address, uint32_t clocks) {
    address &= 0xffffff;
    const uint8_t *word;
    if (address - SLOW_BASE < memory.slow_size)
        word = memory.slow + (address - SLOW_BASE);
    else if (address < 0x200000 && (overlay_over || address >= 0x100000))
        word = memory.chip + (address & (memory.chip_size - 1));
    else
        return -1;
    const int certain = std::min(agnus.steady_left(), static_cast<int>(quiet - late));
    const uint32_t waited = agnus.planes_in_a_row(clocks), at = clocks + waited;
    if (clocks == 0 || static_cast<int>(at) > certain || agnus.blitter.running()) return -1;
    data_ahead = static_cast<uint16_t>(word[0] << 8 | word[1]);
    owners[agnus.h + at] = OWNER_CPU;
    ahead_at = agnus.now + at;
    return static_cast<int32_t>(waited << 16 | data_ahead);
}

// A read or a write of RAM. Returns the word on the bus.
uint16_t Machine::touch(uint8_t *ram, uint32_t address, bool byte, bool write, uint16_t &value) {
    uint8_t *const word = ram - (address & 1);
    if (write) {
        if (byte) return *ram = static_cast<uint8_t>(value), static_cast<uint16_t>((value & 0xff) * 0x101);
        word[0] = static_cast<uint8_t>(value >> 8), word[1] = static_cast<uint8_t>(value);
        return value;
    }
    const auto all = static_cast<uint16_t>(word[0] << 8 | word[1]);
    value = !byte ? all : address & 1 ? all & 0xff : all >> 8;
    return all;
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
uint16_t Machine::beam_ahead(uint16_t reg, uint32_t clocks) const {
    uint32_t v = agnus.v, h = agnus.h + clocks + 5;
    if (h >= agnus.clocks()) {
        h -= agnus.clocks();
        if (h >= 2) v = v + 1 < agnus.lines() ? v + 1 : 0;
    }
    return static_cast<uint16_t>(reg == 0x006 ? v << 8 | h : agnus.long_frame() << 15 | 0x2000u | agnus.long_line() << 7 | v >> 8);
}

uint16_t Machine::custom_read(const RrMemory &memory, uint16_t reg) {
    switch (reg) {
    case 0x002: return dmaconr();
    case 0x004: case 0x006: return beam_ahead(reg, 0);
    case 0x00a: return position(ports[0]);
    case 0x00c: return position(ports[1]);
    case 0x00e: draw(memory); return denise.collisions();
    case 0x010: case 0x016: case 0x01c: case 0x01e: settle(); return paula.read(reg);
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
    if (Paula::hears(reg)) settle(), sound_requests(paula.write(reg, value));
    if (reg == 0x036) preset(ports[0], value), preset(ports[1], value);
}

}  // namespace rr_chips
