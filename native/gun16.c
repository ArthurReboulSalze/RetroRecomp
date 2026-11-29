/* RetroRecomp's 16-bit mouse peripherals. No external emulator code copied. */
#include <string.h>
#include "retro_console16.h"
#if RR16_MD
#include "genesis_runtime.h"
#include "video/genesis_machine.h"
#else
#include "snes/snes.h"
#include "snes/ppu.h"
extern Snes *g_snes;
extern Ppu *g_ppu;
#endif

static Rr16GunInput input = {.x = -1, .y = -1, .offscreen = true};
static uint64_t light_hits, interrupt_count, button_reads;
#if RR16_MD
static bool hv_valid, pending_irq, irq_active, instruction_active;
static uint16_t latched_hv;
static RrMenacer menacer;
static uint64_t button_packets, trigger_packets;
static Rr16GunInput input2 = {.x = -1, .y = -1, .offscreen = true};
static uint64_t second_light_hits;
#else
static RrScope scope;
static RrSnesJustifier justifier;
static unsigned last_h, last_v;
#endif
/* Pointer-free peripheral state, including partially shifted gun packets. */
typedef struct RrGunState {
    Rr16GunInput input;
    uint64_t light_hits, interrupt_count, button_reads;
#if RR16_MD
    bool hv_valid, pending_irq, irq_active;
    uint16_t latched_hv;
    RrMenacer menacer;
    uint64_t button_packets, trigger_packets;
    Rr16GunInput input2;
    uint64_t second_light_hits;
#else
    RrScope scope;
    unsigned last_h, last_v;
#if RR16_GUN == 2   /* the Justifier's two guns and shift register; no other cartridge carries them */
    RrSnesJustifier justifier;
#endif
#endif
} RrGunState;
size_t rr16_gun_state_save(void *data, size_t capacity) {
    if (!data) return sizeof(RrGunState);
    if (capacity < sizeof(RrGunState)) return 0;
    RrGunState state; memset(&state,0,sizeof state);
    state.input=input; state.light_hits=light_hits;
    state.interrupt_count=interrupt_count; state.button_reads=button_reads;
#if RR16_MD
    state.hv_valid=hv_valid; state.pending_irq=pending_irq; state.irq_active=irq_active;
    state.latched_hv=latched_hv; state.menacer=menacer;
    state.button_packets=button_packets; state.trigger_packets=trigger_packets;
    state.input2=input2; state.second_light_hits=second_light_hits;
#else
    state.scope=scope; state.last_h=last_h; state.last_v=last_v;
#if RR16_GUN == 2
    state.justifier=justifier;
#endif
#endif
    memcpy(data,&state,sizeof state); return sizeof state;
}
bool rr16_gun_state_load(const void *data, size_t size) {
    if (!data || size != sizeof(RrGunState)) return false;
    RrGunState state; memcpy(&state,data,sizeof state);
    input=state.input; light_hits=state.light_hits;
    interrupt_count=state.interrupt_count; button_reads=state.button_reads;
#if RR16_MD
    hv_valid=state.hv_valid; pending_irq=state.pending_irq; irq_active=state.irq_active;
    instruction_active=false; latched_hv=state.latched_hv; menacer=state.menacer;
    button_packets=state.button_packets; trigger_packets=state.trigger_packets;
    input2=state.input2; second_light_hits=state.second_light_hits;
#else
    scope=state.scope; last_h=state.last_h; last_v=state.last_v;
#if RR16_GUN == 2
    justifier=state.justifier;
#endif
#endif
    return true;
}
/* A pointer outside the picture is a gun aimed off the screen. */
static Rr16GunInput on_screen(Rr16GunInput value) {
    if (value.x < 0 || value.y < 0 || value.x >= rr16_visible_width() || value.y >= rr16_raster_height())
        value.offscreen = true;
    return value;
}
#if RR16_MD
/* The gun whose light and buttons the port carries now. */
static const Rr16GunInput *selected_gun(uint8_t data, uint8_t control) {
    return RR16_GUN == RR_GUN_JUSTIFIER && rr_justifier_second(data, control) ? &input2 : &input;
}
#endif
void rr16_gun_input(Rr16GunInput value) {
    if (value.player) {
#if RR16_MD
        if (RR16_GUN == RR_GUN_JUSTIFIER && value.player == 1) input2 = on_screen(value);
#else
        if (RR16_GUN == RR_GUN_JUSTIFIER && value.player == 1) justifier.gun[1] = on_screen(value);
#endif
        return;
    }
    input = on_screen(value);
#if !RR16_MD
    rr_scope_input(&scope, input);
    justifier.gun[0] = input;
#endif
}
void rr16_gun_reset(void) {
    light_hits = interrupt_count = button_reads = 0;
    input = (Rr16GunInput){.x = -1, .y = -1, .offscreen = true};
#if RR16_MD
    hv_valid = pending_irq = irq_active = instruction_active = false; latched_hv = 0;
    memset(&menacer, 0, sizeof menacer);
    button_packets = trigger_packets = 0;
    input2 = (Rr16GunInput){.x = -1, .y = -1, .offscreen = true};
    second_light_hits = 0;
#else
    memset(&scope, 0, sizeof scope); scope.input = input;
    scope.packet = 0x02ff; last_h = last_v = 0;
    scope.reported_offscreen = true;
    memset(&justifier, 0, sizeof justifier); justifier.gun[0] = justifier.gun[1] = input;
#endif
}
void rr16_gun_report(FILE *file) {
    fprintf(file, ",\"gun_kind\":%d,\"gun_light_hits\":%llu,\"gun_interrupts\":%llu,\"gun_button_reads\":%llu",
        RR16_GUN, (unsigned long long)light_hits, (unsigned long long)interrupt_count,
        (unsigned long long)button_reads);
#if RR16_MD
    fprintf(file, ",\"gun_latched_hv\":%u,\"gun_buttons_latched\":%u,\"gun_port_control\":%u,\"gun_external_irq_enabled\":%s", latched_hv, menacer.buttons,
        g_machine.bus.io_ctrl[1], (g_machine.vdp.reg[11] & 8) ? "true" : "false");
    fprintf(file, ",\"gun_button_packets\":%llu,\"gun_trigger_packets\":%llu",
        (unsigned long long)button_packets, (unsigned long long)trigger_packets);
    if (second_light_hits)
        fprintf(file, ",\"gun_second_light_hits\":%llu", (unsigned long long)second_light_hits);
#else
    /* A Justifier's packet is the low half of its word: triggers, Start buttons and the gun-select bit. */
    fprintf(file, ",\"gun_packet\":%u,\"gun_latched_h\":%u,\"gun_latched_v\":%u,\"gun_latch_enabled\":%s",
        RR16_GUN == RR_GUN_JUSTIFIER ? (unsigned)(justifier.word & 0xffffu) : (unsigned)scope.packet, last_h, last_v,
        g_snes->ppuLatch ? "true" : "false");
#endif
}
#if RR16_MD
void rr16_md_gun_io_write(uint8_t data, uint8_t control) {
    if (RR16_GUN == RR_GUN_MENACER) {
        bool previous = menacer.main_reset;
        rr_menacer_write(&menacer, &input, data, control);
        if (menacer.main_reset && !previous) {
            ++button_packets;
            if (menacer.buttons & 2) ++trigger_packets;
        }
    }
}
uint8_t rr16_md_gun_read(uint8_t data, uint8_t control) {
    ++button_reads;
    const Rr16GunInput *aimed = selected_gun(data, control);
    /* The Justifier's sensor is silent while the game drives bit 4 high; the Menacer has no such switch. */
    bool light = !aimed->offscreen && g_machine.vdp.scanline == aimed->y + RR16_GUN_Y_OFFSET &&
        (RR16_GUN != RR_GUN_JUSTIFIER || !(data & control & 0x10));
    Rr16GunInput pins = input;
    if (RR16_GUN == RR_GUN_MENACER) {
        pins.aux = (menacer.buttons & 1) != 0; pins.fire = (menacer.buttons & 2) != 0;
        pins.secondary = (menacer.buttons & 4) != 0; pins.start = (menacer.buttons & 8) != 0;
    }
    return rr_md_gun_port(RR16_GUN, &pins, &input2, data, control, light);
}
void rr16_md_gun_line(int line) {
    if (!RR16_GUN || line >= rr16_raster_height()) return;
    GenesisBus *bus = &g_machine.bus;
    if (!(bus->io_ctrl[1] & 0x80) || (bus->io_ctrl[1] & 0x40)) return;
    if (RR16_GUN == RR_GUN_JUSTIFIER && (bus->io_data[1] & bus->io_ctrl[1] & 0x10)) return;
    const Rr16GunInput *aimed = selected_gun(bus->io_data[1], bus->io_ctrl[1]);
    if (aimed->offscreen || line != aimed->y + RR16_GUN_Y_OFFSET) return;
    if (aimed == &input2) ++second_light_hits;
    else ++light_hits;
    latched_hv = (uint16_t)((line << 8) | rr_md_gun_hcounter(aimed->x,
        rr16_visible_width(), RR16_GUN_X_OFFSET, RR16_GUN == RR_GUN_MENACER));
    hv_valid = true;
    if (g_machine.vdp.reg[11] & 8) pending_irq = true;
}
bool rr16_md_gun_pending(void) { return RR16_GUN && pending_irq; }
void rr16_md_gun_irq_begin(void) { pending_irq = false; irq_active = true; ++interrupt_count; }
void rr16_md_gun_irq_end(void) { irq_active = false; }
void rr16_md_instruction(bool active) { instruction_active = active; }
bool rr16_md_instruction_busy(void) { return instruction_active; }
uint16_t rr16_md_gun_hv(uint16_t fallback) {
    /* The engine schedules whole scanlines. Non-latching games receive the
     * sensor estimate during their level-2 handler only, not a frozen clock. */
    return RR16_GUN && hv_valid && ((g_machine.vdp.reg[0] & 2) || irq_active) ? latched_hv : fallback;
}
#else
void rr16_scope_write_strobe(unsigned value) { if (RR16_GUN == RR_GUN_SCOPE) rr_scope_strobe(&scope, value); }
uint8_t rr16_scope_read(void) { ++button_reads; return rr_scope_serial(&scope); }
void rr16_scope_auto(void) { rr_scope_latch(&scope); scope.index = 16; ++button_reads; }
uint8_t rr16_scope_auto_reg(unsigned reg) { ++button_reads; return (uint8_t)(scope.packet >> ((reg & 1) ? 8 : 0)); }
/* Where the Super Scope sees the beam while its trigger or cursor button is held. */
static bool scope_target(unsigned *h, unsigned *v) {
    return RR16_GUN == RR_GUN_SCOPE && (input.fire || input.aux) &&
        rr_scope_target(&input, RR16_GUN_X_OFFSET, RR16_GUN_Y_OFFSET, h, v);
}
uint8_t rr16_scope_iobit(uint8_t fallback) {
    unsigned h, v;
    if (!scope_target(&h, &v)) return fallback;
    return g_snes->vPos == v && g_snes->hPos >= h * 4 && g_snes->hPos < h * 4 + 4 ?
        (uint8_t)(fallback & ~0x80) : fallback;
}
void rr16_scope_beam(unsigned h, unsigned v, unsigned span) {
    unsigned x, y;
    if (!scope_target(&x, &y) || !g_snes->ppuLatch) return;
    if (v != y || x * 4 < h || x * 4 >= h + span) return;
    g_ppu->hCount = (uint16_t)x; g_ppu->vCount = (uint16_t)y;
    g_ppu->countersLatched = true;
    last_h = x; last_v = y; ++light_hits;
}

static size_t input_fields(uint64_t *out, const Rr16GunInput *in) {
    out[0] = (uint64_t)(int64_t)in->x; out[1] = (uint64_t)(int64_t)in->y;
    out[2] = (uint64_t)((in->fire ? 1u : 0u) | (in->aux ? 2u : 0u) | (in->secondary ? 4u : 0u) | (in->start ? 8u : 0u) |
        (in->turbo ? 16u : 0u) | (in->pause ? 32u : 0u) | (in->offscreen ? 64u : 0u));
    return 3;
}
size_t rr16_gun_digest_fields(uint64_t *out, size_t capacity) {
    if (capacity < RR16_GUN_DIGEST_FIELDS) return 0;
    size_t n = input_fields(out, &input);
    out[n++] = last_h; out[n++] = last_v;
    if (RR16_GUN == RR_GUN_JUSTIFIER) {
        n += input_fields(out + n, &justifier.gun[0]);
        n += input_fields(out + n, &justifier.gun[1]);
        out[n++] = justifier.word; out[n++] = justifier.index; out[n++] = justifier.strobe; out[n++] = justifier.sensing;
    } else {
        n += input_fields(out + n, &scope.input);
        out[n++] = scope.pending_fire; out[n++] = scope.pending_pause; out[n++] = scope.previous_fire;
        out[n++] = scope.previous_pause; out[n++] = scope.strobe; out[n++] = scope.reported_turbo;
        out[n++] = scope.reported_offscreen; out[n++] = scope.packet; out[n++] = scope.index;
    }
    return n;
}
void rr16_justifier_strobe(unsigned value) { if (RR16_GUN == RR_GUN_JUSTIFIER) rr_justifier_strobe(&justifier, value); }
uint8_t rr16_justifier_read(void) { ++button_reads; return rr_justifier_serial(&justifier); }
void rr16_justifier_auto(void) { rr_justifier_auto(&justifier); ++button_reads; }
uint8_t rr16_justifier_auto_reg(unsigned reg) {
    ++button_reads;
    return (uint8_t)((justifier.word >> 16) >> ((reg & 1u) ? 8 : 0));
}
/* Where the sensing gun sees the beam: the dot and line that draw the pixel it points at (the picture starts at dot 22 of
 * line 1), plus the cartridge's offsets. The trigger plays no part; a gun aimed off the screen sees nothing. */
static bool justifier_target(unsigned *h, unsigned *v) {
    const Rr16GunInput *gun = &justifier.gun[justifier.sensing];
    if (RR16_GUN != RR_GUN_JUSTIFIER || gun->offscreen) return false;
    int x = gun->x + 22 + RR16_GUN_X_OFFSET, y = gun->y + 1 + RR16_GUN_Y_OFFSET;
    if (x < 0 || x > 339 || y < 0) return false;
    *h = (unsigned)x; *v = (unsigned)y;
    return true;
}
uint8_t rr16_justifier_iobit(uint8_t fallback) {
    unsigned h, v;
    if (!justifier_target(&h, &v)) return fallback;
    return g_snes->vPos == v && g_snes->hPos >= h * 4 && g_snes->hPos < h * 4 + 4 ?
        (uint8_t)(fallback & ~0x80) : fallback;
}
void rr16_justifier_beam(unsigned h, unsigned v, unsigned span) {
    unsigned x, y;
    if (!justifier_target(&x, &y) || !g_snes->ppuLatch) return;
    if (v != y || x * 4 < h || x * 4 >= h + span) return;
    g_ppu->hCount = (uint16_t)x; g_ppu->vCount = (uint16_t)y;
    g_ppu->countersLatched = true;
    last_h = x; last_v = y; ++light_hits;
}
#endif
