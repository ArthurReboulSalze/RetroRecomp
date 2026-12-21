/* Added at the end of the engine's cdi.c, whose machine structure is private (Retro-Recomp's own code, MIT; declared in cdi_machine.h). */

#include <stddef.h>

#include "cdi_steps.h"

void rr_cdi_start(cdi *m, int64_t start) {
    m->clock_start = start;
    rr_cdi_steps_start();
}

void rr_cdi_counts(const cdi *m, unsigned long long *translated, unsigned long long *native, unsigned long long *interpreted) {
    *translated = m->cpu.rr_translated;
    *native = m->cpu.rr_native;
    *interpreted = m->cpu.rr_interpreted;
}

const uint8_t *rr_cdi_code(void *machine, uint32_t address) {
    const cdi *m = machine;
    const uint32_t a = address & 0xffffff, within = a & 0x7ffff;
    if (within > 0x7ffff - 9) return NULL;
    if (a < 0x80000) return m->ram[0] + within;
    if (a >= 0x200000 && a < 0x280000) return m->ram[1] + within;
    if (a >= 0x400000 && a < 0x4ffc00) return m->rom + within;
    if (m->dv.rom) {        /* the Digital Video cartridge plugged in: its 1 MB of RAM and its ROM hold code too */
        if (a >= 0xd00000 && a < 0xe00000) return m->dv.ram + (a - 0xd00000);
        if (a >= 0x500000 && a < 0x580000) return m->dv.rom + (a - 0x500000);
    }
    return NULL;
}

uint32_t rr_cdi_code_room(uint32_t address) { return 0x80000 - (address & 0x7ffff); }

uint8_t *rr_cdi_nvram(cdi *m) { return m->nvram; }
int rr_cdi_tray(const cdi *m) { return m->io.tray; }
void rr_cdi_disc_attach(cdi *m, disc *d) { m->disc = d; m->cd.disc = d; }
int rr_cdi_tray_move(cdi *m, int out) {
    if (m->io.nin[2]) return 0;
    slave_write(&m->io, 2, out ? 0x89 : 0x92);
    if (out) rr_cdi_disc_attach(m, NULL);
    return 1;
}
long long rr_cdi_clock(const cdi *m) { return m->clock; }

static uint64_t fnv(uint64_t hash, const void *data, size_t size) {
    const uint8_t *byte = data;
    for (size_t i = 0; i < size; i++) hash = (hash ^ byte[i]) * 0x100000001b3ull;
    return hash;
}

void rr_cdi_hashes(const cdi *m, RrCdiHashes *out) {
    const uint64_t basis = 0xcbf29ce484222325ull;
    out->ram = fnv(fnv(basis, m->ram[0], RAM_SIZE), m->ram[1], RAM_SIZE);
    const m68k *c = &m->cpu;
    uint64_t cpu = fnv(fnv(basis, c->d, sizeof c->d), c->a, sizeof c->a);
    const uint32_t rest[6] = {m68k_get_usp(c), m68k_get_ssp(c), c->pc, c->sr, (uint32_t)c->stopped, (uint32_t)c->halted};
    cpu = fnv(cpu, rest, sizeof rest);
    out->cpu = fnv(cpu, &m->clock, sizeof m->clock);
    uint64_t picture = basis;
    for (int y = 0; y < m->vdsc.height; y++) picture = fnv(picture, m->vdsc.fb[y], (size_t)m->vdsc.width * 4);
    out->picture = picture;
    out->clock = m->clock;
    out->pc = c->pc;
    out->halted = c->halted;
}

/* ---- the machine's state: quick states, the snapshots of a session and its digest ----
 *
 * One list, member by member: no pointer, no padding, nothing of the logs, of the counters of instructions or of what the CPU only keeps while it runs one (its opcode, its
 * address, its clocks), which the translated regions do not write. The 4 bytes of `fields` are the low half of a
 * Linux `long` (a game would need two years to fill them). The picture is part of it: an interlaced field leaves the other field's lines as they were. */
/* The cartridge's part, after the machine's: its own files' in a game built with the Digital Video cartridge (cdi_dvc_state.inc), nothing in
 * the others (cdi_dvc_absent.c). */
size_t rr_dvc_state_size(void);
int rr_dvc_state_save(const dvc *d, uint8_t *out);
int rr_dvc_state_load(dvc *d, const uint8_t *in);
uint64_t rr_dvc_digest(const dvc *d, uint64_t hash);

#define S(member) {offsetof(cdi, member), sizeof(((cdi *)0)->member)}
static const struct { size_t at, size; } rr_state[] = {
    S(cpu.d), S(cpu.a), S(cpu.usp), S(cpu.ssp), S(cpu.pc), S(cpu.sr), S(cpu.stopped), S(cpu.halted), S(cpu.ipl), S(cpu.nmi_pending),
    S(cpu.trace_pending),
    S(scc.in2), S(scc.in4), S(scc.in5), S(scc.nmi), S(scc.int1_line), S(scc.int2_line), S(scc.lir), S(scc.picr1), S(scc.picr2), S(scc.timer_int),
    S(scc.uart_rx_int), S(scc.uart_tx_int), S(scc.i2c_int), S(scc.tsr), S(scc.tcr), S(scc.rr), S(scc.t0), S(scc.t1), S(scc.t2), S(scc.prescale),
    S(scc.umr), S(scc.usr), S(scc.ucsr), S(scc.ucr), S(scc.uthr), S(scc.urhr), S(scc.tx_on), S(scc.tx_busy), S(scc.rx_on), S(scc.rx_wait),
    S(scc.i2c), S(scc.dma), S(scc.mmu),
    S(ram), S(nvram), S(clock_offset), S(clock_start), S(boot_reads), S(pal), S(mcd_reg), S(cdic_reg), S(line_clock), S(clock),
    S(vdsc.csrw), S(vdsc.dcr), S(vdsc.ddr), S(vdsc.vsr), S(vdsc.dcp), S(vdsc.csr2r), S(vdsc.clut), S(vdsc.clut_bank), S(vdsc.icm), S(vdsc.tcr),
    S(vdsc.order), S(vdsc.tcolor), S(vdsc.mask), S(vdsc.dyuv), S(vdsc.hold), S(vdsc.region), S(vdsc.weight), S(vdsc.backdrop), S(vdsc.cursor_pos),
    S(vdsc.cursor_ctl), S(vdsc.cursor_pat), S(vdsc.line), S(vdsc.field_lines), S(vdsc.blank_lines), S(vdsc.active_lines), S(vdsc.parity), S(vdsc.vac),
    S(vdsc.dca), {offsetof(cdi, vdsc.fields), 4}, S(vdsc.blink), S(vdsc.width), S(vdsc.height),
    S(io.q), S(io.head), S(io.count), S(io.ready), S(io.delay), S(io.in), S(io.nin), S(io.pal), S(io.polling), S(io.x), S(io.y), S(io.buttons), S(io.sent_x),
    S(io.sent_y), S(io.sent_buttons), S(io.moved), S(io.reset), S(io.report_lines), S(io.tray), S(io.tray_lines), S(io.disc), S(io.status), S(io.fresh), S(io.swapped), S(io.lcd), S(io.nlcd),
    S(io.muted), S(io.atten),
    S(cd.ram), S(cd.command), S(cd.time), S(cd.file), S(cd.channel), S(cd.audio_channel), S(cd.abuf), S(cd.xbuf), S(cd.zbuf), S(cd.ivec), S(cd.dbuf),
    S(cd.mode), S(cd.one), S(cd.lba), S(cd.wait), S(cd.phase), S(cd.xa_old), S(cd.play), S(cd.play_addr), S(cd.play_wait), S(cd.play_started), S(cd.swapped), S(cd.last_buf), S(cd.fresh),
    S(cd.audio_next), S(cd.data_next), S(cd.audio_phase), S(cd.rs_pos), S(cd.rs_prev), S(cd.out), S(cd.out_head), S(cd.out_count), S(cd.out_ready),
    S(cd.out_phase), S(cd.atten), S(cd.muted),
    S(vdsc.fb),                 /* the last one: the digest leaves the picture out, it follows from the rest */
};
#undef S
#define RR_STATE_ROWS (sizeof rr_state / sizeof rr_state[0])

size_t rr_cdi_state_size(void) {
    size_t size = 0;
    for (size_t i = 0; i < RR_STATE_ROWS; i++) size += rr_state[i].size;
    return size + rr_dvc_state_size();
}

int rr_cdi_state_save(const cdi *m, uint8_t *out) {
    for (size_t i = 0; i < RR_STATE_ROWS; out += rr_state[i++].size) memcpy(out, (const uint8_t *)m + rr_state[i].at, rr_state[i].size);
    return rr_dvc_state_save(&m->dv, out);
}

/* The cartridge first: a state it refuses leaves the machine as it was. */
int rr_cdi_state_load(cdi *m, const uint8_t *in) {
    size_t machine = 0;
    for (size_t i = 0; i < RR_STATE_ROWS; i++) machine += rr_state[i].size;
    if (!rr_dvc_state_load(&m->dv, in + machine)) return 0;
    for (size_t i = 0; i < RR_STATE_ROWS; in += rr_state[i++].size) memcpy((uint8_t *)m + rr_state[i].at, in, rr_state[i].size);
    return 1;
}

uint64_t rr_cdi_digest(const cdi *m) {
    uint64_t hash = 0xcbf29ce484222325ull;
    for (size_t i = 0; i + 1 < RR_STATE_ROWS; i++) {
        const uint8_t *at = (const uint8_t *)m + rr_state[i].at;
        size_t left = rr_state[i].size;
        for (uint64_t word; left >= 8; left -= 8, at += 8) {
            memcpy(&word, at, 8);
            hash = (hash ^ word) * 0x100000001b3ull;
            hash ^= hash >> 32;
        }
        hash = fnv(hash, at, left);
    }
    return rr_dvc_digest(&m->dv, hash);
}
