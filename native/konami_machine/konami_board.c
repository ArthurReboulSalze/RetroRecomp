/* What every Konami 68000 board has: konami_internal.h says what its family adds. See konami_board.h for the source and the licence. */
#include "konami_internal.h"
#include "konami_walk.h"
#include "m68000_board_observe.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* The shared 68000 reaches its first instruction 40 clocks after the release of the reset, as the manual says; MAME's after 34. The phase of the
 * picture and of the E clock against the processor is free on a board, so both are set where MAME's are: the reset is released RESET_RELEASE clocks after
 * power-on and the board's time starts RESET_LEAD clocks late (a multiple of 10, the E clock's period). */
enum { RESET_RELEASE = 4, RESET_LEAD = 10 };
/* MAME's microcoded 68000 samples its interrupt lines this long before the end of most instructions (700 interrupts of M.I.A. measured). SUBQ to an
 * address register and a branch not taken sample earlier: not modelled (docs/KONAMI.md, section 4). */
enum { SAMPLE_LEAD = 3 };
konami_machine konami_m;

/* ------------------------------------------------------------------ description */

int konami_port(const char *name)
{
    for (int i = 0; i < konami_family.port_count; i++) if (!strcmp(name, konami_family.ports[i])) return i;
    return -1;
}

konami_region konami_rom(const char *name)
{
    for (int i = 0; i < M.regions; i++) if (!strcmp(M.rom[i].name, name)) return M.rom[i];
    return (konami_region){name, NULL, 0};
}

int konami_config_parse(konami_config *config, const char *text, char *error, size_t error_size)
{
    memset(config, 0, sizeof *config);
    if (strncmp(text, "konami-board 1\n", 15)) { snprintf(error, error_size, "not a Konami board description"); return 0; }
    for (const char *line = text + 15; *line; ) {
        char key[16], value[32];
        int port = -1, number = 0;
        if (sscanf(line, "%15s %31s %i", key, value, &number) < 2) { snprintf(error, error_size, "bad line: %.40s", line); return 0; }
        if (!strcmp(key, "set")) snprintf(config->set, sizeof config->set, "%s", value);
        else if (!strcmp(key, "board")) snprintf(config->board, sizeof config->board, "%.15s", value);
        else if (!strcmp(key, "rotation")) config->rotation = atoi(value);
        else if (!strcmp(key, "players")) config->players = atoi(value);
        else if (!strcmp(key, "input") && (port = konami_port(value)) >= 0) config->port_default[port] = (uint16_t)number;
        else { snprintf(error, error_size, "unknown line: %.40s", line); return 0; }
        line = strchr(line, '\n');
        if (!line) break;
        line++;
    }
    return 1;
}

/* ------------------------------------------------------------------ clocks */

/* Every board's line is a whole number of 68000 clocks: 384 pixels of a 6 MHz clock. */
uint32_t konami_line_clocks(void) { return M.type->main_clock / 1000000u * LINE_PIXELS / 6u; }

/* The Z80's clock at a 68000 clock: the rule of the two processors, in integers. */
uint64_t konami_sound_time(uint64_t main_clock)
{
    const uint64_t seconds = main_clock / M.type->main_clock, rest = main_clock % M.type->main_clock;
    return seconds * M.type->sound_clock + rest * M.type->sound_clock / M.type->main_clock;
}

/* The 24 MHz clock the video chips count on. */
uint64_t konami_video_ticks(uint64_t main_clock) { return main_clock * (24000000u / 1000000u) / (M.type->main_clock / 1000000u); }

/* The board's time, in 68000 clocks: the start of the 68000's instruction in progress, seen from a handler. */
uint64_t konami_now(void)
{
    const uint64_t now = rr_sched_now(&M.sched);
    return now > RESET_LEAD ? now - RESET_LEAD : 0;
}

/* The Z80 up to a clock of its own, stopped at the one event that comes from outside it (the rise of a chip's line, a timer: the family's). Taken before the first
 * instruction that starts at or after it, however the run is cut. */
static void run_sound(uint64_t clock)
{
    for (;;) {
        const uint64_t limit = M.nmi_at < clock ? M.nmi_at : clock, now = rr_bz0_ops.run_until(limit);
        if (now >= M.nmi_at) konami_family.sound_event(M.nmi_at);
        else if (now >= clock) return;
    }
}

/* Every 68000 access to what the Z80 shares comes here first: the Z80 runs up to the start of the 68000's instruction. */
void konami_catch_up_sound(void) { run_sound(konami_sound_time(konami_now())); }

/* ------------------------------------------------------------------ sound */

static void push_sample(void)
{
    int32_t ym[2], pcm[2] = {0, 0};
    konami_family.sample(pcm);
    if (M.type->ym_gain) cps1_opm_generate(M.opm, &ym[0], &ym[1]);
    else ym[0] = ym[1] = 0;
    M.ym_samples++;
    int64_t mixed[2];
    for (int side = 0; side < 2; side++) mixed[side] = (int64_t)ym[side ^ M.type->ym_swapped] * M.type->ym_gain + (int64_t)pcm[side ^ M.type->swapped] * M.type->pcm_gain;
    if (M.type->mono) mixed[0] = mixed[1] = mixed[0] + mixed[1];
    if (konami_family.master) konami_family.master(mixed);
    for (int side = 0; side < 2; side++) {
        mixed[side] >>= 16;
        if (mixed[side] > 32767) mixed[side] = 32767;
        if (mixed[side] < -32768) mixed[side] = -32768;
    }
    if (M.audio_count < AUDIO_CAPACITY) {
        M.audio[2 * M.audio_count] = (int16_t)mixed[0];
        M.audio[2 * M.audio_count + 1] = (int16_t)mixed[1];
        M.audio_count++;
    }
}

/* The chips follow the Z80's clock alone, never where a catch-up stopped. */
uint64_t konami_ym_clock(uint64_t sound_clock)
{
    const uint32_t ym = M.type->ym_clock, z80 = M.type->sound_clock;
    return z80 == ym ? sound_clock : sound_clock / z80 * ym + sound_clock % z80 * ym / z80;
}

void konami_sound_until(uint64_t sound_clock)
{
    const uint64_t wanted = konami_ym_clock(sound_clock) / 64;
    while (M.ym_samples < wanted) push_sample();
}

void konami_sound_until_now(void) { konami_catch_up_sound(); konami_sound_until(konami_sound_time(konami_now())); }
void konami_sound_irq(void) { konami_catch_up_sound(); rr_bz0_ops.pulse_irq(); }
void konami_sound_irq_edge(unsigned bit, int rising)
{
    if (M.last_irq != bit && (int)bit == rising) konami_sound_irq();
    M.last_irq = (uint8_t)bit;
}

/* The place in the sound ROM of an address of the Z80: the program, then one bank of 16 KiB where the board has some. */
static int rom_place(uint16_t address, uint32_t *offset)
{
    if (address < M.type->z80_rom) *offset = address;
    else if (address < M.type->z80_bank) *offset = M.type->z80_bank_base + M.sound_bank * 0x4000u + (address & 0x3fffu);
    else return 0;
    return 1;
}
static uint8_t *sound_ram(uint16_t address) { const uint32_t at = (uint16_t)(address - M.type->z80_ram); return at < M.type->z80_ram_bytes ? M.sound_ram + at : NULL; }

uint8_t rr_bz0_read(uint16_t address)
{
    uint32_t place;
    if (rom_place(address, &place)) return place < M.audiocpu_size ? M.audiocpu[place] : 0;
    const uint8_t *ram = sound_ram(address);
    if (ram) return *ram;
    return konami_family.z80_read(address, rr_bz0_ops.now());
}

void rr_bz0_write(uint16_t address, uint8_t value)
{
    uint8_t *ram = sound_ram(address);
    if (ram) { *ram = value; return; }
    konami_family.z80_write(address, value, rr_bz0_ops.now());
}

uint8_t rr_bz0_port_in(uint16_t port) { (void)port; return 0; }                        /* no I/O space on these boards */
void rr_bz0_port_out(uint16_t port, uint8_t value) { (void)port; (void)value; }
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

int rr_bz0_code_location(uint16_t address, uint32_t *offset) { return rom_place(address, offset) && *offset < M.audiocpu_size; }

int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    uint32_t place;
    const uint8_t *ram = sound_ram(address);
    (void)m1;
    if (ram) *byte = *ram;
    else if (rr_bz0_code_location(address, &place)) *byte = M.audiocpu[place];
    else return 0;
    return 1;
}

/* ------------------------------------------------------------------ the 68000's bus */

uint32_t konami_work_bytes(void) { return M.type->ram_bytes ? M.type->ram_bytes : WORK_RAM; }

static uint8_t *work_ram(uint32_t address)
{
    for (int i = 0; i < 2; i++)
        if (M.type->ram[i] && address >= M.type->ram[i] && address < M.type->ram[i] + konami_work_bytes()) return M.ram[i] + (address - M.type->ram[i]);
    return NULL;
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    address &= 0xfffffe;
    if (address < M.type->rom_bytes) return (uint16_t)(M.maincpu[address] << 8 | M.maincpu[address + 1]);
    const uint8_t *ram = work_ram(address);
    if (ram) return (uint16_t)(ram[0] << 8 | ram[1]);
    return konami_family.read(address, mask);
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    address &= 0xfffffe;
    uint8_t *ram = work_ram(address);
    if (ram) konami_store(ram, value, mask);
    else konami_family.write(address, value, mask);
}

uint8_t rr_bd0_bus_read8(uint32_t address)
{
    return address & 1 ? (uint8_t)bus_read(address, 0x00ff) : (uint8_t)(bus_read(address, 0xff00) >> 8);
}
uint16_t rr_bd0_bus_read16(uint32_t address) { return bus_read(address, 0xffff); }
/* The 68000 puts a byte on both halves of its data bus. */
void rr_bd0_bus_write8(uint32_t address, uint8_t value) { bus_write(address, (uint16_t)(value * 0x101), address & 1 ? 0x00ff : 0xff00); }
void rr_bd0_bus_write16(uint32_t address, uint16_t value) { bus_write(address, value, 0xffff); }

int rr_bd0_code_location(uint32_t address, RrBoardCode *code)
{
    address &= 0xffffff;
    if (address < M.type->rom_bytes) { *code = (RrBoardCode){REGION_ROM, address, M.type->rom_bytes - address, M.maincpu + address}; return 1; }
    for (int i = 0; i < 2; i++)
        if (M.type->ram[i] && address >= M.type->ram[i] && address < M.type->ram[i] + konami_work_bytes()) {
            const uint32_t offset = address - M.type->ram[i];
            *code = (RrBoardCode){(uint32_t)(REGION_RAM_A + i), offset, konami_work_bytes() - offset, M.ram[i] + offset};
            return 1;
        }
    return 0;
}

int rr_bd0_live_word(uint32_t address, uint16_t *word)
{
    RrBoardCode code;
    if (!rr_bd0_code_location(address, &code) || code.available < 2) return 0;
    *word = (uint16_t)(code.bytes[0] << 8 | code.bytes[1]);
    return 1;
}

int rr_bd0_int_ack(int level)                                                    /* the game drops the line itself */
{
    (void)level;
    rr_sched_autovector_wait(&M.sched, 0);
    return RR_BOARD_AUTOVECTOR;
}
void rr_bd0_reset_instruction(void) {}                                           /* nothing is wired to the 68000's RESET output */

/* What a conversion's runs interpret, for the next pass. */
enum { OBSERVED_ROWS = 1 << 13 };
static RrObservedRow seen_rows[OBSERVED_ROWS];
static RrObserved seen;
static int observing;
void rr_bd0_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen, pc, rr_bd0_code_location, rr_bd0_live_word); }
void konami_observe(int on) { observing = on; *rr_bz0_ops.observe = on; }
void konami_write_observed(FILE *file)
{
    fputs("{\"m68k\":", file); rr_observed_write(&seen, file);
    fputs(",\"z80\":{", file); rr_bz0_ops.report_seen(file); fputs("}}\n", file);
}
void konami_each_observed(void (*place)(void *, uint32_t, uint32_t, const uint8_t *, unsigned), void (*sound_rom)(uint32_t), void (*sound_ram)(uint16_t, const uint8_t[4]))
{
    rr_observed_each(&seen, REGION_RAM_A, REGION_RAM_B, place, NULL);              /* The program ROM is translated whole: the work RAMs alone. */
    rr_bz0_ops.each_seen(sound_rom, sound_ram);
}
void konami_force_reference(int on) { *rr_bd0_ops.force_reference = on; *rr_bz0_ops.force_reference = on; }
void konami_get_counters(konami_counters *out)
{
    *out = (konami_counters){*rr_bd0_ops.native_instructions, *rr_bd0_ops.interpreted_instructions, *rr_bz0_ops.native_instructions,
                             *rr_bz0_ops.interpreted_instructions, rr_bd0_ops.reg(19), rr_bz0_ops.reg(7)};
}

/* ------------------------------------------------------------------ picture */

/* Single precision on purpose: the products and their truncation are MAME's, and the same on every x86-64 system. */
/* MAME's adjusted level of each five-bit value under a brightness factor, in floats as it computes them. */
void konami_levels(float contrast, uint32_t level[32])
{
    for (int v = 0; v < 32; v++) {
        const int value = (int)((float)(v << 3 | v >> 2) * contrast);
        level[v] = value > 255 ? 255u : (uint32_t)value;
    }
}

int konami_line(void) { return (int)((konami_now() / konami_line_clocks() + VBLANK_LINE) % LINES); }
uint64_t konami_vblank_ticks(void) { return konami_video_ticks(M.lines_run * konami_line_clocks()); }

/* ------------------------------------------------------------------ frame */

void konami_run_frame(void)
{
    M.audio_count = 0;
    for (int n = 0; n < LINES; n++) {
        M.lines_run++;
        const uint64_t end = M.lines_run * konami_line_clocks();
        rr_sched_run_until(&M.sched, end + RESET_LEAD);
        run_sound(konami_sound_time(end));
        konami_sound_until(konami_sound_time(end));
        const int line = (int)((M.lines_run + VBLANK_LINE) % LINES);
        if (line == 0) M.drawn = TOP_LINE;
        if (konami_family.line) konami_family.line(line);
        if (line == VBLANK_LINE) { konami_family.vblank(); M.frame++; }
    }
}

/* ------------------------------------------------------------------ lifetime */

int konami_init(const konami_config *config, const konami_region *regions, int count)
{
    konami_shutdown();
    memset(&M, 0, sizeof M);
    M.config = *config;
    if (count > KONAMI_REGIONS) return 0;
    for (int i = 0; i < count; i++) if (regions[i].size) M.rom[M.regions++] = regions[i];
    M.maincpu = konami_rom("maincpu").data;
    M.audiocpu = konami_rom("audiocpu").data; M.audiocpu_size = konami_rom("audiocpu").size;
    M.type = konami_family.find(config->board);
    if (!M.type || !M.maincpu || konami_rom("maincpu").size < M.type->rom_bytes || !M.audiocpu) return 0;
    if (!konami_family.init()) return 0;
    M.opm = cps1_opm_create(NULL, NULL);                        /* its interrupt is not wired */
    if (!M.opm) return 0;
    M.opm_bytes = cps1_opm_save(M.opm, NULL, 0);
    rr_observed_init(&seen, seen_rows, OBSERVED_ROWS);
    konami_reset();
    M.undo = malloc(konami_state_bytes());
    return M.undo != NULL;
}

void konami_reset(void)
{
    memset(M.ram, 0, sizeof M.ram); memset(M.palette, 0, sizeof M.palette); memset(M.sound_ram, 0, sizeof M.sound_ram);
    for (int i = 0; i < PORTS; i++) M.port[i] = M.config.port_default[i];
    M.lines_run = M.ym_samples = M.frame = 0;
    M.last_irq = M.sound_bank = 0;
    M.drawn = TOP_LINE;
    M.nmi_at = KONAMI_NEVER;
    cps1_opm_reset(M.opm);
    rr_bz0_ops.init();
    rr_bz0_ops.reset();
    konami_family.reset();
    const RrBoardCpuOps *cpus[1] = {&rr_bd0_ops};
    rr_sched_init(&M.sched, cpus, 1, NULL);
    M.sched.sample_lead = SAMPLE_LEAD;
    rr_sched_run_until(&M.sched, RESET_RELEASE);
    rr_sched_set_reset(&M.sched, 0, 0);
}

void konami_shutdown(void)
{
    konami_family.shutdown();
    if (M.opm) cps1_opm_destroy(M.opm);
    M.opm = NULL;
    free(M.undo);
    M.undo = NULL;
}

void konami_set_port(int port, uint16_t value) { if (port >= 0 && port < PORTS) M.port[port] = value; }
uint16_t konami_port_default(int port) { return port >= 0 && port < PORTS ? M.config.port_default[port] : 0; }
const uint32_t *konami_framebuffer(void) { return M.rgb; }
int konami_width(void) { return M.type->width; }
uint32_t konami_audio_clock(void) { return M.type->ym_clock; }
const int16_t *konami_audio(size_t *samples) { *samples = M.audio_count; return M.audio; }
/* The EEPROM of the boards that have one, for the player's save file. */
int konami_has_eeprom(void) { return M.type && konami_family.eeprom(); }
void konami_eeprom_get(uint8_t *out) { memcpy(out, konami_family.eeprom(), KONAMI_EEPROM_BYTES); }
void konami_eeprom_put(const uint8_t *in) { memcpy(konami_family.eeprom(), in, KONAMI_EEPROM_BYTES); }
uint32_t konami_main_pc(void) { return rr_bd0_ops.reg(19); }

uint64_t konami_ram_hash(void) { uint64_t machine, memories; konami_hashes(&machine, &memories); return memories; }

/* ------------------------------------------------------------------ state */

/* Fields in a fixed order, little-endian, never a raw structure: the trunk's, the family's, the processors', the memories. One walk writes and reads them. */
#define STATE_MAGIC "RRKONM02"

static void walk_board(walk *w)
{
    FIELD(M.lines_run, 8); FIELD(M.ym_samples, 8); FIELD(M.frame, 8); FIELD(M.nmi_at, 8); FIELD(M.last_irq, 1); FIELD(M.sound_bank, 1); FIELD(M.drawn, 4);
}

static void walk_memories(walk *w)
{
    block(w, M.ram[0], konami_work_bytes());
    if (M.type->ram[1]) block(w, M.ram[1], konami_work_bytes());
    block(w, M.palette, sizeof M.palette); block(w, M.sound_ram, M.type->z80_ram_bytes);
    konami_family.walk_memories(w);
}

enum { HEAD_BYTES = 8 + 8 + 16, BOARD_BYTES = 4 * 8 + 2 + 4 };
static size_t memory_bytes(void)
{
    return (M.type->ram[1] ? 2u : 1u) * konami_work_bytes() + sizeof M.palette + M.type->z80_ram_bytes + konami_family.memory_bytes;
}

size_t konami_state_bytes(void)
{
    return HEAD_BYTES + BOARD_BYTES + konami_family.state_bytes + RR_BOARD_Z80_STATE_BYTES + rr_sched_state_bytes(&M.sched) + memory_bytes() + M.opm_bytes;
}

void konami_state_save(uint8_t *out)
{
    walk w = {out, 0};
    memset(out, 0, HEAD_BYTES);
    memcpy(out, STATE_MAGIC, 8);
    w.at = out + 8; give(&w, konami_state_bytes(), 8);
    memcpy(w.at, M.type->name, strlen(M.type->name));           /* shorter than the 16 bytes left */
    w.at = out + HEAD_BYTES;
    walk_board(&w);
    konami_family.walk_state(&w);
    rr_bz0_ops.state_get(w.at); w.at += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&M.sched, w.at); w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    cps1_opm_save(M.opm, w.at, M.opm_bytes);
}

/* What the code of the board relies on; every other value is one the game could have written. */
static int plausible(void)
{
    const uint64_t due = konami_ym_clock(konami_sound_time(M.lines_run * konami_line_clocks())) / 64;
    if (M.lines_run % LINES || M.frame != M.lines_run / LINES || M.ym_samples < due || M.ym_samples > due + 2) return 0;
    return M.drawn >= TOP_LINE && M.drawn <= VBLANK_LINE && M.last_irq <= 1 && M.sound_bank <= 7;
}

static int apply(const uint8_t *in)
{
    walk w = {(uint8_t *)in + HEAD_BYTES, 1};                   /* read only: the walk is loading */
    walk_board(&w);
    konami_family.walk_state(&w);
    if (!plausible() || !konami_family.plausible()) return 0;
    if (!rr_bz0_ops.state_set(w.at)) return 0;
    w.at += RR_BOARD_Z80_STATE_BYTES;
    if (!rr_sched_state_load(&M.sched, w.at, rr_sched_state_bytes(&M.sched))) return 0;
    w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    return cps1_opm_load(M.opm, w.at, M.opm_bytes);
}

int konami_state_load(const uint8_t *in, size_t size)
{
    uint8_t head[HEAD_BYTES];
    if (size != konami_state_bytes()) return 0;
    konami_state_save(M.undo);
    memcpy(head, M.undo, HEAD_BYTES);
    if (memcmp(in, head, HEAD_BYTES)) return 0;                 /* another board, another size, another version */
    if (!apply(in)) { apply(M.undo); return 0; }
    M.audio_count = 0;
    return 1;
}

/* Everything but the memories, and the memories: together the whole state. */
void konami_hashes(uint64_t *machine, uint64_t *memories)
{
    const size_t size = konami_state_bytes(), memory = memory_bytes(), first = size - M.opm_bytes - memory;
    uint64_t hash[2] = {0xcbf29ce484222325ull, 0xcbf29ce484222325ull};
    konami_state_save(M.undo);
    for (size_t i = 0; i < size; i++) {
        uint64_t *h = &hash[i >= first && i < first + memory];
        *h = (*h ^ M.undo[i]) * 0x100000001b3ull;
    }
    *machine = hash[0]; *memories = hash[1];
}
