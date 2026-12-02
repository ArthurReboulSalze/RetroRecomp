/* One Mega-CD over the pinned engine (Retro-Recomp's own code, MIT). See megacd_machine.h. */
#include "megacd_machine.h"
#include "m68k_decoder.h"
#include "m68k_floor.h"
#include "z80.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_ram[0x10000];

static SegaCDMachine machine;
static z80 sound;                                    /* the Z80 interpreter, on the engine's register file */
static RrMegaCdSound sink;
static uint64_t z80_interpreted, sound_hash;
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

/* ------------------------------------------------------------------ the sound CPU */

static uint8_t z_read(void *user, uint16_t a) { (void)user; return sms_read8(a); }
static void z_write(void *user, uint16_t a, uint8_t v) { (void)user; sms_write8(a, v); }
static uint8_t z_in(z80 *z, uint8_t p) { (void)z; (void)p; return 0xff; }       /* no I/O space on this machine */
static void z_out(z80 *z, uint8_t p, uint8_t v) { (void)z; (void)p; (void)v; }

static uint8_t flags_of(const z80 *z)
{
    return (uint8_t)(z->cf | z->nf << 1 | z->pf << 2 | z->xf << 3 | z->hf << 4 | z->yf << 5 | z->zf << 6 | z->sf << 7);
}
static void set_flags(z80 *z, uint8_t f)
{
    z->cf = f & 1; z->nf = f >> 1 & 1; z->pf = f >> 2 & 1; z->xf = f >> 3 & 1;
    z->hf = f >> 4 & 1; z->yf = f >> 5 & 1; z->zf = f >> 6 & 1; z->sf = f >> 7 & 1;
}
/* One interpreted Z80 instruction on the register file the engine schedules. */
static void z80_interpreted_step(void)
{
    Z80State *s = &g_z80;
    sound.read_byte = z_read; sound.write_byte = z_write; sound.port_in = z_in; sound.port_out = z_out;
    sound.cyc = 0; sound.pc = s->pc; sound.sp = s->sp; sound.ix = s->ix; sound.iy = s->iy; sound.mem_ptr = s->wz;
    sound.a = s->a; sound.b = s->b; sound.c = s->c; sound.d = s->d; sound.e = s->e; sound.h = s->h; sound.l = s->l; set_flags(&sound, s->f);
    sound.a_ = s->a_; sound.b_ = s->b_; sound.c_ = s->c_; sound.d_ = s->d_; sound.e_ = s->e_; sound.h_ = s->h_; sound.l_ = s->l_; sound.f_ = s->f_;
    sound.i = s->i; sound.r = s->r; sound.iff1 = s->iff1; sound.iff2 = s->iff2; sound.interrupt_mode = s->im; sound.halted = s->halted;
    sound.iff_delay = 0; sound.int_pending = sound.nmi_pending = 0;
    /* EI takes effect after the next instruction: the opcode is read here without side effects, from the sound RAM only. */
    uint8_t opcode = s->pc < 0x4000 ? machine.bus.z80_ram[s->pc & 0x1fff] : 0;
    (void)z80_step_no_interrupts(&sound);
    s->pc = sound.pc; s->sp = sound.sp; s->ix = sound.ix; s->iy = sound.iy; s->wz = sound.mem_ptr;
    s->a = sound.a; s->b = sound.b; s->c = sound.c; s->d = sound.d; s->e = sound.e; s->h = sound.h; s->l = sound.l; s->f = flags_of(&sound);
    s->a_ = sound.a_; s->b_ = sound.b_; s->c_ = sound.c_; s->d_ = sound.d_; s->e_ = sound.e_; s->h_ = sound.h_; s->l_ = sound.l_; s->f_ = sound.f_;
    s->i = sound.i; s->r = sound.r; s->im = sound.interrupt_mode; s->halted = sound.halted;
    if (opcode == 0xfb) { s->iff1 = s->iff2 = true; s->ei_block = 1; }
    else { s->iff1 = sound.iff1; s->iff2 = sound.iff2; }
    s->cyc += sound.cyc ? sound.cyc : 4;
    ++z80_interpreted;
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
    if (seen) observe(c == &machine.coordinator.cpu[1], c->state.regs.PC);
    return segacd_m68k_floor_step(c);
}
void rr_megacd_observe(void)
{
    if (!seen) seen = calloc(SEEN_SLOTS, sizeof *seen);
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
    z80_init(&sound);
    z80_interpreted = 0; sound_hash = 1469598103934665603ull;
    if (events) sink = *events; else memset(&sink, 0, sizeof sink);
    SegaCDNativeProgram program = rr_megacd_program;
    if (!program.z80_step) program.z80_step = z80_interpreted_step;
    if (!segacd_machine_init(&machine, bios, RR_MEGACD_BIOS, &program)) return 0;
    if (!segacd_coordinator_floor(&machine.coordinator, interpreted_step)) return 0;
    machine.bus.version = zone;
    machine.audio_write = on_chip;
    if (backup) memcpy(machine.devices.backup, backup, RR_MEGACD_BACKUP);
    memcpy(first_backup, machine.devices.backup, sizeof first_backup);
    machine.coordinator.io.pcm_timed_sink = on_pcm;
    segacd_coordinator_cdda_sink(&machine.coordinator, on_cdda, NULL);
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
int rr_megacd_frame(uint16_t pad1, uint16_t pad2)
{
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
             (unsigned)c->cpu[0].state.fault_address, (unsigned)c->cpu[1].state.fault_address, machine.z80.state.pc);
}
void rr_megacd_counts(RrMegaCdCounts *counts)
{
    const SegaCDCoordinator *c = &machine.coordinator;
    memset(counts, 0, sizeof *counts);
    for (int n = 0; n < 2; ++n) {
        counts->native[n] = c->native_steps[n]; counts->interpreted[n] = c->floor_steps[n];
        counts->open_bus[n] = c->open_bus[n]; counts->address_errors[n] = c->address_errors[n];
    }
    counts->native[2] = machine.z80.retired > z80_interpreted ? machine.z80.retired - z80_interpreted : 0;
    counts->interpreted[2] = z80_interpreted;
    if (!rr_megacd_program.z80_step) counts->native[2] = 0;      /* `retired` also counts the halted Z80's idle steps */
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
        h = mix64(h, (uint64_t)s->regs.PC << 32 | s->regs.SR); h = mix64(h, s->cycles); h = mix64(h, (uint64_t)s->ssp << 32 | s->regs.USP);
        h = mix64(h, machine.coordinator.time[n]);
    }
    h = mix(h, d->prg, sizeof d->prg); h = mix(h, d->word, sizeof d->word); h = mix(h, d->backup, sizeof d->backup);
    h = mix(h, g_ram, sizeof g_ram); h = mix(h, machine.vdp.vram, sizeof machine.vdp.vram); h = mix(h, machine.vdp.cram, sizeof machine.vdp.cram);
    h = mix(h, machine.vdp.reg, sizeof machine.vdp.reg); h = mix(h, machine.bus.z80_ram, sizeof machine.bus.z80_ram);
    h = mix64(h, (uint64_t)machine.z80.state.pc << 48 | (uint64_t)machine.z80.state.sp << 32 | (uint32_t)machine.z80.state.cyc);
    h = mix64(h, (uint64_t)d->drive.status << 32 | (uint32_t)d->drive.lba); h = mix64(h, sound_hash);
    for (unsigned y = 0; y < machine.height; ++y) h = mix(h, machine.pixels[y], machine.width * 4);
    return h;
}
SegaCDMachine *rr_megacd(void) { return &machine; }
const uint8_t *rr_megacd_backup(void) { return machine.devices.backup; }
int rr_megacd_backup_changed(void) { return memcmp(first_backup, machine.devices.backup, sizeof first_backup) != 0; }
uint64_t rr_megacd_clock(void) { return machine.coordinator.device_time; }
