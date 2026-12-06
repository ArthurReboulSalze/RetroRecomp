/* The Konami board of Run and Gun and Slam Dunk on one screen, MAME's src/mame/konami/rungun.cpp.
 *
 * The memory map, the wiring and the interrupts follow that file (BSD-3-Clause, copyright-holders: R. Belmont); the 053936's layer src/devices/video/k053936.cpp
 * (BSD-3-Clause, copyright-holders: David Haywood) with the steps of src/emu/tilemap.cpp's draw_roz (BSD-3-Clause, copyright-holders: Aaron Giles); the 054539's timer
 * src/devices/sound/k054539.cpp (BSD-3-Clause, copyright-holders: Olivier Galibert); at the revision of the Konami catalogue; see licenses/konami-machine.md.
 *
 * The 053252 (CCU) is written once by the program, in its third frame, and never read (docs/KONAMI.md): its registers are kept and nothing else is made of them. The
 * board's timing is the other boards' (264 lines of 1,024 clocks of the 68000, the same 40 lines of vertical blank). No source of that chip was used. What those
 * writes do to the picture in MAME was measured on MAME's pictures: its 416 columns start at 72, not at the 88 of the file's screen (296 of 300 pictures identical).
 *
 * MAME's lines are this model's plus 8: its picture starts at line 24, the others' at 16. The drawing below works in MAME's coordinates. */
#include "konami_internal.h"

enum { SCREEN_LEFT = 72, SCREEN_TOP = 24, WIDTH = 416, LINE_SHIFT = SCREEN_TOP - TOP_LINE };
enum { ROZ_X = 34, ROZ_Y = 9, SPRITE_DX = -8, SPRITE_DY = 15, SPRITE_BASE = 0x20 };
enum { ENTRIES = 1024, BLACK = 2 * ENTRIES };                  /* the palette, its shadows, then MAME's black pen, past both */
enum { TIMER_SPAN = 1200000 };          /* half a period of the 054539's timer, times 38 plus its register, in clocks of the Z80 */
enum { MUSIC_GAIN = 39322 };            /* MAME's 0.6 on the second 054539, 16.16 */
enum { Z80_EXTRA = 0x1d0 };             /* the RAM after each 054539's registers */

static struct {
    uint16_t sysreg[16], roz_ctrl[16], kx47[8], line_ram[0x400];
    uint16_t roz[2][0x8000], text[2][0x1000], objects[2][0x1000];       /* the 68000 sees one of each pair */
    uint8_t ccu[16], z80_ram[2][Z80_EXTRA];
    uint8_t roz_base, timer_state, nmi_clk, nmi_held, sound_ctrl;
    uint16_t timer_divisor;             /* 38 plus the register; 0: never written */
    uint64_t timer_start, timer_count;  /* the Z80's clock at that write; the half periods since */
    uint32_t fields;                    /* MAME's frame number: the starts of the picture since the reset */
    k054539 music;                      /* the second 054539 */
} R;

/* What the system registers hold (MAME keeps them as written) */
static unsigned video_bank(void) { return !(R.sysreg[4] & 0x0080); }          /* the half of the video memories the 68000 sees */
static unsigned object_bank(void) { return R.sysreg[4] >> 7 & 1; }
static int single_screen(void) { return R.sysreg[4] >> 12 & 1; }
static int sprites_under(void) { return R.sysreg[4] >> 14 & 1; }              /* the title screen: the 053936's layer over the sprites */
static unsigned display_bank(void) { return single_screen() ? 0 : R.fields & 1; }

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
    if (!M.rom.k054539_size || M.rom.k054539_size & (M.rom.k054539_size - 1) || M.rom.audiocpu_size < 0x20000 || M.rom.roz_size < 0x200000 || M.rom.text_size < 0x20000)
        return 0;
    memset(M.eeprom.data, 0xff, ER5911_BYTES);                  /* a blank chip, or the starting contents of the romset */
    if (M.rom.eeprom_size == ER5911_BYTES) memcpy(M.eeprom.data, M.rom.eeprom, ER5911_BYTES);
    return k055673_init(&M.sprites247, M.rom.sprites, M.rom.sprites_size, SPRITE_DX, SPRITE_DY, sprite, NULL);
}

/* The cabinet switched on: MAME writes 0 to every system register and to the sound control. The EEPROM keeps its contents. */
static void reset(void)
{
    er5911_reset(&M.eeprom, M.type->main_clock / 1000);
    k053247_reset(&M.sprites247);
    memset(M.sprites247.ram, 0, sizeof M.sprites247.ram);
    memset(M.sprite_ram, 0, sizeof M.sprite_ram);
    memset(&R, 0, sizeof R);
    k054539_init(&M.pcm539, M.rom.k054539, M.rom.k054539_size);
    k054539_init(&R.music, M.rom.k054539, M.rom.k054539_size);
    memset(M.latch, 0, sizeof M.latch);
    M.volume = M.speakers = M.irq5_enabled = M.irq5 = M.sound_bank = M.pcm_phase = M.last_irq = 0;
    M.muted = 1;                                                /* the MUTE line is low */
}

/* ------------------------------------------------------------------ the sound side */

/* The next half period of the 054539's timer, at the clock of the Z80 that follows it. */
static uint64_t timer_next(void) { return R.timer_start + ((R.timer_count + 1) * TIMER_SPAN + R.timer_divisor - 1) / R.timer_divisor; }

/* The timer's output: its rise interrupts the Z80 while the sound control lets it; the line stays up until the control drops it. */
static void timer_output(uint8_t state)
{
    if ((R.sound_ctrl & 0x10) && !R.nmi_clk && state && !R.nmi_held) { R.nmi_held = 1; rr_bz0_ops.pulse_nmi(); }
    R.nmi_clk = state;
}

static void sound_event(uint64_t at)
{
    (void)at;
    R.timer_count++;
    M.nmi_at = timer_next();
    if (M.pcm539.regs[0x22f] & 0x20) timer_output(R.timer_state ^= 1);
}

/* The registers of the first 054539 that move its timer, after the chip took the value. */
static void timer_write(unsigned offset, uint8_t value, uint64_t now)
{
    if (offset == 0x227) {
        R.timer_divisor = (uint16_t)(38 + value);
        R.timer_start = now;
        R.timer_count = 0;
        M.nmi_at = timer_next();
        timer_output(R.timer_state = 0);
    } else if (offset == 0x22f && !(value & 0x20)) timer_output(R.timer_state = 0);
}

static void sound_ctrl_write(uint8_t value)
{
    M.sound_bank = value & 7;
    if (!(value & 0x10)) R.nmi_held = 0;
    R.sound_ctrl = value;
}

/* One sample of each 054539 at 48,000 a second, the music at 0.6. */
static void sample(int32_t pcm[2])
{
    int32_t effects[2], music[2];
    k054539_sample(&M.pcm539, effects);
    k054539_sample(&R.music, music);
    for (int side = 0; side < 2; side++) pcm[side] = effects[side] + (int32_t)((int64_t)music[side] * MUSIC_GAIN >> 16);
}

static uint8_t z80_read(uint16_t address, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) { konami_sound_until(now); return k054539_read(&M.pcm539, address - 0xe000u); }
    if ((uint16_t)(address - 0xe400) < 0x230) { konami_sound_until(now); return k054539_read(&R.music, address - 0xe400u); }
    if ((uint16_t)(address - 0xe230) < Z80_EXTRA) return R.z80_ram[0][address - 0xe230];
    if ((uint16_t)(address - 0xe630) < Z80_EXTRA) return R.z80_ram[1][address - 0xe630];
    if (address == 0xf002 || address == 0xf003) return M.latch[address & 1];
    return 0;
}

static void z80_write(uint16_t address, uint8_t value, uint64_t now)
{
    if ((uint16_t)(address - 0xe000) < 0x230) {
        konami_sound_until(now);
        k054539_write(&M.pcm539, address - 0xe000u, value);
        timer_write(address - 0xe000u, value, now);
    } else if ((uint16_t)(address - 0xe400) < 0x230) { konami_sound_until(now); k054539_write(&R.music, address - 0xe400u, value); }
    else if ((uint16_t)(address - 0xe230) < Z80_EXTRA) R.z80_ram[0][address - 0xe230] = value;
    else if ((uint16_t)(address - 0xe630) < Z80_EXTRA) R.z80_ram[1][address - 0xe630] = value;
    else if (address == 0xf000) M.latch[2] = value;
    else if (address == 0xf800) sound_ctrl_write(value);
}

/* ------------------------------------------------------------------ the 68000's side */

static void update_irq(void) { rr_sched_set_level(&M.sched, 0, M.irq5 ? 5u : 0u); }

static uint16_t system_read(unsigned reg, uint16_t mask)
{
    switch (reg) {
    case 0: return (uint16_t)((M.port[KONAMI_P1] & 0xff) | (M.port[KONAMI_P3] & 0xff) << 8);
    case 1: return (uint16_t)((M.port[KONAMI_P2] & 0xff) | (M.port[KONAMI_P4] & 0xff) << 8);
    case 2: return (uint16_t)((M.port[KONAMI_SYSTEM] & 0xfdff) | (single_screen() ? 1u : ~R.fields & 1u) << 9);       /* bit 9: the field shown */
    case 3: return (uint16_t)((R.sysreg[3] & 0xff00) | (mask & 0x00ff ? (M.port[KONAMI_DSW] & 0xfc) | er5911_read(&M.eeprom, konami_now()) : 0));
    default: return R.sysreg[reg];
    }
}

/* MAME's handlers see the byte not written as 0. */
static void system_write(unsigned reg, uint16_t value, uint16_t mask)
{
    combine(&R.sysreg[reg], value, mask);
    const uint16_t data = value & mask;
    if (reg == 4) {
        if (mask & 0x00ff) er5911_write(&M.eeprom, data & 7u, konami_now());      /* bits 3 and 4: the coin counters */
        if (mask & 0xff00) {
            M.irq5_enabled = data >> 10 & 1;
            if (!M.irq5_enabled) { M.irq5 = 0; update_irq(); }
        }
    } else if (reg == 6) {
        const uint8_t muted = !(data & 8);
        if (muted != M.muted) { konami_catch_up_sound(); konami_sound_until(konami_sound_time(konami_now())); M.muted = muted; }
        R.roz_base = (uint8_t)((data & 0xf0) >> 4);
    }
}

static uint16_t bus_read(uint32_t address, uint16_t mask)
{
    const unsigned bank = video_bank();
    if (address >= 0x300000 && address < 0x300800) return konami_big(M.palette + bank * 0x800 + (address & 0x7fe));
    if (address >= 0x400000 && address < 0x440000) {           /* the 053936's tiles, in a window of 256 KiB the program chooses */
        const size_t at = ((address - 0x400000) >> 1) + R.roz_base * 0x20000u;
        return mask & 0x00ff && at < M.rom.roz_size ? M.rom.roz[at] : 0;
    }
    if (address >= 0x480000 && address < 0x480020) return system_read(address >> 1 & 15, mask);
    if (address >= 0x4c0000 && address < 0x4c0020) return mask & 0x00ff ? R.ccu[address >> 1 & 15] : 0;
    if (address >= 0x580000 && address < 0x580020) {           /* the 054321 on the high byte; register 8: never busy */
        if (mask & 0xff00 && (address & 0x1e) == 0x14) { konami_catch_up_sound(); return (uint16_t)(M.latch[2] << 8); }
        return 0;
    }
    if (address >= 0x5c0000 && address < 0x5c0010) return k055673_rom_word(&M.sprites247, address >> 1 & 7);
    if (address >= 0x600000 && address < 0x602000) return R.objects[object_bank()][address >> 1 & 0xfff];
    if (address >= 0x6c0000 && address < 0x6d0000) return R.roz[bank][address >> 1 & 0x7fff];
    if (address >= 0x700000 && address < 0x700800) return R.line_ram[address >> 1 & 0x3ff];
    if (address >= 0x740000 && address < 0x742000) return R.text[bank][address >> 1 & 0xfff];
    return 0;
}

static void bus_write(uint32_t address, uint16_t value, uint16_t mask)
{
    const unsigned bank = video_bank();
    if (address >= 0x300000 && address < 0x300800) konami_store(M.palette + bank * 0x800 + (address & 0x7fe), value, mask);
    else if (address >= 0x480000 && address < 0x480020) system_write(address >> 1 & 15, value, mask);
    else if (address >= 0x4c0000 && address < 0x4c0020) { if (mask & 0x00ff) R.ccu[address >> 1 & 15] = (uint8_t)value; }
    else if (address == 0x540000) { if (mask & 0xff00) { konami_catch_up_sound(); rr_bz0_ops.pulse_irq(); } }
    else if (address >= 0x580000 && address < 0x580020) { if (mask & 0xff00) konami_k054321_write(address >> 1 & 15, (uint8_t)(value >> 8)); }
    else if (address >= 0x5c0010 && address < 0x5c0020) combine(&R.kx47[address >> 1 & 7], value, mask);
    else if (address >= 0x600000 && address < 0x602000) combine(&R.objects[object_bank()][address >> 1 & 0xfff], value, mask);
    else if (address >= 0x640000 && address < 0x640008) {
        if (mask & 0xff00) M.sprites247.regs[address & 6] = (uint8_t)(value >> 8);
        if (mask & 0x00ff) M.sprites247.regs[(address & 6) + 1] = (uint8_t)value;
    } else if (address >= 0x680000 && address < 0x680020) combine(&R.roz_ctrl[address >> 1 & 15], value, mask);
    else if (address >= 0x6c0000 && address < 0x6d0000) combine(&R.roz[bank][address >> 1 & 0x7fff], value, mask);
    else if (address >= 0x700000 && address < 0x700800) combine(&R.line_ram[address >> 1 & 0x3ff], value, mask);
    else if (address >= 0x740000 && address < 0x742000) combine(&R.text[bank][address >> 1 & 0xfff], value, mask);
    /* 7c0000: the watchdog, which never bites here */
}

/* ------------------------------------------------------------------ the picture, whole at the start of the vertical blank, as MAME draws it */

static uint16_t *picture_row(int y) { return M.indexed + (size_t)(y - SCREEN_TOP) * WIDTH; }

/* A pixel of the 053936's layer: 128 x 128 tiles of 16 x 16, four bits a pixel, pen 0 clear. */
static void roz_plot(unsigned bank, uint16_t *out, uint32_t x, uint32_t y)
{
    const uint16_t *entry = R.roz[bank] + 2 * ((y >> 4) * 128 + (x >> 4));
    unsigned tx = x & 15, ty = y & 15;
    if (entry[1] & 0x4000) tx ^= 15;
    if (entry[1] & 0x8000) ty ^= 15;
    const size_t at = (size_t)(entry[1] & 0x3fff) * 128 + ty * 8 + tx / 2;
    const unsigned pen = at < M.rom.roz_size ? (tx & 1 ? M.rom.roz[at] & 15u : M.rom.roz[at] >> 4) : 0;
    if (pen) *out = (uint16_t)((0x10 + (entry[0] & 15)) * 16 + pen);
}

/* One line of draw_roz without wrapping, in 16.16 steps (unsigned, as MAME's). `straight`: no rotation, MAME's quicker loop, which stops where the layer ends. */
static void roz_row(unsigned bank, int y, uint32_t cx, uint32_t cy, uint32_t dx, uint32_t dy, int straight)
{
    const uint32_t span = 2048u << 16;
    uint16_t *out = picture_row(y);
    int x = SCREEN_LEFT;
    const int end = SCREEN_LEFT + WIDTH - 1;
    if (straight) {
        while (cx >= span && x <= end) { cx += dx; x++; }
        if (x > end || cy >= span) return;
        for (; x <= end && cx < span; x++, cx += dx) roz_plot(bank, out + (x - SCREEN_LEFT), cx >> 16, cy >> 16);
        return;
    }
    for (; x <= end; x++, cx += dx, cy += dy) if (cx < span && cy < span) roz_plot(bank, out + (x - SCREEN_LEFT), cx >> 16, cy >> 16);
}

static uint32_t scaled(uint16_t value) { return (uint32_t)(256 * (int32_t)(int16_t)value); }

/* The 053936: a start and two steps for every line from its line RAM, or one start and four steps for the whole picture. Offsets (34, 9); the screen's
 * columns and rows are counted from MAME's origin, as its draw_roz does. */
static void roz_draw(unsigned bank, int top, int bottom)
{
    const uint16_t *c = R.roz_ctrl;
    if (c[7] & 0x0040) {
        for (int y = top; y <= bottom; y++) {
            const uint16_t *l = R.line_ram + 4 * ((y - ROZ_Y) & 0x1ff);
            uint32_t startx = scaled((uint16_t)(l[0] + c[0])), starty = scaled((uint16_t)(l[1] + c[1]));
            int32_t incxx = (int16_t)l[2], incxy = (int16_t)l[3];
            if (c[6] & 0x8000) incxx *= 256;
            if (c[6] & 0x0080) incxy *= 256;
            startx -= (uint32_t)(ROZ_X * incxx);
            starty -= (uint32_t)(ROZ_X * incxy);
            const uint32_t dx = (uint32_t)(incxx * 32), dy = (uint32_t)(incxy * 32);
            roz_row(bank, y, (startx << 5) + SCREEN_LEFT * dx, (starty << 5) + SCREEN_LEFT * dy, dx, dy, incxy == 0);
        }
        return;
    }
    uint32_t startx = scaled(c[0]), starty = scaled(c[1]);
    int32_t incyx = (int16_t)c[2], incyy = (int16_t)c[3], incxx = (int16_t)c[4], incxy = (int16_t)c[5];
    if (c[6] & 0x4000) { incyx *= 256; incyy *= 256; }
    if (c[6] & 0x0040) { incxx *= 256; incxy *= 256; }
    startx -= (uint32_t)(ROZ_Y * incyx); starty -= (uint32_t)(ROZ_Y * incyy);
    startx -= (uint32_t)(ROZ_X * incxx); starty -= (uint32_t)(ROZ_X * incxy);
    const uint32_t dx = (uint32_t)(incxx * 32), dy = (uint32_t)(incxy * 32), ex = (uint32_t)(incyx * 32), ey = (uint32_t)(incyy * 32);
    for (int y = top; y <= bottom; y++)
        roz_row(bank, y, (startx << 5) + SCREEN_LEFT * dx + (uint32_t)y * ex, (starty << 5) + SCREEN_LEFT * dy + (uint32_t)y * ey, dx, dy, incxy == 0 && incyx == 0);
}

/* The text layer: 64 x 32 tiles of 8 x 8, four bits a pixel, pen 0 clear, never scrolled. Its words are read a byte at a time, the low ones. */
static void text_draw(unsigned bank, int top, int bottom)
{
    for (int y = top; y <= bottom; y++) {
        uint16_t *out = picture_row(y);
        for (int x = SCREEN_LEFT; x < SCREEN_LEFT + WIDTH; x++) {
            const uint16_t *entry = R.text[bank] + 2 * ((y >> 3) * 64 + (x >> 3));
            const size_t at = (size_t)((entry[0] & 0x0f) << 8 | (entry[1] & 0xff)) * 32 + (size_t)(y & 7) * 4 + (size_t)(x & 7) / 2;
            const unsigned pen = at < M.rom.text_size ? (x & 1 ? M.rom.text[at] & 15u : M.rom.text[at] >> 4) : 0;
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
    M.sprites247.ascending = (R.kx47[6] & 0x10) != 0;
    if (sprites_under()) { k053247_draw(&M.sprites247, &target); roz_draw(bank, top, bottom); }
    else { roz_draw(bank, top, bottom); k053247_draw(&M.sprites247, &target); }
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
    if (at == TOP_LINE) R.fields++;
    if (at != VBLANK_LINE) return;
    draw_to(VBLANK_LINE - 1);
    const unsigned bank = single_screen() ? 1 : display_bank();
    memcpy(M.sprites247.ram, R.objects[bank], sizeof M.sprites247.ram);
    if (M.irq5_enabled) { M.irq5 = 1; update_irq(); }
}

/* ------------------------------------------------------------------ the board's parts of a state */

static void walk_state(walk *w)
{
    for (int n = 0; n < 16; n++) FIELD(R.sysreg[n], 2);
    for (int n = 0; n < 16; n++) FIELD(R.roz_ctrl[n], 2);
    for (int n = 0; n < 8; n++) FIELD(R.kx47[n], 2);
    block(w, R.ccu, sizeof R.ccu);
    FIELD(R.roz_base, 1); FIELD(R.timer_state, 1); FIELD(R.nmi_clk, 1); FIELD(R.nmi_held, 1); FIELD(R.sound_ctrl, 1);
    FIELD(R.timer_divisor, 2); FIELD(R.timer_start, 8); FIELD(R.timer_count, 8); FIELD(R.fields, 4);
    konami_walk_k054539(w, &R.music);
}
enum { STATE_BYTES = 32 + 32 + 16 + 16 + 5 + 2 + 8 + 8 + 4 + 0x230 + 24 + 8 * 16 + 9 };

static void walk_memories(walk *w)
{
    for (int n = 0; n < 0x400; n++) FIELD(R.line_ram[n], 2);
    for (int b = 0; b < 2; b++) for (int n = 0; n < 0x8000; n++) FIELD(R.roz[b][n], 2);
    for (int b = 0; b < 2; b++) for (int n = 0; n < 0x1000; n++) FIELD(R.text[b][n], 2);
    for (int b = 0; b < 2; b++) for (int n = 0; n < 0x1000; n++) FIELD(R.objects[b][n], 2);
    block(w, R.z80_ram[0], sizeof R.z80_ram);
    for (int n = 0; n < 0x4000; n++) FIELD(R.music.reverb[n], 2);
}
enum { MEMORY_BYTES = 0x800 + 2 * 0x10000 + 2 * 0x2000 + 2 * 0x2000 + 2 * Z80_EXTRA + 0x8000 };

static int plausible(void)
{
    if (R.roz_base > 15 || R.timer_state > 1 || R.nmi_clk > 1 || R.nmi_held > 1 || R.fields != M.frame) return 0;       /* a state is taken where a frame ends */
    if (R.timer_divisor ? R.timer_divisor < 38 || R.timer_divisor > 38 + 255 || M.nmi_at != timer_next() : M.nmi_at != KONAMI_NEVER) return 0;
    if (R.music.reverb_at > 0x1fff || R.music.pointer > 0x1ffff) return 0;
    for (int n = 0; n < 8; n++) if (R.music.voice[n].pfrac > 1 << 28 || R.music.voice[n].pfrac < -(1 << 28)) return 0;
    return 1;
}

const board_family konami4_family = {init, reset, bus_read, bus_write, z80_read, z80_write, sample, konami_k054321_master, line, draw_to, update_irq,
                                     sound_event, color, STATE_BYTES, MEMORY_BYTES, walk_state, walk_memories, plausible};
