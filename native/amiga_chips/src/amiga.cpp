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

constexpr uint32_t FAST_BASE = 0x200000, SLOW_BASE = 0xc00000, BOARD_ROM_WINDOW = 0x80000;
// The event counters' pulses: CIA A's once a frame, CIA B's once a line.
constexpr uint16_t FRAME_PULSE_LINE = 5, FRAME_PULSE = 0x54, LINE_PULSE = 0x66;
// Where a caller's frame ends, on line 0: the last line's borders are drawn by then. It is where vAmiga ends one, so that frames compare.
constexpr uint16_t FRAME_END = 0x12;
// Where a line's display window is noted: in the middle of its picture, away from the changes a Copper makes between two lines.
constexpr uint16_t WINDOW_NOTED = 0x74;
// The horizontal counter starts a line at 2, in super high resolution pixels: a window with a start before that never opens.
constexpr int FIRST_START = 8;
// Colour clocks of an E clock.
constexpr uint8_t E_CLOCK = 5;

}  // namespace

Machine::Machine(uint16_t v, uint16_t h, uint8_t first_tick, uint32_t rate) : has_sound(rate != 0), tick(first_tick), sound(rate, true) {
    agnus.v = v, agnus.h = h;
}

void Machine::model(bool ecs, bool ntsc) {
    denise.ecs = ecs && !aga;
    is_ntsc = ntsc;
    if (ntsc) agnus.make_ntsc(), sound = sound.at_clock_rate(CLOCK_RATE_NTSC);
    clocks_drawn = denise.ecs || ntsc ? ROW_CLOCKS : PAL_CLOCKS;
}

void Machine::make_1200() {
#ifndef RR_CHIPS_MODEL
    aga = true;
#endif
    paula.prompt = true;
    sound = sound.without_fixed_filter();
    agnus.make_alice();
    clocks_drawn = PAL_CLOCKS;
}

// The present colour clock is over: no write can count in it any more.
void Machine::remember(const RrMemory &memory) {
    if (std::exchange(remembered, true)) return;
    if (hears(bus.reg))
        hear(memory, {agnus.h, bus.reg, bus.data, true, bus.owner != OWNER_COPPER, bus.all});
    if (undrawn++ == 0) undrawn_from = agnus.h, undrawn_line = agnus.v;
}

// A write for the chip that draws, in the present colour clock.
void Machine::hear(const RrMemory &memory, const Word &write) {
    if (heard == WRITES) draw(memory);
    if (write.reg == 0x08e || write.reg == 0x090 || write.reg == 0x1e4) window_news = 2;
    writes[heard++] = write;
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
    for (; now < heard; now++) aga ? lisa.write(writes[now]) : denise.write(writes[now].reg, writes[now].value);
    heard = 0;
}

void Machine::draw_in_row(const RrMemory &memory, uint32_t row, uint32_t frame, uint32_t column, int write_count) {
    const auto draw = [&](auto &chip) { return [&, write_count](auto *out) { chip(out, write_count); }; };
    auto lisas = [this](uint32_t *out, int count) { lisa.run(undrawn_from, undrawn, writes, count, out); };
    auto denises = [this](uint16_t *out, int count) {
        if (denise.ecs)
            denise.run<FINE_PIXELS>(undrawn_from, undrawn, writes, count, out);
        else
            denise.run<PIXELS>(undrawn_from, undrawn, writes, count, out);
    };
    if (aga)
        draw_in(memory.wide, memory.pictures, row, frame, column, draw(lisas));
    else
        draw_in(memory.picture, memory.pictures, row, frame, column, draw(denises));
}

// The clocks to draw, from place `column` of a row on. A programmed beam may leave the picture.
template <class Pixel, class Chip> void Machine::draw_in(Pixel *picture, uint32_t pictures, uint32_t row, uint32_t frame, uint32_t column, Chip draw) {
    Pixel line[MOST_CLOCKS * FINE_PIXELS];
    const uint32_t each = pixels();
    const auto place = [&](uint32_t to_row, uint32_t of_frame) -> Pixel * {
        if (!picture || column >= clocks_drawn || to_row >= PICTURE_LINES) return nullptr;
        if (pictures >= 2 && (of_frame & 1)) to_row += PICTURE_LINES;
        return picture + (size_t{to_row} * clocks_drawn + column) * each;
    };
    Pixel *const to = place(row, frame);
    Pixel *const out = to && column + undrawn <= clocks_drawn ? to : line;
    draw(out);
    if (to && out == line) std::copy_n(line, (clocks_drawn - column) * each, to);
    // The first pixels of a frame are the end of the last line of the one before.
    if (clocks_drawn == PAL_CLOCKS && row == 0 && column < 16)
        if (Pixel *const before = place(frame_lines, frame ^ 1)) std::copy_n(out, (std::min(column + undrawn, 16u) - column) * each, before);
}

void Machine::clock(const RrMemory &memory) {
    step(memory);
    settle();
    pay_sound(memory);
}

void Machine::run(const RrMemory &memory, uint32_t count) {
    if (count == 0) settle(), pay_sound(memory);
    run_some(memory, count);
    // Who looks into the RAM now finds everything there.
    if (agnus.blitter.owes()) agnus.blitter.pay({memory.chip, memory.chip_size});
}

void Machine::run_some(const RrMemory &memory, uint32_t count) {
    while (count > 0) count -= advance(memory, count);
    went_ahead();
}

// The machine is past the CPU's last access ahead of it.
void Machine::went_ahead() {
    if (const uint64_t at = std::exchange(ahead_at, 0)) {
        if (at > data_at) on_bus(data_ahead);
        if (aga && at == agnus.now) bus.owner = OWNER_CPU;
    }
}

// Some of the next `most` clocks, one at least. Returns how many. `cpu_waits`: none after a free one, from the one that is number `before` on.
RR_WHOLE_1200 uint32_t Machine::advance(const RrMemory &memory, uint32_t most, bool cpu_waits, uint32_t before) {
    most = std::min(most, quiet - late);
    // A Blitter at work goes no further than the bitplanes' pattern is known.
    const int steady = most == 0 ? 0 : agnus.blitter.running() ? agnus.steady(static_cast<int>(most)) : agnus.calm(static_cast<int>(most));
    if (steady < 1) {
        step(memory);
        return 1;
    }
    remember(memory);
    if (heard + steady > WRITES) draw(memory), undrawn_from = agnus.h + 1;
    Leap leap{writes + heard, owners, cpu_waits ? &missed : nullptr, static_cast<int>(before), {}};
    const int done = agnus.leap({memory.chip, memory.chip_size}, steady, leap);
    bus = leap.last;
    if (leap.data_h) data = leap.data, data_owed = leap.data_owed, data_at = agnus.now - (agnus.h - leap.data_h);
    heard = static_cast<uint16_t>(leap.words - writes);
    remembered = false;
    undrawn = static_cast<uint16_t>(agnus.h - undrawn_from);
    late += static_cast<uint32_t>(done);
    return static_cast<uint32_t>(done);
}

RR_APART_500 RR_FLATTEN void Machine::step(const RrMemory &memory) {
    remember(memory);
    bus = agnus.clock({memory.chip, memory.chip_size});
    remembered = false;
    // A refresh drives nothing: the bus keeps the last word.
    if (bus.owner > OWNER_REFRESH && bus.owner != OWNER_BLOCKED) on_bus(bus.data), data_at = agnus.now;
    owners[agnus.h] = bus.owner;
    if (late < quiet && agnus.h && !agnus.interrupts() && !Paula::hears(bus.reg) && bus.owner != OWNER_DISK)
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
        if (h == 0) frames++, frame_lines = undrawn_line + 1;
        if (h == FRAME_END) end_frame(memory);
    }
    if (agnus.now >= frame_ends_by) end_frame(memory);
    if (memory.board && h == ROW_START) {
        if (agnus.blitter.owes()) agnus.blitter.pay({memory.chip, memory.chip_size});
        memory.board->line(memory.board->self, agnus.now, cia[0].pins(0) & 1);
        follow_picture(memory);
        board_asks = memory.board->interrupt(memory.board->self);
    }
    const uint16_t from_disk = agnus.now >= disk.next || bus.owner == OWNER_DISK || disk_news ? disk_clock(memory) : uint16_t{0};
    if (tick == 0) {
        tick = E_CLOCK;
        cia[0].tick(), cia[1].tick();
    }
    tick--;
    if (h == FRAME_PULSE && v == FRAME_PULSE_LINE && frames > 0) {
        if (!begun_again) cia[0].count_event();
        begun_again = false;
    }
    if (h == WINDOW_NOTED && agnus.window_is_open()) {
        // Denise has to be there only if she has heard of another window; the news take her two clocks, so once more on the next line.
        if (window_news) draw(memory), window_news--;
        note_window(v);
    }
    if (h == LINE_PULSE) cia[1].count_event();
    if (const int bit = keyboard.clock(cia[0].holds_serial_line()); bit >= 0) cia[0].serial_bit(bit);
    const auto lines = static_cast<uint16_t>((cia[0].interrupts() | board_asks) << 3 | cia[1].interrupts() << 13);
    sound_requests(paula.clock(h, bus.reg, bus.data, agnus.interrupts() | from_disk | lines));
    if (bus.reg == 0x034) follow_pads();
    if (has_sound) {
        int16_t sample[2];
        const bool bright = !(cia[0].pins(0) & 2);
        if (sound.clock(paula.sound(0) + paula.sound(3), paula.sound(1) + paula.sound(2), bright, sample)) keep_sample(memory, sample);
    }
    if (by_clock)
        draw(memory);
    else
        quiet = quiet_clocks(lines, memory.board);
}

// The caller gets its frame, whole or not (`frame_ends_by`).
void Machine::end_frame(const RrMemory &memory) {
    draw(memory);
    frame_over = true;
    frame_ends_by = agnus.now + LONGEST_FRAME;
}

// The disk has something to do: a slot was its own, or a byte passes. Returns its interrupts.
RR_APART uint16_t Machine::disk_clock(const RrMemory &memory) {
    uint16_t interrupts = std::exchange(disk_news, uint16_t{0});
    if (bus.owner == OWNER_DISK) interrupts |= disk.slot_done(agnus.now, memory.disk, bus.data);
    if (agnus.now >= disk.next) {
        const Disk::News news = disk.byte(memory.disk, words_align());
        interrupts |= news.interrupts;
        if (news.index) cia[1].flag();
    }
    disk_requests();
    return interrupts;
}

void Machine::insert_disk(const RrMemory &memory, bool there, bool read_only) {
    settle();
    disk.insert(agnus.now, memory.disk, there, read_only);
}

// How many clocks can go by before `others` has something to do.
uint32_t Machine::quiet_clocks(uint16_t raised, bool every_line) const {
    const uint64_t paulas = paula.quiet_clocks(raised);
    if (paulas == 0) return 0;
    uint32_t most = keyboard.quiet_clocks(cia[0].holds_serial_line());
    const uint32_t ticks = std::min(cia[0].quiet_ticks(), cia[1].quiet_ticks());
    most = std::min(most, tick + E_CLOCK * std::min<uint32_t>(ticks, MOST_CLOCKS));
    most = static_cast<uint32_t>(std::min<uint64_t>({most, paulas, disk.next - agnus.now - 1, frame_ends_by - agnus.now - 1}));
    const uint16_t h = agnus.h;
    most = std::min<uint32_t>(most, agnus.clocks() - h - 1);
    const uint16_t pulse = agnus.v == FRAME_PULSE_LINE ? FRAME_PULSE : LINE_PULSE;
    for (const uint16_t place : {clocks_drawn != PAL_CLOCKS || agnus.v == 0 || every_line ? ROW_START : pulse, pulse, LINE_PULSE, WINDOW_NOTED, agnus.clocks()})
        if (place > h) return std::min<uint32_t>(most, place - h - 1);
    return 0;
}

void Machine::settle() {
    catch_up();
    quiet = 0;
}

// The clocks that went by reach the chips that mostly stand still. What is left of the quiet ones stays quiet.
void Machine::catch_up() {
    if (late > 0) {
        // The CIAs tick in the clock after `tick` more, and every fifth from there on.
        const uint32_t ticks = late > tick ? (late - tick - 1) / E_CLOCK + 1 : 0;
        if (ticks) cia[0].pass(ticks), cia[1].pass(ticks);
        tick = static_cast<uint8_t>(tick + E_CLOCK * ticks - late);
        keyboard.pass(late, cia[0].holds_serial_line());
        paula.pass(late);
        if (has_sound) sound.pass(late);
        quiet -= late, late = 0;
    }
}

void Machine::keep_sample(const RrMemory &memory, const int16_t sample[2]) {
    if (memory.samples && samples < memory.sample_room) std::copy_n(sample, 2, memory.samples[samples++]);
}

void Machine::pay_sound(const RrMemory &memory) {
    int16_t sample[2];
    while (sound.owes())
        if (sound.next_sample(sample)) keep_sample(memory, sample);
}

// Another board's host counts a frame's time by its picture, 50 or 60 Hz, as vAmiga does: a program that changes it on a console with the other
// crystal gives the sound that lasts such a frame. The real crystal stays what it is: 0.9 % of the time and of the pitch.
void Machine::follow_picture(const RrMemory &memory) {
    const uint32_t clocks = agnus.is_pal() ? CLOCK_RATE : CLOCK_RATE_NTSC;
    if (sound.clocks_in_a_second() == clocks) return;
    settle(), pay_sound(memory);
    sound.clocks_in_a_second(clocks);
}

RR_APART void Machine::note_window(uint16_t v) {
    const int start = aga ? lisa.window_start() : 4 * denise.window_start(), end = aga ? lisa.window_stop() : 4 * denise.window_stop();
    if (start < FIRST_START) return;
    // One that stops before it starts is open to the end of the line. DIWHIGH can name one, and does by accident when only DIWSTRT follows it.
    const uint16_t left = static_cast<uint16_t>(start), stop = end > start ? static_cast<uint16_t>(end) : UINT16_MAX, after = v + 1;
    if (window[3] == 0) {
        window[0] = left, window[1] = v, window[2] = stop, window[3] = after;
    } else {
        window[0] = std::min(window[0], left), window[1] = std::min(window[1], v);
        window[2] = std::max(window[2], stop), window[3] = std::max(window[3], after);
    }
}

// ---- the memory map

Machine::Place Machine::place(const RrMemory &memory, uint32_t address) const {
    if (address < 0x200000) {
        const bool overlay = address < 0x100000 && memory.rom_size && !overlay_over && (cia[0].pins(0) & 1);
        return overlay ? Place::Rom : Place::Chip;
    }
    if (memory.board) {
        if (memory.board->banks[address >> 15]) return Place::Board;
        if (memory.board->rom && address - memory.board->rom_at < BOARD_ROM_WINDOW) return Place::BoardRom;
    }
    // The ROM's chip select leaves A19 and A20 out of it: the last 512 KiB are at $E00000 too.
    if (address >= 0xf80000 || address >> 19 == 0xe00000 >> 19) return memory.rom_size ? Place::Rom : Place::Nowhere;
    if (address >= 0xa00000 && address < 0xc00000) return Place::Cia;
    if (address - FAST_BASE < memory.fast_size) return Place::Fast;
    if (address >= SLOW_BASE && address - SLOW_BASE < memory.slow_size) return Place::Slow;
    // The custom chips answer wherever no slow RAM does, but for the clock's place ($DC0000, no clock here) and $DD0000; an Amiga 1200's at $DF0000
    // only. In vAmiga hers do from $C00000 to $DBFFFF too.
    const uint32_t bank = address >> 16;
    if (bank == 0xdf || (bank >= 0xc0 && bank < 0xe0 && (aga ? agnus.like_vamiga && bank < 0xdc : bank >> 1 != 0xdc >> 1))) return Place::Custom;
    return Place::Nowhere;
}

uint16_t Machine::last_on_bus(const RrMemory &memory) {
    if (data_owed) agnus.blitter.pay({memory.chip, memory.chip_size}), on_bus(agnus.blitter.last_word());
    return data;
}

uint32_t Machine::wait(const RrMemory &memory, Place where) {
    switch (where) {
    case Place::Chip: case Place::Slow: case Place::Custom: return wait_for_bus(memory);
    case Place::Cia: return wait_for_cia(memory);
    default: return 0;
    }
}

// Waits for a slot of the chips' bus. Returns the colour clocks that took. The slot is an Amiga 1200's CPU's own once: its next access waits
// for another, and that counts as a miss.
uint32_t Machine::wait_for_bus(const RrMemory &memory) {
    uint32_t waited = 0;
    while (bus.owner != OWNER_FREE) {
        if (missed < Agnus::CPU_PATIENCE) missed++;
        agnus.hold_blitter = missed >= Agnus::CPU_PATIENCE;
        // A Blitter that works counts for itself what the CPU misses.
        const bool blits = agnus.blitter.running();
        const uint32_t clocks = advance(memory, MOST_CLOCKS, true);
        waited += clocks;
        if (!blits) missed = static_cast<uint8_t>(std::min<uint32_t>(missed + clocks - 1, Agnus::CPU_PATIENCE));
    }
    owners[agnus.h] = OWNER_CPU;
    if (aga) bus.owner = OWNER_CPU;
    missed = 0;
    agnus.hold_blitter = false;
    return waited;
}

// Waits for the part of the E clock in which a CIA answers: the clock after a tick, the second in an Amiga 1200, and three clocks at least.
uint32_t Machine::wait_for_cia(const RrMemory &memory) {
    const uint8_t answers = aga ? E_CLOCK - 3 : E_CLOCK - 2;
    uint32_t waited = 0;
    went_ahead();
    catch_up();
    // From 0 the count goes on at 4.
    uint32_t clocks = 3;
    while ((tick + 5 * E_CLOCK - clocks) % E_CLOCK != answers) clocks++;
    while (waited < clocks) waited += advance(memory, clocks - waited);
    catch_up();
    return waited;
}

uint16_t Machine::read(const RrMemory &memory, uint32_t address, bool byte, uint32_t &waited) {
    address &= 0xffffff;
    const Place where = place(memory, address);
    waited = wait(memory, where);
    return get(memory, where, address, byte);
}

// The CPU has the bus.
uint16_t Machine::get(const RrMemory &memory, Place where, uint32_t address, bool byte) {
    const uint32_t odd = address;       // as the CPU gave it
    // Only a 68EC020 has words at odd addresses.
    if (byte) address &= ~1u;
    const auto from = [=](const uint8_t *ram, uint32_t at, uint32_t size) { return static_cast<uint16_t>(ram[at] << 8 | ram[at + 1 < size ? at + 1 : 0]); };
    uint16_t word = 0;
    // Chip RAM and the ROM repeat over their window; the others end where they end.
    switch (where) {
    case Place::Chip: {
        const uint32_t at = address & (memory.chip_size - 1);
        if (agnus.blitter.owes() && agnus.blitter.will_write(at, at + 2)) agnus.blitter.pay({memory.chip, memory.chip_size});
        on_bus(word = from(memory.chip, at, memory.chip_size));
        break;
    }
    case Place::Slow: word = from(memory.slow, address - SLOW_BASE, memory.slow_size), on_bus(word); break;
    case Place::Fast: word = from(memory.fast, address - FAST_BASE, memory.fast_size); break;
    case Place::Rom: word = from(memory.rom, address & (memory.rom_size - 1), memory.rom_size); break;
    case Place::BoardRom: word = from(memory.board->rom, address & (memory.board->rom_size - 1), memory.board->rom_size); break;
    case Place::Board: return static_cast<uint16_t>(board_access(memory, odd, byte ? 1 : 2, false, 0));
    case Place::Cia: word = cia_read(odd, byte); break;
    case Place::Custom: word = custom_read(memory, address & 0x1fe), on_bus(word); break;
    case Place::Nowhere:
        word = last_on_bus(memory);
        // No expansion board to configure, and no Gayle to tell an Amiga 1200's Kickstart her number: all ones. No clock: $40 on its half of the
        // bus, as an Amiga 500 without one gives.
        if (address >> 16 == 0xe8 || (aga && address >> 16 == 0xde)) on_bus(word = 0xffff);
        if (address >> 16 == 0xdc) on_bus(word = (word & 0xff00) | 0x40);
        break;
    }
    return !byte ? word : odd & 1 ? word & 0xff : word >> 8;
}

uint32_t Machine::write(const RrMemory &memory, uint32_t address, uint16_t value, bool byte) {
    address &= 0xffffff;
    const Place where = place(memory, address);
    const uint32_t waited = wait(memory, met(where, address, true));
    put(memory, where, address, value, byte);
    return waited;
}

// Another board: the CPU sees at once what its access does to the line.
RR_APART uint32_t Machine::board_access(const RrMemory &memory, uint32_t address, uint32_t bytes, bool write, uint32_t value) {
    const RrBoard &board = *memory.board;
    settle();
    if (agnus.blitter.owes()) agnus.blitter.pay({memory.chip, memory.chip_size});
    if (write)
        board.write(board.self, address, bytes, value, agnus.now);
    else
        value = board.read(board.self, address, bytes, agnus.now);
    board_done(board);
    return value;
}

void Machine::board_done(const RrBoard &board) {
    board_asks = board.interrupt(board.self);
    paula.hold(static_cast<uint16_t>((cia[0].interrupts() | board_asks) << 3 | cia[1].interrupts() << 13));
}

void Machine::put(const RrMemory &memory, Place where, uint32_t address, uint16_t value, bool byte) {
    if (where == Place::Board) return static_cast<void>(board_access(memory, address, byte ? 1 : 2, true, byte ? value & 0xff : value));
    if (byte) value = static_cast<uint16_t>((value & 0xff) * 0x101);
    const auto to = [=](uint8_t *ram, uint32_t at, uint32_t size) {
        ram[at] = static_cast<uint8_t>(value >> 8);
        if (!byte) ram[at + 1 < size ? at + 1 : 0] = static_cast<uint8_t>(value);
    };
    switch (where) {
    case Place::Chip: {
        const uint32_t at = address & (memory.chip_size - 1);
        if (agnus.blitter.owes() && agnus.blitter.will_use(at, at + 2)) agnus.blitter.pay({memory.chip, memory.chip_size});
        to(memory.chip, at, memory.chip_size), on_bus(value);
        break;
    }
    case Place::Slow: to(memory.slow, address - SLOW_BASE, memory.slow_size), on_bus(value); break;
    case Place::Fast: to(memory.fast, address - FAST_BASE, memory.fast_size); break;
    case Place::Cia: cia_write(memory, address, value); break;
    case Place::Custom: custom_write(memory, address & 0x1fe, value), on_bus(value); break;
    case Place::Rom: case Place::Nowhere: case Place::Board: case Place::BoardRom: break;
    }
}

uint32_t Machine::read_long(const RrMemory &memory, uint32_t address, uint32_t &waited) {
    if (place(memory, address & 0xffffff) == Place::Board) return waited = 0, board_access(memory, address & 0xffffff, 4, false, 0);
    const uint32_t high = read(memory, address, false, waited);
    same_slot(memory, address);
    uint32_t none;
    const uint32_t low = read(memory, address + 2, false, none);
    if (place(memory, address & 0xffffff) == Place::Chip) on_bus(static_cast<uint16_t>(high));
    return high << 16 | low;
}

uint32_t Machine::write_long(const RrMemory &memory, uint32_t address, uint32_t value) {
    if (place(memory, address & 0xffffff) == Place::Board) return board_access(memory, address & 0xffffff, 4, true, value), 0;
    const uint32_t waited = write(memory, address, static_cast<uint16_t>(value >> 16), false);
    same_slot(memory, address);
    write(memory, address + 2, static_cast<uint16_t>(value), false);
    if (place(memory, address & 0xffffff) == Place::Chip) on_bus(static_cast<uint16_t>(value >> 16));
    return waited;
}

// The second word of a long has the first one's slot.
void Machine::same_slot(const RrMemory &memory, uint32_t address) {
    if (place(memory, address & 0xffffff) == Place::Chip) bus.owner = OWNER_FREE;
}

RR_INTO_CALLER RR_FLATTEN uint32_t Machine::access(const RrMemory &memory, uint32_t address, uint32_t clocks, uint32_t kind, RrAccess &with) {
    const uint32_t bytes = kind & 7;
    const bool write = kind & 8;
    if (by_clock) return access_now(memory, address, clocks, bytes, write, with);
    if (const int waited = ahead(memory, address, clocks, bytes, write, with.value); waited >= 0) return with.state = UINT32_MAX, static_cast<uint32_t>(waited);
    return access_now(memory, address, clocks, bytes, write, with);
}

// -1: the bus is not that predictable.
inline int Machine::ahead(const RrMemory &memory, uint32_t address, uint32_t clocks, uint32_t bytes, bool write, uint32_t &value) {
    address &= 0xffffff;
    const Place where = place(memory, address);
    if (where == Place::Fast || where == Place::Rom || where == Place::BoardRom) {
        // The CPU's alone. A word that begins on a memory's last byte goes on at its first.
        const bool fast = where == Place::Fast, board = where == Place::BoardRom;
        const uint32_t size = fast ? memory.fast_size : board ? memory.board->rom_size : memory.rom_size, at = fast ? address - FAST_BASE : address & (size - 1);
        if (at + bytes > size) return -1;
        if (fast)
            touch(memory.fast + at, address, bytes, write, value);
        else if (!write)
            touch(const_cast<uint8_t *>(board ? memory.board->rom : memory.rom) + at, address, bytes, false, value);
        return 0;
    }
    // How far the bus is certain, and the first clock it is free in.
    const int certain = std::min(agnus.steady(MOST_CLOCKS), static_cast<int>(quiet - late));
    if (static_cast<int>(clocks) > certain || agnus.blitter.running() || agnus.blitter.lingers()) return -1;
    // An Amiga 1200's CPU has had this clock already.
    uint32_t had = aga && ahead_at == agnus.now + clocks;
    // The present one is there for the taking, or not.
    if (clocks == 0 && !ahead_at) had = bus.owner != OWNER_FREE;
    const uint32_t waited = clocks + had ? had + agnus.planes_in_a_row(clocks + had) : 0, at = clocks + waited;
    if (static_cast<int>(at) > certain) return -1;
    if (where == Place::Chip) {
        const uint32_t place = address & (memory.chip_size - 1);
        // A word some plane still has to fetch.
        if (place + bytes > memory.chip_size || (write && agnus.will_fetch_from(place, at, memory.chip_size))) return -1;
        data_ahead = touch(memory.chip + place, address, bytes, write, value);
    } else if (where == Place::Slow) {
        const uint32_t place = address - SLOW_BASE;
        if (place + bytes > memory.slow_size) return -1;
        data_ahead = touch(memory.slow + place, address, bytes, write, value);
    } else {
        // DMACONR, the beam, the ports, SERDATR, INTENAR and INTREQR stay as they are, or go on as the beam does.
        const uint16_t reg = address & 0x1fe;
        if (where != Place::Custom || write) return -1;
        uint16_t word;
        switch (reg) {
        case 0x002: word = dmaconr(); break;
        case 0x004: case 0x006: word = beam_ahead(reg, at); break;
        case 0x00a: word = position(ports[0]); break;
        case 0x00c: word = position(ports[1]); break;
        case 0x016: case 0x01c: case 0x01e: word = paula.read(reg); break;
        case 0x018: word = paula.serial(); break;
        default: return -1;
        }
        data_ahead = word;
        value = bytes == 2 ? word : address & 1 ? word & 0xff : word >> 8;
    }
    owners[agnus.h + at] = OWNER_CPU;
    ahead_at = agnus.now + at;
    return static_cast<int>(waited);
}

RR_INTO_CALLER int32_t Machine::word_ahead(const RrMemory &memory, uint32_t address, uint32_t clocks) {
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

// After those clocks, which this runs.
RR_APART uint32_t Machine::access_now(const RrMemory &memory, uint32_t address, uint32_t clocks, uint32_t bytes, bool write, RrAccess &with) {
    address &= 0xffffff;
    const Place where = place(memory, address);
    uint32_t waited = 0;
    // Those clocks and the wait in one go.
    if ((where == Place::Chip || where == Place::Custom || where == Place::Slow) && clocks && quiet - late > clocks) {
        const bool blits = agnus.blitter.running();
        if (blits ? !ahead_at && agnus.steady(MOST_CLOCKS) > static_cast<int>(clocks) : agnus.calm(MOST_CLOCKS) > static_cast<int>(clocks)) {
            // The last of them can be an Amiga 1200's CPU's own already.
            const uint32_t had = aga && ahead_at == agnus.now + clocks;
            const uint32_t done = advance(memory, MOST_CLOCKS, true, clocks + had), some = std::min(done, clocks);
            clocks -= some, waited = done - some;
            went_ahead();
        }
    }
    run_some(memory, clocks);
    waited += wait(memory, met(where, address, write));
    // The 68EC020 sees at once what its access changes.
    if (!aga) with.state = state() | (address < 0xa00000 ? still() << 8 : 0);
    uint32_t &value = with.value;
    if (where == Place::Board && bytes == 4) {
        value = board_access(memory, address, bytes, write, value);
    } else if (write) {
        if (bytes == 4) put(memory, where, address, static_cast<uint16_t>(value >> 16), false);
        put(memory, where, bytes == 4 ? address + 2 : address, static_cast<uint16_t>(value), bytes == 1);
    } else {
        const uint32_t high = bytes == 4 ? get(memory, where, address, false) : 0u;
        value = high << 16 | get(memory, where, bytes == 4 ? address + 2 : address, bytes == 1);
    }
    if (bytes == 4 && where == Place::Chip) on_bus(static_cast<uint16_t>(value >> 16));
    if (aga) with.state = state() | still() << 8;
    return waited;
}

// A read or a write of RAM: 1, 2 or 4 bytes. Returns what stays on the bus: of a long, which has 32 lines, the word on the high ones.
RR_INTO_CALLER uint16_t Machine::touch(uint8_t *ram, uint32_t address, uint32_t bytes, bool write, uint32_t &value) {
    if (write) {
        if (bytes == 1) return *ram = static_cast<uint8_t>(value), static_cast<uint16_t>((value & 0xff) * 0x101);
        if (bytes == 4) *ram++ = static_cast<uint8_t>(value >> 24), *ram++ = static_cast<uint8_t>(value >> 16);
        ram[0] = static_cast<uint8_t>(value >> 8), ram[1] = static_cast<uint8_t>(value);
        return static_cast<uint16_t>(bytes == 4 ? value >> 16 : value);
    }
    if (bytes == 1) {
        value = *ram, ram -= address & 1;
        return static_cast<uint16_t>(ram[0] << 8 | ram[1]);
    }
    const auto word = [](const uint8_t *at) { return static_cast<uint16_t>(at[0] << 8 | at[1]); };
    value = word(ram);
    if (bytes == 2) return static_cast<uint16_t>(value);
    value = value << 16 | word(ram + 2);
    return static_cast<uint16_t>(value >> 16);
}

// CIA A sits on the low half of the bus and answers when A12 is 0, CIA B on the high half when A13 is 0. A half where
// nobody answers reads all ones; the CPU knows what else can be there.
uint16_t Machine::cia_read(uint32_t address, bool byte) {
    const auto reg = static_cast<uint8_t>(address >> 8 & 15);
    const bool low = !byte || (address & 1), high = !byte || !(address & 1);
    uint16_t word = 0xffff;
    // The drive's answers come from the time, when somebody asks.
    if (reg == 0) cia[0].outside[0] = static_cast<uint8_t>((cia[0].outside[0] & 0xc3) | (disk.status(agnus.now) & 0x3c));
    if (!(address & 0x1000) && low) word = static_cast<uint16_t>((word & 0xff00) | cia[0].read(reg));
    if (!(address & 0x2000) && high) word = static_cast<uint16_t>((word & 0x00ff) | cia[1].read(reg) << 8);
    // Reading ICR lets the interrupt line go; any other register is only looked at.
    if (reg == 13) settle();
    return word;
}

void Machine::cia_write(const RrMemory &memory, uint32_t address, uint16_t value) {
    const auto reg = static_cast<uint8_t>(address >> 8 & 15);
    settle();
    if (!(address & 0x1000)) {
        cia[0].write(reg, static_cast<uint8_t>(value));
        if (!(reg & 1)) follow_pads();       // port A and its directions
        if (memory.board && memory.board->overlay_ends && !(cia[0].pins(0) & 1)) overlay_over = true;
    }
    if (!(address & 0x2000)) {
        cia[1].write(reg, static_cast<uint8_t>(value >> 8));
        if ((reg == 1 || reg == 3) && !(memory.board && memory.board->no_drive)) disk.control(agnus.now, memory.disk, cia[1].pins(1));
    }
}

// The RESET instruction pulls the line that starts every chip again. The beam, the keyboard and the drive go on as they were.
void Machine::restart(const RrMemory &memory) {
    settle();
    for (const uint16_t reg : {0x09a, 0x09c, 0x096, 0x09e}) custom_write(memory, reg, 0x7fff);
    for (const uint16_t reg : {0x024, 0x034, 0x100, 0x180}) custom_write(memory, reg, 0);
    for (int n = 0; n < 2; n++) {
        Cia fresh{n == 1};
        std::copy_n(cia[n].outside, 2, fresh.outside);
        fresh.like_vamiga = cia[n].like_vamiga;
        cia[n] = fresh;
    }
    if (memory.board) {
        if (memory.board->overlay_ends) overlay_over = false;
        memory.board->reset(memory.board->self, agnus.now);
        board_asks = memory.board->interrupt(memory.board->self);
    }
    if (!(memory.board && memory.board->no_drive)) disk.control(agnus.now, memory.disk, cia[1].pins(1));
    if (agnus.like_vamiga) from_the_top(memory);
    follow_pads();
}

// What vAmiga's RESET does beyond that: every chip and the keyboard as when they get their power, and the beam at the top of a new frame.
RR_APART void Machine::from_the_top(const RrMemory &memory) {
    draw(memory);
    for (Cia &one : cia) one.count_from_zero();
    Agnus first;
    if (aga) first.make_alice();
    if (is_ntsc) first.make_ntsc();
    first.now = agnus.now, first.like_vamiga = true;
    Denise blank;
    blank.ecs = denise.ecs, blank.like_vamiga = denise.like_vamiga;
    Lisa dark;
    dark.habits = lisa.habits;
    Paula silent;
    silent.prompt = paula.prompt, silent.like_vamiga = paula.like_vamiga, silent.buttons = paula.buttons;
    Keyboard asleep{false};
    asleep.like_vamiga = keyboard.like_vamiga;
    agnus = first, denise = blank, lisa = dark, paula = silent, keyboard = asleep, bus = Bus{};
    frames++, frame_lines = undrawn_line + 1;
    undrawn = heard = 0, undrawn_from = undrawn_line = 0, remembered = true, missed = 0, window_news = 2, ahead_at = 0, begun_again = true;
}

void Machine::follow_pads() {
    for (int n = 0; n < 2; n++) {
        Pad &pad = pads[n];
        if (!pad.there) continue;
        const int output = paula.pot_pins() >> (8 + 4 * n) & 3;      // OUTLX and DATLX, OUTRX and DATRX
        pad.lines(output == 2, cia[0].drives_high(6 + n), paula.like_vamiga);
        const uint8_t red = static_cast<uint8_t>(0x40 << n);
        const uint16_t mode = static_cast<uint16_t>(0x100 << 4 * n), blue = static_cast<uint16_t>(0x400 << 4 * n);
        cia[0].outside[0] = static_cast<uint8_t>(pad.pin6_low() ? cia[0].outside[0] & ~red : cia[0].outside[0] | red);
        paula.buttons = static_cast<uint16_t>((paula.buttons & ~(mode | blue)) | (pad.pin5_low() ? mode : 0) | (pad.pin9_low() ? blue : 0));
    }
}

// ---- the custom registers

// What VPOSR and VHPOSR show. Observed on vAmiga: five clocks ahead of the beam, the line two clocks later than the clock's return to 0.
uint16_t Machine::beam_ahead(uint16_t reg, uint32_t clocks) const {
    uint32_t v = agnus.v, h = agnus.h + clocks + 5;
    if (h >= agnus.clocks()) {
        h -= agnus.clocks();
        if (h >= 2) v = v + 1 < agnus.lines() ? v + 1 : 0;
    }
    if (agnus.waits_for_genlock) v = agnus.line_held(), h = 0;
    return static_cast<uint16_t>(reg == 0x006 ? v << 8 | h : agnus.long_frame() << 15 | (aga ? 0x2300u : 0x2000u) | agnus.long_line() << 7 | v >> 8);
}

uint16_t Machine::custom_read(const RrMemory &memory, uint16_t reg) {
    switch (reg) {
    case 0x002:
        if (agnus.blitter.zero_waits()) agnus.blitter.pay({memory.chip, memory.chip_size});
        return dmaconr();
    case 0x004: case 0x006: return beam_ahead(reg, 0);
    case 0x00a: return position(ports[0]);
    case 0x00c: return position(ports[1]);
    case 0x00e: draw(memory); return aga ? lisa.collisions() : denise.collisions();
    case 0x010: case 0x012: case 0x014: case 0x016: case 0x01c: case 0x01e: settle(); return paula.read(reg);
    case 0x018: return paula.serial();
    case 0x01a: return disk.read_byte(agnus.now, memory.disk, agnus.disk_dma());
    case 0x008: return 0;
    // DENISEID, or LISAID: the first Denise has none.
    case 0x07c: return aga ? 0x00f8 : denise.ecs ? 0xfffc : 0xffff;
    // A register that only takes writes gives what the last owner of the bus left on it, and takes that as a write: strobes such as
    // COPJMP1 are often read.
    default: {
        if (aga && reg >= 0x180 && reg <= 0x1be) {
            draw(memory);
            if (lisa.colours_are_read()) return lisa.colour_read(reg);
        }
        const uint16_t word = last_on_bus(memory);
        custom_write(memory, reg, word);
        return word;
    }
    }
}

void Machine::custom_write(const RrMemory &memory, uint16_t reg, uint16_t value) {
    if (agnus.blitter.owes()) agnus.blitter.pay({memory.chip, memory.chip_size});
    agnus.write(reg, value);
    if (hears(reg)) hear(memory, {agnus.h, reg, value, false});
    if (Paula::hears(reg)) settle(), sound_requests(paula.write(reg, value));
    if (reg == 0x024) {
        settle();
        // A transfer of no words is over at once: an Amiga 1200's CPU sees its interrupt in the same clock.
        (aga ? paula.intreq : disk_news) |= disk.write_length(agnus.now, memory.disk, value, words_align());
        disk_requests();
    }
    if (reg == 0x1c0 || reg == 0x1dc) settle();
    if (reg == 0x07e) disk.write_sync(value);
    if (reg == 0x034) follow_pads();
    if (reg == 0x036) preset(ports[0], value), preset(ports[1], value);
}

}  // namespace rr_chips
