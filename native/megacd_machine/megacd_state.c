/* The whole state of the Mega-CD between two frames (Retro-Recomp's own code, MIT): what the programs and the chips hold, never a host pointer, a callback, the
 * BIOS (the player's, constant) or a derived table. It is tied to one build of one game (RR16_STATE_ABI), as its parts are the engine's own structures. The
 * counters of native and interpreted instructions are not in it: they say what this process ran. */
#include "megacd_machine.h"
#include "retro_console16.h"
#include "megacd_z80.h"
#include <string.h>

extern uint8_t g_ram[0x10000];
extern unsigned long g_snd_frame;
extern uint32_t g_audio_cycle_counter, g_68k_stamp_rebase;

typedef struct { uint8_t *out; const uint8_t *in; size_t at; } Walk;          /* neither: only counts */

static void part(Walk *w, void *data, size_t size)
{
    if (w->out) memcpy(w->out + w->at, data, size);
    if (w->in) memcpy(data, w->in + w->at, size);
    w->at += size;
}
#define PART(field) part(w, &(field), sizeof(field))

static void walk(Walk *w, SegaCDMachine *m)
{
    SegaCD *d = &m->devices;
    SegaCDCoordinator *c = &m->coordinator;
    /* the CD unit, around its BIOS */
    part(w, d, offsetof(SegaCD, bios));
    part(w, d->prg, sizeof *d - offsetof(SegaCD, prg));
    /* both 68000 and the clocks */
    for (int n = 0; n < 2; ++n) PART(c->cpu[n].state);
    PART(c->time); PART(c->device_time); PART(c->main_remainder); PART(c->waits); PART(c->reset_generation); PART(c->wait_address);
    PART(c->main_irq); PART(c->last_cpu); PART(c->wait_cpu); PART(c->last_result); PART(c->wait_result);
    PART(c->sub_initialized); PART(c->sub_was_running); PART(c->external_stall_seen);
    /* the Z80's clock (its registers: rr_megacd_state_save) */
    PART(m->z80.state); PART(m->z80.time); PART(m->z80.remainder); PART(m->z80.retired); PART(m->z80.wait_ticks);
    /* the console's bus, after its pointer to the VDP, and its VDP, before its callbacks */
    part(w, m->bus.z80_ram, sizeof m->bus - offsetof(GenesisBus, z80_ram));
    part(w, &m->vdp, offsetof(GVDP, bus_read));
    PART(m->line); PART(m->frames); PART(m->bus_clock); PART(m->pixels); PART(m->width); PART(m->height); PART(m->irq4); PART(m->irq6);
    PART(m->vint_due); PART(m->z80_drop); PART(m->vint_main);
    PART(g_ram);
    uint32_t stall = gvdp_rb_pending_stall();
    uint64_t frame = g_snd_frame;
    PART(stall); PART(frame); PART(g_audio_cycle_counter); PART(g_68k_stamp_rebase);
    if (w->in) { gvdp_rb_set_pending_stall(stall); g_snd_frame = (unsigned long)frame; }
#if RR16_GUN
    uint8_t gun[512];
    const size_t size = rr16_gun_state_save(NULL, 0);
    if (!w->in) (void)rr16_gun_state_save(gun, sizeof gun);
    part(w, gun, size);
    if (w->in) (void)rr16_gun_state_load(gun, size);
#endif
}

size_t rr_megacd_state_bytes(void)
{
    static size_t size;
    if (!size) { Walk w = {NULL, NULL, RR_MEGACD_Z80_STATE + sizeof(uint64_t)}; walk(&w, rr_megacd()); size = w.at; }
    return size;
}
void rr_megacd_state_save(uint8_t *out)
{
    const uint64_t sound = rr_megacd_sound_digest(NULL);
    rr_megacd_z80_state(out);
    memcpy(out + RR_MEGACD_Z80_STATE, &sound, sizeof sound);
    Walk w = {out, NULL, RR_MEGACD_Z80_STATE + sizeof sound};
    walk(&w, rr_megacd());
}
int rr_megacd_state_load(const uint8_t *in, size_t size)
{
    SegaCDMachine *m = rr_megacd();
    if (size != rr_megacd_state_bytes() || !rr_megacd_z80_state_set(in)) return 0;
    uint64_t sound;
    memcpy(&sound, in + RR_MEGACD_Z80_STATE, sizeof sound);
    (void)rr_megacd_sound_digest(&sound);
    Walk w = {NULL, in, RR_MEGACD_Z80_STATE + sizeof sound};
    walk(&w, m);
    if (m->width > GVDP_MAX_WIDTH || m->height > GVDP_MAX_HEIGHT) m->width = m->height = 0;
    /* what the engine derives from the state is looked up again */
    segacd_coordinator_end_code_lease(&m->coordinator, SEGACD_MAIN);
    segacd_coordinator_end_code_lease(&m->coordinator, SEGACD_SUB);
    m->coordinator.region_event_valid = 0;
    m->result = M68K_STEP_OK;
    return 1;
}
