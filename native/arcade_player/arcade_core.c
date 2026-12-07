/* The arcade player's core (arcade_core.h). MIT, Retro-Recomp. */
#include "arcade_core.h"
#include <stdlib.h>
#include <string.h>

static const ArcadeBoard *board;
static uint32_t frame;
static int32_t position[ARCADE_ANALOGS];
static ArcadeGun aimed[ARCADE_GUNS];             /* where each gun pointed last: off the picture a gun keeps its place, in the states too */
static uint32_t kept, pressed;                  /* the toggles: their place, and which were held at the last frame */
static uint32_t dip_bits[ARCADE_PORTS], dip_mask[ARCADE_PORTS];

const ArcadeBoard *arcade_machine(void) { return board; }
uint32_t arcade_frame_index(void) { return frame; }
uint32_t arcade_toggles_kept(void) { return kept; }
const char *arcade_stopped(void) { return board->stopped ? board->stopped() : NULL; }

/* ------------------------------------------------------------------ switches */
uint32_t arcade_dip_bits(int port) { return port >= 0 && port < ARCADE_PORTS ? dip_bits[port] : 0; }
static const ArcadeDip *dip_at(int index) { return index >= 0 && index < arcade_game.dip_count ? &arcade_game.dips[index] : NULL; }
void arcade_dip_set(int index, int setting)
{
    const ArcadeDip *dip = dip_at(index);
    if (dip && setting >= 0 && setting < dip->count) dip_bits[dip->port] = (dip_bits[dip->port] & ~dip->mask) | (dip->values[setting] & dip->mask);
}
int arcade_dip_setting(int index)
{
    const ArcadeDip *dip = dip_at(index);
    for (int n = 0; dip && n < dip->count; ++n) if ((dip_bits[dip->port] & dip->mask) == dip->values[n]) return n;
    return -1;
}
bool arcade_dip_visible(int index)
{
    const ArcadeDip *dip = dip_at(index);
    if (!dip) return false;
    if (dip->condition_port < 0) return true;
    return ((dip_bits[dip->condition_port] & dip->condition_mask) == dip->condition_value) == (dip->condition_equals != 0);
}
static void dips_default(void)
{
    memset(dip_bits, 0, sizeof dip_bits); memset(dip_mask, 0, sizeof dip_mask);
    for (int n = 0; n < arcade_game.dip_count; ++n) {
        const ArcadeDip *dip = &arcade_game.dips[n];
        dip_mask[dip->port] |= dip->mask;
        dip_bits[dip->port] = (dip_bits[dip->port] & ~dip->mask) | (dip->fallback & dip->mask);
    }
}
bool arcade_dips_parse(const char *text)
{
    uint32_t wanted[ARCADE_PORTS];
    memcpy(wanted, dip_bits, sizeof wanted);
    while (*text) {
        char *end;
        const unsigned long port = strtoul(text, &end, 10);
        if (end == text || *end != ':' || port >= ARCADE_PORTS) return false;
        text = end + 1;
        const unsigned long value = strtoul(text, &end, 16);
        if (end == text || (*end && *end != ',') || value > 0xffffffffu || ((uint32_t)value & ~dip_mask[port])) return false;
        wanted[port] = (uint32_t)value;
        text = *end ? end + 1 : end;
    }
    memcpy(dip_bits, wanted, sizeof wanted);
    return true;
}
size_t arcade_dips_text(char *out, size_t capacity)
{
    size_t used = 0;
    if (capacity) *out = 0;
    for (int port = 0; port < ARCADE_PORTS; ++port) {
        if (!dip_mask[port]) continue;
        const int n = snprintf(out + used, capacity - used, "%s%d:%x", used ? "," : "", port, (unsigned)dip_bits[port]);
        if (n < 0 || (size_t)n >= capacity - used) return 0;
        used += (size_t)n;
    }
    return used;
}

/* ------------------------------------------------------------------ the frame */
static void rest(void)
{
    kept = pressed = 0;
    memset(aimed, 0, sizeof aimed);
    frame = 0;
    memset(position, 0, sizeof position);
    for (int n = 0; n < arcade_game.analog_count; ++n) position[arcade_game.analogs[n].slot] = arcade_game.analogs[n].centre;
}
static bool relative(int slot)
{
    for (int n = 0; n < arcade_game.analog_count; ++n)
        if (arcade_game.analogs[n].slot == slot)
            return arcade_game.analogs[n].kind == ARCADE_DIAL || arcade_game.analogs[n].kind == ARCADE_TRACKBALL_X || arcade_game.analogs[n].kind == ARCADE_TRACKBALL_Y;
    return false;
}
static int32_t limited(int slot, int32_t value)
{
    if (relative(slot)) return value & 0xffff;
    for (int n = 0; n < arcade_game.analog_count; ++n) {
        const ArcadeAnalog *a = &arcade_game.analogs[n];
        if (a->slot == slot) return value < a->minimum ? a->minimum : value > a->maximum ? a->maximum : value;
    }
    return value;
}

static int32_t toward(int32_t from, int32_t to, int32_t step) { return from < to ? (to - from < step ? to : from + step) : from - to < step ? to : from - step; }
/* A stick's value over one side of a control's travel: never past the end, 0 exactly at the centre. */
static int32_t along(int32_t centre, int32_t end, int32_t axis)
{
    if (axis >= 32766) return end;              /* a session carries a word as -127 to 127 times 258: its full travel is 32766, and is full travel here too */
    return centre + (int32_t)((int64_t)(end - centre) * axis / 32767);
}
bool arcade_has_pedals(void)
{
    for (int n = 0; n < arcade_game.analog_count; ++n) if (arcade_game.analogs[n].kind == ARCADE_PEDAL) return true;
    return false;
}
static int32_t button(uint16_t pad, int8_t action) { return action >= 0 ? pad >> action & 1 : 0; }
/* A held key or button wins over the stick, and the stick moves a control only while nothing digital does (7 December 2026): a pad's
 * stick never rests at exactly 0 (a DualShock 4 gives -643 at rest, and the dead zone is the player's to set to 0), and a stick that
 * took the control whenever it was not 0 left the D-pad and the free buttons nothing to do. */
static void move_controls(const ArcadeHeld *held)
{
    const bool pedals = arcade_has_pedals();
    for (int n = 0; n < arcade_game.analog_count; ++n) {
        const ArcadeAnalog *a = &arcade_game.analogs[n];
        const uint16_t pad = held->pad[a->player];
        const int16_t *axis = held->axis[a->player];
        const int32_t step = a->key_delta > 0 ? a->key_delta : 1;
        const int vertical = a->kind == ARCADE_STICK_Y || a->kind == ARCADE_TRACKBALL_Y;
        int32_t stick = axis[vertical ? 1 : 0], keys = vertical ? (pad >> ARCADE_DOWN & 1) - (pad >> ARCADE_UP & 1) : (pad >> ARCADE_RIGHT & 1) - (pad >> ARCADE_LEFT & 1);
        int32_t value = position[a->slot];
        switch (a->kind) {
        case ARCADE_WHEEL: case ARCADE_STICK_X: case ARCADE_STICK_Y: {
            if (a->reversed) { stick = -stick; keys = -keys; }
            if (stick && !keys) value = along(a->centre, stick < 0 ? a->minimum : a->maximum, stick < 0 ? -stick : stick);
            else value = toward(value, !keys ? a->centre : keys < 0 ? a->minimum : a->maximum, step);
            break;
        }
        case ARCADE_PEDAL: {
            /* At rest at the centre (MAME's default), pressed at the farther end. */
            const int32_t end = a->maximum - a->centre >= a->centre - a->minimum ? a->maximum : a->minimum;
            const int32_t push = axis[a->accelerator ? 2 : 3];
            const bool pressed = button(pad, a->more);
            if (push > 0 && !pressed) value = along(a->centre, end, push);
            else value = toward(value, pressed ? end : a->centre, step);
            break;
        }
        case ARCADE_THROTTLE: {
            int32_t push = (button(pad, a->more) - button(pad, a->less)) * 32767;
            if (!push) push = pedals ? 0 : -axis[3];
            value += (a->reversed ? -1 : 1) * (int32_t)((int64_t)push * step / 32767);
            break;
        }
        case ARCADE_SPRING: {
            int32_t push = (button(pad, a->more) - button(pad, a->less)) * 32767;
            if (!push) push = pedals ? 0 : axis[a->accelerator ? 2 : 3];
            if (a->reversed) push = -push;
            value = toward(value, !push ? a->centre : along(a->centre, push < 0 ? a->minimum : a->maximum, push < 0 ? -push : push), step);
            break;
        }
        default: {
            const int32_t turn = keys ? keys * step : (int32_t)((int64_t)stick * step / 32767);
            value += a->reversed ? -turn : turn;
            break;
        }
        }
        position[a->slot] = limited(a->slot, value);
    }
}

bool arcade_start(const ArcadeRegion *regions, int count, char *error, size_t error_bytes)
{
    board = arcade_board();
    if (error_bytes) *error = 0;
    dips_default();
    rest();
    if (board->audio_channels < 1 || board->audio_channels > 2 || !board->frames_denominator || !board->audio_denominator || board->save_count > ARCADE_SAVES ||
        arcade_game.port_count > ARCADE_PORTS || arcade_game.players < 1 || arcade_game.players > ARCADE_SEATS) {
        snprintf(error, error_bytes, "The board's description is out of bounds.");
        return false;
    }
    return board->init(regions, count, error, error_bytes);
}
void arcade_stop(void) { if (board && board->shutdown) board->shutdown(); }
void arcade_restart(void) { board->reset(); rest(); }

void arcade_frame(const ArcadeHeld *held)
{
    ArcadeInputs inputs;
    memset(&inputs, 0, sizeof inputs);
    for (int port = 0; port < arcade_game.port_count; ++port)
        inputs.port[port] = (arcade_game.port_defaults[port] & ~dip_mask[port]) | dip_bits[port];
    for (int n = 0; n < arcade_game.control_count; ++n) {
        const ArcadeControl *control = &arcade_game.controls[n];
        if ((dip_bits[control->when_port] & control->when_mask) != control->when_value) continue;
        int on = (int)(held->pad[control->player] >> control->action & 1);
        if (control->toggle) {
            const uint32_t own = 1u << (control->toggle - 1);
            if (on && !(pressed & own)) kept ^= own;
            pressed = on ? pressed | own : pressed & ~own;
            on = (kept & own) != 0;
        }
        if (on)
            inputs.port[control->port] = (inputs.port[control->port] & ~control->mask) | (~arcade_game.port_defaults[control->port] & control->mask);
    }
    if (held->live) move_controls(held);
    for (int slot = 0; slot < ARCADE_ANALOGS; ++slot) {
        if (held->analog_given >> slot & 1) position[slot] = limited(slot, held->analog[slot]);
        inputs.analog[slot] = position[slot];
    }
    for (int gun = 0; gun < ARCADE_GUNS; ++gun) {
        if (!held->gun[gun].offscreen) aimed[gun] = held->gun[gun];
        inputs.gun[gun] = aimed[gun];
        inputs.gun[gun].offscreen = held->gun[gun].offscreen;
    }
    board->run_frame(&inputs);
    ++frame;
}

static int16_t part(int at, int size) { return (int16_t)(at <= 0 ? 16384 / size : at >= size ? 32767 : (2 * at + 1) * 16384 / size); }      /* the middle of that place */
ArcadeGun arcade_gun_shown(int x, int y, int width, int height, int rotation)
{
    const int16_t across = part(x, width), down = part(y, height);
    switch (rotation) {
    case 90: return (ArcadeGun){down, (int16_t)(32767 - across), 0, 1};
    case 180: return (ArcadeGun){(int16_t)(32767 - across), (int16_t)(32767 - down), 0, 1};
    case 270: return (ArcadeGun){(int16_t)(32767 - down), across, 0, 1};
    default: return (ArcadeGun){across, down, 0, 1};
    }
}

/* ------------------------------------------------------------------ states */
#define OWN_GUNS (12u + 4u * ARCADE_ANALOGS)
#define OWN_BYTES (OWN_GUNS + 4u * ARCADE_GUNS + 12u)
static const uint8_t MAGIC[8] = {'R', 'R', 'A', 'R', 'C', '0', '0', '3'};
static void put32(uint8_t *at, uint32_t value) { for (int n = 0; n < 4; ++n) at[n] = (uint8_t)(value >> (8 * n)); }
static uint32_t get32(const uint8_t *at) { return (uint32_t)at[0] | (uint32_t)at[1] << 8 | (uint32_t)at[2] << 16 | (uint32_t)at[3] << 24; }
static void own_save(uint8_t *block)
{
    memcpy(block, MAGIC, 8); put32(block + 8, frame);
    for (int n = 0; n < ARCADE_ANALOGS; ++n) put32(block + 12 + 4 * n, (uint32_t)position[n]);
    for (int gun = 0; gun < ARCADE_GUNS; ++gun) put32(block + OWN_GUNS + 4 * gun, (uint16_t)aimed[gun].x | (uint32_t)(uint16_t)aimed[gun].y << 16);
    uint32_t shares = 0;
    for (int gun = 0; gun < ARCADE_GUNS; ++gun) shares |= (uint32_t)(aimed[gun].share != 0) << gun;
    put32(block + OWN_BYTES - 12, shares);
    put32(block + OWN_BYTES - 8, kept); put32(block + OWN_BYTES - 4, pressed);
}
static bool own_right(const uint8_t *block)
{
    if (memcmp(block, MAGIC, 8)) return false;
    for (int n = 0; n < ARCADE_ANALOGS; ++n) if (limited(n, (int32_t)get32(block + 12 + 4 * n)) != (int32_t)get32(block + 12 + 4 * n)) return false;
    return true;
}
static void own_load(const uint8_t *block)
{
    frame = get32(block + 8);
    for (int n = 0; n < ARCADE_ANALOGS; ++n) position[n] = (int32_t)get32(block + 12 + 4 * n);
    for (int gun = 0; gun < ARCADE_GUNS; ++gun) {
        const uint32_t at = get32(block + OWN_GUNS + 4 * gun);
        aimed[gun] = (ArcadeGun){(int16_t)(uint16_t)at, (int16_t)(uint16_t)(at >> 16), 0, (uint8_t)(get32(block + OWN_BYTES - 12) >> gun & 1)};
    }
    kept = get32(block + OWN_BYTES - 8); pressed = get32(block + OWN_BYTES - 4);
}
size_t arcade_state_bytes(void) { return OWN_BYTES + board->state_bytes(); }
void arcade_state_save(uint8_t *block) { own_save(block); board->state_save(block + OWN_BYTES); }
bool arcade_state_load(const uint8_t *block, size_t size)
{
    if (!block || size != arcade_state_bytes() || !own_right(block) || !board->state_load(block + OWN_BYTES, size - OWN_BYTES)) return false;
    own_load(block);
    return true;
}
size_t arcade_snap_bytes(void) { return OWN_BYTES + (board->snap_bytes ? board->snap_bytes() : board->state_bytes()); }
void arcade_snap_save(uint8_t *block) { own_save(block); (board->snap_bytes ? board->snap_save : board->state_save)(block + OWN_BYTES); }
bool arcade_snap_load(const uint8_t *block, size_t size)
{
    if (!block || size != arcade_snap_bytes() || !own_right(block) || !(board->snap_bytes ? board->snap_load : board->state_load)(block + OWN_BYTES, size - OWN_BYTES)) return false;
    own_load(block);
    return true;
}
uint64_t arcade_digest(void)
{
    uint64_t hash = 14695981039346656037ull;
    const uint64_t words[2] = {board->cpu_hash(), board->ram_hash()};
    hash = (hash ^ frame) * 1099511628211ull;
    hash = ((hash ^ kept) * 1099511628211ull ^ pressed) * 1099511628211ull;
    for (int n = 0; n < ARCADE_ANALOGS; ++n) hash = (hash ^ (uint32_t)position[n]) * 1099511628211ull;
    for (int gun = 0; gun < arcade_game.guns && gun < ARCADE_GUNS; ++gun) hash = (hash ^ ((uint16_t)aimed[gun].x | (uint32_t)(uint16_t)aimed[gun].y << 16)) * 1099511628211ull;
    for (int n = 0; n < 2; ++n) hash = (hash ^ words[n]) * 1099511628211ull;
    return hash;
}
