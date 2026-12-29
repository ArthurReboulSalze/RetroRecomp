// A machine bent field by field, for check/images.cpp: each field one its chip believes gets a value of its own kind, several at once and with the beam
// anywhere in a line, where the damage by bytes never leads. From the independent read of 29 December 2026, which found with it what src/fits.cpp did not ask.
// Original code (MIT). The chips' own fields are private: the file that includes this one opens them.
#pragma once
#include "../src/amiga.h"

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <iterator>

namespace bent {
using namespace rr_chips;

static uint64_t R = 1;
static uint64_t rnd() { R ^= R << 13, R ^= R >> 7, R ^= R << 17; return R * 0x2545F4914F6CDD1Dull; }
static uint64_t n(uint64_t m) { return (rnd() >> 16) % m; }
static bool one_in(int k) { return n(k) == 0; }
template <class T> static void junk(T &v) {
    uint8_t *p = (uint8_t *)&v; const int how = (int)n(4);
    for (size_t k = 0; k < sizeof v; k++) p[k] = how == 0 ? 0 : how == 1 ? 0xff : (uint8_t)rnd();
}
template <class T> static void maybe(T &v, int k = 3) { if (one_in(k)) junk(v); }
static const uint16_t REGS[] = {0x08e, 0x090, 0x098, 0x100, 0x102, 0x104, 0x106, 0x108, 0x10c, 0x10e, 0x110, 0x110, 0x110, 0x112, 0x114, 0x11e, 0x140, 0x142, 0x144, 0x146, 0x17e, 0x180, 0x182, 0x1be, 0x1e4, 0x1fc, 0x1100, 0x1104, 0x092, 0x094, 0x096, 0x0e0, 0x0e2, 0x1dc, 0x1c0, 0x1c8, 0x1ce, 0x02a, 0x1058, 0x1092};
static uint16_t reg() { return one_in(12) ? (uint16_t)rnd() : REGS[n(std::size(REGS))]; }
static void change(Machine &m, bool aga) {
    if (one_in(2)) {            // the beam, and what is not drawn yet
        m.agnus.h = (uint16_t)n(one_in(4) ? 257 : 227), m.agnus.v = (uint16_t)(one_in(4) ? 312 : one_in(4) ? n(0x800) : n(313));
        m.remembered = n(2);
        const int most = m.agnus.h + m.remembered;
        m.undrawn = one_in(3) ? 0 : (uint16_t)n(most + 1), m.undrawn_from = m.undrawn ? (uint16_t)(most - m.undrawn) : (uint16_t)n(m.agnus.h + 2);
        m.undrawn_line = one_in(3) ? (uint16_t)rnd() : m.agnus.v, m.frames ^= n(2);
        m.heard = (uint16_t)n(one_in(6) ? 513 : 12);
        uint32_t at = m.undrawn ? m.undrawn_from : m.agnus.h;
        for (int k = 0; k < m.heard; k++) {
            at += (uint32_t)n((m.agnus.h - at) / (one_in(3) ? 1 : 4) + 1);
            if (at > m.agnus.h) at = m.agnus.h;
            m.writes[k] = {(uint16_t)at, reg(), (uint16_t)rnd(), (bool)n(2), (bool)n(2), rnd()}; if (k && m.writes[k - 1].by_bus && m.writes[k - 1].h == at && !one_in(200)) m.writes[k - 1].by_bus = false;
        }
    }
    maybe(m.row_end), maybe(m.last_line), maybe(m.frame_lines), maybe(m.window_news), maybe(m.bus), maybe(m.data_at), maybe(m.disk_news), maybe(m.owners), maybe(m.window), maybe(m.ports), maybe(m.data);
    m.tick = (uint8_t)n(6), m.missed = (uint8_t)n(4); if (one_in(4)) m.samples = (uint32_t)n(2049);
    if (one_in(2)) m.overlay_over = n(2);
    Agnus &a = m.agnus;
    if (one_in(2)) a.dmacon = (uint16_t)(0x200 | rnd());
    maybe(a.bplcon0), maybe(a.fetch_start), maybe(a.fetch_stop), maybe(a.modulo), maybe(a.plane), maybe(a.window), maybe(a.dma_past), maybe(a.window_past), maybe(a.sound), maybe(a.disk), maybe(a.sprite_next), maybe(a.sprite_first), maybe(a.dmacon_before), maybe(a.raised_next), maybe(a.raised), maybe(a.apart), maybe(a.dmacon_changed), maybe(a.dmacon_changed_at), maybe(a.held_line), maybe(a.resolution), maybe(a.sprite_loaded);
    if (aga) maybe(a.fmode);
    if (one_in(5)) { a.beamcon0 = (uint16_t)rnd(); a.htotal = (uint16_t)(0x20 + n(0xe0)); }
    if (one_in(3)) { a.clocks_now = (uint16_t)(20 + n(238)); a.blocked_now = one_in(2) ? UINT16_MAX : (uint16_t)(a.clocks_now - 3); }
    if (one_in(4)) a.lines_now = (uint16_t)(1 + n(0x801));
    a.steady_end = one_in(3) ? (int)n(a.clocks_now + 1) : 0, a.calm_end = one_in(3) ? (int)n(a.clocks_now + 1) : 0;
    if (one_in(3)) { a.fetches = 0; for (int k = 0; k < 32; k++) { a.unit[k] = (uint8_t)(one_in(3) ? 0 : n(aga ? 9 : 7)); if (a.unit[k]) a.fetches |= 1u << k; } }
    if (one_in(3)) a.unit_last = (uint8_t)((8 << n(3)) - 1), a.per_plane = (uint8_t)(1 << n(6)), a.fetch_clock = (uint8_t)n(32), a.planes_fetched = (uint8_t)n(9);
    if (aga && one_in(3)) a.plane_words = (uint8_t)(1 << n(3)), a.sprite_words = (uint8_t)(1 << n(3));
    for (bool *f : {&a.hold_blitter, &a.waits_for_genlock, &a.by_copper, &a.is_long_line, &a.is_long, &a.last_was_long, &a.no_limits, &a.window_open, &a.fetch_wanted, &a.fetch_allowed, &a.fetch_edge, &a.fetch_enabled, &a.sprites_barred, &a.window_opened, &a.fetch_ends, &a.fetching, &a.silent, &a.stop_asked, &a.last_unit, &a.disk_to_ram}) if (one_in(4)) *f = n(2);
    for (auto &s : a.sprite) if (one_in(3)) junk(s.pointer), junk(s.start), junk(s.stop), s.on = n(2), s.doubled = n(2);
    if (one_in(3)) { a.waiting = (int)n(17); for (int k = 0; k < a.waiting; k++) a.pending[k] = {a.now + n(6), reg(), (uint16_t)rnd()}; }
    if (one_in(3)) a.sound_wanted = (uint8_t)n(16);
    if (one_in(4)) a.disk_wanted = (uint8_t)n(4);
    if (one_in(3)) {            // a blit, and the Copper
        Blitter &b = a.blitter;
        junk(b.registers); b.is_running = n(2), b.is_busy = n(2);
        b.registers.width = (uint16_t)(1 + n(one_in(3) ? 2048 : 20)), b.registers.height = (uint16_t)(1 + n(one_in(3) ? 32768 : 20));
        b.x = (uint16_t)n(b.registers.width), b.y = (uint16_t)n(b.registers.height + 1), b.step = (uint8_t)n(7), b.lead = (uint8_t)n(3), b.tail = (uint8_t)n(3), b.d_full = n(2);
    }
    if (one_in(3)) { Copper &c = a.copper; junk(c.list), junk(c.words), junk(c.counter), junk(c.moved_value); c.moved = n(2), c.moved_to = reg(), c.odd = (uint16_t)n(2), c.which = (int)n(2), c.active = n(2), c.danger = n(2), c.state = (Copper::State)n(12); }
    if (!aga) {
        Denise &d = m.denise;
        maybe(d.x, 5), maybe(d.con), maybe(d.mode), maybe(d.busy), maybe(d.window), maybe(d.data), maybe(d.latch), maybe(d.coming), maybe(d.lane), maybe(d.colour), maybe(d.hold), maybe(d.clxcon), maybe(d.clxdat), maybe(d.asked);
        d.coming_next = (uint16_t)n(8);
        if (one_in(2)) { d.resolution = (Denise::Resolution)n(one_in(3) ? 3 : 2); d.fine[0] = one_in(3) ? (Denise::Resolution)n(3) : d.resolution, d.fine[1] = one_in(3) ? (Denise::Resolution)n(3) : d.resolution; }
        for (bool *f : {&d.ready[0], &d.ready[1], &d.window_open, &d.planes_seen, &d.planes_come}) if (one_in(2)) *f = n(2);
        for (auto &s : d.sprite) if (one_in(3)) s.start = (uint16_t)n(one_in(4) ? 65536 : 512), junk(s.data), junk(s.shift), s.half = (uint16_t)n(2), s.armed = n(2), s.attached = n(2);
        if (one_in(2)) { d.waiting = one_in(2) ? 1 : (int)n(17); d.soonest = UINT64_MAX; for (int k = 0; k < d.waiting; k++) { uint16_t r = reg(); d.pending[k] = {d.now + n(one_in(3) ? 64 : 10), r, r == 0x110 ? (uint16_t)n(8) : (uint16_t)rnd()}; d.soonest = std::min(d.soonest, d.pending[k].at); } if (one_in(4)) d.soonest = one_in(2) ? 0 : d.soonest - n(40); }
    } else {
        Lisa &l = m.lisa;
        maybe(l.x, 5), maybe(l.con), maybe(l.mode), maybe(l.bank), maybe(l.half), maybe(l.fmode), maybe(l.diw), maybe(l.window), maybe(l.busy), maybe(l.clxcon), maybe(l.clxdat), maybe(l.hold), maybe(l.data), maybe(l.coming), maybe(l.colour), maybe(l.shade), maybe(l.shade_of), maybe(l.painted), maybe(l.shade_painted), maybe(l.planes_come);
        l.coming_next = (uint8_t)n(8), l.latch = (uint8_t)n(8);
        if (one_in(2)) l.sub = (uint8_t)n(4);
        if (one_in(2)) l.slow = (uint8_t)n(3);
        if (one_in(2)) l.window_open = n(2), l.planes_seen = n(2);
        for (auto &c : l.set) if (one_in(2)) junk(c.lane), c.slow = one_in(3) ? (uint8_t)n(3) : l.slow, c.age = (uint16_t)n(64 << c.slow), c.ready = n(2), c.empty = n(2);
        for (auto &s : l.sprite) if (one_in(3)) s.start = (uint16_t)n(one_in(4) ? 65536 : 2048), junk(s.data), junk(s.shift), s.shown = (uint8_t)n(4), s.left = (uint8_t)rnd(), s.armed = n(2), s.attached = n(2);
        if (one_in(3)) l.paints = (uint8_t)n(3), junk(l.paint[0].entry), junk(l.paint[1].entry);
        if (one_in(2)) { l.waiting = one_in(2) ? 1 : (int)n(17); l.soonest = UINT64_MAX; for (int k = 0; k < l.waiting; k++) { uint16_t r = one_in(2) ? (uint16_t)0x110 : reg(); l.pending[k] = {l.now + n(one_in(3) ? 64 : 10), r == 0x110 ? n(8) : rnd(), r}; l.soonest = std::min(l.soonest, l.pending[k].at); } if (one_in(4)) l.soonest = one_in(2) ? 0 : l.soonest - n(40); }
    }
    Paula &p = m.paula;
    maybe(p.soonest, 6), maybe(p.levels, 5), maybe(p.level_of), maybe(p.held), maybe(p.coming), maybe(p.intreq), maybe(p.intena), maybe(p.serial_over, 6), maybe(p.potgo), maybe(p.on), maybe(p.dmacon);
    for (auto &c : p.channel) if (one_in(3)) junk(c.length), junk(c.period), junk(c.words_left), junk(c.ends), c.loudness = (uint16_t)n(65), junk(c.volume), c.state = (Paula::State)n(6), c.wants = n(2);
    if (one_in(4)) { p.waiting = (int)n(9); for (int k = 0; k < p.waiting; k++) p.pending[k] = {p.now + n(9), reg(), (uint16_t)rnd()}; }
    Keyboard &k = m.keyboard;
    if (one_in(3)) { k.state = (Keyboard::State)n(5), k.bits = (uint8_t)n(9), k.count = (int)n(11), k.wait = one_in(2) ? (uint32_t)n(300) : (uint32_t)rnd(), junk(k.typed), junk(k.starting), junk(k.down), junk(k.code), junk(k.held), k.starts = n(2), k.overflow = n(2), k.is_bad = n(2); }
    Disk &d = m.disk;
    if (one_in(3)) { d.motor = n(2), d.selected = n(2), d.state = (Disk::State)n(4), d.filled = (uint8_t)n(4), d.bits = (uint8_t)n(16), junk(d.left), junk(d.sync), junk(d.length), d.cylinder = (uint8_t)n(RR_DISK_TRACKS / 2), d.side = (uint8_t)n(2); if (one_in(3)) junk(d.next), junk(d.start); }
    for (auto &c : m.cia) for (auto *t : {&c.a, &c.b}) if (one_in(3)) junk(t->counter), junk(t->latch), junk(t->control), junk(t->count), junk(t->load), junk(t->single);
    for (auto &c : m.cia) if (one_in(4)) junk(c.port), junk(c.direction), junk(c.mask), junk(c.pending), junk(c.coming), junk(c.sent), junk(c.turns), junk(c.waits);
}

// The seven images the read of 29 December 2026 got past the check of that day, each from a real one: a name, or nullptr where it is the other Amiga's.
// All are to be refused.
constexpr int CRAFTED = 7;
static const char *craft(Machine &m, int which, bool aga) {
    const auto beam = [&](int v, int h, int from) {
        m.agnus.v = (uint16_t)v, m.agnus.h = (uint16_t)h, m.agnus.steady_end = m.agnus.calm_end = 0, m.window_news = 0;
        m.undrawn_from = (uint16_t)from, m.undrawn = (uint16_t)(h + 1 - from), m.undrawn_line = (uint16_t)v, m.remembered = true, m.heard = 0;
    };
    Denise &d = m.denise;
    Lisa &l = m.lisa;
    if (aga != (which > 3)) return nullptr;
    switch (which) {
    case 0:                     // `soonest` says never, though a word waits: it would be found in the past
        beam(100, 0x60, 0x14);
        m.writes[0] = {0x25, 0x180, 0x0f0, true, false, 0}, m.writes[1] = {0x26, 0x110, 0xffff, true, true, ~0ull}, m.heard = 2;
        d.planes_seen = true, d.waiting = 1, d.soonest = UINT64_MAX, d.pending[0] = {d.now + 3, 0x110, 0};
        return "Denise: a write nobody looks for";
    case 1:                     // a write of the present clock with nothing left to draw: one clock too many, on the last row there is
        beam(312, 0x40, 0x40);
        m.frames |= 1, m.undrawn = 0, m.heard = 1, m.writes[0] = {0x40, 0x180, 0x0f0, false, false, 0}, m.agnus.window_open = false;
        return "a write and nothing to draw";
    case 2:                     // the clock of a word for the planes is drawn with it, and here is something else in it
        beam(312, 0x40, 0x30);
        m.frames |= 1, m.heard = 2, m.writes[0] = {0x38, 0x110, 0xffff, true, true, ~0ull}, m.writes[1] = {0x38, 0x180, 0x0f0, false, false, 0};
        return "two words in one clock";
    case 3: d.lane[0] |= 0x8000000000000000ull; return "a fourth bit of a pixel";
    case 4:
        beam(100, 0x60, 2);
        m.writes[0] = {0x13, 0x180, 0x0f0, true, false, 0}, m.heard = 1;
        l.waiting = 1, l.soonest = UINT64_MAX, l.pending[0] = {l.now + 3, 0, 0x110};
        return "Lisa: a write nobody looks for";
    case 5: l.sub = 1, l.waiting = 1, l.pending[0] = {l.now + 3, 0, 0x110}, l.soonest = l.now + 3; return "Lisa: in the middle of a clock";
    default: l.waiting = 1, l.pending[0] = {l.now + 3, 0, 0x102}, l.soonest = l.now + (1ull << 62); return "Lisa: a write for the end of time";
    }
}

}  // namespace bent
