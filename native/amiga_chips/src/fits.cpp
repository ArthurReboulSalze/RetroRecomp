// Whether a machine that comes from outside (a match's image from another PC, a quick state's file) may be run. Original code (MIT).
//
// A snapshot is a copy of the machine's bytes, so its loader believes them. Each chip says here what it relies on, field by field where it matters:
// what it uses as the place in an array, as a count, as the length of a shift or as a choice, and what was fixed when the machine was switched on.
// A field that is not named may hold anything: it is a register or a word of the program's, and a chip takes any of those. That a machine passes
// says that running it stays inside its own memory and that its frame ends; not that a real Amiga could ever have been in that state.
//
// `now`: the machine that would take its place, for what never changes. The host takes snapshots between two frames, when the machine owes nothing
// (`Machine::run` with 0 clocks), and what follows from that is asked too.
#include "amiga.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <type_traits>

namespace rr_chips {
namespace {

// A bool or an enumeration of another value than its own is not to be read as one: its byte is.
template <class T> unsigned byte_of(const T &field) {
    static_assert(sizeof(T) == 1);
    uint8_t byte;
    std::memcpy(&byte, &field, 1);
    return byte;
}
template <class... Flags> bool flags(const Flags &...of) {
    static_assert((std::is_same_v<Flags, bool> && ...));
    return ((byte_of(of) <= 1) && ...);
}
template <class E> bool up_to(const E &field, E last) { return byte_of(field) <= static_cast<unsigned>(last); }
// `now` counts from the machine's start, one clock at a time: this is some thousand years. Sums with it never wrap.
bool a_time(uint64_t now) { return now < uint64_t{1} << 60; }
// The writes a drawing chip still has to take up are due from now on, and soon: their places in a stretch of pixels come from it.
template <class Pending> bool due(const Pending *pending, int waiting, int room, uint64_t now) {
    return waiting >= 0 && waiting <= room && std::all_of(pending, pending + waiting, [=](const Pending &one) { return one.at >= now && one.at - now < 64; });
}

// A chip looks for a write that waits from `soonest` on: one before it would be found when its place has gone by. (An earlier `soonest` only makes it look.)
template <class Pending> bool overlooked(const Pending *pending, int waiting, uint64_t soonest) {
    return std::any_of(pending, pending + waiting, [=](const Pending &one) { return one.at < soonest; });
}

}  // namespace

bool Blitter::fits() const {
    if (!flags(is_running, is_busy, is_zero, after, zero_shown, alone, d_full, carry, negative, dot_done)) return false;
    // Its words are only owed where that is built in; a machine that has settled owes none.
    if (debt || lead > 2 || tail > 2 || step > 6) return false;
    // A blit ends when it has come to its size.
    return !is_running || (registers.width && registers.width <= 2048 && registers.height && registers.height <= 32768 && x < registers.width && y <= registers.height);
}

bool Copper::fits() const {
    return flags(danger, moved, active, skip) && odd <= 1 && (which == 0 || which == 1) && up_to(state, State::NextLine);
}

bool Agnus::fits(const Agnus &now_there) const {
    if (byte_of(aga) != byte_of(now_there.aga) || byte_of(blitter.alice) != byte_of(now_there.blitter.alice) || byte_of(like_vamiga) != byte_of(now_there.like_vamiga)) return false;
    if (!flags(hold_blitter, waits_for_genlock, by_copper, is_long_line, is_long, last_was_long, no_limits, window_open, fetch_wanted, fetch_allowed, fetch_edge, fetch_enabled,
               sprites_barred, window_opened, fetch_ends, fetching, silent, stop_asked, last_unit, cut_short, disk_to_ram)) return false;
    for (const Sprite &s : sprite)
        if (!flags(s.on, s.doubled)) return false;
    // The beam: `h` is a place in `Machine::owners`, and so is every clock before the two ends.
    if (!a_time(now) || h >= MOST_CLOCKS || v > 0x7ff || htotal > 0xff || vtotal > 0x7ff || vbstop > 0x7ff) return false;
    if (clocks_now < 16 || clocks_now > MOST_CLOCKS || !lines_now || lines_now > 0x801 || (blocked_now != UINT16_MAX && blocked_now != clocks_now - 3)) return false;
    if (steady_end < 0 || steady_end > clocks_now || calm_end < 0 || calm_end > clocks_now) return false;
    // The writes that wait. One that starts a blit never does: it would ask for a place more than there is.
    if (waiting < 0 || waiting > static_cast<int>(std::size(pending))) return false;
    for (int n = 0; n < waiting; n++)
        if (pending[n].reg >= 0x040 && pending[n].reg <= 0x074) return false;
    // The fetch units: which plane is fetched when, and the bit for each clock with one.
    if ((unit_last != 7 && unit_last != 15 && unit_last != 31) || fetch_clock > 31 || planes_fetched > 8) return false;
    if (per_plane != 1 && per_plane != 2 && per_plane != 4 && per_plane != 8 && per_plane != 16 && per_plane != 32) return false;
    for (int at = 0; at < 32; at++)
        if (unit[at] > (aga ? 8 : 6) || (fetches >> at & 1) != (unit[at] != 0)) return false;
    for (const uint8_t words : {plane_words, sprite_words})
        if (words != 1 && words != 2 && words != 4) return false;
    return sound_wanted <= 15 && disk_wanted <= 3 && blitter.fits() && copper.fits();
}

bool Denise::fits(const Denise &now_there) const {
    if (byte_of(ecs) != byte_of(now_there.ecs) || byte_of(like_vamiga) != byte_of(now_there.like_vamiga)) return false;
    if (!flags(ready[0], ready[1], window_open, planes_seen, planes_come)) return false;
    for (const Sprite &s : sprite)
        if (!flags(s.attached, s.armed)) return false;
    if (!up_to(resolution, Resolution::Super) || !up_to(fine[0], Resolution::Super) || !up_to(fine[1], Resolution::Super)) return false;
    if (!a_time(now) || coming_next >= std::size(coming) || !due(pending, waiting, std::size(pending), now)) return false;
    if (overlooked(pending, waiting, soonest)) return false;
    // What a converter holds of a pixel is three bits for each playfield, a place among eight colours.
    if ((lane[0] | lane[1]) & 0x8888888888888888) return false;
    // The words of the planes on their way are named by their place.
    return std::all_of(pending, pending + waiting, [this](const Pending &one) { return one.reg != 0x110 || one.value < std::size(coming); });
}

bool Lisa::fits(const Lisa &now_there) const {
    if (habits != now_there.habits || !flags(window_open, planes_seen)) return false;
    for (const Sprite &s : sprite)
        if (!flags(s.attached, s.armed) || s.shown > 3) return false;
    // A converter's pixel: one of the 64 it holds.
    for (const Converters &c : set)
        if (!flags(c.ready, c.empty) || c.slow > 2 || (!c.empty && c.age >> c.slow >= 64)) return false;
    // Between two clocks she is at the start of one (`sub`).
    if (sub || slow > 2 || paints > std::size(paint) || latch >= std::size(coming) || coming_next >= std::size(coming)) return false;
    if (!a_time(now) || !due(pending, waiting, std::size(pending), now)) return false;
    if (overlooked(pending, waiting, soonest)) return false;
    return std::all_of(pending, pending + waiting, [this](const Pending &one) { return one.reg != 0x110 || one.words < std::size(coming); });
}

bool Paula::fits(const Paula &now_there) const {
    if (byte_of(prompt) != byte_of(now_there.prompt) || byte_of(like_vamiga) != byte_of(now_there.like_vamiga)) return false;
    for (const Channel &c : channel)
        if (!flags(c.wants, c.began_again) || !up_to(c.state, State::SecondWord) || c.loudness > 64) return false;
    return a_time(now) && waiting >= 0 && waiting <= static_cast<int>(std::size(pending)) && level_now <= 6;
}

bool Sound::fits(const Sound &now_there) const {
    // The filters' numbers follow from the rates, and those never change.
    if (rate != now_there.rate || clock_rate != now_there.clock_rate || byte_of(fixed_filter) != byte_of(now_there.fixed_filter) || fixed_step != now_there.fixed_step ||
        output_step != now_there.output_step || std::memcmp(light, now_there.light, sizeof light) || std::memcmp(few, now_there.few, sizeof few) ||
        std::memcmp(lots, now_there.lots, sizeof lots)) return false;
    if (!flags(silent, with_light) || owed || (counted != clock_rate && counted != CLOCK_RATE && counted != CLOCK_RATE_NTSC) || phase >= counted || clocks > counted || unseen > clocks) return false;
    for (const int level : given)
        if (level < -65536 || level > 65536) return false;
    for (const Filters &side : at)
        for (const double level : side.of)
            if (!std::isfinite(level) || std::abs(level) > 1e12) return false;
    return true;
}

bool Cia::fits(const Cia &now_there) const {
    if (settling != now_there.settling || !flags(like_vamiga)) return false;       // `like_vamiga` goes with what is in the port
    for (const Timer *t : {&a, &b})
        if (!flags(t->toggled, t->pin, t->falls)) return false;
    return flags(events.is_held, events.stopped, events.matching, line, told, marked);
}

bool Keyboard::fits(const Keyboard &now_there) const {
    if (byte_of(like_vamiga) != byte_of(now_there.like_vamiga) || !flags(starts, overflow, light, is_bad) || !up_to(state, State::Idle)) return false;
    // The bit it sends is a place in the code; after the last one it only waits for the clock line to rise.
    if (state == State::Sending && (bits > 8 || (bits == 0 && wait > BIT - RISE))) return false;
    return count >= 0 && count <= static_cast<int>(std::size(typed));
}

bool Disk::fits(const Disk &now_there, const RrDisk *disk, uint8_t wanted) const {
    if (byte_of(like_vamiga) != byte_of(now_there.like_vamiga) || !flags(written, in, is_protected, motor, selected, changed, half, ready) || !up_to(state, State::Write)) return false;
    if ((byte_of(in) && !disk) || cylinder >= RR_DISK_TRACKS / 2 || side > 1 || angle >= REVOLUTION || at >= track_length(disk)) return false;
    // The buffer has room for three words: for those a transfer to the disk has asked for (`wanted`, by Agnus), and for one more of a transfer from it.
    return filled <= 3 && bits < 16 && (state != State::Write || filled + wanted <= 3) && (state != State::Read || filled < 3 || bits < 8);
}

bool Pad::fits() const { return flags(there, serial, clock) && place <= 8; }

bool Machine::fits(const Machine &now, const RrMemory &memory) const {
    if (byte_of(aga) != byte_of(now.aga) || byte_of(begun_again) > 1 || byte_of(is_ntsc) != byte_of(now.is_ntsc) || byte_of(has_sound) != byte_of(now.has_sound) || clocks_drawn != now.clocks_drawn || byte_of(by_clock) != byte_of(now.by_clock)) return false;
    if (!flags(frame_over, overlay_over, remembered, data_owed, board_asks) || (byte_of(board_asks) && !memory.board)) return false;
    // Nothing is owed between two frames.
    if (frame_ends_by <= agnus.now || frame_ends_by - agnus.now > LONGEST_FRAME) return false;
    if (quiet || late || data_owed || ahead_at || tick > 5 || missed > Agnus::CPU_PATIENCE || samples > memory.sample_room) return false;
    if (!agnus.fits(now.agnus) || !denise.fits(now.denise) || !lisa.fits(now.lisa) || !paula.fits(now.paula) || !cia[0].fits(now.cia[0]) || !cia[1].fits(now.cia[1]) ||
        !keyboard.fits(now.keyboard) || !disk.fits(now.disk, memory.disk, agnus.disk_wants()) || !sound.fits(now.sound) || !pads[0].fits() || !pads[1].fits()) return false;
    // The clocks of the line that are not drawn yet end with the present one, or before it, and the writes in them come in their order.
    if (heard > WRITES || undrawn > MOST_CLOCKS) return false;
    // A write that waits is in a clock not drawn yet: with the present one only remembered there is none, and the row would be drawn a clock too long.
    if (heard && !undrawn && remembered) return false;
    if (undrawn ? undrawn_from + undrawn != agnus.h + remembered : remembered && undrawn_from > agnus.h + 1) return false;
    uint32_t before = undrawn ? undrawn_from : agnus.h;
    for (int n = 0; n < heard; before = writes[n++].h)
        if (writes[n].h < before || writes[n].h > agnus.h || !flags(writes[n].by_bus, writes[n].fetched)) return false;
    // The clock of a word for the first plane is drawn with it: nothing else comes in that clock, nor the word on the bus now.
    for (int n = 1; n < heard; n++)
        if (writes[n - 1].by_bus && writes[n - 1].h == writes[n].h) return false;
    if (heard && !remembered && writes[heard - 1].by_bus && writes[heard - 1].h == agnus.h) return false;
    return true;
}

}  // namespace rr_chips
