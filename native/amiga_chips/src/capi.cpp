// The C interface (include/rr_amiga_chipset.h): what a host calls. The chips are plain values in the caller's memory (MIT).
#include "amiga.h"

#include <algorithm>
#include <new>
#include <type_traits>
#include <utility>

namespace rr_chips {
namespace {

// The C interface's opaque types and the chips behind them.
template <class C> struct Behind;
template <> struct Behind<RrBlitter> { using Chip = Blitter; };
template <> struct Behind<RrAgnus> { using Chip = Agnus; };
template <> struct Behind<RrDenise> { using Chip = Denise; };
template <> struct Behind<RrLisa> { using Chip = Lisa; };
template <> struct Behind<RrPaula> { using Chip = Paula; };
template <> struct Behind<RrSound> { using Chip = Sound; };
template <> struct Behind<RrCia> { using Chip = Cia; };
template <> struct Behind<RrKeyboard> { using Chip = Keyboard; };
template <> struct Behind<RrMachine> { using Chip = Machine; };

template <class C> auto &chip(C *at) { return *reinterpret_cast<typename Behind<C>::Chip *>(at); }
template <class C> const auto &chip(const C *at) { return *reinterpret_cast<const typename Behind<C>::Chip *>(at); }

// A copy of the bytes is a snapshot, and 8 bytes is all the alignment the header promises.
template <class Chip, class C, class... With> void make(C *at, With... with) {
    static_assert(std::is_trivially_copyable_v<Chip> && std::is_trivially_destructible_v<Chip> && alignof(Chip) <= 8);
    ::new (static_cast<void *>(at)) Chip(with...);
}

uint32_t packed(Requests asked) { return asked.words | static_cast<uint32_t>(asked.restarts) << 8; }

}  // namespace
}  // namespace rr_chips

using namespace rr_chips;

extern "C" {

size_t rr_blitter_size() { return sizeof(Blitter); }
void rr_blitter_init(RrBlitter *at) { make<Blitter>(at); }
void rr_blitter_start(RrBlitter *b, const RrBlitRegisters *r) {
    Blitter &blitter = chip(b);
    blitter.registers = *r;
    blitter.write_b_data(r->data[1]);
    blitter.start();
}
void rr_blitter_slot(RrBlitter *b, uint8_t *ram, size_t ram_size, int granted, RrBlitSlot *out) {
    const Slot slot = chip(b).slot({ram, ram_size}, granted != 0);
    *out = {slot.kind, slot.address, slot.data};
}
uint32_t rr_blitter_flags(const RrBlitter *b) {
    const Blitter &blitter = chip(b);
    return blitter.running() * RR_BLIT_RUNNING | blitter.busy() * RR_BLIT_BUSY | blitter.zero() * RR_BLIT_ZERO;
}
void rr_blitter_registers(const RrBlitter *b, RrBlitRegisters *out) { *out = chip(b).registers; }

size_t rr_agnus_size() { return sizeof(Agnus); }
void rr_agnus_init(RrAgnus *at, uint16_t v, uint16_t h) {
    make<Agnus>(at);
    chip(at).v = v, chip(at).h = h;
}
void rr_alice_init(RrAgnus *at, uint16_t v, uint16_t h) { rr_agnus_init(at, v, h), chip(at).make_alice(); }
void rr_agnus_write(RrAgnus *a, uint16_t reg, uint16_t value) { chip(a).write(reg, value); }
void rr_agnus_clock(RrAgnus *a, uint8_t *ram, size_t ram_size, RrBus *out) {
    const Bus bus = chip(a).clock({ram, ram_size});
    *out = {bus.owner, bus.address, bus.data, bus.reg, {static_cast<uint16_t>(bus.all >> 32), static_cast<uint16_t>(bus.all >> 16), static_cast<uint16_t>(bus.all)}, bus.words};
}
uint32_t rr_agnus_beam(const RrAgnus *a) { return static_cast<uint32_t>(chip(a).v) << 16 | chip(a).h; }
uint32_t rr_agnus_flags(const RrAgnus *a) {
    const Agnus &agnus = chip(a);
    return agnus.window_is_open() | agnus.bitplane_dma() << 1 | agnus.interlaced() << 2 | agnus.was_long() << 3;
}
uint16_t rr_agnus_interrupts(const RrAgnus *a) { return chip(a).interrupts(); }
void rr_agnus_sound_requests(RrAgnus *a, uint32_t asked) { chip(a).sound_requests(static_cast<uint8_t>(asked), static_cast<uint8_t>(asked >> 8)); }

size_t rr_denise_size() { return sizeof(Denise); }
void rr_denise_init(RrDenise *at) { make<Denise>(at); }
void rr_denise_write(RrDenise *d, uint16_t reg, uint16_t value) { chip(d).write(reg, value); }
void rr_denise_clock(RrDenise *d, uint16_t h, uint16_t reg, uint16_t value, uint16_t out[4]) { chip(d).clock<PIXELS>(h, reg, value, out); }
void rr_denise_clock_fine(RrDenise *d, uint16_t h, uint16_t reg, uint16_t value, uint16_t out[8]) { chip(d).clock<FINE_PIXELS>(h, reg, value, out); }
void rr_denise_kind(RrDenise *d, uint32_t kind) { chip(d).ecs = kind & 1, chip(d).like_vamiga = kind & 2; }
uint16_t rr_denise_collisions(RrDenise *d) { return chip(d).collisions(); }

size_t rr_lisa_size() { return sizeof(Lisa); }
void rr_lisa_init(RrLisa *at) { make<Lisa>(at); }
void rr_lisa_write(RrLisa *d, uint16_t reg, uint16_t value) { chip(d).write({0, reg, value, false}); }
void rr_lisa_clock(RrLisa *d, uint16_t h, const RrBus *bus, uint32_t out[8]) {
    const uint64_t all = uint64_t{bus->data} << 48 | uint64_t{bus->more[0]} << 32 | uint64_t{bus->more[1]} << 16 | bus->more[2];
    const Word write = {h, bus->reg, bus->data, true, bus->owner != OWNER_COPPER, all};
    chip(d).run(h, 1, &write, 1, out);
}
uint16_t rr_lisa_collisions(RrLisa *d) { return chip(d).collisions(); }
void rr_lisa_habits(RrLisa *d, uint8_t habits) { chip(d).habits = habits; }

size_t rr_paula_size() { return sizeof(Paula); }
void rr_paula_init(RrPaula *at) { make<Paula>(at); }
uint32_t rr_paula_clock(RrPaula *p, uint16_t h, uint16_t reg, uint16_t value, uint16_t raised) { return packed(chip(p).clock(h, reg, value, raised)); }
uint32_t rr_paula_write(RrPaula *p, uint16_t reg, uint16_t value) { return packed(chip(p).write(reg, value)); }
uint16_t rr_paula_read(const RrPaula *p, uint16_t reg) { return chip(p).read(reg); }
uint32_t rr_paula_interrupt_level(const RrPaula *p) { return static_cast<uint32_t>(chip(p).interrupt_level()); }
void rr_paula_sound(const RrPaula *p, int16_t out[4]) {
    for (int n = 0; n < 4; n++) out[n] = static_cast<int16_t>(chip(p).sound(n));
}
void rr_paula_buttons(RrPaula *p, uint16_t held) { chip(p).buttons = held; }

size_t rr_sound_size() { return sizeof(Sound); }
void rr_sound_init(RrSound *at, uint32_t rate, int32_t fixed_filter) { make<Sound>(at, rate, fixed_filter != 0); }
int32_t rr_sound_clock(RrSound *s, const int16_t levels[4], int32_t light_filter, int16_t out[2]) {
    return chip(s).clock(levels[0] + levels[3], levels[1] + levels[2], light_filter != 0, out);
}

size_t rr_cia_size() { return sizeof(Cia); }
void rr_cia_init(RrCia *at, int32_t second) { make<Cia>(at, second != 0); }
int32_t rr_cia_tick(RrCia *c) { return chip(c).tick(); }
uint8_t rr_cia_read(RrCia *c, uint8_t reg) { return chip(c).read(reg); }
uint8_t rr_cia_look(const RrCia *c, uint8_t reg) { return chip(c).look(reg); }
void rr_cia_write(RrCia *c, uint8_t reg, uint8_t value) { chip(c).write(reg, value); }
void rr_cia_outside(RrCia *c, uint8_t a, uint8_t b) { chip(c).outside[0] = a, chip(c).outside[1] = b; }
uint8_t rr_cia_pins(const RrCia *c, uint32_t port) { return chip(c).pins(port & 1); }
uint32_t rr_cia_lines(const RrCia *c) { return chip(c).interrupts() | chip(c).holds_serial_line() << 1; }
void rr_cia_count_event(RrCia *c) { chip(c).count_event(); }
void rr_cia_flag(RrCia *c) { chip(c).flag(); }
void rr_cia_serial_bit(RrCia *c, int32_t bit) { chip(c).serial_bit(bit != 0); }

size_t rr_keyboard_size() { return sizeof(Keyboard); }
void rr_keyboard_init(RrKeyboard *at, int32_t awake) { make<Keyboard>(at, awake != 0); }
void rr_keyboard_key(RrKeyboard *k, uint8_t key, int32_t down) { chip(k).key(key, down != 0); }
int32_t rr_keyboard_clock(RrKeyboard *k, int32_t line_held) { return chip(k).clock(line_held != 0); }
uint32_t rr_keyboard_lines(const RrKeyboard *k) { return chip(k).resets() | chip(k).caps_light() << 1; }

void rr_port_stick(RrPort *p, uint8_t held) { stick(*p, held); }
void rr_port_mouse(RrPort *p, int8_t x, int8_t y) { mouse(*p, x, y); }
void rr_port_preset(RrPort *p, uint16_t value) { preset(*p, value); }
void rr_machine_pad(RrMachine *m, uint32_t second, int32_t there, uint8_t held) {
    Pad &pad = chip(m).pads[second & 1];
    if (!there) { pad = Pad{}; return; }
    pad.there = true, pad.held = held;
    chip(m).follow_pads();
}
uint16_t rr_port_read(const RrPort *p) { return position(*p); }

size_t rr_machine_size() { return sizeof(Machine); }
int32_t rr_machine_fits(const RrMachine *image, const RrMachine *m, const RrMemory *memory) { return chip(image).fits(chip(m), *memory); }
void rr_machine_no_padding(RrMachine *m) { RR_NO_PADDING(&chip(m)); }
void rr_machine_init(RrMachine *at, uint16_t v, uint16_t h, uint32_t tick, uint32_t rate) {
    make<Machine>(at, v, h, static_cast<uint8_t>(tick), rate);
}
void rr_machine_init_1200(RrMachine *at, uint16_t v, uint16_t h, uint32_t tick, uint32_t rate) {
    rr_machine_init(at, v, h, tick, rate);
    chip(at).make_1200();
}
void rr_machine_model(RrMachine *m, uint32_t model) { chip(m).model(model & 1, model & 2); }
uint32_t rr_machine_picture_width(const RrMachine *m) { return chip(m).picture_width(); }
void rr_machine_insert_disk(RrMachine *m, const RrMemory *memory, int32_t in, int32_t read_only) { chip(m).insert_disk(*memory, in != 0, read_only != 0); }
uint32_t rr_machine_drive(const RrMachine *m) {
    const Disk &disk = chip(m).disk;
    return static_cast<uint32_t>(disk.motor_is_on() | disk.is_busy() << 1 | disk.written << 2 | disk.is_read() << 3 | disk.is_written() << 4 | disk.head_side() << 5 | disk.head_at() << 8);
}
void rr_machine_disk_saved(RrMachine *m) { chip(m).disk.written = false; }
void rr_machine_clock(RrMachine *m, const RrMemory *memory) { chip(m).clock(*memory); }
uint16_t rr_machine_read(RrMachine *m, const RrMemory *memory, uint32_t address, int32_t byte, uint32_t *waited) {
    return chip(m).read(*memory, address, byte != 0, *waited);
}
uint32_t rr_machine_write(RrMachine *m, const RrMemory *memory, uint32_t address, uint16_t value, int32_t byte) {
    return chip(m).write(*memory, address, value, byte != 0);
}
uint32_t rr_machine_read_long(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t *waited) { return chip(m).read_long(*memory, address, *waited); }
uint32_t rr_machine_write_long(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t value) { return chip(m).write_long(*memory, address, value); }
uint32_t rr_machine_wait_for_cia(RrMachine *m, const RrMemory *memory) { return chip(m).wait_for_cia(*memory); }
void rr_machine_video_write(RrMachine *m, uint16_t reg, uint16_t value) { chip(m).video_write(reg, value); }
RrLisa *rr_machine_lisa(RrMachine *m) { return chip(m).is_1200() ? reinterpret_cast<RrLisa *>(&chip(m).lisa) : nullptr; }
uint32_t rr_machine_run(RrMachine *m, const RrMemory *memory, uint32_t clocks) {
    chip(m).run(*memory, clocks);
    return rr_machine_state(m) | chip(m).still() << 8;
}
RR_INTO_CALLER uint32_t rr_machine_access(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t clocks, uint32_t kind, RrAccess *access) {
    return chip(m).access(*memory, address, clocks, kind, *access);
}
RR_INTO_CALLER int32_t rr_machine_word_ahead(RrMachine *m, const RrMemory *memory, uint32_t address, uint32_t clocks) {
    return chip(m).word_ahead(*memory, address, clocks);
}
uint32_t rr_machine_state(const RrMachine *m) {
    return chip(m).state();
}
void rr_machine_next_frame(RrMachine *m) { chip(m).frame_over = false; }
void rr_machine_take_window(RrMachine *m, uint16_t window[4]) {
    std::copy_n(chip(m).window, 4, window);
    std::fill_n(chip(m).window, 4, uint16_t{0});
}
void rr_machine_restart(RrMachine *m, const RrMemory *memory) { chip(m).restart(*memory); }
void rr_machine_end_overlay(RrMachine *m) { chip(m).overlay_over = true; }
void rr_machine_like_vamiga(RrMachine *m, int32_t on, int32_t mouse_there) {
    Machine &machine = chip(m);
    machine.paula.like_vamiga = machine.agnus.like_vamiga = machine.keyboard.like_vamiga = machine.disk.like_vamiga = on & 1;
    machine.denise.like_vamiga = on != 0;
    machine.cia[0].like_vamiga = mouse_there != 0;
}
void rr_machine_by_clock(RrMachine *m, int32_t on) { chip(m).settle(), chip(m).by_clock = on != 0; }
uint32_t rr_machine_interrupt_level(const RrMachine *m) { return static_cast<uint32_t>(chip(m).interrupt_level()); }
uint32_t rr_machine_owner(const RrMachine *m) { return chip(m).owner(); }
uint16_t rr_machine_dmaconr(const RrMachine *m) { return chip(m).dmaconr(); }
const uint8_t *rr_machine_owners(const RrMachine *m) { return chip(m).owners; }
uint32_t rr_machine_take_samples(RrMachine *m) { return std::exchange(chip(m).samples, 0u); }
RrAgnus *rr_machine_agnus(RrMachine *m) { return reinterpret_cast<RrAgnus *>(&chip(m).agnus); }
RrDenise *rr_machine_denise(RrMachine *m) { return reinterpret_cast<RrDenise *>(&chip(m).denise); }
RrPaula *rr_machine_paula(RrMachine *m) { return chip(m).settle(), reinterpret_cast<RrPaula *>(&chip(m).paula); }
RrCia *rr_machine_cia(RrMachine *m, uint32_t second) { return chip(m).settle(), reinterpret_cast<RrCia *>(&chip(m).cia[second & 1]); }
RrKeyboard *rr_machine_keyboard(RrMachine *m) { return chip(m).settle(), reinterpret_cast<RrKeyboard *>(&chip(m).keyboard); }
RrPort *rr_machine_port(RrMachine *m, uint32_t second) { return &chip(m).ports[second & 1]; }

}  // extern "C"
