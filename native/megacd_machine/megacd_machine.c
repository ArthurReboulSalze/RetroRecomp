/* One Mega-CD over the pinned engine (Retro-Recomp's own code, MIT). See megacd_machine.h. */
#include "megacd_machine.h"
#include "retro_console16.h"
#include "m68k_decoder.h"
#include "m68k_floor.h"
#include "megacd_z80.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_ram[0x10000];

static SegaCDMachine machine;
static RrMegaCdSound sink;
static uint64_t sound_hash, z80_before[2];            /* the Z80 counts from the start of the process */
static int running;
static uint8_t first_backup[RR_MEGACD_BACKUP];

static uint64_t mix(uint64_t h, const void *data, size_t size)
{
    const uint8_t *p = data;
    for (size_t i = 0; i < size; ++i) h = (h ^ p[i]) * 1099511628211ull;
    return h;
}
static uint64_t mix64(uint64_t h, uint64_t value)
{
    for (int i = 0; i < 8; ++i) h = (h ^ (uint8_t)(value >> 8 * i)) * 1099511628211ull;
    return h;
}

/* ------------------------------------------------------------------ sound events */

static void on_pcm(void *user, uint64_t clock, int16_t left, int16_t right)
{
    (void)user;
    sound_hash = mix64(mix64(sound_hash, clock), 1u << 16 | (uint16_t)left) ^ (uint16_t)right;
    if (sink.pcm) sink.pcm(sink.user, clock, left, right);
}
static void on_cdda(void *user, uint64_t clock, int16_t left, int16_t right)
{
    (void)user;
    sound_hash = mix64(mix64(sound_hash, clock), 2u << 16 | (uint16_t)left) ^ (uint16_t)right;
    if (sink.cdda) sink.cdda(sink.user, clock, left, right);
}
static void on_chip(void *user, uint64_t clock, uint8_t port, uint8_t value)
{
    (void)user;
    sound_hash = mix64(mix64(sound_hash, clock), 3u << 16 | (unsigned)port << 8 | value);
    if (sink.chip) sink.chip(sink.user, clock, port, value);
}

/* ------------------------------------------------------------------ observation */

typedef struct { uint8_t cpu, count; uint16_t zero; uint32_t pc; uint16_t word[10]; } Seen;
enum { SEEN_SLOTS = 1 << 20 };
static Seen *seen;
static int observing;
static uint32_t seen_count;

static uint8_t observed_byte(uint32_t a, void *user)
{
    unsigned cpu = (unsigned)(uintptr_t)user; uint16_t w = 0;
    a &= 0xffffffu;
    if (cpu == 0 && a >= 0xff0000u) return g_ram[a & 0xffffu];
    if (cpu == 0 ? a < 0x40000u || (a >= 0x200000u && a < 0x240000u) : a < 0xe0000u)
        (void)segacd_read16(&machine.devices, cpu ? SEGACD_SUB : SEGACD_MAIN, a & ~1u, &w);
    return (uint8_t)((a & 1) ? w : w >> 8);
}
static void observe(unsigned cpu, uint32_t pc)
{
    GenesisRom view; memset(&view, 0, sizeof view);
    view.rom_size = UINT32_MAX; view.read8_override = observed_byte; view.read8_user = (void *)(uintptr_t)cpu;
    M68KInstr ins;
    if (!m68k_decode_68000(&view, pc, &ins) || ins.word_count > 10) return;
    Seen r; memset(&r, 0, sizeof r);
    r.cpu = (uint8_t)cpu; r.count = (uint8_t)ins.word_count; r.pc = pc;
    for (int i = 0; i < ins.word_count; ++i) r.word[i] = ins.words[i];
    uint32_t h = 2166136261u;
    for (size_t i = 0; i < sizeof r; ++i) h = (h ^ ((uint8_t *)&r)[i]) * 16777619u;
    for (uint32_t i = h & (SEEN_SLOTS - 1);; i = (i + 1) & (SEEN_SLOTS - 1)) {
        if (!seen[i].count) { if (seen_count < SEEN_SLOTS / 2) { seen[i] = r; ++seen_count; } return; }
        if (!memcmp(&seen[i], &r, sizeof r)) return;
    }
}
static M68kStepResult interpreted_step(M68kStepContext *c)
{
    if (observing) observe(c == &machine.coordinator.cpu[1], c->state.regs.PC);
    return segacd_m68k_floor_step(c);
}
void rr_megacd_observe(void)
{
    if (!seen) seen = calloc(SEEN_SLOTS, sizeof *seen);
    observing = seen != NULL;
    rr_megacd_z80_observe(1);
}
void rr_megacd_observe_pause(void) { observing = 0; rr_megacd_z80_observe(0); }
void rr_megacd_each_observed(void (*m68k)(unsigned cpu, uint32_t pc, const uint16_t *words, unsigned count), void (*z80)(uint16_t address, const uint8_t bytes[4]))
{
    if (seen) for (uint32_t i = 0; i < SEEN_SLOTS; ++i) if (seen[i].count) m68k(seen[i].cpu, seen[i].pc, seen[i].word, seen[i].count);
    rr_megacd_z80_each(z80);
}
int rr_megacd_observed(const char *path, uint32_t *count)
{
    FILE *f = seen ? fopen(path, "wb") : NULL;
    if (!f) return 0;
    int good = 1;
    for (uint32_t i = 0; i < SEEN_SLOTS; ++i) if (seen[i].count) good &= fwrite(&seen[i], sizeof *seen, 1, f) == 1;
    good &= fclose(f) == 0;
    if (count) *count = seen_count;
    return good && seen_count < SEEN_SLOTS / 2;        /* a full table would hide instructions: the caller must know */
}

/* ------------------------------------------------------------------ the machine */

int rr_megacd_start(const uint8_t bios[RR_MEGACD_BIOS], uint8_t zone, const uint8_t *backup, const RrMegaCdSound *events)
{
    if (running) return 0;
    rr_megacd_z80_start();
    rr_megacd_z80_observe(observing);
    rr_megacd_z80_counts(&z80_before[0], &z80_before[1]);
    sound_hash = 1469598103934665603ull;
    if (events) sink = *events; else memset(&sink, 0, sizeof sink);
    SegaCDNativeProgram program = rr_megacd_program;
    program.z80_step = rr_megacd_z80_step;
    if (!segacd_machine_init(&machine, bios, RR_MEGACD_BIOS, &program)) return 0;
    if (!segacd_coordinator_floor(&machine.coordinator, interpreted_step)) return 0;
    machine.bus.version = zone;
    machine.audio_write = on_chip;
    if (backup) memcpy(machine.devices.backup, backup, RR_MEGACD_BACKUP);
    memcpy(first_backup, machine.devices.backup, sizeof first_backup);
    machine.coordinator.io.pcm_timed_sink = on_pcm;
    segacd_coordinator_cdda_sink(&machine.coordinator, on_cdda, NULL);
    rr16_gun_reset();
    running = 1;
    return 1;
}
void rr_megacd_stop(void)
{
    if (running) segacd_machine_close(&machine);
    running = 0;
}
int rr_megacd_insert(const SegaCDTOC *toc, SegaCDReadSector read, void *user)
{
    if (!running || !segacd_cdd_mount(&machine.devices.drive, toc)) return 0;
    segacd_coordinator_media(&machine.coordinator, read, user, NULL, NULL);
    return 1;
}
void rr_megacd_pads(int six_buttons) { machine.bus.pad_type[0] = machine.bus.pad_type[1] = six_buttons != 0; }
int rr_megacd_frame(uint16_t pad1, uint16_t pad2)
{
    /* A six-button pad starts its sequence again when its TH line rests for about 1.5 ms: between two frames it did. */
    for (int n = 0; n < 2; ++n)
        if (machine.bus.pad_type[n]) { machine.bus.pad_th_count[n] = 0; machine.bus.pad_th_prev[n] = machine.bus.io_data[n] & 0x40; }
    segacd_machine_pad(&machine, 0, pad1);
    segacd_machine_pad(&machine, 1, pad2);
    return (int)segacd_machine_run_frame(&machine);
}
void rr_megacd_fault(char *text, size_t size)
{
    static const char *const reasons[] = {"", "an instruction without code", "a stopped processor nothing wakes", "a program counter outside the memory",
        "a word at an odd address while such an error is being taken", "a memory wait nobody ends", "a re-entered machine", "an instruction the interpreter does not know"};
    const SegaCDCoordinator *c = &machine.coordinator;
    unsigned reason = (unsigned)machine.result;
    if (machine.devices.media_error) {
        snprintf(text, size, "sector %d of the disc could not be read", (int)machine.devices.media_error_lba);
        return;
    }
    if (!reason) { if (size) text[0] = 0; return; }
    snprintf(text, size, "%s (main 68000 at %06X, opcode %04X; CD unit's 68000 at %06X, opcode %04X; address %06X / %06X; Z80 at %04X)",
             reasons[reason < sizeof reasons / sizeof *reasons ? reason : 0],
             (unsigned)c->cpu[0].state.instruction_pc, c->cpu[0].state.fault_opcode, (unsigned)c->cpu[1].state.instruction_pc, c->cpu[1].state.fault_opcode,
             (unsigned)c->cpu[0].state.fault_address, (unsigned)c->cpu[1].state.fault_address, (unsigned)rr_megacd_z80_pc());
}
void rr_megacd_counts(RrMegaCdCounts *counts)
{
    const SegaCDCoordinator *c = &machine.coordinator;
    memset(counts, 0, sizeof *counts);
    for (int n = 0; n < 2; ++n) {
        counts->native[n] = c->native_steps[n]; counts->interpreted[n] = c->floor_steps[n];
        counts->open_bus[n] = c->open_bus[n]; counts->address_errors[n] = c->address_errors[n];
    }
    rr_megacd_z80_counts(&counts->native[2], &counts->interpreted[2]);
    counts->native[2] -= z80_before[0]; counts->interpreted[2] -= z80_before[1];
    counts->cdda_faults = machine.devices.cdda_faults;
    counts->unknown_command = machine.devices.drive.unsupported_command;
}
uint64_t rr_megacd_hash(void)
{
    uint64_t h = 1469598103934665603ull;
    const SegaCD *d = &machine.devices;
    for (int n = 0; n < 2; ++n) {
        const M68kStepState *s = &machine.coordinator.cpu[n].state;
        for (int i = 0; i < 8; ++i) h = mix64(h, (uint64_t)s->regs.D[i] << 32 | s->regs.A[i]);
        h = mix64(h, (uint64_t)s->regs.PC << 32 | (uint32_t)s->regs.PCH << 16 | s->regs.SR); h = mix64(h, s->cycles); h = mix64(h, (uint64_t)s->ssp << 32 | s->regs.USP);
        h = mix64(h, machine.coordinator.time[n]);
    }
    h = mix(h, d->prg, sizeof d->prg); h = mix(h, d->word, sizeof d->word); h = mix(h, d->backup, sizeof d->backup);
    h = mix(h, g_ram, sizeof g_ram); h = mix(h, machine.vdp.vram, sizeof machine.vdp.vram); h = mix(h, machine.vdp.cram, sizeof machine.vdp.cram);
    h = mix(h, machine.vdp.reg, sizeof machine.vdp.reg); h = mix(h, machine.bus.z80_ram, sizeof machine.bus.z80_ram);
    uint8_t z80_state[RR_MEGACD_Z80_STATE];
    rr_megacd_z80_state(z80_state);
    h = mix(h, z80_state, sizeof z80_state); h = mix64(h, machine.z80.state.cyc);
    h = mix64(h, (uint64_t)d->drive.status << 32 | (uint32_t)d->drive.lba); h = mix64(h, sound_hash);
    for (unsigned y = 0; y < machine.height; ++y) h = mix(h, machine.pixels[y], machine.width * 4);
    return h;
}
uint64_t rr_megacd_session_hash(void)
{
    uint64_t h = rr_megacd_hash();
    const SegaCD *d = &machine.devices;
    const Rf5c164 *pcm = &d->pcm;
    h = mix(h, pcm->wave, sizeof pcm->wave);
    for (int n = 0; n < 8; ++n) {
        const Rf5c164Channel *c = &pcm->channel[n];
        h = mix64(h, (uint64_t)c->env << 56 | (uint64_t)c->pan << 48 | (uint64_t)c->fdl << 40 | (uint64_t)c->fdh << 32 | (uint64_t)c->lsl << 24 | (uint64_t)c->lsh << 16 | (uint64_t)c->start << 8 | c->on);
        h = mix64(h, c->address);
    }
    h = mix64(h, (uint64_t)pcm->selected << 40 | (uint64_t)pcm->bank << 32 | (uint64_t)pcm->enabled << 24 | (uint64_t)pcm->disabled << 16 | pcm->phase);
    const SegaCDCdc *cdc = &d->cdc;
    h = mix(h, cdc->ram, sizeof cdc->ram);
    h = mix64(h, (uint64_t)cdc->ar << 56 | (uint64_t)cdc->ifstat << 48 | (uint64_t)cdc->ifctrl << 40 | (uint64_t)cdc->ctrl0 << 32 | (uint64_t)cdc->ctrl1 << 24 | (uint64_t)cdc->fifo_count << 16 | (uint64_t)cdc->transfer_active << 8 | cdc->transfer_end);
    h = mix64(h, (uint64_t)cdc->dbc << 48 | (uint64_t)cdc->dac << 32 | (uint64_t)cdc->write_address << 16 | cdc->block_pointer);
    h = mix64(h, (uint64_t)cdc->remaining << 32 | cdc->decoder_irq_clocks);
    for (int n = 0; n < 8; ++n) h = mix64(h, (uint64_t)d->stamp.reg[n] << 48 | (uint64_t)d->command[n] << 32 | (uint64_t)d->status[n] << 16 | (n < 7 ? d->stamp.active[n] : d->stamp.busy));
    h = mix64(h, (uint64_t)d->stamp.vector << 32 | d->stamp.line); h = mix64(h, (uint64_t)d->stamp.line_clocks << 32 | d->stamp.remaining_clocks);
    h = mix64(h, (uint64_t)d->dma.address << 16 | (uint64_t)d->dma.phase << 8 | d->dma.active);
    h = mix64(h, (uint64_t)d->main_control << 56 | (uint64_t)d->write_protect << 48 | (uint64_t)d->prg_bank << 40 | (uint64_t)d->memory_mode << 32 | (uint64_t)d->irq_mask << 24 | (uint64_t)d->irq_pending << 16 | (uint64_t)d->flags[0] << 8 | d->flags[1]);
    h = mix64(h, (uint64_t)d->timer_reload << 48 | (uint64_t)d->hint_vector << 32 | (uint64_t)d->font_color << 16 | d->font_bits);
    h = mix64(h, d->timer_origin); h = mix64(h, d->stopwatch_origin);
    const SegaCDDrive *drive = &d->drive;
    h = mix(h, drive->rx, sizeof drive->rx); h = mix(h, drive->tx, sizeof drive->tx);
    h = mix64(h, (uint64_t)(uint32_t)drive->seek_target << 32 | (uint64_t)drive->fader << 16 | drive->control); h = mix64(h, drive->seek_deadline); h = mix64(h, drive->frame_origin);
    h = mix64(h, (uint64_t)d->cdda.fader_raw_target << 32 | (uint64_t)d->cdda.fifo_head << 24 | (uint64_t)d->cdda.fifo_count << 16 | d->cdda.fifo_frame); h = mix64(h, d->cdda.phase);
    h = mix64(h, (uint64_t)machine.bus.io_data[0] << 40 | (uint64_t)machine.bus.io_data[1] << 32 | (uint64_t)machine.bus.io_ctrl[0] << 24 | (uint64_t)machine.bus.io_ctrl[1] << 16 | machine.irq4 << 8 | machine.irq6);
#if RR16_GUN
    uint8_t gun[512] = {0};
    const size_t size = rr16_gun_state_save(NULL, 0);
    if (size <= sizeof gun && rr16_gun_state_save(gun, sizeof gun)) h = mix(h, gun, size);       /* a cleared structure of integers: the same bytes on every build */
#endif
    return h;
}
SegaCDMachine *rr_megacd(void) { return &machine; }
uint64_t rr_megacd_sound_digest(const uint64_t *value) { if (value) sound_hash = *value; return sound_hash; }
const uint8_t *rr_megacd_backup(void) { return machine.devices.backup; }
int rr_megacd_backup_changed(void) { return memcmp(first_backup, machine.devices.backup, sizeof first_backup) != 0; }
uint64_t rr_megacd_clock(void) { return machine.coordinator.device_time; }
