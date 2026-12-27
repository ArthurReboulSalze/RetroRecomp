// Denise: see denise.h (MIT).
#include "denise.h"

#include <algorithm>
#include <bit>
#include <cstring>
#include <iterator>
#include <utility>

namespace rr_chips {
namespace {

// The colour clock a line of the picture begins with (horizontal blanking).
constexpr uint16_t BLANKING_ENDS = 0x12;
constexpr uint16_t HAM = 0x0800, DUAL = 0x0400, HIRES = 0x8000;
// BPLCON0 (ECS): super high resolution; BPLCON3 counts.
constexpr uint16_t SUPER = 0x0040, ECSENA = 0x0001;
// BPLCON2 (ECS): six planes are no half-brite, the sixth one counts for nothing.
constexpr uint16_t KILLEHB = 0x0200;
// BPLCON3 (ECS): the border is black.
constexpr uint16_t BRDRBLNK = 0x0020;
// Not a register: BPLCON0 again, for the resolution of new words.
constexpr uint16_t RESOLUTION = 0x1100;
// The last column the window's comparators find: the two pixels only a long line has are not looked at.
constexpr uint16_t LAST_COLUMN = 0x1c7;

// A plane's word as one bit in each of sixteen groups of four.
constexpr uint64_t spread(uint64_t word) {
    word = (word | word << 24) & 0x000000ff000000ff;
    word = (word | word << 12) & 0x000f000f000f000f;
    word = (word | word << 6) & 0x0303030303030303;
    return (word | word << 3) & 0x1111111111111111;
}
// The three bits of such a group as bits 0, 2 and 4: planes 1, 3 and 5.
constexpr uint8_t PLANES[8] = {0, 1, 4, 5, 16, 17, 20, 21};
constexpr uint16_t ODD_PLANES = 0x15;

// The bits of a byte as eight bytes, the first pixel's first in memory.
struct Bytes {
    uint8_t of[256][8];
};
constexpr Bytes make_bytes() {
    Bytes all{};
    for (int byte = 0; byte < 256; byte++)
        for (int n = 0; n < 8; n++) all.of[byte][n] = byte >> (7 - n) & 1;
    return all;
}
constexpr Bytes BYTES = make_bytes();
// Two playfields: the colour register of six planes' pixel, the first one before the second or the other way round.
struct Dual {
    uint8_t of[64];
    constexpr uint8_t operator[](int planes) const { return of[planes]; }
};
constexpr Dual make_dual(bool second_before) {
    Dual all{};
    for (int planes = 0; planes < 64; planes++) {
        const int one = (planes & 1) | (planes >> 1 & 2) | (planes >> 2 & 4), two = (planes >> 1 & 1) | (planes >> 2 & 2) | (planes >> 3 & 4);
        all.of[planes] = static_cast<uint8_t>(two && (!one || second_before) ? two | 8 : one);
    }
    return all;
}
constexpr Dual DUAL_INDEX[2] = {make_dual(false), make_dual(true)};
// Adds the pixels of a plane's word.
void add_word(uint8_t *planes, uint16_t word, int plane) {
    const uint8_t *halves[2] = {BYTES.of[word >> 8], BYTES.of[word & 0xff]};
    for (int half = 0; half < 2; half++, planes += 8) {
        uint64_t eight, before;
        std::memcpy(&eight, halves[half], 8), std::memcpy(&before, planes, 8);
        before |= eight << plane;
        std::memcpy(planes, &before, 8);
    }
}

}  // namespace

bool Denise::splits() const { return ecs && (mode & SUPER); }
bool Denise::black_border() const { return (mode & ECSENA) && (con[3] & BRDRBLNK); }

template <int N> void Denise::run(uint16_t h, int count, const Write *writes, int write_count, uint16_t *out) {
    const uint16_t end = static_cast<uint16_t>(h + count);
    for (const Write *last = writes + write_count; writes != last; writes++) {
        if (writes->reg >= 0x110 && writes->reg <= 0x11a && writes->by_bus && (writes = words<N>(h, end, writes, last, out)) == last) break;
        // A word for a plane but the first waits in its register, and nobody sees it until the first one's comes.
        if (writes->reg >= 0x112 && writes->reg <= 0x11a) {
            data[(writes->reg - 0x110) / 2] = writes->value;
            continue;
        }
        out = clocks<N>(h, writes->h - h, out);
        h = writes->h;
        write(writes->reg, writes->value);
        // In the clock the blanking ends `planes_seen` still tells of the line before.
        if (writes->reg != 0x110 || !writes->by_bus || (planes_seen && h != BLANKING_ENDS)) continue;
        planes_come = true;
        out = clocks<N>(h++, 1, out);
        planes_come = false;
    }
    clocks<N>(h, end - h, out);
}
template void Denise::run<PIXELS>(uint16_t, int, const Write *, int, uint16_t *);
template void Denise::run<FINE_PIXELS>(uint16_t, int, const Write *, int, uint16_t *);

// A stretch of the line in which nothing is written but the words the bitplanes fetch: all of it at once. Returns the first write after it, or
// `writes` where it is not that simple.
template <int N> const Denise::Write *Denise::words(uint16_t &h, uint16_t end, const Write *writes, const Write *last, uint16_t *&out) {
    if (!planes_seen || h <= BLANKING_ENDS || super() || resolution == Resolution::Super || fine[0] != resolution || fine[1] != resolution) return writes;
    // What is still on its way: the words before, at most.
    const bool one_waits = waiting == 1 && pending[0].reg == 0x110;
    if ((waiting && !one_waits) || (one_waits && (ready[0] || ready[1]))) return writes;
    // How far: a word has to be in the converters when the next one comes.
    const int phases = phases_of(resolution), apart = (phases + 1) / 2;
    const Write *stop = writes;
    int before = one_waits ? static_cast<int>(pending[0].at - now) - 3 + 2 * h : ready[0] || ready[1] ? 2 * h - 3 : -2 * phases;
    for (; stop != last && stop->reg >= 0x110 && stop->reg <= 0x11a && stop->by_bus; stop++) {
        if (stop->reg != 0x110) continue;
        if (2 * stop->h - before < 2 * apart) break;
        before = 2 * stop->h;
    }
    if (stop != last) end = stop->h;
    if (end < h + 2 * apart) return writes;

    const bool high = resolution == Resolution::High;
    const int from = 2 * h, count = 2 * (end - h), used = con[0] >> 12 & 7;
    alignas(8) uint8_t planes[4 * 257 + 32];
    std::memset(planes, 0, static_cast<size_t>(count << high) + 16);
    int first[2] = {count, count}, loaded[2] = {-1, -1};
    // The words `latch` holds go into the converters where the scroll comparators find their place, from pixel `at` on.
    const auto take = [&](int at) {
        for (int set = 0; set < 2; set++) {
            if (!ready[set]) continue;
            const int place = at + (((con[1] >> (4 * set)) - (from + at - 1)) & phases);
            if (place >= count) continue;
            ready[set] = false;
            first[set] = std::min(first[set], place), loaded[set] = place;
            for (int n = set; n < std::min(used, 6); n += 2) add_word(planes + (place << high), latch[n], n);
            lane[set] = lane_of(latch, set);
        }
    };
    const uint64_t before_these[2] = {lane[0], lane[1]};
    take(0);
    if (one_waits && pending[0].at < now + static_cast<uint64_t>(count)) {
        waiting = 0;
        std::copy_n(coming[pending[0].value], 6, latch);
        ready[0] = ready[1] = true;
        take(static_cast<int>(pending[0].at - now));
    }
    for (; writes != stop; writes++) {
        data[(writes->reg - 0x110) / 2] = writes->value;
        if (writes->reg != 0x110) continue;
        const int at = 2 * writes->h + 3 - from;
        if (at < count) {
            std::copy_n(data, 6, latch);
            ready[0] = ready[1] = true;
            take(at);
        } else {
            std::copy_n(data, 6, coming[coming_next]);
            later(0x110, coming_next, static_cast<uint64_t>(at));
            coming_next = (coming_next + 1) % std::size(coming);
        }
    }
    for (int set = 0; set < 2; set++) {
        uint64_t left = before_these[set];
        for (int n = 0; left && n < first[set] << high; n++, left <<= 4) planes[n] |= static_cast<uint8_t>(PLANES[left >> 60] << set);
        const int gone = 4 * ((count - std::max(loaded[set], 0)) << high);
        lane[set] = gone < 64 ? lane[set] << gone : 0;
    }
    x = static_cast<uint16_t>(from);
    out = high ? line_of<N, true>(planes, count, out) : line_of<N, false>(planes, count, out);
    x = static_cast<uint16_t>(from + count), now += static_cast<uint64_t>(count);
    h = end;
    return writes;
}

// Low resolution pixels from their planes, a byte for each pixel of the planes: the display window, the colours, the sprites and the collisions.
template <int N, bool HIGH> uint16_t *Denise::line_of(const uint8_t *planes, int count, uint16_t *out) {
    constexpr int EACH = HIGH ? 2 : 1, WIDE = N / 2 / EACH;
    uint16_t sprites[2 * 257];
    const bool some = sprites_of(count, sprites);
    // With hold and modify a pixel's colour depends on the one before.
    const bool apart = !(mode & HAM);
    uint16_t shade[64];
    if (apart) playfield_colours(shade);
    for (int at = 0; at < count;) {
        const int here = x + at;
        if (here == window[0]) window_open = true;
        if (here == window[1] && here <= LAST_COLUMN) window_open = false;
        int next = count;
        for (const int edge : window)
            if (edge > here) next = std::min(next, edge - x);
        uint16_t *to = out + at * (N / 2);
        const uint8_t *index = planes + at * EACH;
        const int many = (next - at) * EACH;
        if (!window_open) {
            std::fill_n(to, many * WIDE, border());
        } else {
            for (int n = 0; n < many; n++) {
                const uint16_t one = apart ? shade[index[n]] : colour_of(index[n], some ? sprites[at + n / EACH] : uint16_t{0});
                for (int k = 0; k < WIDE; k++) to[n * WIDE + k] = one;
            }
            if (!(clxdat & 1)) collide_all(index, many);
        }
        for (int n = at; some && n < next; n++) {
            if (!sprites[n]) continue;
            for (int half = 0; half < EACH; half++) {
                const uint16_t pixel = planes[n * EACH + half];
                if (apart) std::fill_n(out + (n * EACH + half) * WIDE, WIDE, colour_of(pixel, sprites[n]));
                collide(pixel, HIGH && half == 0 ? uint16_t{0} : sprites[n]);
            }
        }
        at = next;
    }
    return out + count * (N / 2);
}

// The sprites' pixels of the next `count` low resolution pixels, in which no register changes. False: there are none.
bool Denise::sprites_of(int count, uint16_t *pixels) {
    bool some = false;
    for (unsigned left = busy; left; left &= left - 1) {
        const int number = std::countr_zero(left);
        Sprite &s = sprite[number];
        const int start = s.armed ? s.start + 1 - x : -1;
        const auto shift_out = [&](int from, int to) {
            if (!(s.shift[0] | s.shift[1]) || from >= to) return;
            if (!std::exchange(some, true)) std::fill_n(pixels, count, uint16_t{0});
            for (int n = from; n < std::min(to, from + 16); n++) {
                pixels[n] = static_cast<uint16_t>(pixels[n] | static_cast<unsigned>(s.shift[0] >> 15 | s.shift[1] >> 15 << 1) << (2 * number));
                s.shift[0] = static_cast<uint16_t>(s.shift[0] << 1), s.shift[1] = static_cast<uint16_t>(s.shift[1] << 1);
            }
        };
        const bool begins = start >= 0 && start < count;
        shift_out(0, begins ? start : count);
        if (begins) {
            std::copy_n(s.data, 2, s.shift);
            shift_out(start, count);
        }
        if (!s.armed && !(s.shift[0] | s.shift[1])) busy &= ~(1 << number);
    }
    return some;
}

// The playfields' collision, which any of these pixels can bring.
void Denise::collide_all(const uint8_t *planes, int count) {
    collide(planes[0], 0);
    if (clxdat & 1) return;
    uint64_t seen = 0;
    for (int n = 0; n < count; n++) seen |= uint64_t{1} << planes[n];
    for (; seen && !(clxdat & 1); seen &= seen - 1) collide(static_cast<uint16_t>(std::countr_zero(seen)), 0);
}

// Clocks without a write.
template <int N> uint16_t *Denise::clocks(uint16_t h, int count, uint16_t *out) {
    while (count > 0) {
        // The counter goes from $1C7 ($1C9 after a long line) to 2: the first colour clock of a line still belongs to the line before.
        if (h) x = static_cast<uint16_t>(2 * h);
        if (h == BLANKING_ENDS) planes_seen = false;
        const int most = h == 0 ? 1 : h < BLANKING_ENDS ? std::min(count, BLANKING_ENDS - h) : count;
        out = pixels<N>(2 * most, out);
        h = static_cast<uint16_t>(h + most), count -= most;
    }
    return out;
}

// Low resolution pixels.
template <int N> uint16_t *Denise::pixels(int count, uint16_t *out) {
    while (count > 0) {
        if (waiting > 0 && now >= soonest) apply_pending();
        if (planes_come || super()) {
            out = pixel<N>(out), count--;
            continue;
        }
        start_pixel();
        // A word of super high resolution that comes in after the mode is over.
        if (super()) {
            super_pixel(out, N / 2);
            out += N / 2, x++, now++, count--;
            continue;
        }
        const int alike = std::min(count, 1 + undisturbed());
        out = like_the_one_before<N>(alike, out), count -= alike;
    }
    return out;
}

// How many pixels after this one in which no comparator finds anything and no write takes effect.
int Denise::undisturbed() const {
    int most = 2 * 257;
    if (waiting) most = static_cast<int>(std::min<uint64_t>(static_cast<uint64_t>(most), soonest - now));
    for (const int edge : window)
        if (edge > x) most = std::min(most, edge - x);
    const int phases = phases_of(resolution);
    for (int set = 0; set < 2; set++)
        if (ready[set]) most = std::min(most, ((con[1] >> (4 * set)) - (x - 1)) & phases);
    // An armed sprite begins in the pixel after its position.
    for (unsigned some = busy; some; some &= some - 1) {
        const Sprite &s = sprite[std::countr_zero(some)];
        if (s.armed && s.start >= x) most = std::min(most, s.start + 1 - x);
    }
    return most - 1;
}

template <int N> uint16_t *Denise::pixel(uint16_t *out) {
    start_pixel();
    if (super()) {
        super_pixel(out, N / 2);
    } else {
        uint16_t two[2];
        low_resolution_pixel(two);
        for (int n = 0; n < N / 2; n++) out[n] = two[4 * n / N];
    }
    x++, now++;
    return out + N / 2;
}

// Pixels of which only the first can bring something new, which `start_pixel` has seen to, but for the sprites.
template <int N> uint16_t *Denise::like_the_one_before(int count, uint16_t *out) {
    for (unsigned some = busy; some; some &= some - 1) {
        Sprite &s = sprite[std::countr_zero(some)];
        if (s.armed && x == s.start + 1) std::copy_n(s.data, 2, s.shift);
    }
    const bool drawing = pixels_left();
    x = static_cast<uint16_t>(x + count), now += static_cast<uint64_t>(count);
    if (!drawing && !shown()) {
        // The border: the converters shift their pixels out behind it.
        std::fill_n(out, count * (N / 2), border());
        for (int set = 0; set < 2; set++) {
            const int bits = count * (4 << static_cast<int>(fine[set]));
            lane[set] = bits < 64 ? lane[set] << bits : 0;
        }
        return out + count * (N / 2);
    }
    if (fine[0] == Resolution::Low && fine[1] == Resolution::Low) return playfields<N, false>(count, drawing, out);
    return playfields<N, true>(count, drawing, out);
}

// Pixels of low and high resolution. `drawing`: a sprite has pixels left.
template <int N, bool HIGH> uint16_t *Denise::playfields(int count, bool drawing, uint16_t *out) {
    const bool simple = shown() && !(mode & (HAM | DUAL));
    if (!drawing && simple && !(lane[0] | lane[1])) {
        std::fill_n(out, count * (N / 2), colour[0]);
        if (!(clxdat & 1)) collide(0, 0);
        return out + count * (N / 2);
    }
    const bool twice[2] = {fine[0] != Resolution::Low, fine[1] != Resolution::Low};
    for (; count--; out += N / 2) {
        const uint16_t sprites = drawing ? next_sprite_pixels() : uint16_t{0};
        uint16_t planes = shift_out(0) | shift_out(1);
        for (int half = 0; half < (HIGH ? 2 : 1); half++) {
            if (half == 1) {
                if (twice[0]) planes = shift_out(0, planes);
                if (twice[1]) planes = shift_out(1, planes);
            }
            const uint16_t shade = simple && !sprites && planes < 32 ? colour[planes] : colour_of(planes, sprites);
            std::fill_n(out + half * (N / 4), HIGH ? N / 4 : N / 2, shade);
            if (planes_seen && (sprites || !(clxdat & 1))) collide(planes, HIGH && half == 0 ? uint16_t{0} : sprites);
        }
    }
    return out;
}

// The sprites' converters are not all empty.
bool Denise::pixels_left() const {
    unsigned left = 0;
    for (unsigned some = busy; some; some &= some - 1) {
        const Sprite &s = sprite[std::countr_zero(some)];
        left |= s.shift[0] | s.shift[1];
    }
    return left;
}

// `sprite_pixels` where no comparator finds anything.
uint16_t Denise::next_sprite_pixels() {
    unsigned pixels = 0;
    for (unsigned some = busy; some; some &= some - 1) {
        const int n = std::countr_zero(some);
        Sprite &s = sprite[n];
        pixels |= static_cast<unsigned>(s.shift[0] >> 15 | s.shift[1] >> 15 << 1) << (2 * n);
        s.shift[0] = static_cast<uint16_t>(s.shift[0] << 1), s.shift[1] = static_cast<uint16_t>(s.shift[1] << 1);
        if (!s.armed && !(s.shift[0] | s.shift[1])) busy &= ~(1 << n);
    }
    return static_cast<uint16_t>(pixels);
}

void Denise::write(uint16_t reg, uint16_t value) {
    int delay = 0;
    if (reg >= 0x140 && reg <= 0x17e) {
        delay = reg & 4 ? 2 : 3;
    } else {
        switch (reg) {
        case 0x100:
            mode = value;
            later(RESOLUTION, value, 9);
            delay = 3;
            break;
        case 0x102: delay = 3; break;
        // The words of all the planes go on together, as they are now.
        case 0x110:
            data[0] = value;
            value = coming_next, coming_next = (coming_next + 1) % std::size(coming);
            std::copy_n(data, 6, coming[value]);
            delay = 3;
            break;
        case 0x112: case 0x114: case 0x116: case 0x118: case 0x11a: data[(reg - 0x110) / 2] = value; return;
        case 0x104: delay = 4; break;
        case 0x08e: case 0x090: case 0x1e4: delay = 2; break;
        default: break;
        }
    }
    if (delay)
        later(reg, value, static_cast<uint64_t>(delay));
    else
        apply(reg, value);
}

void Denise::later(uint16_t reg, uint16_t value, uint64_t delay) {
    if (waiting == static_cast<int>(std::size(pending))) return;
    const uint64_t at = now + delay;
    soonest = waiting ? std::min(soonest, at) : at;
    pending[waiting++] = {at, reg, value};
}

void Denise::apply_pending() {
    int kept = 0;
    for (int n = 0; n < waiting; n++) {
        const Pending change = pending[n];
        if (change.at <= now) {
            apply(change.reg, change.value);
        } else {
            soonest = kept ? std::min(soonest, change.at) : change.at;
            pending[kept++] = change;
        }
    }
    waiting = kept;
}

void Denise::apply(uint16_t reg, uint16_t value) {
    if (reg >= 0x180 && reg <= 0x1be) {
        colour[(reg - 0x180) / 2] = value & 0xfff;
        return;
    }
    if (reg >= 0x140 && reg <= 0x17e) {
        const int number = (reg - 0x140) / 8;
        Sprite &s = sprite[number];
        switch (reg & 6) {
        case 0: s.start = static_cast<uint16_t>((s.start & 1) | (value & 0xff) << 1); break;
        case 2:
            s.start = (s.start & 0x1fe) | (value & 1);
            s.half = value >> 4 & 1;
            s.attached = value & 0x80;
            s.armed = false;
            break;
        case 4:
            s.data[0] = value;
            s.armed = true;
            busy |= 1 << number;
            break;
        default: s.data[1] = value; break;
        }
        return;
    }
    switch (reg) {
    // Either one ends what DIWHIGH said of both.
    case 0x08e: window[0] = value & 0xff, window[1] = (window[1] & 0xff) | 0x100; break;
    case 0x090: window[0] &= 0xff, window[1] = (value & 0xff) | 0x100; break;
    case 0x098: clxcon = value; break;
    case 0x100: case 0x102: case 0x104: con[(reg - 0x100) / 2] = value; break;
    case 0x106:
        if (ecs) con[3] = value;
        break;
    // DIWHIGH: the window's highest horizontal bits, until the next write to DIWSTRT or DIWSTOP.
    case 0x1e4:
        if (!ecs) break;
        window[0] = static_cast<uint16_t>((window[0] & 0xff) | (value & 0x20) << 3);
        window[1] = static_cast<uint16_t>((window[1] & 0xff) | (value & 0x2000) >> 5);
        break;
    case RESOLUTION: resolution = ecs && (value & SUPER) ? Resolution::Super : value & HIRES ? Resolution::High : Resolution::Low; break;
    case 0x110:
        std::copy_n(coming[value], 6, latch);
        ready[0] = ready[1] = true;
        break;
    default: break;
    }
}

// The window's comparators and the converters' loads, at each low resolution pixel.
void Denise::start_pixel() {
    if (x == window[0]) window_open = true;
    if (x == window[1] && x <= LAST_COLUMN) window_open = false;
    if (!ready[0] && !ready[1]) return;
    // The scroll comparators load the converters.
    const int phases = phases_of(resolution), phase = (x - 1) & phases;
    for (int set = 0; set < 2; set++)
        if (ready[set] && phase == (con[1] >> (4 * set) & phases)) load(set);
}

void Denise::load(int set) {
    ready[set] = false;
    fine[set] = resolution;
    lane[set] = lane_of(latch, set);
}
uint64_t Denise::lane_of(const uint16_t words[6], int set) const {
    const int count = con[0] >> 12 & 7;
    uint64_t pixels = 0;
    for (int n = 0; n < 3; n++)
        if (2 * n + set < count) pixels |= spread(words[2 * n + set]) << n;
    return pixels;
}

// The next pixel of the odd planes (`set` 0) or of the even ones.
uint16_t Denise::shift_out(int set) {
    const uint64_t bits = lane[set];
    lane[set] = bits << 4;
    return static_cast<uint16_t>(PLANES[bits >> 60] << set);
}

// The same in the place of that set's bits in `planes`.
uint16_t Denise::shift_out(int set, uint16_t planes) { return static_cast<uint16_t>((planes & ~(ODD_PLANES << set)) | shift_out(set)); }

void Denise::low_resolution_pixel(uint16_t out[2]) {
    const uint16_t sprites = sprite_pixels(0);
    uint16_t planes = 0;
    // In low resolution the second pixel is the first again, unless BPL1DAT comes in between.
    if (fine[0] == Resolution::Low && fine[1] == Resolution::Low && (planes_seen || !planes_come)) {
        planes = shift_out(0) | shift_out(1);
        out[0] = out[1] = colour_of(planes, sprites);
        if (planes_seen) collide(planes, sprites);
        return;
    }
    for (int half = 0; half < 2; half++) {
        for (int set = 0; set < 2; set++)
            if (half == 0 || fine[set] != Resolution::Low) planes = shift_out(set, planes);
        if (half == 1 && (x & 1)) planes_seen |= planes_come;
        out[half] = colour_of(planes, sprites);
        if (planes_seen) collide(planes, half == 1 ? sprites : 0);
    }
}

// The four super high resolution pixels of a low resolution one, of which `out` takes each (`count` 4) or every other.
void Denise::super_pixel(uint16_t *out, int count) {
    // The colour registers are too slow for these pixels: each holds two bits per gun for two of them. The first and the third pixel choose
    // one register together, which gives the one its high bits and the other its low bits; so do the second and the fourth. Sprites choose
    // theirs apart from the playfield, among the upper sixteen. So on Amiberry; `like_vamiga` has the high bits in the even pixels, one
    // choice for all, and a border that takes no part.
    const bool split = mode & SUPER;
    uint16_t index[4]{}, of_sprite[4]{}, whole[4]{};
    bool is_whole[4]{};
    uint16_t planes = 0, sprites = 0;       // sprites are twice as fine here
    for (int k = 0; k < 4; k++) {
        for (int set = 0; set < 2; set++) {
            const Resolution speed = fine[set];
            if (k == 0 || speed == Resolution::Super || (speed == Resolution::High && k == 2)) planes = shift_out(set, planes);
        }
        if (k == 0 || (k == 2 && split)) sprites = sprite_pixels(static_cast<uint16_t>(k / 2));
        if (k == 2 && (x & 1)) planes_seen |= planes_come;
        if (!split || (!shown() && (like_vamiga || black_border()))) {
            is_whole[k] = true, whole[k] = colour_of(planes, sprites);
        } else if (shown()) {
            const Choice choice = choose(planes, sprites);
            if (choice.of_sprite && !like_vamiga)
                of_sprite[k] = choice.index, index[k] = choose(planes, 0).index;
            else
                index[k] = choice.index;
        }
        if (planes_seen) collide(planes, sprites);
    }
    for (int n = 0; n < count; n++) {
        const int k = n * (4 / count);
        if (is_whole[k]) {
            out[n] = whole[k];
            continue;
        }
        const uint16_t *from = of_sprite[k] ? of_sprite : index;
        const int both = colour[(of_sprite[k] ? 16 : 0) | (from[(k & 1) | 2] & 3) << 2 | (from[k & 1] & 3)];
        const bool high = like_vamiga ? !(k & 1) : k < 2;
        out[n] = static_cast<uint16_t>((both >> (high ? 2 : 0) & 0x333) * 5);
    }
}

// The pixels of the eight sprites, two bits each. `half`: in super high resolution a sprite's pixels are half as wide, and SPRxCTL's bit 4
// is one more bit of its position.
uint16_t Denise::sprite_pixels(uint16_t half) {
    if (!busy) return 0;
    const bool split = splits();
    unsigned pixels = 0;
    for (unsigned left = busy; left; left &= left - 1) {
        const int n = std::countr_zero(left);
        Sprite &s = sprite[n];
        if (s.armed && x == s.start + 1 && (!split || half == s.half)) s.shift[0] = s.data[0], s.shift[1] = s.data[1];
        pixels |= static_cast<unsigned>(s.shift[0] >> 15 | s.shift[1] >> 15 << 1) << (2 * n);
        s.shift[0] = static_cast<uint16_t>(s.shift[0] << 1), s.shift[1] = static_cast<uint16_t>(s.shift[1] << 1);
        if (!s.armed && !(s.shift[0] | s.shift[1])) busy &= ~(1 << n);
    }
    return static_cast<uint16_t>(pixels);
}

uint16_t Denise::collisions() {
    const uint16_t seen = clxdat | 0x8000;
    asked = NOTHING, clxdat = 0;
    return seen;
}

// CLXCON (planes that count and the bits they must show, odd sprites that count) and CLXDAT.
void Denise::collide(uint16_t planes, uint16_t sprites) {
    const bool dual = mode & DUAL;
    if (!sprites && ((clxdat & 1) || !window_open)) return;
    const uint64_t question = uint64_t{clxcon} << 32 | uint64_t{sprites} << 16 | static_cast<uint64_t>(window_open << 9 | dual << 8 | planes);
    if (question == asked) return;
    asked = question;
    const int wrong = (planes ^ clxcon) & (clxcon >> 6 & 0x3f);
    const bool odd = window_open && !(wrong & ODD_PLANES), even = window_open && !(wrong & ODD_PLANES << 1);
    if (!sprites) {
        clxdat |= odd && even;
        return;
    }
    int pairs = 0;
    for (int pair = 0; pair < 4; pair++)
        if (sprites >> (4 * pair) & (clxcon >> (12 + pair) & 1 ? 15 : 3)) pairs |= 1 << pair;
    int seen = odd && even;
    // Outside dual playfield the odd planes count only where the even ones match too (observed on vAmiga).
    if (odd && (even || dual)) seen |= pairs << 1;
    if (even) seen |= pairs << 5;
    static constexpr int BOTH[6] = {3, 5, 9, 6, 10, 12};
    for (int n = 0; n < 6; n++)
        if ((pairs & BOTH[n]) == BOTH[n]) seen |= 1 << (9 + n);
    clxdat |= static_cast<uint16_t>(seen);
}

Denise::Choice Denise::choose(uint16_t planes, uint16_t sprites) const {
    const int first = con[2] & 7, second = con[2] >> 3 & 7;
    // The colour of the playfields, and how many pairs of sprites go before the one in front.
    int index = planes, behind = planes ? second : 8;
    if (mode & DUAL) {
        index = DUAL_INDEX[con[2] >> 6 & 1][planes & 63];
        behind = index & 8 ? second : index ? first : 8;
    }
    if (sprites) {
        // Only the first pair that has a pixel here counts.
        int pair = 0;
        while (!(sprites >> (4 * pair) & 15)) pair++;
        const int pixel = sprites >> (4 * pair) & 15;
        if (pair < behind) {
            if (sprite[2 * pair + 1].attached) return {static_cast<uint16_t>(16 + pixel), true};
            return {static_cast<uint16_t>(16 + 4 * pair + (pixel & 3 ? pixel & 3 : pixel >> 2)), true};
        }
    }
    return {static_cast<uint16_t>(index), false};
}

void Denise::playfield_colours(uint16_t (&to)[64]) const {
    if (mode & DUAL) {
        for (uint16_t planes = 0; planes < 64; planes++) to[planes] = colour[choose(planes, 0).index];
        return;
    }
    // Six planes, or fewer now, while pixels of six are still on their way.
    const bool killed = ecs && (con[2] & KILLEHB);
    std::copy_n(colour, 32, to);
    for (int n = 0; n < 32; n++) to[32 + n] = killed ? like_vamiga ? uint16_t{0} : colour[n] : static_cast<uint16_t>(colour[n] | HALF);
}

uint16_t Denise::colour_of(uint16_t planes, uint16_t sprites) {
    if (!shown()) return border();
    if (!sprites && planes < 32 && !(mode & (HAM | DUAL))) return colour[planes];
    const Choice choice = choose(planes, sprites);
    if ((mode & (HAM | DUAL | HIRES)) == HAM && !splits()) {
        const int value = planes & 15;
        switch (planes >> 4) {
        case 0: hold = colour[value]; break;
        case 1: hold = static_cast<uint16_t>((hold & 0xff0) | value); break;
        case 2: hold = static_cast<uint16_t>((hold & 0x0ff) | value << 8); break;
        default: hold = static_cast<uint16_t>((hold & 0xf0f) | value << 4); break;
        }
        if (!choice.of_sprite) return hold;
    }
    if (choice.index < 32) return colour[choice.index];
    const bool killed = ecs && (con[2] & KILLEHB);
    if (killed && like_vamiga) return 0;
    return colour[choice.index - 32] | (killed ? uint16_t{0} : HALF);
}

}  // namespace rr_chips
