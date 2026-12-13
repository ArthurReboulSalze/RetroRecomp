/* MSX hardware fixtures: the TMS9918A picture and flags, the AY-3-8910 sound, the key click. MIT, Retro-Recomp.
 * A development check (tools/msx_reference.py), never built into a game. Each fixture programs the chips through
 * their I/O ports on a fresh machine, runs whole lines, and compares with values worked out by hand from the
 * TMS9918A and AY-3-8910 data manuals (the expected number is written next to each check). Prints one line per check
 * and exits 1 if any fails. */
#include "msx_machine.h"
#include "media_request.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static MsxMachine m;
static int failures;

static void check(const char *name, long got, long want)
{
    printf("%s %s: %ld (expected %ld)\n", got == want ? "ok  " : "FAIL", name, got, want);
    failures += got != want;
}

static void check_range(const char *name, double got, double low, double high)
{
    int ok = got >= low && got <= high;
    printf("%s %s: %.3f (expected %.3f to %.3f)\n", ok ? "ok  " : "FAIL", name, got, low, high);
    failures += !ok;
}

static void reg(int r, uint8_t v) { msx_out(&m, 0x99, v); msx_out(&m, 0x99, (uint8_t)(0x80 | r)); }

static void poke(uint16_t address, const uint8_t *bytes, int n)
{
    msx_out(&m, 0x99, (uint8_t)(address & 0xFF));
    msx_out(&m, 0x99, (uint8_t)(0x40 | (address >> 8)));
    for (int i = 0; i < n; ++i) msx_out(&m, 0x98, bytes[i]);
}

static void poke1(uint16_t address, uint8_t value) { poke(address, &value, 1); }

static void frame(void) { msx_advance(&m, (uint64_t)MSX_CYCLES_PER_LINE * MSX_LINES_NTSC); }

static uint8_t px(int x, int y) { return m.vdp.frame[y][x]; }

/* Graphic 1, names 1800h, colours 2000h, patterns 0000h, sprite attributes 1B00h, sprite patterns 3800h, backdrop 4,
 * all names 0 (pattern 0 empty, colour byte 00h: the backdrop), the sprite list ended at entry 0. */
static void fresh(uint8_t r1)
{
    msx_init(&m, MSX_LINES_NTSC);
    reg(0, 0x00); reg(1, r1); reg(2, 0x06); reg(3, 0x80); reg(4, 0x00); reg(5, 0x36); reg(6, 0x07); reg(7, 0x04);
    poke1(0x1B00, 208);
}

static void sprite(int n, uint8_t y, uint8_t x, uint8_t pattern, uint8_t colour)
{
    uint8_t a[4] = { y, x, pattern, colour };
    poke((uint16_t)(0x1B00 + n * 4), a, 4);
}

static void video_checks(void)
{
    /* Graphic 1: name 1 at (0,0), its pattern row 0 = 80h, colours F0h for names 0-7. */
    fresh(0x40);
    poke1(0x1800, 1); poke1(0x0008, 0x80); poke1(0x2000, 0xF0);
    frame();
    check("graphic 1: foreground pixel (0,0)", px(0, 0), 15);
    check("graphic 1: background colour 0 shows the backdrop (1,0)", px(1, 0), 4);
    check("graphic 1: pattern row 1 empty (0,1)", px(0, 1), 4);
    check("graphic 1: border colour of line 0", m.vdp.border[0], 4);
    poke1(0x1800 + 32 + 1, 9); poke1(9 * 8, 0x80); poke1(0x2001, 0x70);   /* name 9: second colour byte, second row */
    frame();
    check("graphic 1: name 9 at column 1, row 1 takes colour byte 1 (8,8)", px(8, 8), 7);

    /* Graphic 2 with the table masks: R#3 = 9Fh and R#4 = 00h make the lower thirds reuse the first third's tables. */
    fresh(0x40);
    reg(0, 0x02); reg(3, 0x9F); reg(4, 0x00);
    poke1(0x1800 + 16 * 32, 5); poke1(5 * 8, 0xFF); poke1(0x2000 + 5 * 8, 0x20);
    frame();
    check("graphic 2 masked: third 2 draws from third 0's pattern and colour (0,128)", px(0, 128), 2);
    reg(3, 0xFF); reg(4, 0x03);
    poke1(0x1028, 0x80); poke1(0x3028, 0x30);   /* third 2, name 5: its own pattern 1028h and colour 3028h */
    frame();
    check("graphic 2 unmasked: third 2 reads its own pattern and colour (0,128)", px(0, 128), 3);
    /* TMS99xx: R#3's low five bits also mask pattern address bits 6-10. R#3 = 80h, R#4 = 03h, name 45h in third 2:
     * pattern 1228h masked to 1028h, colour 2000h | (1228h & 3Fh) = 2028h. */
    reg(3, 0x80);
    poke1(0x1800 + 16 * 32, 0x45); poke1(0x1028, 0xFF); poke1(0x1228, 0x00); poke1(0x2028, 0x50);
    frame();
    check("graphic 2: R#3's low bits mask the pattern address too (0,128)", px(0, 128), 5);

    /* Text 1: names 0000h, patterns 0800h, colours from R#7 = F4h; 40 columns of 6 pixels from x = 8. */
    fresh(0x50);
    reg(2, 0x00); reg(4, 0x01); reg(7, 0xF4);
    poke1(0x0000, 2); poke1(0x0027, 2); poke1(0x0800 + 2 * 8, 0x84);
    frame();
    check("text 1: left border (5,0)", px(5, 0), 4);
    check("text 1: first pixel of column 0 at x = 6 (6,0)", px(6, 0), 15);
    check("text 1: bit 2 of the pattern is the sixth pixel (11,0)", px(11, 0), 15);
    check("text 1: the next column starts at x = 12 (12,0)", px(12, 0), 4);
    check("text 1: column 39 starts at x = 240 (240,0)", px(240, 0), 15);
    check("text 1: column 39's sixth pixel (245,0)", px(245, 0), 15);
    reg(7, 0xF6);
    frame();
    check("text 1: right border from x = 246, backdrop 6 (246,0)", px(246, 0), 6);

    /* Multicolor: name 3 at (0,0); pattern byte 3*8 + 0 = 9Ah gives colours 9 and 10 for lines 0-3. */
    fresh(0x48);
    poke1(0x1800, 3); poke1(0x1800 + 32, 3); poke1(24, 0x9A); poke1(26, 0xC0);
    frame();
    check("multicolor: left block (0,0)", px(0, 0), 9);
    check("multicolor: right block (4,0)", px(4, 0), 10);
    check("multicolor: next block row reads byte 25, empty (0,4)", px(0, 4), 4);
    check("multicolor: name row 1 reads byte 3 x 8 + 2 (0,8)", px(0, 8), 12);

    /* Sprites, 8 x 8: pattern 0 row 0 = 80h (one pixel), pattern 1 row 0 = FFh. Y = 9 shows from line 10. */
    fresh(0x40);
    poke1(0x3800, 0x80); poke1(0x3808, 0xFF);
    sprite(0, 9, 20, 0, 6); poke1(0x1B04, 208);
    frame();
    check("sprite: drawn one line below its Y (20,10)", px(20, 10), 6);
    check("sprite: nothing on line Y (20,9)", px(20, 9), 4);
    check("sprite: one pixel wide (21,10)", px(21, 10), 4);
    sprite(0, 9, 40, 0, 0x86);
    frame();
    check("sprite: early clock moves it 32 pixels left (8,10)", px(8, 10), 6);
    sprite(0, 255, 20, 0, 6);
    frame();
    check("sprite: Y = 255 shows on line 0 (20,0)", px(20, 0), 6);

    fresh(0x41);                               /* magnified */
    poke1(0x3800, 0x80);
    sprite(0, 9, 20, 0, 6); poke1(0x1B04, 208);
    frame();
    check("magnified: pixel doubled across (21,10)", px(21, 10), 6);
    check("magnified: pixel doubled down (20,11)", px(20, 11), 6);
    check("magnified: pattern row 1 starts at line 12 (20,12)", px(20, 12), 4);

    fresh(0x42);                               /* 16 x 16: pattern 5 masked to 4, right half row 0 = 01h */
    poke1(0x3800 + 4 * 8 + 16, 0x01);
    sprite(0, 9, 20, 5, 6); poke1(0x1B04, 208);
    frame();
    check("16 x 16: right half's last pixel (35,10)", px(35, 10), 6);

    /* Five sprites on one line: four drawn, the fifth-sprite flag with number 4. */
    fresh(0x40);
    poke1(0x3800, 0x80);
    for (int i = 0; i < 5; ++i) sprite(i, 9, (uint8_t)(i * 10), 0, 6);
    poke1(0x1B00 + 5 * 4, 208);
    frame();
    check("four per line: the fourth is drawn (30,10)", px(30, 10), 6);
    check("four per line: the fifth is not (40,10)", px(40, 10), 4);
    check("fifth-sprite flag and number, frame flag set (status)", msx_in(&m, 0x99), 0xC4);
    check("status read clears F, 5S and C, keeps the number", msx_in(&m, 0x99), 0x04);

    fresh(0x40);                               /* three sprites, list ended at 3: the number of the last processed */
    poke1(0x3800, 0x80);
    for (int i = 0; i < 3; ++i) sprite(i, 9, (uint8_t)(i * 10), 0, 6);
    poke1(0x1B0C, 208);
    frame();
    check("no fifth sprite: low bits hold the entry that ended the list (status)", msx_in(&m, 0x99), 0x83);

    /* Collision: colour 0 sprites collide; a colour 0 sprite in front leaves the one behind visible. */
    fresh(0x40);
    poke1(0x3800, 0x80); poke1(0x3808, 0xFF);
    sprite(0, 9, 50, 0, 0); sprite(1, 9, 50, 0, 7); poke1(0x1B08, 208);
    frame();
    check("collision: colour 0 in front, the sprite behind shows (50,10)", px(50, 10), 7);
    check("collision: flag set by a colour 0 sprite (status & 20h)", msx_in(&m, 0x99) & 0x20, 0x20);
    sprite(0, 9, 0, 1, 0x86); sprite(1, 9, 4, 1, 0x87);   /* both at x = -32 and -28: they meet only off screen */
    frame();
    check("collision: none outside the 256 visible columns (status & 20h)", msx_in(&m, 0x99) & 0x20, 0);
    sprite(0, 100, 50, 0, 6); sprite(1, 9, 60, 0, 7);
    frame();
    check("Y = 208 control: sprite 1 drawn while sprite 0 is elsewhere (60,10)", px(60, 10), 7);
    sprite(0, 208, 50, 0, 6);                  /* Y = 208 ends the list: sprite 1 is not drawn either */
    frame();
    check("Y = 208 ends the list (60,10)", px(60, 10), 4);

    fresh(0x41);                               /* magnified pixels collide: x = 20-21 and 21-22 meet at 21 */
    poke1(0x3800, 0x80);
    sprite(0, 9, 20, 0, 6); sprite(1, 9, 21, 0, 7); poke1(0x1B08, 208);
    frame();
    check("magnified collision (status & 20h)", msx_in(&m, 0x99) & 0x20, 0x20);

    fresh(0x40);                               /* the fifth-sprite flag is refused while the frame flag is set */
    poke1(0x3800, 0x80);
    frame();                                   /* frame flag set at line 192, not read */
    for (int i = 0; i < 5; ++i) sprite(i, 9, (uint8_t)(i * 10), 0, 6);
    poke1(0x1B00 + 5 * 4, 208);
    frame();
    check("fifth sprite while F is set: no 5S, low bits = the entry that ended the list (status)", msx_in(&m, 0x99), 0x85);

    fresh(0x40);                               /* sprites on line 192 are evaluated for the flags, not drawn */
    poke1(0x3800, 0x80);
    for (int i = 0; i < 5; ++i) sprite(i, 191, (uint8_t)(i * 10), 0, 6);
    poke1(0x1B00 + 5 * 4, 208);
    frame();
    check("five sprites on line 192 raise 5S before F (status)", msx_in(&m, 0x99), 0xC4);

    fresh(0x00);                               /* display off: border colour, no sprite processing */
    poke1(0x3800, 0x80); poke1(0x1800, 1); poke1(0x0008, 0xFF); poke1(0x2000, 0xF0);
    sprite(0, 9, 50, 0, 6); sprite(1, 9, 50, 0, 7); poke1(0x1B08, 208);
    frame();
    check("display off: background not drawn (0,0)", px(0, 0), 4);
    check("display off: no collision (status & 20h)", msx_in(&m, 0x99) & 0x20, 0);
}

/* Sound: run `seconds` and collect the samples. */
static int16_t samples[MSX_AUDIO_RATE * 2];

static unsigned listen(double seconds)
{
    unsigned total = 0, want = (unsigned)(seconds * MSX_AUDIO_RATE);
    uint64_t step = MSX_CPU_CLOCK / 200;
    while (total < want && total < sizeof samples / sizeof *samples) {
        msx_advance(&m, step);
        total += msx_audio_take(&m, samples + total, (unsigned)(sizeof samples / sizeof *samples) - total);
    }
    return total < want ? total : want;
}

static void psg(int r, uint8_t v) { msx_out(&m, 0xA0, (uint8_t)r); msx_out(&m, 0xA1, v); }

static double rising_crossings(unsigned n, double *low, double *high)
{
    double mean = 0, lo = 1e9, hi = -1e9;
    for (unsigned i = 0; i < n; ++i) { mean += samples[i]; lo = fmin(lo, samples[i]); hi = fmax(hi, samples[i]); }
    mean /= n;
    unsigned crossings = 0;
    for (unsigned i = 1; i < n; ++i) crossings += samples[i - 1] < mean && samples[i] >= mean;
    if (low) *low = lo;
    if (high) *high = hi;
    return crossings;
}

static void sound_checks(void)
{
    double lo, hi;
    /* Tone A, period 254: 1,789,772.5 / (16 x 254) = 440.39 Hz. */
    msx_init(&m, MSX_LINES_NTSC);
    psg(0, 254); psg(1, 0); psg(7, 0xBE); psg(8, 15);
    {                                          /* exactly one second of CPU cycles, in chunks the buffer holds */
        unsigned total = 0;
        for (uint64_t done = 0; done < MSX_CPU_CLOCK;) {
            uint64_t step = MSX_CPU_CLOCK - done < 17897 ? MSX_CPU_CLOCK - done : 17897;
            msx_advance(&m, step);
            done += step;
            total += msx_audio_take(&m, samples, MSX_AUDIO_BUFFER);
        }
        /* the last 16-cycle tick ends at 3,579,536: 3,579,536 / (3,579,545 / 44,100) = 44,099.9 samples */
        check_range("audio: one second of cycles gives 44,099-44,100 samples", total, 44099, 44100);
        check("audio: no sample dropped", (long)m.synth.dropped, 0);
    }
    unsigned n = listen(1.0);
    check_range("tone A, period 254: rising crossings in one second (440.39 Hz)", rising_crossings(n, &lo, &hi), 439, 441);
    double loud = hi - lo;
    psg(8, 7);
    listen(0.1);
    n = listen(0.5);
    rising_crossings(n, &lo, &hi);
    check_range("volume 7 against 15: amplitude ratio (0.1074 from the level table)", (hi - lo) / loud, 0.102, 0.113);

    /* Envelope shape 8 (repeated fall), period 70: one ramp lasts 256 x 70 / 1,789,772.5 s, 99.88 per second. All
     * tones and noises off, so the channel follows the envelope alone. */
    msx_init(&m, MSX_LINES_NTSC);
    psg(7, 0xBF); psg(8, 0x10); psg(11, 70); psg(12, 0); psg(13, 0x08);
    n = listen(1.0);
    unsigned jumps = 0;                         /* a restart may fall across two samples: compare two apart */
    for (unsigned i = 2; i < n; ++i)
        if (samples[i] - samples[i - 2] > 2000) { ++jumps; i += 2; }
    check_range("envelope shape 8, period 70: ramps restarting in one second (99.88)", jumps, 98, 101);
    psg(13, 0x0D);                              /* shape 13: rise once, then hold at the top */
    listen(0.05);
    n = listen(0.2);
    rising_crossings(n, &lo, &hi);
    check("envelope shape 13: holds at level 15 (32,767 / 3 x 21,000 / 57,876 x 4/5)", (long)lo, 3169);
    check("envelope shape 13: no change after the ramp", (long)(hi - lo), 0);
    psg(13, 0x00);                              /* a write restarts: shape 0 falls once and holds at 0 */
    listen(0.05);
    n = listen(0.2);
    rising_crossings(n, &lo, &hi);
    check("R#13 write restarts the envelope: shape 0 ends at level 0", (long)hi, 0);
    psg(13, 0x0A);                              /* shape 10: fall, rise, fall... no jump, the whole range */
    listen(0.05);
    n = listen(0.5);
    rising_crossings(n, &lo, &hi);
    jumps = 0;
    for (unsigned i = 2; i < n; ++i) jumps += abs(samples[i] - samples[i - 2]) > 2000;
    check("envelope shape 10: a triangle, no jump", jumps, 0);
    check("envelope shape 10: spans levels 0 to 15", (long)(hi - lo), 3169);

    /* Noise on channel A, period 31: the register shifts 1,789,772.5 / (16 x 31) = 3,608 times a second; a new bit
     * differs from the last on half the shifts and rises on a quarter: about 902 rising edges a second. */
    msx_init(&m, MSX_LINES_NTSC);
    psg(6, 31); psg(7, 0xB7); psg(8, 15);
    n = listen(1.0);
    check_range("noise, period 31: rising edges in one second (about 902)", rising_crossings(n, NULL, NULL), 820, 985);

    /* Key click: PPI port C bit 7 raises the output by the click's share of the mix. */
    msx_init(&m, MSX_LINES_NTSC);
    listen(0.05);
    msx_out(&m, 0xAB, 0x0F);                    /* bit set/reset: set bit 7 */
    listen(0.01);                               /* the sample that holds the edge is a mix */
    n = listen(0.1);
    rising_crossings(n, &lo, &hi);
    check("key click: output level with bit 7 set (32,767 x 15,876 / 57,876 x 4/5)", (long)lo, 32767L * 15876 / 57876 * 4 / 5);
}

/* Cartridges: a synthetic image whose every 8 KB block ends with the byte C0h + block number; the cartridge in slot 1,
 * selected in all four pages (A8h = 55h). */
static uint8_t image[0x80000];

static void cartridge(MsxMapper mapper, uint32_t size, uint16_t base, int mirrored)
{
    memset(image, 0xFF, sizeof image);
    for (uint32_t b = 0; b < size / 0x2000; ++b)
        image[b * 0x2000 + 0x1FFF] = (uint8_t)(0xC0 + b);
    msx_init(&m, MSX_LINES_NTSC);
    MsxDevice d = { MSX_DEV_ROM, image, size, base, NULL };
    d.mapper = mapper;
    d.mirrored = (uint8_t)mirrored;
    msx_set_device(&m, 1, 0, d);
    msx_out(&m, 0xA8, 0x55);
}

static long marker(uint16_t region_base) { return msx_read(&m, (uint16_t)(region_base + 0x1FFF)); }

static void cartridge_checks(void)
{
    cartridge(MSX_MAPPER_PLAIN, 0x4000, 0x4000, 1);           /* 16 KB at 4000h, mirrored over the slot */
    check("plain 16 KB mirrored: 4000h is block 0", marker(0x4000), 0xC0);
    check("plain 16 KB mirrored: 0000h repeats block 0", marker(0x0000), 0xC0);
    check("plain 16 KB mirrored: A000h repeats block 1", marker(0xA000), 0xC1);
    cartridge(MSX_MAPPER_PLAIN, 0x4000, 0x4000, 0);
    check("plain 16 KB not mirrored: 8000h is empty (FFh)", marker(0x8000), 0xFF);
    cartridge(MSX_MAPPER_PLAIN, 0xC000, 0x0000, 1);           /* 48 KB from 0000h */
    check("plain 48 KB at 0000h: A000h is block 5", marker(0xA000), 0xC5);

    cartridge(MSX_MAPPER_KONAMI, 0x20000, 0, 0);              /* 128 KB: 16 blocks */
    check("Konami reset: 4000h-BFFFh are blocks 0-3 (A000h)", marker(0xA000), 0xC3);
    msx_write(&m, 0x6123, 5); msx_write(&m, 0x8000, 9); msx_write(&m, 0xBFFF, 15);
    check("Konami: any write in 6000h-7FFFh selects 6000h", marker(0x6000), 0xC5);
    check("Konami: 8000h", marker(0x8000), 0xC9);
    check("Konami: A000h, written at BFFFh", marker(0xA000), 0xCF);
    check("Konami: 6000h mirrored at 2000h", marker(0x2000), 0xC5);
    check("Konami: A000h mirrored at E000h", marker(0xE000), 0xCF);
    msx_write(&m, 0x5000, 7);
    check("Konami: 4000h-5FFFh stays block 0", marker(0x4000), 0xC0);
    msx_write(&m, 0x6000, 20);
    check("Konami: block 20 of 16 (mask 31) reads FFh", marker(0x6000), 0xFF);
    msx_write(&m, 0x6000, 36);
    check("Konami: block 36 wraps to 4 (mask 31 applied, then 4 < 16)", marker(0x6000), 0xC4);

    cartridge(MSX_MAPPER_KONAMI_SCC, 0x20000, 0, 0);
    msx_write(&m, 0x5000, 1); msx_write(&m, 0x7000, 5); msx_write(&m, 0x9000, 9); msx_write(&m, 0xB000, 15);
    check("Konami SCC: 5000h selects 4000h", marker(0x4000), 0xC1);
    check("Konami SCC: 7000h selects 6000h", marker(0x6000), 0xC5);
    check("Konami SCC: B000h selects A000h", marker(0xA000), 0xCF);
    check("Konami SCC: 4000h mirrored at C000h", marker(0xC000), 0xC1);
    check("Konami SCC: 8000h mirrored at 0000h", marker(0x0000), 0xC9);
    msx_write(&m, 0x6000, 3);
    check("Konami SCC: 6000h is no register", marker(0x6000), 0xC5);
    image[9 * 0x2000 + 0x1800] = 0x77;
    msx_write(&m, 0x9800, 0x12);
    check("Konami SCC: SCC off, 9800h reads the ROM (block 9)", msx_read(&m, 0x9800), 0x77);
    msx_write(&m, 0x9000, 0x3F);
    check("Konami SCC: 3Fh at 9000h also selects block 63 & 15 = 15 for 8000h", m.slot[1][0].block[4], 15);
    image[15 * 0x2000] = 0x5A;
    check("Konami SCC: 8000h-97FFh still read the ROM block", msx_read(&m, 0x8000), 0x5A);
    msx_write(&m, 0x9800, 0x12); msx_write(&m, 0x987F, 0x34);
    check("SCC: wave byte reads back", msx_read(&m, 0x9800), 0x12);
    check("SCC: 60h-7Fh is channel 4's (and 5's) wave", msx_read(&m, 0x987F), 0x34);
    check("SCC: the frequency block reads FFh", msx_read(&m, 0x9880), 0xFF);
    image[15 * 0x2000 + 0x1800] = 0x66;
    msx_write(&m, 0x9000, 0x3F);
    check("SCC still on after 3Fh again: 9800h is the SCC", msx_read(&m, 0x9800), 0x12);
    msx_write(&m, 0x9000, 0x05);
    check("SCC off: 9800h reads the ROM again, now block 5", msx_read(&m, 0x9800), image[5 * 0x2000 + 0x1800]);
    check("SCC off: 9FFFh is block 5's marker", marker(0x8000), 0xC5);

    cartridge(MSX_MAPPER_ASCII8, 0x20000, 0, 0);
    check("ASCII 8: reset maps block 0 everywhere (A000h)", marker(0xA000), 0xC0);
    check("ASCII 8: page 0 empty", marker(0x0000), 0xFF);
    msx_write(&m, 0x6000, 1); msx_write(&m, 0x6FFF, 5); msx_write(&m, 0x7000, 9); msx_write(&m, 0x7800, 15);
    check("ASCII 8: 6000h selects 4000h", marker(0x4000), 0xC1);
    check("ASCII 8: 6800h-6FFFh selects 6000h", marker(0x6000), 0xC5);
    check("ASCII 8: 7000h selects 8000h", marker(0x8000), 0xC9);
    check("ASCII 8: 7800h selects A000h", marker(0xA000), 0xCF);
    check("ASCII 8: page 3 empty", marker(0xE000), 0xFF);
    msx_write(&m, 0x7000, 17);
    check("ASCII 8: block 17 of 16 wraps to 1", marker(0x8000), 0xC1);
    msx_write(&m, 0x7FFF, 3);
    check("ASCII 8: 7FFFh is the A000h register too", marker(0xA000), 0xC3);
    msx_out(&m, 0xA8, 0x51);                      /* page 1 to slot 0: the write does not reach the cartridge */
    msx_write(&m, 0x6000, 7);
    msx_out(&m, 0xA8, 0x55);
    check("ASCII 8: a register write reaches the mapper only through its slot", marker(0x4000), 0xC1);

    cartridge(MSX_MAPPER_ASCII16, 0x22000, 0, 0);             /* 136 KB: bank 8 is block 16 and the padding */
    msx_write(&m, 0x7000, 8);
    check("ASCII 16, 136 KB: bank 8's first half is block 16 (8000h)", marker(0x8000), 0xD0);
    check("ASCII 16, 136 KB: its second half is padding, FFh (A000h)", marker(0xA000), 0xFF);

    cartridge(MSX_MAPPER_PLAIN, 0xC000, 0x4000, 0);           /* 48 KB at 4000h, not mirrored */
    check("plain 48 KB at 4000h: E000h is block 5", marker(0xE000), 0xC5);
    check("plain 48 KB at 4000h: 2000h is empty", marker(0x2000), 0xFF);

    cartridge(MSX_MAPPER_ASCII16, 0x20000, 0, 0);
    msx_write(&m, 0x6000, 2); msx_write(&m, 0x77FF, 3);
    check("ASCII 16: 6000h selects page 1, bank 2 = blocks 4-5 (6000h)", marker(0x6000), 0xC5);
    check("ASCII 16: 77FFh selects page 2, bank 3 = blocks 6-7 (8000h)", marker(0x8000), 0xC6);
    msx_write(&m, 0x6800, 7);
    check("ASCII 16: 6800h is no register", marker(0x4000), 0xC4);
    check("ASCII 16: page 0 empty", marker(0x0000), 0xFF);

    cartridge(MSX_MAPPER_RTYPE, 0x60000, 0, 0);              /* 384 KB: 24 banks of 16 KB, 48 blocks */
    check("R-Type reset: 4000h is bank 0Fh = block 30", marker(0x4000), 0xDE);
    check("R-Type reset: 6000h is block 31", marker(0x6000), 0xDF);
    check("R-Type reset: 8000h is bank 0", marker(0x8000), 0xC0);
    msx_write(&m, 0x7000, 0x05);
    check("R-Type: 7000h selects page 2, bank 5 = block 10 (8000h)", marker(0x8000), 0xCA);
    check("R-Type: and block 11 (A000h)", marker(0xA000), 0xCB);
    msx_write(&m, 0x7FFF, 0x13);
    check("R-Type: 7FFFh, bit 4 set: bank 13h = block 38", marker(0x8000), 0xE6);
    msx_write(&m, 0x7ABC, 0x1F);
    check("R-Type: bit 4 set keeps bits 0-2: 1Fh is bank 17h = block 46", marker(0x8000), 0xEE);
    msx_write(&m, 0x7000, 0x2F);
    check("R-Type: bit 4 clear keeps bits 0-3: 2Fh is bank 0Fh = block 30", marker(0x8000), 0xDE);
    msx_write(&m, 0x6000, 0x03); msx_write(&m, 0x5000, 0x03);
    check("R-Type: 6000h and 5000h are no register", marker(0x8000), 0xDE);
    check("R-Type: page 1 stays bank 0Fh", marker(0x4000), 0xDE);
    check("R-Type: page 0 empty", marker(0x0000), 0xFF);
    check("R-Type: page 3 empty", marker(0xC000), 0xFF);
}

static void scc_checks(void)
{
    /* Through the registers of a Konami SCC cartridge; channel 1's wave starts 100, -100, 100. */
    cartridge(MSX_MAPPER_KONAMI_SCC, 0x20000, 0, 0);
    msx_write(&m, 0x9000, 0x3F);
    MsxScc *s = &m.slot[1][0].scc;
    msx_write(&m, 0x9800, 100); msx_write(&m, 0x9801, 0x9C); msx_write(&m, 0x9802, 100);
    msx_write(&m, 0x9880, 8); msx_write(&m, 0x9881, 0); msx_write(&m, 0x988F, 0x01);
    check("SCC: a period write latches sample 0 at volume 15 (100 x 15 >> 4)", msx_scc_step(s, 0), 93);
    check("SCC: period 8 does not move", msx_scc_step(s, 1000), 93);
    msx_write(&m, 0x9880, 9);
    check("SCC: period 9, 9 cycles: no step yet", msx_scc_step(s, 9), 93);
    check("SCC: the 10th cycle steps (sample 1: -100 x 15 >> 4 = -94, floor)", msx_scc_step(s, 1), -94);
    msx_write(&m, 0x988A, 8);
    check("SCC: a new volume waits for the next step", msx_scc_step(s, 0), -94);
    check("SCC: and is taken at it (sample 2 at volume 8: 100 x 8 >> 4)", msx_scc_step(s, 10), 50);
    msx_write(&m, 0x988A, 4); msx_write(&m, 0x9881, 0);
    check("SCC: a period write takes the pending volume (100 x 4 >> 4)", msx_scc_step(s, 0), 25);
    msx_write(&m, 0x9802, 0);
    check("SCC: a wave write at the playing sample waits for the next step", msx_scc_step(s, 0), 25);
    msx_write(&m, 0x9860, 64); msx_write(&m, 0x9886, 0); msx_write(&m, 0x9888, 0); msx_write(&m, 0x988F, 0x18);
    check("SCC: channels 4 and 5 share one wave (2 x 64 x 15 >> 4)", msx_scc_step(s, 0), 120);
}


/* Konami's Sound Cartridge: the figures are the cartridge description's (BiFi, as the MSX Resource Center keeps it) and what SD Snatcher's
 * detection does with it; the expected number is written next to each check. The memory is read only until a RAM mode lets it be written,
 * so `poke` goes through mode 10h. */
static uint8_t scci_ram[0x10000];

static void sound_cartridge(int layout)
{
    msx_init(&m, MSX_LINES_NTSC);
    msx_set_sound_cartridge(&m, 1, 0, scci_ram, layout);
    msx_out(&m, 0xA8, 0x55);
}

static long rd(uint16_t address) { return msx_read(&m, address); }

static void poke_ram(uint16_t address, uint8_t value)
{
    uint8_t mode = m.slot[1][0].scci_mode;
    msx_write(&m, 0xBFFE, 0x10);
    msx_write(&m, address, value);
    msx_write(&m, 0xBFFE, mode);
}

static void sound_cartridge_checks(void)
{
    /* The Snatcher layout: RAM at bank values 0-7. After a reset the banks show areas 0-3 of it. */
    sound_cartridge(MSX_SCCI_LOW);
    check("cartridge: Snatcher layout, powered-on RAM reads 00h", rd(0x4000), 0x00);
    poke_ram(0x4000, 0x11); poke_ram(0x6000, 0x22); poke_ram(0x8000, 0x33); poke_ram(0xA000, 0x44);
    check("cartridge: bank 1 shows area 0", rd(0x4000), 0x11);
    check("cartridge: bank 2 shows area 1", rd(0x6000), 0x22);
    check("cartridge: bank 3 shows area 2", rd(0x8000), 0x33);
    check("cartridge: bank 4 shows area 3", rd(0xA000), 0x44);
    check("cartridge: nothing at 0000h", rd(0x0000), 0xFF);
    check("cartridge: nothing at C000h", rd(0xC000), 0xFF);
    msx_write(&m, 0x4000, 0x99);
    check("cartridge: in bank-select mode the memory is read only (a write changes nothing)", rd(0x4000), 0x11);
    msx_write(&m, 0x5000, 1);
    check("cartridge: bank 1 value 1 shows area 1", rd(0x4000), 0x22);
    msx_write(&m, 0x5000, 8);
    check("cartridge: Snatcher layout, value 8 shows nothing (FFh)", rd(0x4000), 0xFF);
    msx_write(&m, 0x5000, 0x10);
    check("cartridge: bits 7-4 of a bank value are ignored (10h is area 0)", rd(0x4000), 0x11);
    msx_write(&m, 0x7000, 0);
    check("cartridge: bank 2 register is at 7000h (area 0)", rd(0x6000), 0x11);
    msx_write(&m, 0x7000, 1);
    msx_write(&m, 0x9000, 0x0F);
    check("cartridge: bank 3 register is at 9000h (area 15 shows nothing)", rd(0x8000), 0xFF);
    msx_write(&m, 0xB000, 3);
    check("cartridge: bank 4 register is at B000h", rd(0xA000), 0x44);
    msx_write(&m, 0xB7FF, 0);
    check("cartridge: a write anywhere in B000h-B7FFh selects bank 4", rd(0xA000), 0x11);

    /* The SD Snatcher layout: RAM at 8-15, banks show nothing after a reset. */
    sound_cartridge(MSX_SCCI_HIGH);
    check("cartridge: SD Snatcher layout, banks 0-3 show nothing", rd(0x4000), 0xFF);
    msx_write(&m, 0x5000, 8);
    poke_ram(0x4000, 0x33);
    check("cartridge: SD Snatcher layout, value 8 shows RAM area 0", rd(0x4000), 0x33);
    msx_write(&m, 0x5000, 0);
    check("cartridge: SD Snatcher layout, value 0 shows nothing", rd(0x4000), 0xFF);
    msx_write(&m, 0x5000, 0x18);
    check("cartridge: SD Snatcher layout, 18h is area 8 (bit 4 ignored)", rd(0x4000), 0x33);
    msx_write(&m, 0x9000, 0x0F); poke_ram(0x9FFF, 0x77);
    check("cartridge: SD Snatcher layout, value 15 shows RAM area 7", rd(0x9FFF), 0x77);

    /* The mode register. Markers: area 0 = 11h, 1 = 22h, 2 = 33h, 3 = 44h at their first byte, area 7 = 77h. */
    sound_cartridge(MSX_SCCI_LOW);
    poke_ram(0x4000, 0x11); poke_ram(0x6000, 0x22); poke_ram(0x8000, 0x33); poke_ram(0xA000, 0x44);
    msx_write(&m, 0x5000, 7); poke_ram(0x4000, 0x77); msx_write(&m, 0x5000, 0);
    msx_write(&m, 0xBFFE, 0x10);
    check("mode 10h: bank 1 keeps its area 0", rd(0x4000), 0x11);
    msx_write(&m, 0x5000, 7);
    check("mode 10h: the bank registers stop (bank 1 still area 0)", rd(0x4000), 0x11);
    check("mode 10h: the write to 5000h went to the RAM", rd(0x5000), 0x07);
    msx_write(&m, 0xBFFF, 0x00);
    check("mode 00h (written at BFFFh): bank 1 still area 0", rd(0x4000), 0x11);
    check("mode 00h: the RAM at 5000h kept the byte written in RAM mode", rd(0x5000), 0x07);
    msx_write(&m, 0x5000, 1);
    check("mode 00h: the bank registers work again", rd(0x4000), 0x22);
    msx_write(&m, 0x5000, 0);
    msx_write(&m, 0xBFFE, 0x02);
    msx_write(&m, 0x6001, 0x5E); msx_write(&m, 0x8001, 0x5F);
    check("mode 02h: bank 2 is RAM, a write is kept", rd(0x6001), 0x5E);
    check("mode 02h: bank 3 is not, a write changes nothing", rd(0x8001), 0x00);
    msx_write(&m, 0x7000, 5);
    check("mode 02h: bank 2 is RAM, so a write at 7000h is data: the bank keeps area 1 (openMSX 22.0 does the same, 256 modes)", rd(0x6001), 0x5E);
    check("mode 02h: the byte written at 7000h is in the RAM", rd(0x7000), 0x05);
    msx_write(&m, 0x5000, 3);
    check("mode 02h: bank 1 is not RAM, its register works (area 3)", rd(0x4000), 0x44);
    msx_write(&m, 0x5000, 0);
    msx_write(&m, 0xBFFE, 0x04); msx_write(&m, 0x8002, 0x12);
    check("mode 04h (bit 5 clear): bank 3 is not RAM", rd(0x8002), 0x00);
    msx_write(&m, 0xBFFE, 0x24); msx_write(&m, 0x8002, 0x12);
    check("mode 24h: bank 3 is RAM (SCC+ mode)", rd(0x8002), 0x12);
    msx_write(&m, 0xBFFE, 0x24); msx_write(&m, 0xA002, 0x13);
    check("mode 24h: bank 4 is never forced by the mode bits", rd(0xA002), 0x00);
    msx_write(&m, 0xBFFE, 0x10);
    msx_write(&m, 0xBFFD, 0x99); msx_write(&m, 0xBFFE, 0x10);
    check("mode register: BFFDh is RAM", rd(0xBFFD), 0x99);
    check("mode register: a read at BFFEh gives the memory, not the register (00h there)", rd(0xBFFE), 0x00);
    sound_cartridge(MSX_SCCI_HIGH);
    msx_write(&m, 0xBFFE, 0x10); msx_write(&m, 0x4000, 0x31);
    check("mode 10h on the SD layout: banks 0-3 show nothing, so there is nothing to write", rd(0x4000), 0xFF);

    /* The sound chip, SCC mode: bank 3 value xx111111 opens 9800h-9FDFh. On the SD layout that value is RAM area 7 underneath. */
    sound_cartridge(MSX_SCCI_HIGH);
    msx_write(&m, 0x9000, 0x0F); poke_ram(0x9800, 0x55);
    check("SCC mode: with bank 3 at 0Fh, 9800h is the memory", rd(0x9800), 0x55);
    msx_write(&m, 0x9000, 0x3F);
    check("SCC mode: bank 3 at 3Fh opens the chip, whose wave reads 0, not the memory's 55h", rd(0x9800), 0x00);
    poke_ram(0x9FE0, 0x5A);
    msx_write(&m, 0x9800, 100); msx_write(&m, 0x9801, 0x9C);
    check("SCC mode: wave of channel 1 reads back 100", rd(0x9800), 100);
    check("SCC mode: and -100", rd(0x9801), 0x9C);
    msx_write(&m, 0x9860, 64);
    check("SCC mode: a write to channel 4's wave fills channel 5's (view at 98A0h)", rd(0x98A0), 64);
    msx_write(&m, 0x9886, 0); msx_write(&m, 0x9888, 0); msx_write(&m, 0x988F, 0x18);
    MsxScc *s = &m.slot[1][0].scc;
    check("SCC mode: channels 4 and 5 play 64 each at volume 15 (2 x 64 x 15 >> 4)", msx_scc_step(s, 0), 120);
    check("SCC mode: the window ends at 9FDFh (9FE0h is the memory)", rd(0x9FE0), 0x5A);
    msx_write(&m, 0xBFFE, 0x10);
    msx_write(&m, 0x9801, 0x21);
    msx_write(&m, 0xBFFE, 0x00);
    check("RAM mode: a write in the chip's window goes to the memory, not the chip (the wave still reads -100)", rd(0x9801), 0x9C);
    msx_write(&m, 0xBFFE, 0x20);
    check("SCC+ mode: the window of SCC mode closes (9801h is the memory: 21h)", rd(0x9801), 0x21);

    /* SCC+ mode: bank 4 with bit 7 opens B800h-BFDFh, five waves of their own. */
    sound_cartridge(MSX_SCCI_LOW);
    msx_write(&m, 0xBFFE, 0x20); msx_write(&m, 0xB000, 0x80);
    msx_write(&m, 0xB860, 11); msx_write(&m, 0xB880, 77);
    check("SCC+ mode: channel 4 wave at B860h", rd(0xB860), 11);
    check("SCC+ mode: channel 5 has a wave of its own at B880h", rd(0xB880), 77);
    msx_write(&m, 0xB860, 33);
    check("SCC+ mode: a write to channel 4 does not reach channel 5", rd(0xB880), 77);
    msx_write(&m, 0xB8A6, 0); msx_write(&m, 0xB8A8, 0); msx_write(&m, 0xB8AF, 0x10);
    s = &m.slot[1][0].scc;
    check("SCC+ mode: channel 5 alone plays its own wave (77 x 15 >> 4 = 72)", msx_scc_step(s, 0), 72);
    msx_write(&m, 0xB8AF, 0x08);
    check("SCC+ mode: channel 4 alone plays its wave (33 x 15 >> 4 = 30)", msx_scc_step(s, 0), 30);
    msx_write(&m, 0xB8AD, 8); msx_write(&m, 0xB8A6, 0);
    check("SCC+ mode: volume 8 on channel 4, taken at the period write (33 x 8 >> 4 = 16)", msx_scc_step(s, 0), 16);
    msx_write(&m, 0xB8BF, 0x00);
    check("SCC+ mode: B8B0h-B8BFh mirror the registers (B8BFh is the switches)", msx_scc_step(s, 0), 0);
    poke_ram(0xBFE0, 0x61);
    check("SCC+ mode: the window ends at BFDFh (BFE0h is the memory)", rd(0xBFE0), 0x61);
    msx_write(&m, 0xBFFE, 0x3F);
    check("mode 3Fh (RAM, SCC+): the registers read, the wave is still 33", rd(0xB860), 33);
    msx_write(&m, 0xB860, 0x44);
    check("mode 3Fh: a write there goes to the memory, not the chip", rd(0xB860), 33);
    msx_write(&m, 0xBFFE, 0x00);
    check("mode 00h with bank 4 at area 0: the byte written in RAM mode is there", rd(0xB860), 0x44);
}

static uint8_t font[0x40000];

static void kanji_checks(void)
{
    /* A made-up 256 KiB font whose every byte is a function of its address: (a ^ a >> 8 ^ a >> 16) & 0xFF. */
    for (uint32_t a = 0; a < sizeof font; ++a)
        font[a] = (uint8_t)(a ^ (a >> 8) ^ (a >> 16));
    msx_init(&m, MSX_LINES_NTSC);
    msx_reset(&m);
    check("kanji: no font, port D9h reads FFh", msx_in(&m, 0xD9), 0xFF);
    msx_set_kanji(&m, font, sizeof font);
    /* Glyph 1-0x123: D8h = 0x23 & 3Fh, D9h = 0x123 >> 6 = 4: address (4 << 11) | (0x23 << 5) = 0x2460. */
    msx_out(&m, 0xD8, 0x23); msx_out(&m, 0xD9, 0x04);
    check("kanji: level 1, first byte at 2460h (60h ^ 24h)", msx_in(&m, 0xD9), 0x44);
    check("kanji: the next read steps to 2461h (61h ^ 24h)", msx_in(&m, 0xD9), 0x45);
    for (int i = 0; i < 29; ++i) msx_in(&m, 0xD9);
    check("kanji: the 32nd byte is 247Fh (7Fh ^ 24h)", msx_in(&m, 0xD9), 0x5B);
    check("kanji: then the five low bits wrap to 2460h", msx_in(&m, 0xD9), 0x44);
    check("kanji: port D8h reads FFh", msx_in(&m, 0xD8), 0xFF);
    /* Level 2 from 20000h: DAh = 01h, DBh = 02h: 20000h | (2 << 11) | (1 << 5) = 21020h (20h ^ 10h ^ 02h). */
    msx_out(&m, 0xDA, 0x01); msx_out(&m, 0xDB, 0x02);
    check("kanji: level 2 at 21020h", msx_in(&m, 0xDB), 0x32);
    check("kanji: level 1 kept its own address (2461h after the wrap)", msx_in(&m, 0xD9), 0x45);
    msx_set_kanji(&m, font, 0x20000);
    msx_out(&m, 0xDA, 0x01); msx_out(&m, 0xDB, 0x02);
    check("kanji: a 128 KiB font mirrors level 2 on level 1 (1020h: 20h ^ 10h)", msx_in(&m, 0xDB), 0x30);
    msx_set_kanji(&m, font, 0x1000);
    check("kanji: a font of another size is refused", msx_in(&m, 0xD9), 0xFF);
}

/* The disk-request rule (media_request.h) with quiet 60 and still 16: frames run with one picture unless said, commands given. */
static int media_run(RrMediaRequest *q, uint64_t *frame, int frames, uint32_t picture)
{
    int due = 0;
    for (int i = 0; i < frames; ++i) due += rr_media_frame(q, (*frame)++, picture);
    return due;
}

static void media_request_checks(void)
{
    RrMediaRequest q;
    uint64_t f = 0;
    rr_media_request_init(&q, 60, 16);
    media_run(&q, &f, 100, 1);                                   /* a still screen, no drive command */
    rr_media_command(&q, f - 1, 1, 1);                           /* a lone boot-sector read at frame 99 */
    check("media: a lone identity read waits for its quiet frames", media_run(&q, &f, 59, 1), 0);
    check("media: 60 frames after it, the next disk is due", media_run(&q, &f, 1, 1), 1);
    check("media: once", media_run(&q, &f, 200, 1), 0);
    rr_media_command(&q, f - 1, 1, 1);                           /* another lone read: the program refused that disk too */
    check("media: a second request is answered", media_run(&q, &f, 60, 1), 1);
    check("media: two answered", (long)q.answered, 2);

    rr_media_request_init(&q, 60, 16);
    f = 0;
    media_run(&q, &f, 100, 1);
    rr_media_command(&q, f - 1, 1, 1);
    media_run(&q, &f, 10, 1);
    rr_media_command(&q, f - 1, 3, 0);                           /* more reads follow: the program is loading */
    check("media: an identity read followed by others is not a request", media_run(&q, &f, 200, 1), 0);
    rr_media_command(&q, f - 1, 1, 1);
    rr_media_command(&q, f, 1, 0);                               /* another read the next frame */
    check("media: nor one with a read right after it", media_run(&q, &f, 200, 1), 0);

    rr_media_request_init(&q, 60, 16);
    f = 0;
    media_run(&q, &f, 100, 1);
    rr_media_command(&q, f - 1, 2, 0);                           /* a read at frame 99 */
    media_run(&q, &f, 30, 1);
    rr_media_command(&q, f - 1, 1, 1);                           /* an identity read 30 frames later */
    check("media: nor one with a read 30 frames before it", media_run(&q, &f, 200, 1), 0);

    rr_media_request_init(&q, 60, 16);
    f = 0;
    for (int i = 0; i < 100; ++i) rr_media_frame(&q, f++, (uint32_t)i);   /* a moving picture */
    rr_media_command(&q, f - 1, 1, 1);
    check("media: nor one while the picture moves", media_run(&q, &f, 200, 1), 0);
    rr_media_request_init(&q, 60, 16);
    f = 0;
    for (int i = 0; i < 100; ++i) rr_media_frame(&q, f++, (uint32_t)i);
    media_run(&q, &f, 16, 7);                                    /* 16 frames of one picture: still_frames 15 */
    rr_media_command(&q, f - 1, 1, 1);
    check("media: a picture still for 15 frames is not enough", media_run(&q, &f, 200, 7), 0);
    rr_media_command(&q, f - 1, 1, 1);
    check("media: still long enough later, it is", media_run(&q, &f, 200, 7), 1);

    /* The program took the disk and shows its list of saves, waiting for the player with no other read: the disk stays in. */
    rr_media_request_init(&q, 60, 16);
    f = 0;
    media_run(&q, &f, 100, 1);                                   /* "insert the user disk" */
    rr_media_command(&q, f - 1, 1, 1);
    int due = media_run(&q, &f, 16, 1);
    due += media_run(&q, &f, 400, 2);                            /* the list */
    check("media: a disk the program took is left in, its menu waiting", due, 0);
    check("media: and no later return of the first screen takes it out", media_run(&q, &f, 200, 1), 0);

    /* The program refused it: a few frames of feedback, then the screen it was asking on. */
    rr_media_request_init(&q, 60, 16);
    f = 0;
    media_run(&q, &f, 100, 1);
    rr_media_command(&q, f - 1, 1, 1);
    due = media_run(&q, &f, 8, 1) + media_run(&q, &f, 8, 3) + media_run(&q, &f, 100, 1);
    check("media: a refused disk after a flash of feedback is changed", due, 1);

    /* A blinking prompt, in its other phase when the quiet frames end. */
    rr_media_request_init(&q, 60, 16);
    f = 0;
    media_run(&q, &f, 100, 1);
    rr_media_command(&q, f - 1, 1, 1);
    due = media_run(&q, &f, 40, 1) + media_run(&q, &f, 30, 4);
    check("media: a blinking prompt is waited for", due, 0);
    check("media: and answered when it comes back", media_run(&q, &f, 30, 1), 1);

    /* The player changes the disk while the request waits. */
    rr_media_request_init(&q, 60, 16);
    f = 0;
    media_run(&q, &f, 100, 1);
    rr_media_command(&q, f - 1, 1, 1);
    media_run(&q, &f, 20, 1);
    rr_media_changed(&q);
    check("media: a change by hand drops the waiting request", media_run(&q, &f, 200, 1), 0);
}

int main(void)
{
    video_checks();
    sound_checks();
    cartridge_checks();
    scc_checks();
    sound_cartridge_checks();
    kanji_checks();
    media_request_checks();
    printf("%s: %d failure(s)\n", failures ? "FAIL" : "PASS", failures);
    return failures ? 1 : 0;
}
