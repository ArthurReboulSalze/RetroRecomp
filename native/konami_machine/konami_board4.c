/* The Konami board of Run and Gun and Slam Dunk on one screen, MAME's src/mame/konami/rungun.cpp.
 *
 * The memory map, the wiring and the interrupts follow that file (BSD-3-Clause, copyright-holders: R. Belmont); the 054539's timer
 * src/devices/sound/k054539.cpp (BSD-3-Clause, copyright-holders: Olivier Galibert); at the revision of the Konami catalogue; see licenses/konami-machine.md.
 *
 * The 053252 (CCU) is written once by the program, in its third frame, and never read (docs/KONAMI.md): its registers are kept and nothing else is made of them. The
 * board's timing is the other boards' (264 lines of 1,024 clocks of the 68000, the same 40 lines of vertical blank). No source of that chip was used. What those
 * writes do to the picture in MAME was measured on MAME's pictures: its 416 columns start at 72, not at the 88 of the file's screen (296 of 300 pictures identical).
 *
 * MAME's lines are this model's plus 8: its picture starts at line 24, the others' at 16. The drawing below works in MAME's coordinates. */
#include "konami_internal.h"
#include "er5911.h"
#include "k053247.h"
#include "k053936.h"
#include "k054321.h"
#include "k054539.h"

enum { KONAMI_SYSTEM, KONAMI_DSW, KONAMI_P1, KONAMI_P2, KONAMI_P3, KONAMI_P4, PORT_COUNT };
static const char *const ports[PORT_COUNT] = {"SYSTEM", "DSW", "P1", "P2", "P3", "P4"};
/* No YM2151: the sound clock is 64 times the 054539's 48,000 samples a second, and the 054539's two sides reach the speakers crossed.
 * pcm_gain: four times MAME's route, on purpose. At MAME's the loudest sample of five minutes is 2,955 of 32,767, 14 dB or more under the other boards; how loud a cabinet
 * plays is its amplifier's setting. */
static const board_type type =
    {.name = "rng", .main_clock = 16000000, .sound_clock = 8000000, .ym_clock = 3072000, .rom_bytes = 0x300000, .ram = {0x380000, 0}, .ram_bytes = 0x20000, .left = 72, .width = 416,
     .palette_size = 1024, .pcm_gain = 4 * 65536, .swapped = 1, .z80_rom = 0x8000, .z80_bank = 0xc000, .z80_bank_base = 0x10000, .z80_ram = 0xc000, .z80_ram_bytes = 0x2000};
static const board_type *find(const char *name) { return strcmp(type.name, name) ? NULL : &type; }

enum { SCREEN_LEFT = 72, SCREEN_TOP = 24, WIDTH = 416, LINE_SHIFT = SCREEN_TOP - TOP_LINE };
enum { ROZ_X = 34, ROZ_Y = 9, SPRITE_DX = -8, SPRITE_DY = 15, SPRITE_BASE = 0x20 };
enum { ENTRIES = 1024, BLACK = 2 * ENTRIES };                  /* the palette, its shadows, then MAME's black pen, past both */
enum { TIMER_SPAN = 1200000 };          /* half a period of the 054539's timer, times 38 plus its register, in clocks of the Z80 */
enum { MUSIC_GAIN = 39322 };            /* MAME's 0.6 on the second 054539, 16.16 */
enum { Z80_EXTRA = 0x1d0 };             /* the RAM after each 054539's registers */

static struct {
    konami_region roz_rom, text_rom;
    k053247 sprites;
    k054539 pcm, music;                 /* the effects, whose timer interrupts the Z80, and the music */
    k054321 latches;
    er5911 eeprom;
    uint8_t irq5_enabled, irq5;
    k053936 psac;
    uint16_t sysreg[16], kx47[8];
    uint16_t roz[2][0x8000], text[2][0x1000], objects[2][0x1000];       /* the 68000 sees one of each pair */
    uint8_t ccu[16], z80_ram[2][Z80_EXTRA];
    uint8_t roz_base, timer_state, nmi_clk, nmi_held, sound_ctrl;
    uint16_t timer_divisor;             /* 38 plus the register; 0: never written */
    uint64_t timer_start, timer_count;  /* the Z80's clock at that write; the half periods since */
    uint32_t fields;                    /* MAME's frame number: the starts of the picture since the reset */
} U;

/* What the system registers hold (MAME keeps them as written) */
static unsigned video_bank(void) { return !(U.sysreg[4] & 0x0080); }          /* the half of the video memories the 68000 sees */
static unsigned object_bank(void) { return U.sysreg[4] >> 7 & 1; }
static int single_screen(void) { return U.sysreg[4] >> 12 & 1; }
static int sprites_under(void) { return U.sysreg[4] >> 14 & 1; }              /* the title screen: the 053936's layer over the sprites */
static unsigned display_bank(void) { return single_screen() ? 0 : U.fields & 1; }

static void combine(uint16_t *word, uint16_t value, uint16_t mask) { *word = (uint16_t)((*word & ~mask) | (value & mask)); }

/* ------------------------------------------------------------------ the wiring of the sprite chip */

static void sprite(void *board, k053247_sprite *s)
{
    (void)board;
    s->color = SPRITE_BASE | (s->color & 0x1f);
    s->priority = 0;
}

static int init(void)
{
    const konami_region sprites = konami_rom("sprites"), samples = konami_rom("k054539"), contents = konami_rom("eeprom");
    memset(&U, 0, sizeof U);
    U.roz_rom = konami_rom("roz"); U.text_rom = konami_rom("text");
    if (!samples.size || samples.size & (samples.size - 1) || M.audiocpu_size < 0x20000 || U.roz_rom.size < 0x200000 || U.text_rom.size < 0x20000) return 0;
    er5911_load(&U.eeprom, contents.data, contents.size);
    return k055673_init(&U.sprites, sprites.data, sprites.size, SPRITE_DX, SPRITE_DY, sprite, NULL);
}
static void release(void) { k053247_free(&U.sprites); }

/* The cabinet switched on: MAME writes 0 to every system register and to the sound control. The EEPROM keeps its contents. */
static void reset(void)
{
    const konami_region samples = konami_rom("k054539");
    er5911_reset(&U.eeprom, M.type->main_clock / 1000);
    k053247_reset(&U.sprites);
    memset(U.sprites.ram, 0, sizeof U.sprites.ram);
    k054539_init(&U.pcm, samples.data, samples.size);
    k054539_init(&U.music, samples.data, samples.size);
    k054321_reset(&U.latches);
    memset(&U.psac, 0, sizeof U.psac);
    memset(U.sysreg, 0, sizeof U.sysreg); memset(U.kx47, 0, sizeof U.kx47);
    memset(U.roz, 0, sizeof U.roz); memset(U.text, 0, sizeof U.text); memset(U.objects, 0, sizeof U.objects);
    memset(U.ccu, 0, sizeof U.ccu); memset(U.z80_ram, 0, sizeof U.z80_ram);
    U.irq5_enabled = U.irq5 = 0;
    U.roz_base = U.timer_state = U.nmi_clk = U.nmi_held = U.sound_ctrl = 0;
    U.timer_divisor = 0;
    U.timer_start = U.timer_count = 0;
    U.fields = 0;
}

/* ------------------------------------------------------------------ the sound side */

/* The next half period of the 054539's timer, at the clock of the Z80 that follows it. */
static uint64_t timer_next(void) { return U.timer_start + ((U.timer_count + 1) * TIMER_SPAN + U.timer_divisor - 1) / U.timer_divisor; }

/* The timer's output: its rise interrupts the Z80 while the sound control lets it; the line stays up until the control drops it. */
static void timer_output(uint8_t state)
{
    if ((U.sound_ctrl & 0x10) && !U.nmi_clk && state && !U.nmi_held) { U.nmi_held = 1; rr_bz0_ops.pulse_nmi(); }
    U.nmi_clk = state;
}

static void sound_event(uint64_t at)
{
    (void)at;
    U.timer_count++;
    M.nmi_at = timer_next();
    if (U.pcm.regs[0x22f] & 0x20) timer_output(U.timer_state ^= 1);
}

/* The registers of the first 054539 that move its timer, after the chip took the value. */
static void timer_write(unsigned offset, uint8_t value, uint64_t now)
{
    if (offset == 0x227) {
        U.timer_divisor = (uint16_t)(38 + value);
        U.timer_start = now;
        U.timer_count = 0;
        M.nmi_at = timer_next();
        timer_output(U.timer_state = 0);
    } else if (offset == 0x22f && !(value & 0x20)) timer_output(U.timer_state = 0);
}

static void sound_ctrl_write(uint8_t value)
{
    M.sound_bank = value & 7;
    if (!(value & 0x10)) U.nmi_held = 0;
    U.sound_ctrl = value;
}

/* One sample of each 054539 at 48,000 a second, the music at 0.6. */
static void sample(int32_t pcm[2])
{
    int32_t effects[2], music[2];
    k054539_sample(&U.pcm, effects);
    k054539_sample(&U.music, music);
    for (int side = 0; side < 2; side++) pcm[side] = effects[side] + (int32_t)((int64_t)music[side] * MUSIC_GAIN >> 16);
}

static void master(int64_t mixed[2]) { k054321_master(&U.latches, mixed); }

static uint8_t z80_read(uint16_t address, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) { konami_sound_until(now); return k054539_read(&U.pcm, address - 0xe000u); }
    if ((uint16_t)(address - 0xe400) < 0x230) { konami_sound_until(now); return k054539_read(&U.music, address - 0xe400u); }
    if ((uint16_t)(address - 0xe230) < Z80_EXTRA) return U.z80_ram[0][address - 0xe230];
    if ((uint16_t)(address - 0xe630) < Z80_EXTRA) return U.z80_ram[1][address - 0xe630];
    if (address == 0xf002 || address == 0xf003) return U.latches.latch[address & 1];
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) {
        konami_sound_until(now);
        k054539_write(&U.pcm, address - 0xe000u, value);
        timer_write(address - 0xe000u, value, now);
    } else if ((uint16_t)(address - 0xe400) < 0x230) { konami_sound_until(now); k054539_write(&U.music, address - 0xe400u, value); }
    else if ((uint16_t)(address - 0xe230) < Z80_EXTRA) U.z80_ram[0][address - 0xe230] = value;
    else if ((uint16_t)(address - 0xe630) < Z80_EXTRA) U.z80_ram[1][address - 0xe630] = value;
    else if (address == 0xf000) U.latches.latch[2] = value;
    else if (address == 0xf800) sound_ctrl_write(value);
}

/* ------------------------------------------------------------------ the 68000's side */

static void update_irq(void) { rr_sched_set_level(&M.sched, 0, U.irq5 ? 5u : 0u); }

static uint16_t system_read(unsigned reg, uint16_t mask)
{
    switch (reg) {
    case 0: return (uint16_t)((M.port[KONAMI_P1] & 0xff) | (M.port[KONAMI_P3] & 0xff) << 8);
    case 1: return (uint16_t)((M.port[KONAMI_P2] & 0xff) | (M.port[KONAMI_P4] & 0xff) << 8);
    case 2: return (uint16_t)((M.port[KONAMI_SYSTEM] & 0xfdff) | (single_screen() ? 1u : ~U.fields & 1u) << 9);       /* bit 9: the field shown */
    case 3: return (uint16_t)((U.sysreg[3] & 0xff00) | (mask & 0x00ff ? (M.port[KONAMI_DSW] & 0xfc) | er5911_read(&U.eeprom, konami_now()) : 0));
    default: return U.sysreg[reg];
    }
}

/* MAME's handlers see the byte not written as 0. */
static void system_write(unsigned reg, uint16_t value, uint16_t mask)
{
    combine(&U.sysreg[reg], value, mask);
    const uint16_t data = value & mask;
    if (reg == 4) {
        if (mask & 0x00ff) er5911_write(&U.eeprom, data & 7u, konami_now());      /* bits 3 and 4: the coin counters */
        if (mask & 0xff00) {
            U.irq5_enabled = data >> 10 & 1;
            if (!U.irq5_enabled) { U.irq5 = 0; update_irq(); }
        }
    } else if (reg == 6) {
        k054321_mute(&U.latches, !(data & 8));
        U.roz_base = (uint8_t)((data & 0xf0) >> 4);
    }
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    const unsigned bank = video_bank();
    if (address >= 0x300000 && address < 0x300800) return konami_big(M.palette + bank * 0x800 + (address & 0x7fe));
    if (address >= 0x400000 && address < 0x440000) {           /* the 053936's tiles, in a window of 256 KiB the program chooses */
        const size_t at = ((address - 0x400000) >> 1) + U.roz_base * 0x20000u;
        return mask & 0x00ff && at < U.roz_rom.size ? U.roz_rom.data[at] : 0;
    }
    if (address >= 0x480000 && address < 0x480020) return system_read(address >> 1 & 15, mask);
    if (address >= 0x4c0000 && address < 0x4c0020) return mask & 0x00ff ? U.ccu[address >> 1 & 15] : 0;
    if (address >= 0x580000 && address < 0x580020) {           /* the 054321 on the high byte; register 8: never busy */
        if (mask & 0xff00 && (address & 0x1e) == 0x14) { konami_catch_up_sound(); return (uint16_t)(U.latches.latch[2] << 8); }
        return 0;
    }
    if (address >= 0x5c0000 && address < 0x5c0010) return k055673_rom_word(&U.sprites, address >> 1 & 7);
    if (address >= 0x600000 && address < 0x602000) return U.objects[object_bank()][address >> 1 & 0xfff];
    if (address >= 0x6c0000 && address < 0x6d0000) return U.roz[bank][address >> 1 & 0x7fff];
    if (address >= 0x700000 && address < 0x700800) return U.psac.line_ram[address >> 1 & 0x3ff];
    if (address >= 0x740000 && address < 0x742000) return U.text[bank][address >> 1 & 0xfff];
    return 0;
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const unsigned bank = video_bank();
    if (address >= 0x300000 && address < 0x300800) konami_store(M.palette + bank * 0x800 + (address & 0x7fe), value, mask);
    else if (address >= 0x480000 && address < 0x480020) system_write(address >> 1 & 15, value, mask);
    else if (address >= 0x4c0000 && address < 0x4c0020) { if (mask & 0x00ff) U.ccu[address >> 1 & 15] = (uint8_t)value; }
    else if (address == 0x540000) { if (mask & 0xff00) konami_sound_irq(); }
    else if (address >= 0x580000 && address < 0x580020) { if (mask & 0xff00) k054321_write(&U.latches, address >> 1 & 15, (uint8_t)(value >> 8)); }
    else if (address >= 0x5c0010 && address < 0x5c0020) combine(&U.kx47[address >> 1 & 7], value, mask);
    else if (address >= 0x600000 && address < 0x602000) combine(&U.objects[object_bank()][address >> 1 & 0xfff], value, mask);
    else if (address >= 0x640000 && address < 0x640008) {
        if (mask & 0xff00) U.sprites.regs[address & 6] = (uint8_t)(value >> 8);
        if (mask & 0x00ff) U.sprites.regs[(address & 6) + 1] = (uint8_t)value;
    } else if (address >= 0x680000 && address < 0x680020) combine(&U.psac.ctrl[address >> 1 & 15], value, mask);
    else if (address >= 0x6c0000 && address < 0x6d0000) combine(&U.roz[bank][address >> 1 & 0x7fff], value, mask);
    else if (address >= 0x700000 && address < 0x700800) combine(&U.psac.line_ram[address >> 1 & 0x3ff], value, mask);
    else if (address >= 0x740000 && address < 0x742000) combine(&U.text[bank][address >> 1 & 0xfff], value, mask);
    /* 7c0000: the watchdog, which never bites here */
}

/* ------------------------------------------------------------------ the picture, whole at the start of the vertical blank, as MAME draws it */

static uint16_t *picture_row(int y) { return M.indexed + (size_t)(y - SCREEN_TOP) * WIDTH; }

/* A pixel of the 053936's layer: 128 x 128 tiles of 16 x 16, four bits a pixel, pen 0 clear. */
static void roz_plot(const void *map, uint16_t *out, uint32_t x, uint32_t y)
{
    const uint16_t *entry = (const uint16_t *)map + 2 * ((y >> 4) * 128 + (x >> 4));
    unsigned tx = x & 15, ty = y & 15;
    if (entry[1] & 0x4000) tx ^= 15;
    if (entry[1] & 0x8000) ty ^= 15;
    const size_t at = (size_t)(entry[1] & 0x3fff) * 128 + ty * 8 + tx / 2;
    const unsigned pen = at < U.roz_rom.size ? (tx & 1 ? U.roz_rom.data[at] & 15u : U.roz_rom.data[at] >> 4) : 0;
    if (pen) *out = (uint16_t)((0x10 + (entry[0] & 15)) * 16 + pen);
}

/* Offsets (34, 9). */
static void roz_draw(unsigned bank, int top, int bottom)
{
    const k053936_screen screen = {M.indexed, SCREEN_LEFT, SCREEN_TOP, WIDTH, ROZ_X, ROZ_Y, 2048};
    k053936_draw(&U.psac, &screen, roz_plot, U.roz[bank], top, bottom);
}

/* The text layer: 64 x 32 tiles of 8 x 8, four bits a pixel, pen 0 clear, never scrolled. Its words are read a byte at a time, the low ones. */
static void text_draw(unsigned bank, int top, int bottom)
{
    for (int y = top; y <= bottom; y++) {
        uint16_t *out = picture_row(y);
        for (int x = SCREEN_LEFT; x < SCREEN_LEFT + WIDTH; x++) {
            const uint16_t *entry = U.text[bank] + 2 * ((y >> 3) * 64 + (x >> 3));
            const size_t at = (size_t)((entry[0] & 0x0f) << 8 | (entry[1] & 0xff)) * 32 + (size_t)(y & 7) * 4 + (size_t)(x & 7) / 2;
            const unsigned pen = at < U.text_rom.size ? (x & 1 ? U.text_rom.data[at] & 15u : U.text_rom.data[at] >> 4) : 0;
            if (pen) out[x - SCREEN_LEFT] = (uint16_t)(((entry[0] & 0xf0) >> 4) * 16 + pen);
        }
    }
}

static void draw_to(int last)
{
    const int first = M.drawn;
    if (last < first) return;
    M.drawn = last + 1;
    const int top = first + LINE_SHIFT, bottom = last + LINE_SHIFT;
    const unsigned bank = display_bank();
    for (int y = top; y <= bottom; y++) {
        uint16_t *out = picture_row(y);
        for (int x = 0; x < WIDTH; x++) out[x] = BLACK;
    }
    memset(M.order + (size_t)(top - SCREEN_TOP) * WIDTH, 0, (size_t)(bottom - top + 1) * WIDTH);
    const sprite_target target = {M.indexed, M.order, WIDTH, SCREEN_LEFT, SCREEN_LEFT + WIDTH - 1, top, bottom, ENTRIES, 1, SCREEN_TOP};
    U.sprites.ascending = (U.kx47[6] & 0x10) != 0;
    if (sprites_under()) { k053247_draw(&U.sprites, &target); roz_draw(bank, top, bottom); }
    else { roz_draw(bank, top, bottom); k053247_draw(&U.sprites, &target); }
    text_draw(bank, top, bottom);
}

/* The first palette alone reaches the screen (the second is the other monitor's), with MAME's shadows. */
static void color(void)
{
    static uint32_t table[BLACK + 1];
    static const float group[2] = {1.0f, 0.6f};
    for (int g = 0; g < 2; g++) {
        uint32_t level[32];
        konami_levels(group[g], level);
        for (int n = 0; n < ENTRIES; n++) {
            const unsigned raw = konami_big(M.palette + 2 * n);
            table[ENTRIES * g + n] = level[raw & 31] << 16 | level[raw >> 5 & 31] << 8 | level[raw >> 10 & 31];
        }
    }
    table[BLACK] = 0;
    for (int i = 0; i < WIDTH * KONAMI_HEIGHT; i++) M.rgb[i] = table[M.indexed[i]];
}

/* MAME counts a frame where the picture starts. At the vertical blank it draws the picture, then its interrupt copies the sprites (shown the next frame) and
 * raises IRQ 5. */
static void line(int at)
{
    if (at == TOP_LINE) U.fields++;
    if (at != VBLANK_LINE) return;
    draw_to(VBLANK_LINE - 1);
    const unsigned bank = single_screen() ? 1 : display_bank();
    memcpy(U.sprites.ram, U.objects[bank], sizeof U.sprites.ram);
    if (U.irq5_enabled) { U.irq5 = 1; update_irq(); }
}

static void vblank(void) { color(); update_irq(); }            /* the picture is drawn already (`line`) */
static uint8_t *eeprom(void) { return U.eeprom.data; }

/* ------------------------------------------------------------------ the board's parts of a state */

static void walk_state(walk *w)
{
    k054321_walk(&U.latches, w); FIELD(U.irq5_enabled, 1); FIELD(U.irq5, 1);
    er5911_walk(&U.eeprom, w); k053247_walk(&U.sprites, w); k054539_walk(&U.pcm, w);
    for (int n = 0; n < 16; n++) FIELD(U.sysreg[n], 2);
    k053936_walk(&U.psac, w);
    for (int n = 0; n < 8; n++) FIELD(U.kx47[n], 2);
    block(w, U.ccu, sizeof U.ccu);
    FIELD(U.roz_base, 1); FIELD(U.timer_state, 1); FIELD(U.nmi_clk, 1); FIELD(U.nmi_held, 1); FIELD(U.sound_ctrl, 1);
    FIELD(U.timer_divisor, 2); FIELD(U.timer_start, 8); FIELD(U.timer_count, 8); FIELD(U.fields, 4);
    k054539_walk(&U.music, w);
}
enum { STATE_BYTES = K054321_STATE_BYTES + 2 + ER5911_STATE_BYTES + K053247_STATE_BYTES + 2 * K054539_STATE_BYTES + 32 + K053936_STATE_BYTES + 16 + 16 + 5 + 2 + 8 + 8 + 4 };

static void walk_memories(walk *w)
{
    k053247_walk_memories(&U.sprites, w); k054539_walk_memories(&U.pcm, w);
    k053936_walk_memories(&U.psac, w);
    for (int b = 0; b < 2; b++) for (int n = 0; n < 0x8000; n++) FIELD(U.roz[b][n], 2);
    for (int b = 0; b < 2; b++) for (int n = 0; n < 0x1000; n++) FIELD(U.text[b][n], 2);
    for (int b = 0; b < 2; b++) for (int n = 0; n < 0x1000; n++) FIELD(U.objects[b][n], 2);
    block(w, U.z80_ram[0], sizeof U.z80_ram);
    k054539_walk_memories(&U.music, w);
}
enum { MEMORY_BYTES = K053247_MEMORY_BYTES + 2 * K054539_MEMORY_BYTES + K053936_MEMORY_BYTES + 2 * 0x10000 + 2 * 0x2000 + 2 * 0x2000 + 2 * Z80_EXTRA };

static int plausible(void)
{
    if (!k054321_plausible(&U.latches) || U.irq5_enabled > 1 || U.irq5 > 1 || !er5911_plausible(&U.eeprom) || !k054539_plausible(&U.pcm) || !k054539_plausible(&U.music)) return 0;
    if (U.roz_base > 15 || U.timer_state > 1 || U.nmi_clk > 1 || U.nmi_held > 1 || U.fields != M.frame) return 0;       /* a state is taken where a frame ends */
    return U.timer_divisor ? U.timer_divisor >= 38 && U.timer_divisor <= 38 + 255 && M.nmi_at == timer_next() : M.nmi_at == KONAMI_NEVER;
}

const board_family konami_family = {ports, PORT_COUNT, find, init, release, reset, bus_read, bus_write, z80_read, z80_write, sound_event, sample, master, line, vblank, eeprom,
                                    STATE_BYTES, MEMORY_BYTES, walk_state, walk_memories, plausible};
