/* Original peripheral protocols. See docs/GUNS_16BIT.md for references. */
#ifndef RETRO_GUN16_H
#define RETRO_GUN16_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stddef.h>

enum { RR_GUN_NONE, RR_GUN_MENACER, RR_GUN_JUSTIFIER, RR_GUN_SCOPE };
size_t rr16_gun_state_save(void *data, size_t capacity);
bool rr16_gun_state_load(const void *data, size_t size);
typedef struct Rr16GunInput {
    int x, y;
    bool fire, aux, secondary, start, turbo, pause, offscreen;
    /* Which gun this is: 0 the first, 1 the second Konami Justifier (Mega Drive, Super Nintendo), plugged into the first. A second gun
     * that was never aimed answers exactly as an unplugged one. Every other device reads gun 0 only. */
    unsigned char player;
} Rr16GunInput;

static uint8_t rr_menacer_buttons(const Rr16GunInput *in) {
    return (uint8_t)((in->aux ? 1 : 0) | (in->fire ? 2 : 0) |
                    (in->secondary ? 4 : 0) | (in->start ? 8 : 0));
}
typedef struct RrMenacer {
    uint8_t buttons;
    bool main_reset;
} RrMenacer;
static void rr_menacer_write(RrMenacer *gun, const Rr16GunInput *in,
                             uint8_t data, uint8_t control) {
    /* PD4/PD5 must be outputs. A long receiver reset (PD4 high, PD5 low)
     * acquires a button packet. TH-only device identification does not acquire
     * buttons, and a short counter reset retains the previous packet. */
    bool reset = (control & 0x30) == 0x30 && (data & 0x30) == 0x10;
    if (reset && !gun->main_reset) gun->buttons = rr_menacer_buttons(in);
    gun->main_reset = reset;
}

/* The Justifier the game talks to: it drives TR (bit 5) high for the second gun, plugged into the first. */
static bool rr_justifier_second(uint8_t data, uint8_t control) { return (data & control & 0x20) != 0; }

/* MD data-port pins, before merging CPU-driven outputs. `in2` is the second Justifier (NULL or never
 * aimed: its buttons are released). */
static uint8_t rr_md_gun_port(int kind, const Rr16GunInput *in, const Rr16GunInput *in2, uint8_t data,
                             uint8_t control, bool light_low) {
    uint8_t pins;
    if (kind == RR_GUN_MENACER) {
        pins = (uint8_t)(0x40 | rr_menacer_buttons(in));
    } else {
        const Rr16GunInput *gun = rr_justifier_second(data, control) ? in2 : in;
        pins = (data & control & 0x40) ? 0x30 :
            (uint8_t)(0x70 | (gun && gun->fire ? 0 : 1) | (gun && gun->start ? 0 : 2));
    }
    if (light_low) pins &= (uint8_t)~0x40;
    control &= 0x7f;
    return (uint8_t)((pins & ~control) | (data & control));
}

/* Documented discontinuous counter ranges, expressed arithmetically. */
static uint8_t rr_md_gun_hcounter(int x, int width, int offset, bool menacer) {
    if (menacer) x = x * 289 / 320;
    int index = (x / 2 + offset) % (width == 320 ? 210 : 171);
    if (index < 0) index += width == 320 ? 210 : 171;
    return (uint8_t)(index < (width == 320 ? 183 : 148) ? index :
                     index + (width == 320 ? 46 : 85));
}

/* The dot and line a Super Scope's sensor latches for the aim: the picture starts at dot 22 of line 1 and the scope answers
 * about 18 dots late, so H = x + 40 and V = y + 1 (fullsnes: X = OPHCT - 40, Y = OPVCT - 1; snes9x latches the same). A
 * cartridge whose own sight does not sit there takes reviewed offsets keyed by its dump (retrorecomp/guns16.py SNES_SCOPE).
 * Nothing is latched for a gun aimed off the picture. */
static inline bool rr_scope_target(const Rr16GunInput *in, int x_offset, int y_offset, unsigned *h, unsigned *v) {
    if (in->offscreen) return false;
    const int dot = in->x + 40 + x_offset, line = in->y + 1 + y_offset;
    if (dot < 0 || dot > 339) return false;
    *h = (unsigned)dot; *v = (unsigned)(line > 0 ? line : 0);
    return true;
}

typedef struct RrScope {
    Rr16GunInput input;
    bool pending_fire, pending_pause, previous_fire, previous_pause, strobe;
    bool reported_turbo;
    bool reported_offscreen;
    uint16_t packet;
    unsigned index;
} RrScope;
static void rr_scope_input(RrScope *scope, Rr16GunInput input) {
    if (input.fire && (!scope->previous_fire || (input.turbo && !scope->input.turbo)))
        scope->pending_fire = true;
    if (input.pause && !scope->previous_pause) scope->pending_pause = true;
    scope->previous_fire = input.fire;
    scope->previous_pause = input.pause;
    scope->input = input;
}
static uint16_t rr_scope_latch(RrScope *scope) {
    bool fire = scope->pending_fire || (scope->input.turbo && scope->input.fire);
    if (fire) scope->reported_turbo = scope->input.turbo;
    if (fire || scope->input.aux) scope->reported_offscreen = scope->input.offscreen;
    scope->packet = (uint16_t)(0x00ff | (fire ? 0x8000 : 0) |
        (scope->input.aux ? 0x4000 : 0) | (scope->reported_turbo ? 0x2000 : 0) |
        (scope->pending_pause && !fire && !scope->input.aux ? 0x1000 : 0) |
        (scope->reported_offscreen ? 0x0200 : 0));
    scope->pending_fire = scope->pending_pause = false;
    scope->index = 0;
    return scope->packet;
}
static void rr_scope_strobe(RrScope *scope, unsigned value) {
    bool next = (value & 1) != 0;
    if (scope->strobe && !next) rr_scope_latch(scope);
    scope->strobe = next;
}
static uint8_t rr_scope_serial(RrScope *scope) {
    if (scope->strobe) return scope->input.fire ? 1 : 0;
    if (scope->index >= 16) return 1;
    return (uint8_t)((scope->packet >> (15 - scope->index++)) & 1);
}

/* Konami Justifier on the Super Nintendo (console port 2), one gun or a second one chained to it. Data1 shifts out 32 bits, then
 * ones: 12 zeros, the identifier 1110 and 01010101, the two triggers, the two Start buttons, the gun-select bit, three zeros.
 * Every latch pulse hands the light sensor to the other gun, plugged or not; the gun-select bit is 1 when the first gun held it
 * until that pulse. An absent second gun and an idle one look the same to the console (docs/GUNS_16BIT.md, references). */
typedef struct RrSnesJustifier {
    Rr16GunInput gun[2];
    uint32_t word;
    uint8_t index, strobe, sensing;
} RrSnesJustifier;
static void rr_justifier_pulse(RrSnesJustifier *j) {
    j->sensing ^= 1u;
    j->word = 0x000e5500u | (j->gun[0].fire ? 0x80u : 0u) | (j->gun[1].fire ? 0x40u : 0u) |
        (j->gun[0].start ? 0x20u : 0u) | (j->gun[1].start ? 0x10u : 0u) | (j->sensing ? 0x08u : 0u);
    j->index = 0;
}
static void rr_justifier_strobe(RrSnesJustifier *j, unsigned value) {
    uint8_t next = (uint8_t)(value & 1u);
    if (j->strobe && !next) rr_justifier_pulse(j);
    j->strobe = next;
}
static uint8_t rr_justifier_serial(RrSnesJustifier *j) {
    if (j->strobe) return 0;   /* the first bit, held while the latch is high */
    if (j->index >= 32) return 1;
    return (uint8_t)((j->word >> (31 - j->index++)) & 1u);
}
/* The automatic read pulses the latch itself and clocks sixteen bits. */
static uint16_t rr_justifier_auto(RrSnesJustifier *j) {
    rr_justifier_pulse(j);
    j->index = 16;
    return (uint16_t)(j->word >> 16);
}
#ifndef RR16_GUNS
#define RR16_GUNS 1   /* the guns the cartridge takes, written beside RR16_GUN */
#endif
/* The Super Nintendo guns that drive the PPU's counter latch. */
#define RR16_SNES_LIGHT (RR16_GUN == RR_GUN_SCOPE || RR16_GUN == RR_GUN_JUSTIFIER)

void rr16_gun_input(Rr16GunInput input);
void rr16_justifier_strobe(unsigned value);
uint8_t rr16_justifier_read(void);
void rr16_justifier_auto(void);
uint8_t rr16_justifier_auto_reg(unsigned reg);
uint8_t rr16_justifier_iobit(uint8_t fallback);
void rr16_justifier_beam(unsigned h, unsigned v, unsigned span);
/* The Super Nintendo gun's state for the multiplayer digest, as named values (every build hashes the same bytes, the evidence
 * counters stay out): how many were written, 0 without room. */
#define RR16_GUN_DIGEST_FIELDS 40
size_t rr16_gun_digest_fields(uint64_t *out, size_t capacity);
void rr16_gun_reset(void);
void rr16_gun_report(FILE *file);
void rr16_md_gun_line(int line);
bool rr16_md_gun_pending(void);
void rr16_md_gun_irq_begin(void);
void rr16_md_gun_irq_end(void);
void rr16_md_instruction(bool active);
bool rr16_md_instruction_busy(void);
uint8_t rr16_md_gun_read(uint8_t data, uint8_t control);
void rr16_md_gun_io_write(uint8_t data, uint8_t control);
uint16_t rr16_md_gun_hv(uint16_t fallback);
void rr16_scope_write_strobe(unsigned value);
uint8_t rr16_scope_read(void);
void rr16_scope_auto(void);
uint8_t rr16_scope_auto_reg(unsigned reg);
uint8_t rr16_scope_iobit(uint8_t fallback);
void rr16_scope_beam(unsigned h, unsigned v, unsigned span);
#endif
