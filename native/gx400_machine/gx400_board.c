/* Konami's GX400 family of boards. See gx400_board.h for the source and the licence. */
#include "gx400_board.h"
#include "cps1_opm.h"
#include "k007232.h"
#include "konami_walk.h"
#include "m68000_board_instance.h"
#include "m68000_board_observe.h"
#include "m68000_board_sched.h"
#include "vlm5030.h"
#include "z80_board_cpu.h"
#include <stdlib.h>

RR_BOARD_CPU(0)
RR_BOARD_Z80(0)

/* The phase of the picture and of the E clock against the 68000, and when it samples its lines: set where MAME's are, as on the Konami boards (konami_board.c). */
enum { RESET_RELEASE = 4, RESET_LEAD = 10, SAMPLE_LEAD = 3 };
/* 384 pixels a line at 18.432 MHz / 3, 264 lines, the 68000 at half of 18.432 MHz. */
enum { MAIN_CLOCK = 9216000, LINE_CLOCKS = 576, LINES = 264, VBLANK_LINE = GX400_TOP + GX400_HEIGHT };
enum { SOUND_CLOCK = 3579545, AUDIO_CAPACITY = 2048 };          /* the Z80, the YM2151, the 007232 and the VLM5030 */
enum { REGION_ROM = 1, REGION_WORK };
enum { WORK_BYTES = 0x8000, PALETTE_ENTRIES = 2048 };
enum { VLM_STEP = 8, VLM_SPAN = 55 };                           /* a sample of the YM2151 is 64 clocks, one of the VLM5030 440 */

/* The RAMs of every board, in one block: a board's map says where the 68000 sees them. */
enum { WORK = 0, TILES = WORK + WORK_BYTES, SHAPES = TILES + 0x4000, SPRITES = SHAPES + 0x10000, SCROLL = SPRITES + 0x1000, RAM_BYTES = SCROLL + 0x2000 };
typedef struct { uint32_t base, bytes, place; } ram_window;

typedef struct {
    const char *name;
    uint32_t rom_bytes;
    ram_window ram[6];                  /* the first one is the work RAM */
    uint32_t palette;                   /* 4,096 bytes on the low half of the bus: xBGR 1-5-5-5, the high byte first */
    uint16_t code[2], color[2];         /* offsets in TILES of the two tilemaps */
    uint16_t scroll_x[2], scroll_y[2];  /* offsets in SCROLL */
    uint8_t vblank_level, vblank_bit;   /* the interrupt of the vertical blank and its bit of the interrupt latch */
    int ym_gain, ym_swapped, pcm_gain, vlm_gain;        /* 16.16, MAME's routes */
} board_type;

static const board_type board_types[] = {
    {.name = "salamand", .rom_bytes = 0x80000, .palette = 0x090000,
     .ram = {{0x080000, WORK_BYTES, WORK}, {0x100000, 0x4000, TILES}, {0x120000, 0x10000, SHAPES}, {0x180000, 0x1000, SPRITES}, {0x190000, 0x2000, SCROLL}},
     .code = {0x1000, 0}, .color = {0x3000, 0x2000}, .scroll_x = {0x400, 0}, .scroll_y = {0xf00, 0xf80}, .vblank_level = 1, .vblank_bit = 0,
     .ym_gain = 78643, .ym_swapped = 1, .pcm_gain = 5243, .vlm_gain = 163840},
    {.name = "blkpnthr", .rom_bytes = 0x80000, .palette = 0x080000,
     .ram = {{0x090000, WORK_BYTES, WORK}, {0x100000, 0x4000, TILES}, {0x104000, 0x2000, TILES}, {0x120000, 0x10000, SHAPES}, {0x180000, 0x2000, SCROLL}, {0x190000, 0x1000, SPRITES}},
     .code = {0x2000, 0x3000}, .color = {0, 0x1000}, .scroll_x = {0, 0x400}, .scroll_y = {0xf80, 0xf00}, .vblank_level = 2, .vblank_bit = 0,
     .ym_gain = 65536, .pcm_gain = 6554},
};

static struct {
    gx400_config config;
    gx400_regions rom;
    const board_type *type;
    cps1_opm *opm;
    k007232 samples;
    vlm5030 speech;
    RrBoardSched sched;
    /* state */
    uint8_t ram[RAM_BYTES], palette[2 * PALETTE_ENTRIES], sound_ram[0x800];
    uint16_t port[GX400_PORTS];
    uint64_t lines_run;                 /* since the reset; line 0 of the count is the first of VBLANK */
    uint64_t ym_samples, frame;
    uint8_t out_latch, int_latch, sound_latch;
    uint8_t speech_phase;               /* how far the YM2151's sample is between the two of the VLM5030, in 55ths */
    int32_t k007232_out, speech_out[2];
    /* not state */
    size_t opm_bytes;
    uint8_t *undo;                      /* one state, for a load that is refused half way and for the hashes */
    uint16_t indexed[GX400_WIDTH * GX400_HEIGHT];
    uint32_t rgb[GX400_WIDTH * GX400_HEIGHT];
    int16_t audio[2 * AUDIO_CAPACITY];
    size_t audio_count;
} M;

/* ------------------------------------------------------------------ description */

static const char *const port_names[GX400_PORTS] = {"IN0", "IN1", "IN2", "IN3", "DSW0", "DSW1", "TEST", "WHEEL", "ACCEL"};

int gx400_port(const char *name)
{
    for (int i = 0; i < GX400_PORTS; i++) if (!strcmp(name, port_names[i])) return i;
    return -1;
}

int gx400_config_parse(gx400_config *config, const char *text, char *error, size_t error_size)
{
    memset(config, 0, sizeof *config);
    if (strncmp(text, "gx400-board 1\n", 14)) { snprintf(error, error_size, "not a GX400 board description"); return 0; }
    for (const char *line = text + 14; *line; ) {
        char key[16], value[32];
        int port = -1, number = 0;
        if (sscanf(line, "%15s %31s %i", key, value, &number) < 2) { snprintf(error, error_size, "bad line: %.40s", line); return 0; }
        if (!strcmp(key, "set")) snprintf(config->set, sizeof config->set, "%s", value);
        else if (!strcmp(key, "board")) snprintf(config->board, sizeof config->board, "%.15s", value);
        else if (!strcmp(key, "rotation")) config->rotation = atoi(value);
        else if (!strcmp(key, "players")) config->players = atoi(value);
        else if (!strcmp(key, "input") && (port = gx400_port(value)) >= 0) config->port_default[port] = (uint16_t)number;
        else { snprintf(error, error_size, "unknown line: %.40s", line); return 0; }
        line = strchr(line, '\n');
        if (!line) break;
        line++;
    }
    return 1;
}

/* ------------------------------------------------------------------ clocks */

/* The Z80's clock at a 68000 clock: the rule of the two processors, in integers. */
static uint64_t sound_time(uint64_t main_clock) { return main_clock / MAIN_CLOCK * SOUND_CLOCK + main_clock % MAIN_CLOCK * SOUND_CLOCK / MAIN_CLOCK; }

/* The board's time: the start of the 68000's instruction in progress, seen from a handler. Every 68000 access to what the Z80 shares comes here first. */
static void catch_up_sound(void)
{
    const uint64_t now = rr_sched_now(&M.sched);
    rr_bz0_ops.run_until(sound_time(now > RESET_LEAD ? now - RESET_LEAD : 0));
}

/* ------------------------------------------------------------------ sound */

static void push_sample(void)
{
    int32_t ym[2], a, b;
    if (!(M.ym_samples & 1)) { k007232_sample(&M.samples, &a, &b); M.k007232_out = a + b; }      /* one sample for two of the YM2151 */
    M.speech_phase += VLM_STEP;
    if (M.speech_phase >= VLM_SPAN) {
        M.speech_phase -= VLM_SPAN;
        M.speech_out[0] = M.speech_out[1];
        M.speech_out[1] = vlm5030_sample(&M.speech) * 64;       /* nine bits and a sign's worth to sixteen */
    }
    const int32_t speech = (M.speech_out[0] * (VLM_SPAN - M.speech_phase) + M.speech_out[1] * M.speech_phase) / VLM_SPAN;
    cps1_opm_generate(M.opm, &ym[0], &ym[1]);
    M.ym_samples++;
    const int64_t both = (int64_t)M.k007232_out * M.type->pcm_gain + (int64_t)speech * M.type->vlm_gain;
    for (int side = 0; side < 2; side++) {
        int64_t mixed = ((int64_t)ym[side ^ M.type->ym_swapped] * M.type->ym_gain + both) >> 16;
        if (mixed > 32767) mixed = 32767;
        if (mixed < -32768) mixed = -32768;
        if (M.audio_count < AUDIO_CAPACITY) M.audio[2 * M.audio_count + (size_t)side] = (int16_t)mixed;
    }
    if (M.audio_count < AUDIO_CAPACITY) M.audio_count++;
}

/* The chips follow the Z80's clock alone, never where a catch-up stopped. */
static void sound_until(uint64_t clock) { while (M.ym_samples < clock / 64) push_sample(); }

uint8_t rr_bz0_read(uint16_t address)
{
    if (address < 0x8000) return address < M.rom.audiocpu_size ? M.rom.audiocpu[address] : 0;
    if (address < 0x8800) return M.sound_ram[address & 0x7ff];
    const uint64_t now = rr_bz0_ops.now();
    if (address == 0xa000) return M.sound_latch;
    if (address >= 0xb000 && address <= 0xb00d) { sound_until(now); return k007232_read(&M.samples, address & 15); }
    if (address == 0xc000 || address == 0xc001) { sound_until(now); return cps1_opm_read(M.opm, address & 1, now); }
    if (address == 0xe000 && M.rom.vlm_size) { sound_until(now); return (uint8_t)vlm5030_busy(&M.speech); }
    return 0;
}

void rr_bz0_write(uint16_t address, uint8_t value)
{
    if (address >= 0x8000 && address < 0x8800) { M.sound_ram[address & 0x7ff] = value; return; }
    const uint64_t now = rr_bz0_ops.now();
    if (address >= 0xb000 && address <= 0xb00d) {
        sound_until(now);
        if (k007232_write(&M.samples, address & 15, value)) {           /* the external port drives the two volumes */
            k007232_set_volume(&M.samples, 0, (value >> 4) * 0x11, 0);
            k007232_set_volume(&M.samples, 1, 0, (value & 15) * 0x11);
        }
    } else if (address == 0xc000 || address == 0xc001) { sound_until(now); cps1_opm_write(M.opm, address & 1, value, now); }
    else if (!M.rom.vlm_size) return;
    else if (address == 0xd000) { sound_until(now); vlm5030_data_write(&M.speech, value); }
    else if (address == 0xf000) { sound_until(now); vlm5030_set_rst(&M.speech, value & 1); vlm5030_set_st(&M.speech, value & 2); }
}

uint8_t rr_bz0_port_in(uint16_t port) { (void)port; return 0; }                        /* no I/O space on these boards */
void rr_bz0_port_out(uint16_t port, uint8_t value) { (void)port; (void)value; }
uint8_t rr_bz0_irq_acknowledge(void) { return 0xff; }

int rr_bz0_code_location(uint16_t address, uint32_t *offset) { *offset = address; return address < 0x8000 && address < M.rom.audiocpu_size; }
int rr_bz0_code_byte(uint16_t address, int m1, uint8_t *byte)
{
    uint32_t place;
    (void)m1;
    if (address >= 0x8000 && address < 0x8800) *byte = M.sound_ram[address & 0x7ff];
    else if (rr_bz0_code_location(address, &place)) *byte = M.rom.audiocpu[place];
    else return 0;
    return 1;
}

/* ------------------------------------------------------------------ the 68000's bus */

static uint8_t *ram_at(uint32_t address)
{
    for (const ram_window *w = M.type->ram; w < M.type->ram + 6 && w->bytes; w++) if (address - w->base < w->bytes) return M.ram + w->place + (address - w->base);
    return NULL;
}

static uint16_t bus_read(uint32_t address)
{
    address &= 0xfffffe;
    if (address < M.type->rom_bytes) return (uint16_t)(M.rom.maincpu[address] << 8 | M.rom.maincpu[address + 1]);
    const uint8_t *ram = ram_at(address);
    if (ram) return (uint16_t)(ram[0] << 8 | ram[1]);
    if (address - M.type->palette < 4 * PALETTE_ENTRIES) return M.palette[(address - M.type->palette) >> 1];
    switch (address) {
    case 0x0c0002: return M.port[GX400_DSW0];
    case 0x0c2000: return M.port[GX400_IN0];
    case 0x0c2002: return M.port[GX400_IN1];
    case 0x0c2004: return M.port[GX400_IN2];
    case 0x0c2006: return M.port[GX400_DSW1];
    default: return 0;
    }
}

static void set_out_latch(uint8_t value)
{
    if (value & 8 && !(M.out_latch & 8)) { catch_up_sound(); rr_bz0_ops.pulse_irq(); }          /* bit 3, rising: the Z80's interrupt; 1 and 2 lock the coins out */
    M.out_latch = value;
}

static void set_int_latch(uint8_t value)
{
    M.int_latch = value;                                                        /* bits 2 and 3: the picture flipped */
    if (!(value >> M.type->vblank_bit & 1)) rr_sched_set_level(&M.sched, 0, 0); /* dropped by writing the enable 0 */
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    address &= 0xfffffe;
    uint8_t *ram = ram_at(address);
    if (ram) {
        if (mask & 0xff00) ram[0] = (uint8_t)(value >> 8);
        if (mask & 0x00ff) ram[1] = (uint8_t)value;
    } else if (address - M.type->palette < 4 * PALETTE_ENTRIES) {
        if (mask & 0x00ff) M.palette[(address - M.type->palette) >> 1] = (uint8_t)value;
    } else if (address == 0x0a0000) {
        if (mask & 0xff00) set_out_latch((uint8_t)(value >> 8));
        if (mask & 0x00ff) set_int_latch((uint8_t)value);
    } else if (address == 0x0c0000 && mask & 0x00ff) { catch_up_sound(); M.sound_latch = (uint8_t)value; }
    /* 0c0004: the watchdog, which never bites here */
}

uint8_t rr_bd0_bus_read8(uint32_t address) { const uint16_t value = bus_read(address); return address & 1 ? (uint8_t)value : (uint8_t)(value >> 8); }
uint16_t rr_bd0_bus_read16(uint32_t address) { return bus_read(address); }
/* The 68000 puts a byte on both halves of its data bus. */
void rr_bd0_bus_write8(uint32_t address, uint8_t value) { bus_write(address, (uint16_t)(value * 0x101), address & 1 ? 0x00ff : 0xff00); }
void rr_bd0_bus_write16(uint32_t address, uint16_t value) { bus_write(address, value, 0xffff); }

int rr_bd0_code_location(uint32_t address, RrBoardCode *code)
{
    address &= 0xffffff;
    if (address < M.type->rom_bytes) { *code = (RrBoardCode){REGION_ROM, address, M.type->rom_bytes - address, M.rom.maincpu + address}; return 1; }
    const uint32_t offset = address - M.type->ram[0].base;
    if (offset >= WORK_BYTES) return 0;
    *code = (RrBoardCode){REGION_WORK, offset, WORK_BYTES - offset, M.ram + WORK + offset};
    return 1;
}

int rr_bd0_live_word(uint32_t address, uint16_t *word)
{
    RrBoardCode code;
    if (!rr_bd0_code_location(address, &code) || code.available < 2) return 0;
    *word = (uint16_t)(code.bytes[0] << 8 | code.bytes[1]);
    return 1;
}

int rr_bd0_int_ack(int level)                                                   /* the game drops the line itself */
{
    (void)level;
    rr_sched_autovector_wait(&M.sched, 0);
    return RR_BOARD_AUTOVECTOR;
}
void rr_bd0_reset_instruction(void) {}                                          /* nothing is wired to the 68000's RESET output */

/* What a conversion's runs interpret, for the next pass. */
enum { OBSERVED_ROWS = 1 << 13 };
static RrObservedRow seen_rows[OBSERVED_ROWS];
static RrObserved seen;
static int observing;
void rr_bd0_note_interpreted(uint32_t pc) { if (observing) rr_board_observe(&seen, pc, rr_bd0_code_location, rr_bd0_live_word); }
void gx400_observe(int on) { observing = on; *rr_bz0_ops.observe = on; }
void gx400_write_observed(FILE *file)
{
    fputs("{\"m68k\":", file); rr_observed_write(&seen, file);
    fputs(",\"z80\":{", file); rr_bz0_ops.report_seen(file); fputs("}}\n", file);
}
void gx400_force_reference(int on) { *rr_bd0_ops.force_reference = on; *rr_bz0_ops.force_reference = on; }
void gx400_get_counters(gx400_counters *out)
{
    *out = (gx400_counters){*rr_bd0_ops.native_instructions, *rr_bd0_ops.interpreted_instructions, *rr_bz0_ops.native_instructions,
                            *rr_bz0_ops.interpreted_instructions, rr_bd0_ops.reg(19), rr_bz0_ops.reg(7)};
}

/* ------------------------------------------------------------------ picture and frame */

static void draw_frame(void)
{
    static uint32_t colors[PALETTE_ENTRIES];
    const board_type *t = M.type;
    gx400_video video = {.shapes = M.ram + SHAPES, .sprites = M.ram + SPRITES, .flip_x = M.int_latch >> 2 & 1, .flip_y = M.int_latch >> 3 & 1};
    for (int n = 0; n < 2; n++) {
        video.code[n] = M.ram + TILES + t->code[n]; video.color[n] = M.ram + TILES + t->color[n];
        video.scroll_x[n] = M.ram + SCROLL + t->scroll_x[n]; video.scroll_y[n] = M.ram + SCROLL + t->scroll_y[n];
    }
    gx400_draw(&video, M.indexed);
    for (int i = 0; i < PALETTE_ENTRIES; i++) {
        const unsigned raw = (unsigned)(M.palette[2 * i] << 8 | M.palette[2 * i + 1]), r = raw & 31, g = raw >> 5 & 31, b = raw >> 10 & 31;
        colors[i] = (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2);
    }
    for (int i = 0; i < GX400_WIDTH * GX400_HEIGHT; i++) M.rgb[i] = colors[M.indexed[i]];
}

void gx400_run_frame(void)
{
    M.audio_count = 0;
    M.lines_run += LINES;                                                       /* nothing happens inside a frame on these boards */
    const uint64_t end = M.lines_run * LINE_CLOCKS, sound_end = sound_time(end);
    rr_sched_run_until(&M.sched, end + RESET_LEAD);
    rr_bz0_ops.run_until(sound_end);
    sound_until(sound_end);
    draw_frame();
    if (M.int_latch >> M.type->vblank_bit & 1) rr_sched_set_level(&M.sched, 0, M.type->vblank_level);
    M.frame++;
}

/* ------------------------------------------------------------------ lifetime */

int gx400_init(const gx400_config *config, const gx400_regions *regions)
{
    gx400_shutdown();
    memset(&M, 0, sizeof M);
    M.config = *config;
    M.rom = *regions;
    for (size_t i = 0; i < sizeof board_types / sizeof *board_types; i++) if (!strcmp(board_types[i].name, config->board)) M.type = &board_types[i];
    if (!M.type || !regions->maincpu || regions->maincpu_size < M.type->rom_bytes || !regions->audiocpu || !regions->k007232_size) return 0;
    if (regions->vlm_size & (regions->vlm_size - 1) || !regions->vlm_size != !M.type->vlm_gain) return 0;
    M.opm = cps1_opm_create(NULL, NULL);                        /* its interrupt is not wired */
    if (!M.opm) return 0;
    M.opm_bytes = cps1_opm_save(M.opm, NULL, 0);
    rr_observed_init(&seen, seen_rows, OBSERVED_ROWS);
    gx400_reset();
    M.undo = malloc(gx400_state_bytes());
    return M.undo != NULL;
}

void gx400_reset(void)
{
    memset(M.ram, 0, sizeof M.ram); memset(M.palette, 0, sizeof M.palette); memset(M.sound_ram, 0, sizeof M.sound_ram);
    for (int i = 0; i < GX400_PORTS; i++) M.port[i] = M.config.port_default[i];
    M.lines_run = M.ym_samples = M.frame = 0;
    M.out_latch = M.int_latch = M.sound_latch = M.speech_phase = 0;
    M.k007232_out = M.speech_out[0] = M.speech_out[1] = 0;
    k007232_init(&M.samples, M.rom.k007232, M.rom.k007232_size);
    vlm5030_init(&M.speech, M.rom.vlm, M.rom.vlm_size);
    cps1_opm_reset(M.opm);
    rr_bz0_ops.init();
    rr_bz0_ops.reset();
    const RrBoardCpuOps *cpus[1] = {&rr_bd0_ops};
    rr_sched_init(&M.sched, cpus, 1, NULL);
    M.sched.sample_lead = SAMPLE_LEAD;
    rr_sched_run_until(&M.sched, RESET_RELEASE);
    rr_sched_set_reset(&M.sched, 0, 0);
}

void gx400_shutdown(void)
{
    if (M.opm) cps1_opm_destroy(M.opm);
    M.opm = NULL;
    free(M.undo);
    M.undo = NULL;
}

void gx400_set_port(int port, uint16_t value) { if (port >= 0 && port < GX400_PORTS) M.port[port] = value; }
const uint32_t *gx400_framebuffer(void) { return M.rgb; }
const int16_t *gx400_audio(size_t *samples) { *samples = M.audio_count; return M.audio; }
uint32_t gx400_main_pc(void) { return rr_bd0_ops.reg(19); }

/* ------------------------------------------------------------------ state */

#define STATE_MAGIC "RRGX4001"
enum { HEAD_BYTES = 8 + 8 + 16, BOARD_BYTES = 3 * 8 + 4 + 12, MEMORY_BYTES = RAM_BYTES + 2 * PALETTE_ENTRIES + 0x800 };

static void walk_board(walk *w)
{
    FIELD(M.lines_run, 8); FIELD(M.ym_samples, 8); FIELD(M.frame, 8);
    FIELD(M.out_latch, 1); FIELD(M.int_latch, 1); FIELD(M.sound_latch, 1); FIELD(M.speech_phase, 1);
    FIELD(M.k007232_out, 4); FIELD(M.speech_out[0], 4); FIELD(M.speech_out[1], 4);
    walk_k007232(w, &M.samples);
}
static void walk_memories(walk *w) { block(w, M.ram, RAM_BYTES); block(w, M.palette, sizeof M.palette); block(w, M.sound_ram, sizeof M.sound_ram); }

size_t gx400_state_bytes(void)
{
    return HEAD_BYTES + BOARD_BYTES + WALK_K007232_BYTES + VLM5030_STATE_BYTES + RR_BOARD_Z80_STATE_BYTES + rr_sched_state_bytes(&M.sched) + MEMORY_BYTES + M.opm_bytes;
}

void gx400_state_save(uint8_t *out)
{
    walk w = {out, 0};
    memset(out, 0, HEAD_BYTES);
    memcpy(out, STATE_MAGIC, 8);
    w.at = out + 8; give(&w, gx400_state_bytes(), 8);
    memcpy(w.at, M.type->name, strlen(M.type->name));           /* shorter than the 16 bytes left */
    w.at = out + HEAD_BYTES;
    walk_board(&w);
    vlm5030_state_get(&M.speech, w.at); w.at += VLM5030_STATE_BYTES;
    rr_bz0_ops.state_get(w.at); w.at += RR_BOARD_Z80_STATE_BYTES;
    rr_sched_state_save(&M.sched, w.at); w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    cps1_opm_save(M.opm, w.at, M.opm_bytes);
}

/* What the code of the board and of its chips relies on; every other value is one the game could have written. */
static int plausible(void)
{
    const uint64_t due = sound_time(M.lines_run * LINE_CLOCKS) / 64;
    if (M.lines_run % LINES || M.frame != M.lines_run / LINES || M.ym_samples < due || M.ym_samples > due + 2 || M.speech_phase >= VLM_SPAN) return 0;
    for (int n = 0; n < 2; n++) if (M.speech_out[n] > 32767 || M.speech_out[n] < -32768) return 0;
    return plausible_k007232(&M.samples, 1);
}

static int apply(const uint8_t *in)
{
    walk w = {(uint8_t *)in + HEAD_BYTES, 1};                   /* read only: the walk is loading */
    walk_board(&w);
    if (!plausible() || !vlm5030_state_set(&M.speech, w.at)) return 0;
    w.at += VLM5030_STATE_BYTES;
    if (!rr_bz0_ops.state_set(w.at)) return 0;
    w.at += RR_BOARD_Z80_STATE_BYTES;
    if (!rr_sched_state_load(&M.sched, w.at, rr_sched_state_bytes(&M.sched))) return 0;
    w.at += rr_sched_state_bytes(&M.sched);
    walk_memories(&w);
    return cps1_opm_load(M.opm, w.at, M.opm_bytes);
}

int gx400_state_load(const uint8_t *in, size_t size)
{
    uint8_t head[HEAD_BYTES];
    if (size != gx400_state_bytes()) return 0;
    gx400_state_save(M.undo);
    memcpy(head, M.undo, HEAD_BYTES);
    if (memcmp(in, head, HEAD_BYTES)) return 0;                 /* another board, another size, another version */
    if (!apply(in)) { apply(M.undo); return 0; }
    M.audio_count = 0;
    return 1;
}

/* Everything but the memories, and the memories: together the whole state. */
void gx400_hashes(uint64_t *machine, uint64_t *memories)
{
    const size_t size = gx400_state_bytes(), first = size - M.opm_bytes - MEMORY_BYTES;
    uint64_t hash[2] = {0xcbf29ce484222325ull, 0xcbf29ce484222325ull};
    gx400_state_save(M.undo);
    for (size_t i = 0; i < size; i++) {
        uint64_t *h = &hash[i >= first && i < first + MEMORY_BYTES];
        *h = (*h ^ M.undo[i]) * 0x100000001b3ull;
    }
    *machine = hash[0]; *memories = hash[1];
}
uint64_t gx400_ram_hash(void) { uint64_t machine, memories; gx400_hashes(&machine, &memories); return memories; }
