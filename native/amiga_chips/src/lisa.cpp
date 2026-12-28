// Lisa: see lisa.h (MIT).
#include "lisa.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cstring>
#include <iterator>
#include <utility>

namespace rr_chips {
namespace {

// The colour clock a line of the picture begins with (horizontal blanking).
constexpr uint16_t LISAS_LINE = 0x12;
// BPLCON0.
constexpr uint16_t LISA_HAM = 0x0800, LISA_DUAL = 0x0400, LISA_HIGH = 0x8000, LISA_SUPER = 0x0040, ENHANCED = 0x0001;
// BPLCON3: the border is black; sprites show in it; colours take their low halves. BPLCON2: six planes are no half-brite.
constexpr uint16_t BORDER_BLANK = 0x0020, BORDER_SPRITES = 0x0002, LOW_NIBBLES = 0x0200, KILL_HALF = 0x0200;
// Not registers: BPLCON0 again, for the resolution of new words; BPLCON2 again, for half-brite.
constexpr uint16_t NEW_WORDS = 0x1100, HALVES = 0x1104;
// Where playfield 2's colours begin (BPLCON3's PF2OF).
constexpr uint8_t SECOND[8] = {0, 2, 4, 8, 16, 32, 64, 128};
// The pixels a converter holds.
constexpr int LANE = 64;
// The low resolution pixels until a fetched word is where the converters can take it, and the super high resolution ones until the first shows.
constexpr int WORDS_LATE = 3, SEEN_AFTER = 6;
// The bits of the odd and of the even planes in eight bytes.
constexpr uint64_t ODD_BYTES = 0x5555555555555555, EVEN_BYTES = ~ODD_BYTES;
// Stretches of fewer colour clocks are not worth the trouble.
constexpr int SHORT = 4;
// The longest stretch drawn in one go: a line.
constexpr int MOST_PIXELS = 257 * Lisa::PIXELS;

// The eight bits of a byte in a byte each, the highest bit first (lowest byte).
constexpr std::array<uint64_t, 256> SPREAD = [] {
    std::array<uint64_t, 256> table{};
    for (uint64_t n = 0; n < 256; n++)
        for (int bit = 0; bit < 8; bit++) table[n] |= (n >> (7 - bit) & 1) << (8 * bit);
    return table;
}();

// The planes BPLCON0 asks for, whatever the fetches can give.
int planes_asked(uint16_t con0) { return std::min((con0 >> 12 & 7) | (con0 >> 1 & 8), 8); }

bool is_plane(uint16_t reg) { return reg >= 0x110 && reg <= 0x11e; }

uint8_t slowness(uint16_t con0) { return con0 & LISA_SUPER ? 0 : con0 & LISA_HIGH ? 1 : 2; }

}  // namespace

// One word written by the CPU or the Copper to a data register that FMODE has made wider (observed on Amiberry): the 32-bit bus carries it
// twice, and in page mode the first word is missed.
uint64_t Lisa::widen(uint16_t reg, uint16_t value) const {
    int wide = 0;
    if (reg >= 0x110 && reg <= 0x11e)
        wide = fmode & 3;
    else if (reg >= 0x140 && reg <= 0x17e && (reg & 4))
        wide = fmode >> 2 & 3;
    static constexpr uint64_t PLACES[4] = {uint64_t{1} << 48, 0x0001000100000000, uint64_t{1} << 32, 0x000100010001};
    return value * PLACES[wide];
}

// The 64 bits of a colour clock's bus: a fetch brings its words, the CPU and the Copper write one.
uint64_t Lisa::words_of(const Word &write) const {
    if (!write.fetched) return widen(write.reg, write.value);
    return write.all;
}

void Lisa::run(uint16_t h, int count, const Word *writes, int write_count, uint32_t *out) {
    const uint16_t end = static_cast<uint16_t>(h + count);
    for (const Word *const last = writes + write_count;; writes++) {
        writes = words(h, end, writes, last, out);
        if (writes == last) break;
        // A word for a plane but the first waits in its register, and nobody sees it until the first one's comes.
        if (is_plane(writes->reg) && writes->reg != 0x110) {
            data[(writes->reg - 0x110) / 2] = words_of(*writes);
            continue;
        }
        out = clocks(h, writes->h - h, out);
        h = writes->h;
        write(*writes);
    }
    clocks(h, end - h, out);
}

// Nothing written so far has still to count, but for the planes' words.
bool Lisa::settled() const {
    return !paints && !planes_come && std::none_of(pending, pending + waiting, [](const Pending &change) { return change.reg != 0x110; });
}

// A stretch of the line in which nothing is written but the planes' words, if anything: all of it at once. Returns the first write after it, or `writes`
// where it is not that simple. Pixels are super high resolution ones, counted from the stretch's first.
const Word *Lisa::words(uint16_t &h, uint16_t end, const Word *writes, const Word *last, uint32_t *&out) {
    if (habits || h < LISAS_LINE) return writes;
    // What was written just before the stretch counts a little later.
    const uint16_t next = writes == last ? end : writes->h;
    while (!settled() && h + SHORT < next) out = clocks(h, 1, out), h++;
    if (end < h + SHORT || !settled()) return writes;
    // Both converters shift at one speed and in step.
    const int each = 1 << slow, phase = scroll(0) & (each - 1);
    if ((scroll(1) & (each - 1)) != phase) return writes;
    for (const Converters &c : set)
        if (!c.empty && (c.slow != slow || (-c.age & (each - 1)) != phase)) return writes;

    const Word *stop = writes;
    while (stop != last && is_plane(stop->reg)) stop++;
    if (stop != last) end = stop->h;
    if (end < h + SHORT) return writes;
    if (h == LISAS_LINE) planes_seen = false;

    const int from = PIXELS * h, count = PIXELS * (end - h), used = planes_asked(con[0]), again = places();
    const auto at_unit = [=, this](int pixel) { return (pixel + each - phase) >> slow; };
    alignas(8) uint8_t planes[MOST_PIXELS + 2 * LANE];
    std::memset(planes, 0, static_cast<size_t>(at_unit(count) + LANE + 8));
    int reach = 0;      // from here on nothing is in there yet
    for (const Converters &c : set) {
        if (c.empty) continue;
        const int bit = c.age >> slow;
        uint8_t lane[LANE];
        std::memcpy(lane, c.lane, LANE);
        for (int n = bit; n < LANE; n++) planes[at_unit(0) + n - bit] |= lane[n];
        reach = at_unit(0) + LANE;
    }
    // The words `latch` holds go into the converters where the scroll comparators find their place, unless others come before that.
    int place[2] = {0, 0};
    const auto find_places = [&](int at) {
        for (int n = 0; n < 2; n++) place[n] = at + ((scroll(n) - (from + at - 4)) & (again - 1));
    };
    // The odd planes, the even ones or all of them.
    const auto load = [&](int first, int step, uint64_t others, int at) {
        uint64_t words[8], any = 0;
        for (int n = first; n < used; n += step) any |= words[n] = coming[latch][n];
        for (; any || at < reach; at += 8, any <<= 8) {
            uint64_t eight;
            std::memcpy(&eight, planes + at, 8);
            eight &= others;
            if (any)
                for (int n = first; n < used; n += step) eight |= SPREAD[words[n] >> 56] << n, words[n] <<= 8;
            std::memcpy(planes + at, &eight, 8);
            if (any) reach = std::max(reach, at + 8);
        }
    };
    const auto take = [&](int before) {
        const bool odd = set[0].ready && place[0] < before, even = set[1].ready && place[1] < before;
        if (odd && even && place[0] == place[1]) {
            load(0, 1, 0, at_unit(place[0]));
        } else {
            if (odd) load(0, 2, EVEN_BYTES, at_unit(place[0]));
            if (even) load(1, 2, ODD_BYTES, at_unit(place[1]));
        }
        set[0].ready &= !odd, set[1].ready &= !even;
    };
    find_places(0);
    const auto come = [&](int at, uint8_t which) {
        take(at);
        latch = which, set[0].ready = set[1].ready = true;
        find_places(at);
    };
    int kept = 0;
    for (int n = 0; n < waiting; n++) {
        const int at = static_cast<int>(4 * (pending[n].at - now));
        if (at < count)
            come(at, static_cast<uint8_t>(pending[n].words));
        else
            pending[kept++] = pending[n];
    }
    waiting = kept;
    int seen_from = planes_seen ? 0 : count;
    for (; writes != stop; writes++) {
        data[(writes->reg - 0x110) / 2] = words_of(*writes);
        if (writes->reg != 0x110) continue;
        const int here = PIXELS * writes->h - from, at = here + 4 * WORDS_LATE;
        const uint8_t which = coming_next;
        std::copy_n(data, 8, coming[which]);
        coming_next = (coming_next + 1) % std::size(coming);
        if (!planes_seen) seen_from = std::min(seen_from, here + SEEN_AFTER);
        if (at < count)
            come(at, which);
        else
            later(0x110, which, static_cast<uint64_t>(at / 4));
    }
    take(count);
    // What the converters still hold.
    uint64_t left[LANE / 8], any = 0;
    std::memcpy(left, planes + at_unit(count), LANE);
    for (const uint64_t eight : left) any |= eight;
    for (int n = 0; n < 2; n++) {
        Converters &c = set[n];
        const uint64_t own = n ? EVEN_BYTES : ODD_BYTES;
        c.empty = !(any & own), c.slow = slow, c.age = static_cast<uint16_t>(-phase & (each - 1));
        if (!c.empty)
            for (int k = 0; k < LANE / 8; k++) c.lane[k] = left[k] & own;
    }
    x = static_cast<uint16_t>(2 * h);
    stretch(planes, phase, seen_from, count, out);
    planes_seen |= seen_from < count;
    out += count, now += static_cast<uint64_t>(count / 4), h = end;
    x = static_cast<uint16_t>(2 * h);
    return writes;
}

// Those pixels, from the planes' bits: the display window, the colours, the sprites and the collisions. A byte of `planes` lasts as long as a bit in the converters,
// the first until pixel `phase`, the others from there on. The planes count from pixel `seen_from` on.
void Lisa::stretch(const uint8_t *planes, int phase, int seen_from, int count, uint32_t *out) {
    const int from = 4 * x, each = 1 << slow;
    uint16_t sprites[MOST_PIXELS];
    const bool with_sprites = busy && sprite_pixels(count, sprites);
    for (int at = 0; at < count;) {
        if (from + at == window[0]) window_open = true;
        if (from + at == window[1]) window_open = false;
        planes_seen |= at >= seen_from;
        int next = at < seen_from ? seen_from : count;
        for (const int edge : window)
            if (edge > from + at) next = std::min(next, edge - from);
        if (!window_open || !planes_seen) {
            std::fill_n(out + at, next - at, colour_of(0, 0));
        } else {
            const int first = (at + each - phase) >> slow, last = (next - 1 + each - phase) >> slow;
            if ((mode & (LISA_HAM | LISA_DUAL)) == LISA_HAM) {
                hold_and_modify(planes, phase, at, next, out);
            } else {
                const uint32_t *const shown = shades();
                // The first and the last may be cut.
                const auto some = [&](int unit) {
                    const int begin = std::max(at, (unit << slow) - each + phase), end = std::min(next, (unit << slow) + phase);
                    std::fill_n(out + begin, end - begin, shown[planes[unit]]);
                };
                some(first);
                uint32_t *to = out + (first << slow) + phase;
                if (slow == 2)
                    for (int unit = first + 1; unit < last; unit++, to += 4) to[0] = to[1] = to[2] = to[3] = shown[planes[unit]];
                else if (slow == 1)
                    for (int unit = first + 1; unit < last; unit++, to += 2) to[0] = to[1] = shown[planes[unit]];
                else
                    for (int unit = first + 1; unit < last; unit++) *to++ = shown[planes[unit]];
                some(last);
            }
            if (!(clxdat & 1)) {
                uint64_t seen[4] = {};
                for (int unit = first; unit <= last; unit++) seen[planes[unit] >> 6] |= uint64_t{1} << (planes[unit] & 63);
                for (int n = 0; n < 4; n++)
                    for (; seen[n] && !(clxdat & 1); seen[n] &= seen[n] - 1) collide(static_cast<uint8_t>(64 * n + std::countr_zero(seen[n])), 0);
            }
        }
        if (with_sprites) sprites_over(planes, phase, at, next, sprites, out);
        at = next;
    }
}

// The colours of all the planes' bits, where no pixel's depends on the one before.
const uint32_t *Lisa::shades() {
    const bool numbers = !(mode & LISA_DUAL) && !halves();
    if (numbers && !(con[4] >> 8)) return colour;
    const uint64_t now_of = uint64_t{con[4]} << 48 | uint64_t{con[2]} << 32 | (uint64_t{half} & KILL_HALF) << 16 | (uint64_t{con[3]} & 0x1c00) << 3 | (mode & (LISA_HAM | LISA_DUAL)) | (mode >> 12 & 7) | (mode >> 1 & 8);
    if (shade_of != now_of || shade_painted != painted) {
        shade_of = now_of, shade_painted = painted;
        for (int planes = 0; planes < 256; planes++) shade[planes] = numbers ? colour[planes ^ con[4] >> 8] : colour_of(static_cast<uint8_t>(planes), 0);
    }
    return shade;
}

void Lisa::hold_and_modify(const uint8_t *planes, int phase, int from, int to, uint32_t *out) {
    const int each = 1 << slow;
    for (int at = from; at < to;) {
        const int unit = (at + each - phase) >> slow, end = std::min(to, (unit << slow) + phase);
        const uint32_t shown = colour_of(planes[unit], 0);
        while (at < end) out[at++] = shown;
    }
}

// Where a sprite has a pixel.
void Lisa::sprites_over(const uint8_t *planes, int phase, int from, int to, const uint16_t *sprites, uint32_t *out) {
    const int each = 1 << slow;
    const bool shown = window_open && planes_seen, border = (mode & ENHANCED) && (bank & (BORDER_SPRITES | BORDER_BLANK)) == BORDER_SPRITES;
    for (int at = from; at < to;) {
        const uint16_t some = sprites[at];
        if (!some) {
            uint64_t four;
            while (at + 4 < to && (std::memcpy(&four, sprites + at + 1, 8), !four)) at += 4;
            at++;
            continue;
        }
        const int unit = (at + each - phase) >> slow, end = std::min(to, (unit << slow) + phase);
        int next = at + 1;
        while (next < end && sprites[next] == some) next++;
        if (planes_seen) collide(planes[unit], some);
        uint32_t over;
        if (shown ? sprite_colour(some, pairs_before(planes[unit]), over) : border && sprite_colour(some, 8, over)) std::fill_n(out + at, next - at, over);
        at = next;
    }
}

// Clocks without a write.
uint32_t *Lisa::clocks(uint16_t h, int count, uint32_t *out) {
    while (count > 0) {
        // The counter goes from $1C7 to 2: the first colour clock of a line still belongs to the line before.
        x = h ? static_cast<uint16_t>(2 * h) : uint16_t{0x1c6};
        if (h == LISAS_LINE) planes_seen = false;
        const int most = h == 0 ? 1 : h < LISAS_LINE ? std::min(count, LISAS_LINE - h) : count;
        for (int left = PIXELS * most; left > 0;) {
            const int alike = events(left);
            draw(alike, out);
            out += alike, left -= alike;
            const int at = sub + alike;
            x = static_cast<uint16_t>(x + (at >> 2)), now += static_cast<uint64_t>(at >> 2);
            sub = at & 3;
        }
        h = static_cast<uint16_t>(h + most), count -= most;
    }
    return out;
}

// ---- registers

// A colour counts two super high resolution pixels later; the delays of the others are in low resolution pixels.
void Lisa::put(uint16_t reg, uint64_t words) {
    int delay = 0;
    if (reg >= 0x140 && reg <= 0x17e) {
        delay = reg & 4 ? 2 : 3;
    } else {
        switch (reg) {
        case 0x100:
            mode = static_cast<uint16_t>(words >> 48);
            later(NEW_WORDS, words, 9);
            delay = 3;
            break;
        case 0x110:
            if (!planes_seen && !planes_come) planes_come = SEEN_AFTER + 1;
            data[0] = words;
            std::copy_n(data, 8, coming[coming_next]);
            words = coming_next, coming_next = (coming_next + 1) % std::size(coming);
            delay = WORDS_LATE;
            break;
        case 0x112: case 0x114: case 0x116: case 0x118: case 0x11a: case 0x11c: case 0x11e: data[(reg - 0x110) / 2] = words; return;
        case 0x102: delay = 3; break;
        case 0x104: later(HALVES, words, 1), delay = 4; break;
        case 0x106: bank = static_cast<uint16_t>(words >> 48), delay = 4; break;
        case 0x10c: case 0x08e: case 0x090: case 0x1e4: delay = 2; break;
        default: break;
        }
    }
    if (delay)
        later(reg, words, static_cast<uint64_t>(delay));
    else
        apply(reg, words);
}

void Lisa::later(uint16_t reg, uint64_t words, uint64_t delay) {
    if (waiting == static_cast<int>(std::size(pending))) return;
    const uint64_t at = now + delay;
    soonest = waiting ? std::min(soonest, at) : at;
    pending[waiting++] = {at, words, reg};
}

void Lisa::apply_pending() {
    int kept = 0;
    for (int n = 0; n < waiting; n++) {
        const Pending change = pending[n];
        if (change.at <= now) {
            apply(change.reg, change.words);
        } else {
            soonest = kept ? std::min(soonest, change.at) : change.at;
            pending[kept++] = change;
        }
    }
    waiting = kept;
}

void Lisa::apply(uint16_t reg, uint64_t words) {
    const auto value = static_cast<uint16_t>(words >> 48);
    if (reg >= 0x180 && reg <= 0x1be) {
        if (colours_are_read()) return;
        const uint32_t nibbles = (value & 0xf00u) << 8 | (value & 0x0f0u) << 4 | (value & 0x00fu);
        if (paints == std::size(paint)) repaint();
        const auto entry = static_cast<uint8_t>((bank >> 13) * 32 + (reg - 0x180) / 2);
        paint[paints++] = bank & LOW_NIBBLES ? Paint{0xf0f0f0, nibbles, entry} : Paint{0, nibbles * 0x11, entry};
        return;
    }
    if (reg >= 0x140 && reg <= 0x17e) {
        const int n = (reg - 0x140) / 8;
        Sprite &s = sprite[n];
        switch (reg & 6) {
        case 0: s.start = static_cast<uint16_t>((s.start & 7) | (value & 0xff) << 3); break;
        case 2:
            s.start = static_cast<uint16_t>((s.start & 0x7f8) | (value & 1) << 2 | (value >> 3 & 3));
            s.attached = value & 0x80;
            s.armed = false;
            break;
        case 4:
            s.data[0] = words;
            s.armed = true;
            busy |= 1 << n;
            break;
        default: s.data[1] = words; break;
        }
        // The clocks in which Alice's own fetches arrive.
        if ((habits & LATE_SPRITES) && (reg & 4) && x == 0x2c + 8 * n + 2 * (reg & 2)) begun_already(n);
        return;
    }
    switch (reg) {
    case 0x08e: case 0x090: case 0x1e4: {
        if (reg == 0x1e4)
            diw[2] = value | 0x8000;
        else
            diw[reg == 0x090] = value, diw[2] = 0;
        const int high = diw[2] ? diw[2] : 0x2000;
        window[0] = static_cast<uint16_t>(((diw[0] & 0xff) | (high << 3 & 0x100)) << 2 | (high >> 3 & 3));
        window[1] = static_cast<uint16_t>(((diw[1] & 0xff) | (high >> 5 & 0x100)) << 2 | (high >> 11 & 3));
        break;
    }
    case 0x098: clxcon[0] = value, clxcon[1] = 0; break;
    case 0x10e: clxcon[1] = value; break;
    case 0x100: case 0x102: case 0x104: case 0x106: con[(reg - 0x100) / 2] = value; break;
    case 0x10c: con[4] = value; break;
    case 0x1fc: fmode = value; break;
    case HALVES: half = value; break;
    case 0x110: latch = static_cast<uint8_t>(words), set[0].ready = set[1].ready = true; break;
    case NEW_WORDS: slow = slowness(value); break;
    default: break;
    }
}

uint16_t Lisa::colour_read(uint16_t reg) {
    repaint();
    const uint32_t entry = colour[(bank >> 13) * 32 + (reg - 0x180) / 2] >> (bank & LOW_NIBBLES ? 0 : 4);
    return static_cast<uint16_t>((entry >> 8 & 0xf00) | (entry >> 4 & 0x0f0) | (entry & 0x00f));
}

void Lisa::repaint() {
    for (int n = 0; n < paints; n++) colour[paint[n].entry] = (colour[paint[n].entry] & paint[n].kept) | paint[n].fresh;
    paints = 0, painted++;
}

// ---- pixels

// The scroll of the odd or the even planes, in super high resolution pixels.
uint16_t Lisa::scroll(int number) const {
    const int bits = con[1] >> (4 * number);
    return static_cast<uint16_t>((bits & 15) << 2 | (habits & COARSE_SCROLL ? 0 : bits >> 8 & 3) | (bits >> 10 & 3) << 6);
}

// What happens at the present pixel, and how many pixels from here on, `most` at the most, are the same but for what the converters give.
int Lisa::events(int most) {
    if (sub == 0 && waiting && now >= soonest) apply_pending();
    if (paints) {
        if (sub == 2)
            repaint();
        else
            most = std::min(most, sub < 2 ? 2 - sub : 6 - sub);
    }
    if (planes_come) {
        // It counts from the last of these pixels on.
        if (planes_come == 1)
            planes_come = 0, planes_seen = true;
        else
            most = std::min(most, planes_come - 1);
    }
    const int at = 4 * x + sub;
    if (at == window[0]) window_open = true;
    if (at == window[1]) window_open = false;
    for (const int edge : window)
        if (edge > at) most = std::min(most, edge - at);
    if (set[0].ready || set[1].ready) {
        const int mask = places() - 1;
        for (int n = 0; n < 2; n++) {
            if (!set[n].ready) continue;
            const int to_come = (scroll(n) - (at - 4)) & mask;
            if (to_come)
                most = std::min(most, to_come);
            else
                load(n);
        }
    }
    if (waiting) most = static_cast<int>(std::min<uint64_t>(static_cast<uint64_t>(most), 4 * (soonest - now) - sub));
    if (habits & EARLY_END)
        for (const int edge : {4 * 3, 4 * 16})
            if (edge > at) most = std::min(most, edge - at);
    if (planes_come) planes_come = static_cast<uint8_t>(planes_come - most);
    return most;
}

// The scroll comparator loads the converters.
void Lisa::load(int number) {
    Converters &c = set[number];
    const uint64_t (&words)[8] = coming[latch];
    c.ready = false;
    const int count = planes_asked(con[0]);
    uint64_t any = 0;
    for (int n = number; n < count; n += 2) any |= words[n];
    c.empty = !any, c.slow = slow, c.age = 0;
    if (!any) return;
    std::fill(std::begin(c.lane), std::end(c.lane), uint64_t{0});
    for (int n = number; n < count; n += 2)
        if (uint64_t bits = words[n])
            for (int byte = 0; bits; byte++, bits <<= 8) c.lane[byte] |= SPREAD[bits >> 56] << n;
}

// The planes' bits at the present pixel, and for how many pixels they stay.
inline int Lisa::next_bits(uint8_t &planes) const {
    int stay = MOST_PIXELS;
    planes = 0;
    for (const Converters &c : set) {
        if (c.empty) continue;
        const int bit = c.age >> c.slow;
        planes |= static_cast<uint8_t>(c.lane[bit >> 3] >> (8 * (bit & 7)));
        stay = std::min(stay, ((bit + 1) << c.slow) - c.age);
    }
    return stay;
}

// The converters shift `count` pixels out.
inline void Lisa::pass(int count) {
    for (Converters &c : set) {
        if (c.empty) continue;
        const int age = c.age + count;
        if (age >= LANE << c.slow)
            c.empty = true;
        else
            c.age = static_cast<uint16_t>(age);
    }
}

// Pixels without a sprite. `look`: the colour of a set of bits.
template <class Look> void Lisa::planes_only(int count, uint32_t *out, Look look) {
    while (count > 0) {
        uint8_t planes;
        const int stay = std::min(next_bits(planes), count);
        const uint32_t shown = look(planes);
        for (int n = 0; n < stay; n++) out[n] = shown;
        out += stay, count -= stay;
        pass(stay);
    }
}

// `count` pixels in which no register changes and no comparator but the sprites' finds anything.
void Lisa::draw(int count, uint32_t *out) {
    uint16_t sprites[MOST_PIXELS];
    const bool with_sprites = busy && sprite_pixels(count, sprites);
    const bool shown = window_open && planes_seen;
    // The planes' bits and BPLCON4 are the number of the colour, and nothing more.
    const bool plain = shown && !(mode & (LISA_HAM | LISA_DUAL)) && !halves() && !(habits & EARLY_END);
    const uint8_t other = con[4] >> 8;
    if (!with_sprites) {
        if (!shown) {
            std::fill_n(out, count, colour_of(0, 0));
            pass(count);
        } else if (!(clxdat & 1)) {
            planes_only(count, out, [this](uint8_t planes) { return collide(planes, 0), colour_of(planes, 0); });
        } else if (plain) {
            planes_only(count, out, [this, other](uint8_t planes) { return colour[planes ^ other]; });
        } else {
            planes_only(count, out, [this](uint8_t planes) { return colour_of(planes, 0); });
        }
        return;
    }
    const uint16_t *over = sprites;
    while (count > 0) {
        uint8_t planes;
        const int stay = std::min(next_bits(planes), count);
        for (int n = 0; n < stay;) {
            const uint16_t same = over[n];
            const uint32_t pixel = plain && !same ? colour[planes ^ other] : colour_of(planes, same);
            if (planes_seen && (same || !(clxdat & 1))) collide(planes, same);
            do out[n++] = pixel;
            while (n < stay && over[n] == same);
        }
        out += stay, over += stay, count -= stay;
        pass(stay);
    }
}

// ---- sprites

// A sprite's pixel in super high resolution ones.
int Lisa::sprite_size() const {
    switch (con[3] >> 6 & 3) {
    case 0: return con[0] & LISA_SUPER ? 2 : 4;
    case 1: return 4;
    case 2: return 2;
    default: return 1;
    }
}

// The next `count` pixels of the eight sprites, two bits each; false: there are none.
bool Lisa::sprite_pixels(int count, uint16_t *pixels) {
    const int size = sprite_size(), from = 4 * x + sub - 4;
    const uint16_t grid = sprite_grid(size);
    bool any = false;
    for (unsigned left = busy; left; left &= left - 1) {
        const int n = std::countr_zero(left);
        Sprite &s = sprite[n];
        const int begins = (s.start & grid) - from;
        const bool starts = s.armed && begins >= 0 && begins < count;
        int at = 0;
        for (int part = 0; part < 2; part++) {
            const int end = part == 0 && starts ? begins : count;
            while (at < end) {
                if (s.left == 0) {
                    if (!(s.shift[0] | s.shift[1])) {
                        s.shown = 0;
                        break;
                    }
                    s.shown = static_cast<uint8_t>(s.shift[0] >> 63 | s.shift[1] >> 63 << 1);
                    s.shift[0] <<= 1, s.shift[1] <<= 1;
                    s.left = static_cast<uint8_t>(size);
                }
                const int stay = std::min<int>(s.left, end - at);
                if (s.shown) {
                    if (!any) any = true, std::fill_n(pixels, count, uint16_t{0});
                    for (int k = 0; k < stay; k++) pixels[at + k] |= static_cast<uint16_t>(s.shown << (2 * n));
                }
                s.left = static_cast<uint8_t>(s.left - stay), at += stay;
            }
            if (!starts || part) break;
            at = begins;
            s.shift[0] = s.data[0], s.shift[1] = s.data[1], s.left = 0;
        }
        if (!s.armed && !(s.shift[0] | s.shift[1]) && s.left == 0) s.shown = 0, busy &= ~(1 << n);
    }
    return any;
}

// The sprite's new words, as if they had been there when it began in this line. See LATE_SPRITES.
void Lisa::begun_already(int number) {
    const int size = sprite_size();
    Sprite &s = sprite[number];
    const int begun = 4 * x - 4 - (s.start & sprite_grid(size));
    if (!s.armed || begun <= 0 || begun >= 64 * size) return;
    s.shift[0] = s.data[0] << begun / size, s.shift[1] = s.data[1] << begun / size;
    s.shown = static_cast<uint8_t>(s.shift[0] >> 63 | s.shift[1] >> 63 << 1);
    s.shift[0] <<= 1, s.shift[1] <<= 1;
    s.left = static_cast<uint8_t>(size - begun % size);
}

// ---- collisions

uint16_t Lisa::collisions() { return std::exchange(clxdat, uint16_t{0}) | 0x8000; }

// CLXCON and CLXCON2 (planes that count and the bits they must show, odd sprites that count) and CLXDAT.
void Lisa::collide(uint8_t planes, uint16_t sprites) {
    const int counts = (clxcon[0] >> 6 & 0x3f) | (clxcon[1] & 0xc0);
    const int bits = (clxcon[0] & 0x3f) | (clxcon[1] << 6 & 0xc0);
    const int wrong = (planes ^ bits) & counts;
    const bool odd = window_open && !(wrong & 0x55), even = window_open && !(wrong & 0xaa);
    int seen = odd && even;
    if (sprites) {
        // CLXCON's ENSP bits let the odd sprite of a pair count.
        static constexpr uint16_t COUNT[16] = {0x3333, 0x333f, 0x33f3, 0x33ff, 0x3f33, 0x3f3f, 0x3ff3, 0x3fff,
                                               0xf333, 0xf33f, 0xf3f3, 0xf3ff, 0xff33, 0xff3f, 0xfff3, 0xffff};
        unsigned some = sprites & COUNT[clxcon[0] >> 12];
        some |= some >> 1, some |= some >> 2;
        const int pairs = static_cast<int>((some & 1) | (some >> 3 & 2) | (some >> 6 & 4) | (some >> 9 & 8));
        if (odd && (even || (mode & LISA_DUAL))) seen |= pairs << 1;
        if (even) seen |= pairs << 5;
        // Bits 9 to 14: pairs 0 and 1, 0 and 2, 0 and 3, 1 and 2, 1 and 3, 2 and 3.
        static constexpr uint8_t BOTH[16] = {0, 0, 0, 1, 0, 2, 8, 11, 0, 4, 16, 21, 32, 38, 56, 63};
        seen |= BOTH[pairs] << 9;
    }
    clxdat |= static_cast<uint16_t>(seen);
}

// ---- colours

// Six planes, and the sixth halves.
bool Lisa::halves() const { return planes_asked(mode) == 6 && !(half & KILL_HALF); }

// How many pairs of sprites go before the playfield in front.
int Lisa::pairs_before(uint8_t planes) const {
    const int first = con[2] & 7, second = con[2] >> 3 & 7;
    if (!(mode & LISA_DUAL)) return planes ? second : 8;
    if ((planes & 0xaa) && (!(planes & 0x55) || (con[2] & 0x40))) return second;
    return planes & 0x55 ? first : 8;
}

uint32_t Lisa::colour_of(uint8_t planes, uint16_t sprites) {
    // The counter starts again before the line's end: vAmiga has no more of the planes there, Amiberry goes on (seen in Pinball Illusions).
    if ((habits & EARLY_END) && x >= 3 && x < 16) planes = 0;
    if (!window_open || !planes_seen) {
        hold = colour[0];
        if (!(mode & ENHANCED)) return hold;
        uint32_t over;
        if (sprites && (bank & (BORDER_SPRITES | BORDER_BLANK)) == BORDER_SPRITES && sprite_colour(sprites, 8, over)) return over;
        return bank & BORDER_BLANK ? 0 : hold;
    }
    const bool dual = mode & LISA_DUAL;
    const uint8_t other = con[4] >> 8;
    // The colour of the playfields.
    uint8_t index = planes;
    if (dual) {
        const auto four = [](int p) { return (p & 1) | (p >> 1 & 2) | (p >> 2 & 4) | (p >> 3 & 8); };
        const int one = four(planes), two = four(planes >> 1);
        if (two && (!one || (con[2] & 0x40)))
            index = static_cast<uint8_t>(two + SECOND[con[3] >> 10 & 7]);
        else
            index = static_cast<uint8_t>(one);
    }
    // Both playfields clear: colour 0 on vAmiga, BPLCON4 all the same on Amiberry.
    const uint8_t seen = (habits & CLEAR_IS_0) && dual && !index ? uint8_t{0} : index ^ other;
    uint32_t shown;
    if ((mode & (LISA_HAM | LISA_DUAL)) == LISA_HAM) {
        // Observed on Amiberry: BPLCON4 changes the two control bits and the number of a colour, not the bits that modify.
        const bool vamigas = habits & HAM_BITS;
        const uint8_t control = vamigas ? planes : seen, bits = vamigas ? seen : planes;
        if (planes_asked(mode) >= 7) {
            const uint32_t value = bits & 0xfcu;
            switch (control & 3) {
            case 0: hold = colour[seen >> 2]; break;
            case 1: hold = (hold & 0xffff03) | value; break;
            case 2: hold = (hold & 0x03ffff) | value << 16; break;
            default: hold = (hold & 0xff03ff) | value << 8; break;
            }
        } else {
            const uint32_t value = (bits & 15u) * (habits & SHORT_HAM6 ? 0x10 : 0x11);
            switch (control >> 4 & 3) {
            case 0: hold = colour[vamigas ? (planes & 15) ^ other : seen & 15]; break;
            case 1: hold = (hold & 0xffff00) | value; break;
            case 2: hold = (hold & 0x00ffff) | value << 16; break;
            default: hold = (hold & 0xff00ff) | value << 8; break;
            }
        }
        shown = hold;
    } else if (halves() && (habits & HALVES_ALL ? seen >> 5 == 1 : (seen & 32) && !dual)) {
        // The sixth bit, after BPLCON4.
        shown = colour[seen & 31] >> 1 & 0x7f7f7f;
    } else {
        shown = colour[seen];
    }
    if (sprites) sprite_colour(sprites, pairs_before(planes), shown);
    return shown;
}

// The sprite in front of the others, if it is in front of the playfield too.
bool Lisa::sprite_colour(uint16_t sprites, int behind, uint32_t &out) const {
    const int pair = std::countr_zero(sprites) / 4;
    if (pair >= behind) return false;
    const int pixel = sprites >> (4 * pair) & 15;
    const int even = con[4] & 0xf0, odd = con[4] << 4 & 0xf0;
    const int index = sprite[2 * pair + 1].attached ? odd + pixel : pixel & 3 ? even + 4 * pair + (pixel & 3) : odd + 4 * pair + (pixel >> 2);
    if ((habits & HALVES_ALL) && index >> 5 == 1 && halves())
        out = colour[index & 31] >> 1 & 0x7f7f7f;
    else
        out = colour[index];
    return true;
}

}  // namespace rr_chips
