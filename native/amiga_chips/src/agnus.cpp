// Agnus: see agnus.h (MIT).
#include "agnus.h"

#include <iterator>
#include <utility>

namespace rr_chips {
namespace {

constexpr uint16_t DMAEN = 0x0200, BPLEN = 0x0100, COPEN = 0x0080, BLTEN = 0x0040, BLTPRI = 0x0400, SPREN = 0x0020, DSKEN = 0x0010;
// Lines of a long frame. NTSC has lines of 227 and 228 clocks in turn.
constexpr uint16_t PAL_LINES = 313, NTSC_LINES = 263;
// The shortest line that still has its four refresh slots.
constexpr uint16_t FEWEST_CLOCKS = 16;
// BEAMCON0 (ECS): PAL lines and frames; lines of the programmed length and frames of the programmed height; no long lines in NTSC;
// the vertical blanking is the programmed one; bitplane fetches may begin and end anywhere in the line.
constexpr uint16_t GENLOCK = 0x0002;       // BPLCON0
constexpr uint16_t BEAM_PAL = 0x0020, VARBEAM = 0x0080, NO_LONG_LINES = 0x0800, VARVB = 0x1000, HARD_OFF = 0x4000;
// BPLCON0: long frames and short ones in turn; super high and high resolution.
constexpr uint16_t LACE = 0x0004, SUPER_FETCH = 0x0040, HIGH_FETCH = 0x8000;
// FMODE: scan doubling of the sprites whose position has bit 7.
constexpr uint16_t SSCAN2 = 0x8000;
// Where the hardware lets bitplane fetches begin, and where it ends them.
constexpr uint16_t FETCH_FIRST = 0x18, FETCH_LAST = 0xd8;
// Not registers: DDFSTRT is being changed; Alice's fetch units take up BPLCON0's resolution, two clocks after the write; the Blitter begins.
constexpr uint16_t NO_START = 0x1092, NEW_RESOLUTION = 0x1100, START_BLIT = 0x1058;
// INTREQ: a new frame, a blit done.
constexpr uint16_t VERTICAL_BLANK = 0x0020, BLIT_DONE = 0x0040;
// First line of sprite DMA, PAL and NTSC.
constexpr uint16_t SPRITE_LINE = 25, SPRITE_LINE_NTSC = 19;
// From this clock on the sprites' comparators look at the next line.
constexpr uint16_t SPRITE_NEXT = 0xe1;

// The plane fetched at each clock of a fetch unit (0: none), in low, high and super high resolution.
constexpr uint8_t FETCHES[3][8] = {{0, 4, 6, 2, 0, 3, 5, 1}, {4, 2, 3, 1, 4, 2, 3, 1}, {2, 1, 2, 1, 2, 1, 2, 1}};
// Alice's eight planes.
constexpr uint8_t ALL_PLANES[8] = {8, 4, 6, 2, 7, 3, 5, 1};

int resolution_of(uint16_t con0) { return con0 & SUPER_FETCH ? 2 : con0 & HIGH_FETCH ? 1 : 0; }

void set_high(uint32_t &pointer, uint16_t value) { pointer = ((pointer & 0xffff) | uint32_t{value} << 16) & POINTER_MASK; }
void set_low(uint32_t &pointer, uint16_t value) { pointer = ((pointer & 0xffff0000) | value) & POINTER_MASK; }
void set_half(uint32_t &pointer, uint16_t reg, uint16_t value) { reg & 2 ? set_low(pointer, value) : set_high(pointer, value); }

}  // namespace

bool Agnus::dma(uint16_t channel) const { return (dmacon & (DMAEN | channel)) == (DMAEN | channel); }
bool Agnus::copper_dma() const { return dma(COPEN); }
bool Agnus::bitplane_dma() const { return dma(BPLEN); }
bool Agnus::disk_dma() const { return dma(DSKEN); }
bool Agnus::interlaced() const { return bplcon0 & LACE; }

void Agnus::measure() {
    const bool pal = beamcon0 & BEAM_PAL;
    if (beamcon0 & VARBEAM) {
        lines_now = static_cast<uint16_t>(vtotal + 1 + (is_long && interlaced()));
        clocks_now = static_cast<uint16_t>(std::max<int>(htotal + 1, FEWEST_CLOCKS) + is_long_line);
        sprite_next = clocks_now - 2;
    } else {
        lines_now = static_cast<uint16_t>((pal ? PAL_LINES : NTSC_LINES) - !is_long);
        clocks_now = PAL_CLOCKS + is_long_line;
        sprite_next = SPRITE_NEXT;
    }
    last_refresh = cut_short ? UINT16_MAX : static_cast<uint16_t>(clocks_now - 1);
    blocked_now = clocks_now & 1 ? static_cast<uint16_t>(clocks_now - 3) : UINT16_MAX;
    sprite_first = beamcon0 & VARVB ? vbstop : pal ? SPRITE_LINE : SPRITE_LINE_NTSC;
    no_limits = beamcon0 & HARD_OFF;
}

// What a fetch unit does in each of its clocks: BPLCON0 and, in Alice, FMODE say it.
void Agnus::plan_fetches() {
    int planes = bplcon0 >> 12 & 7;
    const uint8_t *order;
    if (aga) {
#if RR_CHIPS_MODEL != 500
        plane_words = WORDS[fmode & 3], sprite_words = WORDS[fmode >> 2 & 3];
#endif
        planes |= bplcon0 >> 1 & 8;
        const int period = (8 >> resolution_of(resolution)) * plane_words;
        // The planes that fit are the new resolution's at once.
        if (planes > std::min((8 >> resolution_of(bplcon0)) * plane_words, 8)) planes = 0;
        order = period == 2 ? FETCHES[2] : period == 4 ? FETCHES[1] : ALL_PLANES;
        per_plane = static_cast<uint8_t>(period);
    } else {
        const int kind = resolution_of(bplcon0);
        if (kind == 0)
            planes = planes > 6 ? 4 : planes;
        else if (planes > (kind == 1 ? 4 : 2))
            planes = 0;
        order = FETCHES[kind];
        per_plane = static_cast<uint8_t>(8 >> kind);
    }
    planes_fetched = static_cast<uint8_t>(planes);
    const auto begun = static_cast<uint8_t>(h - units_from), was_last = std::exchange(unit_last, static_cast<uint8_t>(std::max<int>(per_plane, 8) - 1));
    // Units that change length in the middle of a line stand where they would, had the fetch begun with them (observed on vAmiga). The next
    // clock of theirs is this one, or the one after it where this one has been.
    if (aga && fetching && was_last != unit_last) {
        const int next = h + (fetch_clock != (begun & was_last));
        fetch_clock = static_cast<uint8_t>(next - units_from) & unit_last;
        // The line's last one is the one that begins at DDFSTOP or after it.
        if (!no_limits) last_unit = stop_asked && next - fetch_clock >= fetch_stop;
    }
    fetches = 0;
    for (int at = 0; at < 32; at++) {
        const int place = at % per_plane;
        unit[at] = place < 8 && order[place] <= planes ? order[place] : uint8_t{0};
        if (unit[at]) fetches |= 1u << at;
    }
}

Bus Agnus::clock(ChipRam ram) {
    if (blitter.owes()) blitter.pay(ram);
    now++;
    raised = raised_next[0], raised_next[0] = raised_next[1], raised_next[1] = 0;
    h++;
    if (h >= clocks_now) {
        // Observed on vAmiga: a fetch unit counts one position more than a short line has (what it would fetch there is lost) and
        // goes on into the next line; the comparators of DDFSTRT and DDFSTOP see two positions more.
        // Long lines have that position, so theirs is one more.
        const bool odd = clocks_now & 1;
        const uint16_t past = clocks_now + 1;
        if (odd) fetch_step();
        fetch_limits(past);
        if (fetch_edge && fetch_start == past && !fetching && fetch_enabled) begin_fetching();
        // Alice's long units end with the line (observed on vAmiga).
        if (unit_last > 7) fetching = false, last_unit = false;
        h = 0, units_from = -fetch_clock & 31;
        next_line();
    }
    dmacon_before[0] = dmacon_before[1], dmacon_before[1] = dmacon;
    if (waiting > 0) apply_pending();
    if (h == sprite_next) sprite_edges();
    const int number = fetch_step();
    Bus bus;
    if (number) {
        bus = fetch_plane(ram, number);
        // An early or late fetch takes the slot of a refresh.
        if (h == 1) bus = {}, bus.owner = OWNER_REFRESH;
    } else if (h == last_refresh || (h <= 0x05 && (h & 1))) {
        bus.owner = OWNER_REFRESH;
    } else if (h <= 0x33 && (h & 1)) {
        if (h >= 0x15) {
            if (!sprites_barred) bus = sprite_slot(ram);
        } else if (h >= 0x0d) {
            bus = sound_slot(ram);
        } else if (disk_wanted) {
            bus = disk_slot(ram);
        }
    }
    if (copper.may_act(*this)) {
        if (bus.owner == OWNER_FREE)
            bus = copper_slot(ram);
        else
            copper.passed_over(*this, h);
    }
    if (blitter.running()) {
        const bool working = blitter.before_last_write();
        const Bus blit = blitter_slot(ram, bus.owner == OWNER_FREE && dma(BLTEN) && !holds_blitter());
        if (bus.owner == OWNER_FREE) bus = blit;
        if (working && !blitter.before_last_write()) raised_next[1] = BLIT_DONE, restless();
    } else {
        blitter.rest();
    }
    return bus;
}

int Agnus::leap(ChipRam ram, int count, Leap &leap) {
    raised = 0;
    if (blitter.running()) {
        fetch_edge = window_opened = false;
        if (fetching) sprites_barred = true;
        return leap_with_blitter(ram, count, leap);
    }
    blitter.rest();
    const uint16_t first = h;
    uint16_t end = static_cast<uint16_t>(h + count);
    // The clock a CPU that waits can have at the earliest.
    const int waits_from = leap.missed ? first + std::max(1, leap.before) : MOST_CLOCKS;
    leap.last = {};
    while (h != end) {
        if (int even = steady(end - h); even > 0) {
            // A CPU that waits has the first clock behind the bitplanes' row.
            if (const int from = std::max(1, waits_from - h); from <= even)
                if (const int had = from + static_cast<int>(planes_in_a_row(static_cast<uint32_t>(from))); had <= even) even = had, end = static_cast<uint16_t>(h + even);
            fmode ? leap_by_units<false>(ram, even, leap) : leap_by_units<true>(ram, even, leap);
            // The last clock's word is not for the list, any other is.
            if (h != end)
                leap.last = {};
            else if (leap.last.owner != OWNER_FREE)
                leap.words--;
            continue;
        }
        // A clock some comparator of the bitplanes is due in, or refresh.
        h++;
        const int number = fetch_step();
        Bus bus;
        if (number) {
            bus = fetch_plane(ram, number);
            if (h == 1) bus = {}, bus.owner = OWNER_REFRESH;
        } else if (h == last_refresh || (h <= 0x05 && (h & 1))) {
            bus.owner = OWNER_REFRESH;
        }
        if (bus.owner == OWNER_FREE) {
            if (h >= waits_from) break;
            continue;
        }
        leap.owners[h] = bus.owner;
        if (bus.owner != OWNER_REFRESH) leap.data = bus.data, leap.data_h = h;
        if (h == end)
            leap.last = bus;
        else if (bus.owner != OWNER_REFRESH)
            *leap.words++ = {h, bus.reg, bus.data, true, true, bus.all};
    }
    now += static_cast<uint64_t>(h - first);
    return h - first;
}

// Steady clocks with a Blitter that stands still: the bitplanes' words, by their places in the units.
template <bool one> RR_APART void Agnus::leap_by_units(ChipRam ram, int count, Leap &leap) {
    fetch_edge = window_opened = false;
    const uint16_t end = static_cast<uint16_t>(h + count);
    if (fetching) {
        sprites_barred = true;
        Word *to = leap.words;
        uint8_t *const owners = leap.owners;
        const unsigned past = fetch_clock + static_cast<unsigned>(count);
        const uint16_t base = static_cast<uint16_t>(h + 1 - fetch_clock);
        // A unit of 8 or 16 clocks is in the table more than once.
        uint32_t slots = fetches & (~0u << fetch_clock);
        for (unsigned begin = 0;; begin += 32, slots = fetches) {
            if (begin + 32 > past) slots &= (1u << (past - begin)) - 1;
            for (; slots; slots &= slots - 1) {
                const int at = std::countr_zero(slots);
                const Bus word = plane_word<one>(ram, unit[at] - 1, at & unit_last);
                const auto here = static_cast<uint16_t>(base + begin + static_cast<unsigned>(at));
                owners[here] = word.owner;
                *to++ = {here, word.reg, word.data, true, true, word.all};
                if (here == end) leap.last = word;
            }
            if (begin + 32 >= past) break;
        }
        if (to != leap.words) leap.data = to[-1].value, leap.data_h = to[-1].h;
        leap.words = to;
        fetch_clock = past & unit_last;
    }
    h = end;
}

// Nothing the bitplanes can still fetch in this line is what the blit writes.
bool Agnus::planes_apart(ChipRam ram) {
    if (!fetching) return true;
    const uint32_t now_of = blitter.area_number() << 11 | v;
    if (apart == now_of) return true;
    // A line's words, and with FMODE the ones before in their group.
    constexpr uint32_t LINE = 512, GROUP = 8;
    for (int n = 0; n < planes_fetched; n++) {
        const uint32_t from = plane[n] & static_cast<uint32_t>(ram.size - 1);
        if (from + LINE > ram.size || blitter.will_write(from & ~(GROUP - 1), from + LINE)) return false;
    }
    apart = now_of;
    return true;
}

// `leap_with_blitter` where the Blitter's words can wait.
RR_APART int Agnus::leap_owing(ChipRam ram, int count, Leap &leap) {
    const bool on = dma(BLTEN), greedy = dmacon & BLTPRI;
    bool granted = on && !holds_blitter();
    Blitter::Steps steps = blitter.steps_ahead();
    Word *words = leap.words;
    const int first = h, end = first + std::min(count, blitter.may_owe()), waits_from = leap.missed ? first + leap.before : MOST_CLOCKS;
    int at = first, slots = 0, clock = fetch_clock, data_at = 0, missed = leap.missed ? *leap.missed : 0;
    uint8_t owner;
    Bus last;
    while (true) {
        at++;
        const int number = fetching ? unit[clock] : 0;
        owner = OWNER_FREE;
        if (number) {
            last = plane_word(ram, number - 1, clock), owner = last.owner;
        } else if (granted) {
            slots++;
            if (steps.pass()) owner = OWNER_BLITTER;
        }
        clock = (clock + fetching) & unit_last;
        if (owner != OWNER_FREE) leap.owners[at] = owner, data_at = at;
        if (at == end || (at >= waits_from && owner == OWNER_FREE)) break;
        if (number) *words++ = {static_cast<uint16_t>(at), last.reg, last.data, true, true, last.all};
        if (at < waits_from) continue;
        missed = std::min(missed + 1, CPU_PATIENCE);
        granted = on && (greedy || missed < CPU_PATIENCE);
    }
    if (leap.missed) *leap.missed = static_cast<uint8_t>(missed);
    if (missed && at > waits_from) hold_blitter = missed >= CPU_PATIENCE;
    if (data_at) leap.data = last.data, leap.data_h = static_cast<uint16_t>(data_at), leap.data_owed = leap.owners[data_at] == OWNER_BLITTER;
    leap.words = words;
    leap.last = owner == last.owner ? last : Bus{};
    leap.last.owner = owner;
    fetch_clock = static_cast<uint8_t>(clock), h = static_cast<uint16_t>(at), now += static_cast<uint64_t>(at - first);
    blitter.owe(slots, steps);
    return at - first;
}

RR_APART_500 int Agnus::leap_with_blitter(ChipRam ram, int count, Leap &leap) {
    if (Blitter::OWING && blitter.can_owe(ram.size) && planes_apart(ram)) return leap_owing(ram, count, leap);
    const uint16_t first = h;
    const bool on = dma(BLTEN);
    bool granted = on && !holds_blitter();
    Bus last;
    while (true) {
        h++;
        const int number = fetching ? unit[fetch_clock] : 0;
        const bool gets_slot = !number && granted;
        bool done = false;
        if (number)
            last = plane_word(ram, number - 1, fetch_clock);
        else
            last = {};
        // Without a slot it stands still, but for the end of a blit.
        if (gets_slot || !blitter.fetches()) {
            const bool working = blitter.before_last_write();
            const Slot slot = blitter.slot(ram, gets_slot);
            if (!number && slot.kind >= RR_BLIT_TAKEN) last.owner = OWNER_BLITTER, last.address = slot.address, last.data = slot.data;
            done = working && !blitter.before_last_write();
        }
        fetch_clock = (fetch_clock + fetching) & unit_last;
        if (last.owner != OWNER_FREE) leap.owners[h] = last.owner, leap.data = last.data, leap.data_h = h;
        if (done) {
            raised_next[1] = BLIT_DONE, restless();
            break;
        }
        const bool waits = leap.missed && h - first >= leap.before;
        if (h - first == count || (waits && last.owner == OWNER_FREE)) break;
        if (number) *leap.words++ = {h, last.reg, last.data, true, true, last.all};
        if (!waits) continue;
        if (*leap.missed < CPU_PATIENCE) ++*leap.missed;
        hold_blitter = *leap.missed >= CPU_PATIENCE;
        granted = on && !holds_blitter();
    }
    leap.last = last;
    now += static_cast<uint64_t>(h - first);
    return h - first;
}

// The next clock of this line that a sprite wants.
int Agnus::next_sprite_slot() const {
    if (!dma(SPREN) || (v < sprite_first && !like_vamiga) || v >= lines_now - 1) return clocks_now;
    for (int n = std::max(0, h - 0x13) / 4; n < 8; n++) {
        if (!sprite[n].on && v != sprite[n].stop) continue;
        const int first = 0x15 + 4 * n;
        return h < first ? first : first + 2;
    }
    return clocks_now;
}

// From the next clock on, how far everything stays as it is. `steady_end` is the present clock where nothing does.
RR_APART_500 void Agnus::find_steady() {
    steady_end = 0;
    if (h + 1 >= calm_end) find_calm();
    if (calm_end == 0 || h < 5 || silent || h >= clocks_now - 2) return;
    // The fetch units, as in `fetch_step`'s common case.
    const bool on = dma(BPLEN);
    if (dma_past != (on ? 0xff : 0) || window_past != (window_open ? 0xff : 0) || fetch_enabled != (on && window_open)) return;
    if (fetching && (!fetch_enabled || fetch_ends)) return;
    int end = std::min(calm_end, clocks_now - 1);
    // The last unit of the line, and the one before it, up to the clock before the next begins.
    if (fetching && (stop_asked || last_unit)) end = std::min(end, h + unit_last + 1 - (fetch_clock ? fetch_clock : last_unit ? 0 : unit_last + 1));
    for (const int edge : {int{FETCH_FIRST}, int{FETCH_LAST}, int{fetch_start}, int{fetch_stop}})
        if (edge > h) end = std::min(end, edge);
    if (end > h + 1) steady_end = end;
}

// What `find_steady` looks for beside the fetch units.
RR_APART_500 void Agnus::find_calm() {
    calm_end = 0;
    if (waiting || (raised_next[0] | raised_next[1])) return;
    if (dmacon_before[0] != dmacon || dmacon_before[1] != dmacon) return;
    int end = clocks_now;
    if (sprite_next > h) end = std::min(end, int{sprite_next});
    // The slots of the disk, of the sound and of the sprites.
    if (disk_wanted && h < 0x0b) end = std::min(end, std::max(h + 1, 0x07));
    if (sound_wanted) end = std::min(end, next_sound_slot());
    if (h < 0x33) end = std::min(end, next_sprite_slot());
    end = std::min(end, copper.sleeps_until(*this));
    if (end > h + 1) calm_end = end;
}

void Agnus::next_line() {
    restless();
    copper.line_ends(clocks_now);
    cut_short = false;
    // In NTSC lines come long and short in turn.
    is_long_line = !is_long_line && !(beamcon0 & (BEAM_PAL | NO_LONG_LINES));
    v++;
    if (v >= lines_now) {
        v = 0;
        last_was_long = is_long;
        is_long ^= interlaced();
        dmacon_changed = UINT16_MAX;
        raised |= VERTICAL_BLANK;
        copper.vertical_blank(dma(COPEN));
    }
    measure();
    window_edges();
    if (v == lines_now - 1) window_open = false;
    window_past = window_open ? 0xff : 0;
}

// The vertical comparators of DIWSTRT and DIWSTOP: at the start of a line, and when one of the two is written.
void Agnus::window_edges() {
    if (v == window[1])
        window_open = false;
    else if (v == window[0])
        window_open = true;
}

// ---- bitplanes

// The comparators of DDFSTRT and DDFSTOP. They run on every line, whether fetches are enabled or not.
void Agnus::fetch_limits(uint16_t clock) {
    const bool start = clock == fetch_start, stop = clock == fetch_stop;
    if (!start && !stop) return;
    // Both at once: the start is remembered only if there are fetches to stop.
    fetch_wanted = start && (!stop || fetching || fetch_enabled);
    if (fetch_wanted) fetch_edge = true;
    if (stop) stop_asked = true;
}

// Bitplane DMA and the vertical window, as the fetch logic sees them: units may start two clocks after a change, on an even
// clock, and stop one clock later.
void Agnus::fetch_gate() {
    dma_past = static_cast<uint8_t>(dma_past << 1 | dma(BPLEN));
    window_past = static_cast<uint8_t>(window_past << 1 | window_open);
    window_opened = false;
    if (!(h & 1) && (dma_past & 4) && (window_past & 8)) {
        if (!fetch_enabled) {
            fetch_enabled = true;
            window_opened = h == 0;
            // DMA coming on late in the line starts at once; the window doing so does not.
            fetch_edge |= fetch_wanted && (h == 0 || (dma_past & 0x18) != 0x18);
        }
    } else if (((h & 1) && !(dma_past & window_past & 8)) || window_past == 0) {
        fetch_enabled = false;
        fetching &= silent && window_past != 0;
    }
}

void Agnus::begin_fetching() {
    fetching = true;
    fetch_ends = false, fetch_clock = 0, stop_asked = false, last_unit = false;
    units_from = h & 31;
}

// One clock of the fetch units: the plane fetched in it, 0 for none.
int Agnus::fetch_step() {
    if (!silent && h > 1 && h != FETCH_FIRST && h != FETCH_LAST && h != fetch_start && h != fetch_stop) {
        // Most clocks: no comparator is due, and DMA and the window are what they have been for a while.
        const bool on = dma(BPLEN);
        if (dma_past == (on ? 0xff : 0) && window_past == (window_open ? 0xff : 0) && fetch_enabled == (on && window_open)) {
            if (!fetching) {
                fetch_edge = window_opened = false;
                return 0;
            }
            if (fetch_enabled && !fetch_ends && !stop_asked && !last_unit) {
                fetch_edge = window_opened = false;
                sprites_barred = true;
                const int at = fetch_clock;
                fetch_clock = (fetch_clock + 1) & unit_last;
                return unit[at];
            }
        }
    }
    fetch_edge = false;
    bool began = false;
    if (h == 0) fetch_allowed = no_limits;
    if (h == FETCH_FIRST) fetch_allowed = true;
    fetch_limits(h);
    if (h == 0) dmacon_changed = UINT16_MAX;
    const bool first = h == FETCH_FIRST && !no_limits;
    if (first) fetch_edge = fetch_wanted;
    fetch_gate();
    if (h == 1) sprites_barred = false;
    // A start that meets a unit still running, or ending in this very clock, is lost for this line.
    if (fetching && fetch_ends) fetching = false, fetch_edge = false;
    if (!fetching && fetch_edge && fetch_allowed && fetch_enabled) {
        begin_fetching();
        silent = first && fetch_start != FETCH_FIRST && !(dma_past & 8);
        began = true;
    }
    if (silent && ((fetch_enabled && (dma_past & 8)) || h == fetch_start || h == fetch_stop)) {
        silent = false;
        fetching &= fetch_enabled;
    }
    if (first && fetch_start != FETCH_FIRST && fetch_wanted && !fetch_enabled && window_past != 0) {
        begin_fetching();
        silent = began = true;
    }
    // Observed on vAmiga: a DDFSTRT before $18 gives the first line of the window one unit more, at its very beginning.
    if (h == 0 && !fetching && window_opened && fetch_start < FETCH_FIRST && unit_last == 7) fetching = true, fetch_ends = false, fetch_clock = units_from = 0, last_unit = true;
    if (h == FETCH_LAST && !no_limits && fetching && !began) stop_asked = true, fetch_allowed = false;
    if (!fetching) return 0;
    sprites_barred |= !silent;
    const int at = fetch_clock;
    if (at == 0 && stop_asked && !began) last_unit = true;
    fetch_clock = (fetch_clock + 1) & unit_last;
    if (fetch_clock == 0 && last_unit) fetch_ends = true;
    // DMA has the last word on every slot, three clocks after a change.
    return dma_past & window_past & (silent ? 1 : 8) ? unit[at] : 0;
}

// The words of a wide fetch, the first one on top. The Amiga 1200's chip RAM is a 32-bit bus: a pointer in the middle of a long word gets that word twice,
// page mode without the wide bus gets one word twice too, and both together the long word at the pointer and the second of the same eight
// bytes (seen on vAmiga and Amiberry alike).
uint64_t Agnus::wide_words(ChipRam ram, uint32_t address, int mode) {
    const auto word = [=](uint32_t at) { return uint64_t{ram.read(at)}; };
    if (mode == 1) return word(address) << 48 | word(address | 2) << 32;
    if (mode == 2) return word(address) * 0x0001000100000000;
    return word(address) << 48 | word(address | 2) << 32 | word(address | 4) << 16 | word(address | 6);
}

Bus Agnus::fetch_plane(ChipRam ram, int number) {
    const int n = number - 1;
    // Observed on vAmiga (and told of the hardware): a pointer written just before its fetch is lost to the fetch's own update.
    // In clock 1 the refresh has the bus, and the write stays.
    if (h != 1) lose_pending(static_cast<uint16_t>(0x0e0 + 4 * n), true);
    // `fetch_clock` is already the next one: 0 after the unit's last clock.
    return plane_word(ram, n, (fetch_clock - 1) & unit_last);
}

// ---- sound

void Agnus::sound_requests(uint8_t words, uint8_t restarts) {
    if (words) restless();
    sound_wanted |= words;
    for (int n = 0; restarts; n++, restarts >>= 1)
        if (restarts & 1) sound[n] = sound_start[n];
}

Bus Agnus::sound_slot(ChipRam ram) {
    const int n = (h - 0x0d) / 2;
    Bus bus;
    if (!(sound_wanted >> n & 1)) return bus;
    sound_wanted &= ~(1 << n);
    bus.owner = static_cast<uint8_t>(OWNER_AUDIO + n);
    bus.address = sound[n], bus.data = ram.read(sound[n]);
    bus.reg = static_cast<uint16_t>(0x0aa + 0x10 * n);
    sound[n] = (sound[n] + 2) & POINTER_MASK;
    return bus;
}

// ---- the disk: three slots a line, each a word to or from RAM

Bus Agnus::disk_slot(ChipRam ram) {
    Bus bus;
    // DMACON as it was two clocks ago, as for the sprites.
    if ((dmacon_before[0] & (DMAEN | DSKEN)) != (DMAEN | DSKEN)) return bus;
    // As with the bitplanes' pointers.
    lose_pending(0x020, true);
    disk_wanted--;
    if (disk_to_ram) ram.write(disk, disk_word);
    bus.owner = OWNER_DISK;
    bus.address = disk, bus.data = disk_to_ram ? disk_word : ram.read(disk);
    bus.reg = disk_to_ram ? 0x008 : 0x026;
    disk = (disk + 2) & POINTER_MASK;
    return bus;
}

// ---- sprites

// The line the sprites' comparators look at: the next one from $E1 on.
uint16_t Agnus::sprite_line() const {
    if (h < sprite_next) return v;
    return v + 1 < lines_now ? static_cast<uint16_t>(v + 1) : uint16_t{0};
}

// The sprites' vertical comparators, once per line (observed on vAmiga: at $E1 of the line before, all
// sprites going off at the last line of the frame, and none beginning before the first line of sprite DMA).
void Agnus::sprite_edges() {
    const uint16_t line = sprite_line();
    const bool first = line == sprite_first && dma(SPREN);
    for (Sprite &s : sprite) {
        if (first) s.on = false, s.stop = line;
        if (line == lines_now - 1) s.on = false;
        if (line == s.start && line >= sprite_first) s.on = true;
        if (line == s.stop) s.on = false;
    }
}

Bus Agnus::sprite_slot(ChipRam ram) {
    // The slots are given out two clocks ahead: one whose DMA stopped meanwhile is lost to everybody.
    const bool given = (dmacon_before[0] & (DMAEN | SPREN)) == (DMAEN | SPREN);
    const bool early = v < sprite_first && !(like_vamiga && dmacon_changed == v && now > dmacon_changed_at + 1);
    if (!given || early || v >= lines_now - 1) return {};
    const int n = (h - 0x15) / 4;
    const bool second = h & 2;
    Sprite &s = sprite[n];
    const bool last = v == s.stop;
    if (!last && (!s.on || ((fmode & SSCAN2) && s.doubled && ((v ^ s.start) & 1)))) return {};
    // Observed on vAmiga: the word fetched right after a write to SPRxCTL took effect is not taken for a control word.
    const bool control = last && s.written + 1 != now;
    Bus bus;
    if (!dma(SPREN)) {
        bus.owner = OWNER_BLOCKED;
        return bus;
    }
    lose_pending(static_cast<uint16_t>(0x120 + 4 * n), true);
    bus = wide_read(ram, s.pointer, fmode >> 2);
    bus.owner = static_cast<uint8_t>(OWNER_SPRITE + n);
    bus.reg = static_cast<uint16_t>(0x140 + 8 * n + (control ? 0 : 4) + 2 * second);
    s.pointer = (s.pointer + 2u * sprite_words) & POINTER_MASK;
    if (control) {
        // As with the pointers: the word fetched wins over one written just before.
        lose_pending(bus.reg, false);
        sprite_loaded = bus.reg, sprite_loaded_at = now;
        sprite_control(n, second, bus.data);
    }
    return bus;
}

// SPRxPOS (`second` false) and SPRxCTL (its bits 6 and 5 are the ECS's tenth position bits): only their vertical parts are Agnus's.
void Agnus::sprite_control(int number, bool second, uint16_t value) {
    const uint16_t line = sprite_line();
    Sprite &s = sprite[number];
    if (second) {
        s.start = static_cast<uint16_t>((s.start & 0xff) | (value & 4) << 6 | (value & 0x40) << 3);
        s.stop = static_cast<uint16_t>(value >> 8 | (value & 2) << 7 | (value & 0x20) << 4);
    } else {
        s.start = static_cast<uint16_t>((s.start & 0x100) | value >> 8);
        s.doubled = value & 0x80;
    }
    // Observed on vAmiga: a sprite does not begin on the very line DMA starts on.
    if (line == s.start && line != sprite_first) s.on = true;
    if (line == s.stop) s.on = false;
}

// ---- the Copper and the Blitter

Bus Agnus::copper_slot(ChipRam ram) {
    Bus bus = copper.slot(*this, ram);
    if (copper.moved) {
        copper.moved = false;
        bus.reg = copper.moved_to;
        by_copper = true;
        write(copper.moved_to, copper.moved_value);
        by_copper = false;
    }
    return bus;
}

// The CPU has waited long enough, and DMACON does not let the Blitter pass over it.
bool Agnus::holds_blitter() const { return hold_blitter && !(dmacon & BLTPRI); }

// A blit is asked for (`asked`: by a write that has not come through yet, too) and has not begun.
bool Agnus::starts_blit(bool asked) const {
    for (int n = 0; n < waiting; n++)
        if (pending[n].reg == START_BLIT || (asked && (pending[n].reg == 0x058 || pending[n].reg == 0x05e))) return true;
    return false;
}
bool Agnus::blitter_works() const { return blitter.busy_for_copper() || starts_blit(false) || (blitter.owes_a_word() && holds_blitter()); }
bool Agnus::blitter_busy() const { return blitter.busy() || (aga && starts_blit(true)); }

Bus Agnus::blitter_slot(ChipRam ram, bool free) {
    const Slot slot = blitter.slot(ram, free);
    Bus bus;
    if (slot.kind >= RR_BLIT_TAKEN) bus.owner = OWNER_BLITTER, bus.address = slot.address, bus.data = slot.data;
    return bus;
}

// ---- registers

void Agnus::write(uint16_t reg, uint16_t value) {
    restless(), apart = UINT32_MAX;
    // A sprite's control word fetched in this very clock wins too.
    if (sprite_loaded == reg && sprite_loaded_at == now) return;
    int delay = 0;
    if (reg >= 0x120 && reg <= 0x17f) {
        delay = 2;
    } else if (reg >= 0x0e0 && reg <= 0x0ff) {
        delay = 2;
    } else {
        switch (reg) {
        case 0x100:
            waits_for_genlock = value & GENLOCK;
            if (aga) later(NEW_RESOLUTION, value, 2);
            delay = aga ? 2 : 4;
            break;
        // Between the old value and the new one DDFSTRT's comparator sees nothing for a clock.
        case 0x092: later(NO_START, 0, 4), delay = 5; break;
        case 0x094: delay = 5; break;
        case 0x08e: case 0x090: case 0x1e4: delay = 3; break;
        case 0x020: case 0x022: case 0x096: case 0x108: case 0x10a: delay = 2; break;
        default: break;
        }
    }
    if (delay)
        later(reg, value, static_cast<uint64_t>(delay));
    else
        apply(reg, value);
}

void Agnus::later(uint16_t reg, uint16_t value, uint64_t delay) {
    if (waiting == static_cast<int>(std::size(pending))) {
        const Pending first = pending[0];
        std::copy(pending + 1, std::end(pending), pending);
        waiting--;
        apply(first.reg, first.value);
    }
    pending[waiting++] = {now + delay, reg, value};
}

// `both`: the two halves of a pointer.
void Agnus::lose_pending(uint16_t reg, bool both) {
    for (int n = 0; n < waiting; n++)
        if ((both ? pending[n].reg & ~2 : pending[n].reg) == reg) pending[n].reg = 0;
}

void Agnus::apply_pending() {
    int kept = 0;
    for (int n = 0, count = waiting; n < count; n++) {
        const Pending change = pending[n];
        if (change.at <= now)
            apply(change.reg, change.value);
        else
            pending[kept++] = change;
    }
    waiting = kept;
}

void Agnus::apply(uint16_t reg, uint16_t value) {
    if (reg >= 0x040 && reg <= 0x074) {
        blitter.write_register(reg, value);
        // vAmiga starts a blit one clock sooner after BLTSIZH than after BLTSIZE.
        if (reg == 0x058 || reg == 0x05e) later(START_BLIT, 0, reg == 0x05e && like_vamiga ? 1 : 2);
        return;
    }
    if (reg >= 0x0a0 && reg <= 0x0d2) {
        if (!(reg & 0xc)) set_half(sound_start[(reg - 0x0a0) >> 4], reg, value);
        return;
    }
    if (reg >= 0x0e0 && reg <= (aga ? 0x0fe : 0x0f6)) return set_half(plane[(reg - 0x0e0) / 4], reg, value);
    if (reg >= 0x120 && reg <= 0x13e) return set_half(sprite[(reg - 0x120) / 4].pointer, reg, value);
    if (reg >= 0x140 && reg <= 0x17e) {
        if (reg & 4) return;
        const int number = (reg - 0x140) / 8;
        sprite_control(number, reg & 2, value);
        if (reg & 2) sprite[number].written = now;
        return;
    }
    switch (reg) {
    case 0x020: case 0x022: set_half(disk, reg, value); break;
    case START_BLIT: blitter.start_with_lead(); break;
    case 0x080: case 0x082: case 0x084: case 0x086: {
        const int number = reg >> 2 & 1;
        set_half(copper.list[number], reg, value);
        copper.list_written(number);
        break;
    }
    case 0x088: copper.jump(0, by_copper); break;
    case 0x08a: copper.jump(1, by_copper); break;
    case 0x02e: copper.danger = value & 2; break;
    case 0x08e: case 0x090:
        // DIWHIGH counts until the next write to either.
        window[reg == 0x090] = static_cast<uint16_t>(value >> 8 | (reg == 0x090 && !(value & 0x8000) ? 0x100 : 0));
        // In the line's last clock the comparator is through with this line.
        if (h < clocks_now - 1) window_edges();
        break;
    // DIWHIGH (ECS): the window's upper vertical bits.
    case 0x1e4:
        window[0] = static_cast<uint16_t>((window[0] & 0xff) | (value & 7) << 8);
        window[1] = static_cast<uint16_t>((window[1] & 0xff) | (value & 0x700));
        if (h < clocks_now - 1) window_edges();
        break;
    // In PAL no line is long, the present one included.
    case 0x1dc: beamcon0 = value, is_long_line = is_long_line && !(value & BEAM_PAL), measure(); break;
    case 0x1c0: htotal = value & 0xff, measure(); break;
    case 0x1c8: vtotal = value & 0x7ff, measure(); break;
    case 0x1ce: vbstop = value & 0x7ff, measure(); break;
    case NO_START: fetch_start = UINT16_MAX; break;
    case 0x092: fetch_start = value & 0xfe; break;
    case 0x094: fetch_stop = value & 0xfe; break;
    case 0x096: {
        const uint16_t before = dmacon;
        if (value & 0x8000) {
            const bool on = dma(COPEN);
            dmacon |= value & 0x07ff;
            if (dma(COPEN) && !on) copper.dma_on(h & uint16_t{like_vamiga});
        } else {
            dmacon &= ~(value & 0x07ff);
        }
        if ((dmacon ^ before) & (DMAEN | SPREN | DSKEN)) dmacon_changed = v, dmacon_changed_at = now;
        break;
    }
    case 0x100:
        if (value & ~bplcon0 & GENLOCK) held_line = v;
        bplcon0 = value, measure(), plan_fetches();
        break;
    case NEW_RESOLUTION: resolution = value, plan_fetches(); break;
#if RR_CHIPS_MODEL != 500
    case 0x1fc:
        if (aga) fmode = value, plan_fetches();
        break;
#endif
    case 0x02a: {
        // At 60 Hz it also makes the line a short one: this one too, but for a write in its last two clocks (observed on vAmiga).
        const bool too_late = is_long_line && h + 2 >= clocks_now;
        cut_short |= like_vamiga && is_long_line && !too_late && h > 0;
        is_long = value & 0x8000, is_long_line = false;
        measure();
        if (too_late) last_refresh = clocks_now++;
        break;
    }
    case 0x108: modulo[0] = static_cast<int16_t>(value & 0xfffe); break;
    case 0x10a: modulo[1] = static_cast<int16_t>(value & 0xfffe); break;
    default: break;
    }
}

}  // namespace rr_chips
