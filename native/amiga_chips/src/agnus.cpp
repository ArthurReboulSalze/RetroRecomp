// Agnus: see agnus.h (MIT).
#include "agnus.h"

#include <iterator>
#include <utility>

namespace rr_chips {
namespace {

constexpr uint16_t DMAEN = 0x0200, BPLEN = 0x0100, COPEN = 0x0080, BLTEN = 0x0040, BLTPRI = 0x0400, SPREN = 0x0020;
// Lines of a long frame. NTSC has lines of 227 and 228 clocks in turn.
constexpr uint16_t PAL_LINES = 313, NTSC_LINES = 263;
// The shortest line that still has its four refresh slots.
constexpr uint16_t FEWEST_CLOCKS = 16;
// BEAMCON0 (ECS): PAL lines and frames; lines of the programmed length and frames of the programmed height; no long lines in NTSC;
// the vertical blanking is the programmed one; bitplane fetches may begin and end anywhere in the line.
constexpr uint16_t BEAM_PAL = 0x0020, VARBEAM = 0x0080, NO_LONG_LINES = 0x0800, VARVB = 0x1000, HARD_OFF = 0x4000;
// BPLCON0: long frames and short ones in turn; super high and high resolution.
constexpr uint16_t LACE = 0x0004, SUPER_FETCH = 0x0040, HIGH_FETCH = 0x8000;
// Where the hardware lets bitplane fetches begin, and where it ends them.
constexpr uint16_t FETCH_FIRST = 0x18, FETCH_LAST = 0xd8;
// Not registers: DDFSTRT is being changed; the Blitter begins.
constexpr uint16_t NO_START = 0x1092, START_BLIT = 0x1058;
// INTREQ: a new frame, a blit done.
constexpr uint16_t VERTICAL_BLANK = 0x0020, BLIT_DONE = 0x0040;
// First line of sprite DMA, PAL and NTSC.
constexpr uint16_t SPRITE_LINE = 25, SPRITE_LINE_NTSC = 19;
// From this clock on the sprites' comparators look at the next line.
constexpr uint16_t SPRITE_NEXT = 0xe1;

// The plane fetched at each clock of a fetch unit (0: none), in low, high and super high resolution.
constexpr uint8_t FETCHES[3][8] = {{0, 4, 6, 2, 0, 3, 5, 1}, {4, 2, 3, 1, 4, 2, 3, 1}, {2, 1, 2, 1, 2, 1, 2, 1}};

void set_high(uint32_t &pointer, uint16_t value) { pointer = ((pointer & 0xffff) | uint32_t{value} << 16) & POINTER_MASK; }
void set_low(uint32_t &pointer, uint16_t value) { pointer = ((pointer & 0xffff0000) | value) & POINTER_MASK; }
void set_half(uint32_t &pointer, uint16_t reg, uint16_t value) { reg & 2 ? set_low(pointer, value) : set_high(pointer, value); }

}  // namespace

bool Agnus::dma(uint16_t channel) const { return (dmacon & (DMAEN | channel)) == (DMAEN | channel); }
bool Agnus::copper_dma() const { return dma(COPEN); }
bool Agnus::bitplane_dma() const { return dma(BPLEN); }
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
    blocked_now = clocks_now & 1 ? static_cast<uint16_t>(clocks_now - 3) : UINT16_MAX;
    sprite_first = beamcon0 & VARVB ? vbstop : pal ? SPRITE_LINE : SPRITE_LINE_NTSC;
    no_limits = beamcon0 & HARD_OFF;
    int planes = bplcon0 >> 12 & 7, kind = 0;
    if (bplcon0 & SUPER_FETCH)
        kind = 2, planes = planes > 2 ? 0 : planes;
    else if (bplcon0 & HIGH_FETCH)
        kind = 1, planes = planes > 4 ? 0 : planes;
    else
        planes = planes > 6 ? 4 : planes;
    per_plane = static_cast<uint8_t>(8 >> kind);
    fetches = 0;
    for (int at = 0; at < 8; at++) {
        unit[at] = FETCHES[kind][at] <= planes ? FETCHES[kind][at] : uint8_t{0};
        if (unit[at]) fetches |= 1 << at;
    }
}

Bus Agnus::clock(ChipRam ram) {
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
        h = 0;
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
    } else if (h == clocks_now - 1 || (h <= 0x05 && (h & 1))) {
        bus.owner = OWNER_REFRESH;
    } else if (h <= 0x33 && (h & 1)) {
        if (h >= 0x15) {
            if (!sprites_barred) bus = sprite_slot(ram);
        } else if (h >= 0x0d) {
            bus = sound_slot(ram);
        }
    }
    if (copper.may_act(*this)) {
        if (bus.owner == OWNER_FREE)
            bus = copper_slot(ram);
        else
            copper.passed_over(*this, h);
    }
    if (blitter.running()) {
        const bool working = blitter.busy_for_copper();
        const Bus blit = blitter_slot(ram, bus.owner == OWNER_FREE && dma(BLTEN) && !holds_blitter());
        if (bus.owner == OWNER_FREE) bus = blit;
        if (working && !blitter.busy_for_copper()) raised_next[1] = BLIT_DONE, steady_end = 0;
    }
    return bus;
}

int Agnus::leap(ChipRam ram, int count, Leap &leap) {
    raised = 0;
    fetch_edge = window_opened = false;
    if (fetching) sprites_barred = true;
    if (blitter.running()) return leap_with_blitter(ram, count, leap);
    const uint16_t end = static_cast<uint16_t>(h + count);
    leap.last = {};
    if (fetching) {
        Word *to = leap.words;
        uint8_t *const owners = leap.owners;
        const unsigned past = fetch_clock + static_cast<unsigned>(count);
        const uint16_t base = static_cast<uint16_t>(h + 1 - fetch_clock);
        unsigned slots = fetches & (0xffu << fetch_clock);
        for (unsigned begin = 0;; begin += 8, slots = fetches) {
            if (begin + 8 > past) slots &= (1u << (past - begin)) - 1;
            for (; slots; slots &= slots - 1) {
                const int at = std::countr_zero(slots);
                const Bus word = plane_word(ram, unit[at] - 1, at);
                const auto here = static_cast<uint16_t>(base + begin + static_cast<unsigned>(at));
                owners[here] = word.owner;
                *to++ = {here, word.reg, word.data, true};
                if (here == end) leap.last = word;
            }
            if (begin + 8 >= past) break;
        }
        if (to != leap.words) leap.data = to[-1].value, leap.data_h = to[-1].h;
        leap.words = leap.last.owner == OWNER_FREE ? to : to - 1;
        fetch_clock = past % 8;
    }
    h = end;
    now += static_cast<uint64_t>(count);
    return count;
}

int Agnus::leap_with_blitter(ChipRam ram, int count, Leap &leap) {
    const uint16_t first = h;
    const bool on = dma(BLTEN);
    bool granted = on && !holds_blitter();
    Bus last;
    while (true) {
        h++;
        const int number = fetching ? unit[fetch_clock] : 0;
        const bool working = blitter.busy_for_copper();
        const Slot slot = blitter.slot(ram, !number && granted);
        last = {};
        if (number)
            last = plane_word(ram, number - 1, fetch_clock);
        else if (slot.kind >= RR_BLIT_TAKEN)
            last.owner = OWNER_BLITTER, last.address = slot.address, last.data = slot.data;
        fetch_clock = (fetch_clock + fetching) & 7;
        if (last.owner != OWNER_FREE) leap.owners[h] = last.owner, leap.data = last.data, leap.data_h = h;
        if (working && !blitter.busy_for_copper()) {
            raised_next[1] = BLIT_DONE, steady_end = 0;
            break;
        }
        if (h - first == count || (leap.missed && last.owner == OWNER_FREE)) break;
        if (number) *leap.words++ = {h, last.reg, last.data, true};
        if (!leap.missed) continue;
        if (*leap.missed < CPU_PATIENCE) ++*leap.missed;
        hold_blitter = *leap.missed >= CPU_PATIENCE;
        granted = on && !holds_blitter();
    }
    leap.last = last;
    const int done = h - first;
    now += static_cast<uint64_t>(done);
    return done;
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
void Agnus::find_steady() {
    steady_end = 0;
    if (waiting || (raised_next[0] | raised_next[1]) || h < 5 || silent || h >= clocks_now - 2) return;
    if (dmacon_before[0] != dmacon || dmacon_before[1] != dmacon) return;
    // The fetch units, as in `fetch_step`'s common case.
    const bool on = dma(BPLEN);
    if (dma_past != (on ? 0xff : 0) || window_past != (window_open ? 0xff : 0) || fetch_enabled != (on && window_open)) return;
    if (fetching && (!fetch_enabled || fetch_ends)) return;
    int end = clocks_now - 1;
    // The last unit of the line, and the one before it, up to the clock before the next begins.
    if (fetching && (stop_asked || last_unit)) end = std::min(end, h + 8 - (fetch_clock ? fetch_clock : last_unit ? 0 : 8));
    for (const int edge : {int{FETCH_FIRST}, int{FETCH_LAST}, int{fetch_start}, int{fetch_stop}, int{sprite_next}})
        if (edge > h) end = std::min(end, edge);
    // The slots of the sound and of the sprites.
    if (sound_wanted && h < 0x13) end = std::min(end, std::max(h + 1, 0x0d));
    if (h < 0x33) end = std::min(end, next_sprite_slot());
    end = std::min(end, copper.sleeps_until(*this));
    if (end > h + 1) steady_end = end;
}

void Agnus::next_line() {
    steady_end = 0;
    copper.line_ends(clocks_now);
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
                fetch_clock = (fetch_clock + 1) & 7;
                return unit[at];
            }
        }
    }
    fetch_edge = false;
    bool began = false;
    if (h == 0) fetch_allowed = no_limits;
    if (h == FETCH_FIRST) fetch_allowed = true;
    fetch_limits(h);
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
    if (h == 0 && !fetching && window_opened && fetch_start < FETCH_FIRST) fetching = true, fetch_ends = false, fetch_clock = 0, last_unit = true;
    if (h == FETCH_LAST && !no_limits && fetching && !began) stop_asked = true, fetch_allowed = false;
    if (!fetching) return 0;
    sprites_barred |= !silent;
    const int at = fetch_clock;
    if (at == 0 && stop_asked && !began) last_unit = true;
    fetch_clock = (fetch_clock + 1) & 7;
    if (fetch_clock == 0 && last_unit) fetch_ends = true;
    // DMA has the last word on every slot, three clocks after a change.
    return dma_past & window_past & (silent ? 1 : 8) ? unit[at] : 0;
}

Bus Agnus::fetch_plane(ChipRam ram, int number) {
    const int n = number - 1;
    // Observed on vAmiga (and told of the hardware): a pointer written just before its fetch is lost to the fetch's own update.
    // In clock 1 the refresh has the bus, and the write stays.
    if (h != 1) lose_pending(static_cast<uint16_t>(0x0e0 + 4 * n), true);
    // `fetch_clock` is already the next one: 0 after the unit's last clock.
    return plane_word(ram, n, (fetch_clock - 1) & 7);
}

// ---- sound

void Agnus::sound_requests(uint8_t words, uint8_t restarts) {
    if (words) steady_end = 0;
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
    if (!last && !s.on) return {};
    // Observed on vAmiga: the word fetched right after a write to SPRxCTL took effect is not taken for a control word.
    const bool control = last && s.written + 1 != now;
    Bus bus;
    if (!dma(SPREN)) {
        bus.owner = OWNER_BLOCKED;
        return bus;
    }
    lose_pending(static_cast<uint16_t>(0x120 + 4 * n), true);
    bus.owner = static_cast<uint8_t>(OWNER_SPRITE + n);
    bus.address = s.pointer, bus.data = ram.read(s.pointer);
    bus.reg = static_cast<uint16_t>(0x140 + 8 * n + (control ? 0 : 4) + 2 * second);
    s.pointer = (s.pointer + 2) & POINTER_MASK;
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

Bus Agnus::blitter_slot(ChipRam ram, bool free) {
    const Slot slot = blitter.slot(ram, free);
    Bus bus;
    if (slot.kind >= RR_BLIT_TAKEN) bus.owner = OWNER_BLITTER, bus.address = slot.address, bus.data = slot.data;
    return bus;
}

// ---- registers

void Agnus::write(uint16_t reg, uint16_t value) {
    steady_end = 0;
    // A sprite's control word fetched in this very clock wins too.
    if (sprite_loaded == reg && sprite_loaded_at == now) return;
    int delay = 0;
    if (reg >= 0x120 && reg <= 0x17f) {
        delay = 2;
    } else if (reg >= 0x0e0 && reg <= 0x0ff) {
        delay = 2;
    } else {
        switch (reg) {
        case 0x100: delay = 4; break;
        // Between the old value and the new one DDFSTRT's comparator sees nothing for a clock.
        case 0x092: later(NO_START, 0, 4), delay = 5; break;
        case 0x094: delay = 5; break;
        case 0x08e: case 0x090: case 0x1e4: delay = 3; break;
        case 0x096: case 0x108: case 0x10a: delay = 2; break;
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
        if (reg == 0x058 || reg == 0x05e) later(START_BLIT, 0, 2);
        return;
    }
    if (reg >= 0x0a0 && reg <= 0x0d2) {
        if (!(reg & 0xc)) set_half(sound_start[(reg - 0x0a0) >> 4], reg, value);
        return;
    }
    if (reg >= 0x0e0 && reg <= 0x0f6) return set_half(plane[(reg - 0x0e0) / 4], reg, value);
    if (reg >= 0x120 && reg <= 0x13e) return set_half(sprite[(reg - 0x120) / 4].pointer, reg, value);
    if (reg >= 0x140 && reg <= 0x17e) {
        if (reg & 4) return;
        const int number = (reg - 0x140) / 8;
        sprite_control(number, reg & 2, value);
        if (reg & 2) sprite[number].written = now;
        return;
    }
    switch (reg) {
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
    case 0x1dc: beamcon0 = value, measure(); break;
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
        if (dmacon != before) dmacon_changed = v, dmacon_changed_at = now;
        break;
    }
    case 0x100: bplcon0 = value, measure(); break;
    case 0x02a: is_long = value & 0x8000, measure(); break;
    case 0x108: modulo[0] = static_cast<int16_t>(value & 0xfffe); break;
    case 0x10a: modulo[1] = static_cast<int16_t>(value & 0xfffe); break;
    default: break;
    }
}

}  // namespace rr_chips
