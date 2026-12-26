// Denise: see denise.h (MIT).
#include "denise.h"

#include <algorithm>
#include <bit>
#include <iterator>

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

}  // namespace

bool Denise::splits() const { return ecs && (mode & SUPER); }
bool Denise::black_border() const { return (mode & ECSENA) && (con[3] & BRDRBLNK); }

template <int N> void Denise::run(uint16_t h, int count, const Write *writes, int write_count, uint16_t *out) {
    const uint16_t end = static_cast<uint16_t>(h + count);
    for (const Write *last = writes + write_count; writes != last; writes++) {
        out = clocks<N>(h, writes->h - h, out);
        h = writes->h;
        write(writes->reg, writes->value);
        if (writes->reg != 0x110 || !writes->by_bus) continue;
        planes_come = true;
        out = clocks<N>(h++, 1, out);
        planes_come = false;
    }
    clocks<N>(h, end - h, out);
}
template void Denise::run<PIXELS>(uint16_t, int, const Write *, int, uint16_t *);
template void Denise::run<FINE_PIXELS>(uint16_t, int, const Write *, int, uint16_t *);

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
        const int alike = undisturbed(count);
        if (alike > 1)
            out = like_the_one_before<N>(alike, out), count -= alike;
        else
            out = pixel<N>(out), count--;
    }
    return out;
}

// How many pixels from here on, `most` at the most, in which no comparator finds anything and no write takes effect.
int Denise::undisturbed(int most) const {
    if (planes_come) return 0;
    if (waiting) {
        if (soonest <= now) return 0;
        most = static_cast<int>(std::min<uint64_t>(static_cast<uint64_t>(most), soonest - now));
    }
    for (const int edge : window)
        if (edge >= x) most = std::min(most, edge - x);
    const int phases = phases_of(resolution);
    for (int set = 0; set < 2; set++)
        if (ready[set]) most = std::min(most, ((con[1] >> (4 * set)) - (x - 1)) & phases);
    return most;
}

template <int N> uint16_t *Denise::pixel(uint16_t *out) {
    if (waiting > 0 && now >= soonest) apply_pending();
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

// Undisturbed pixels.
template <int N> uint16_t *Denise::like_the_one_before(int count, uint16_t *out) {
    const bool is_super = super(), low = fine[0] == Resolution::Low && fine[1] == Resolution::Low;
    if (!shown() && !busy && !splits()) {
        // The border: the converters shift their pixels out behind it.
        std::fill_n(out, count * (N / 2), border());
        out += count * (N / 2);
        for (int set = 0; set < 2; set++) {
            const int bits = count * (4 << static_cast<int>(fine[set]));
            lane[set] = bits < 64 ? lane[set] << bits : 0;
        }
        x = static_cast<uint16_t>(x + count), now += static_cast<uint64_t>(count);
        return out;
    }
    if (shown() && !busy && low && !is_super && !(mode & (HAM | DUAL))) {
        // Playfields and nothing else.
        for (int left = count; left--; out += N / 2) {
            const uint16_t planes = shift_out(0) | shift_out(1);
            std::fill_n(out, N / 2, planes < 32 ? colour[planes] : colour_of(planes, 0));
            if (!(clxdat & 1)) collide(planes, 0);
        }
        x = static_cast<uint16_t>(x + count), now += static_cast<uint64_t>(count);
        return out;
    }
    for (; count--; out += N / 2) {
        if (is_super) {
            super_pixel(out, N / 2);
        } else {
            uint16_t two[2];
            low_resolution_pixel(two);
            for (int n = 0; n < N / 2; n++) out[n] = two[4 * n / N];
        }
        x++, now++;
    }
    return out;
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
        case 0x102: case 0x110: case 0x112: case 0x114: case 0x116: case 0x118: case 0x11a: delay = 3; break;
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
        data[0] = value;
        std::copy(std::begin(data), std::end(data), latch);
        ready[0] = ready[1] = true;
        break;
    case 0x112: case 0x114: case 0x116: case 0x118: case 0x11a: data[(reg - 0x110) / 2] = value; break;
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
    const int count = con[0] >> 12 & 7;
    ready[set] = false;
    fine[set] = resolution;
    lane[set] = 0;
    for (int n = 0; n < 3; n++)
        if (2 * n + set < count) lane[set] |= spread(latch[2 * n + set]) << n;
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
        const int one = (planes & 1) | (planes >> 1 & 2) | (planes >> 2 & 4);
        const int two = (planes >> 1 & 1) | (planes >> 2 & 2) | (planes >> 3 & 4);
        if (two && (!one || (con[2] & 0x40)))
            index = two | 8, behind = second;
        else
            index = one, behind = one ? first : 8;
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
