/* The sound of the older GX400 boards. See gx400_psg.h for the sources and the licences. */
#include "gx400_psg.h"
#include "konami_walk.h"

enum { CLOCKS = 64, TICKS = CLOCKS / 16 };      /* of a sample: the K005289's clocks, the AYs' ticks of 8 of their own */
enum { PORT_A = 14, PORT_B = 15 };
/* MAME's routes: 0.20 for the first AY, whose three channels are tied together; the channels of the second one are taken at 1. */
enum { TIED_GAIN = 13107 };
/* 1 - exp(-1 / (Req C rate)): 1,356 ohms against 10,000, 33 nF, 3,579,545 / 64 Hz; 16.16 */
enum { FILTER_STEP = 23905 };

/* The levels of the AY's DAC with a load of 1,000 ohms, MAME's « legacy » scale, in 1/65536: a channel alone (its fixed volume, or the envelope's whose level 0 is not « off »),
 * and the three tied together. Only additions, multiplications and divisions: the same numbers on every system. */
static const double dac_ohms[16] = {15950, 15350, 15090, 14760, 14275, 13620, 12890, 11370, 10600, 8590, 7190, 5985, 4820, 3945, 3017, 2345};
static const double dac_up = 800000, dac_down = 8000000, dac_load = 1000;
static int32_t alone[2][16], tied[8][16][16][16];
static int scale_of[16];                        /* what the neutral chip gives for each level */
static int ready;

static void fill_alone(int32_t *table, int zero_is_off)
{
    double level[16], low = 10, high = 0;
    for (int n = 0; n < 16; n++) {
        double down = 1 / dac_down + 1 / dac_load, up = 1 / dac_ohms[n];
        down += 1 / dac_ohms[n];
        if (!zero_is_off || n) { up += 1 / dac_up; down += 1 / dac_up; }
        level[n] = up / down;
        if (level[n] < low) low = level[n];
        if (level[n] > high) high = level[n];
    }
    for (int n = 0; n < 16; n++) table[n] = (int32_t)(((level[n] - low) / (high - low) - 0.25) * 0.5 * 65536);
}

static double tied_level(int envelopes, int a, int b, int c)
{
    const double on = (a || envelopes & 1) + (b || envelopes & 2) + (c || envelopes & 4);
    double up = on / dac_up, down = on / dac_up + 3 / dac_down + 1 / dac_load;
    up += 1 / dac_ohms[a]; down += 1 / dac_ohms[a];
    up += 1 / dac_ohms[b]; down += 1 / dac_ohms[b];
    up += 1 / dac_ohms[c]; down += 1 / dac_ohms[c];
    return up / down;
}

static void fill_tables(void)
{
    if (ready) return;
    const double low = tied_level(0, 0, 0, 0), high = tied_level(7, 15, 15, 15);
    for (int e = 0; e < 8; e++) for (int a = 0; a < 16; a++) for (int b = 0; b < 16; b++) for (int c = 0; c < 16; c++)
        tied[e][a][b][c] = (int32_t)((tied_level(e, a, b, c) - low) / (high - low) * 3 * 65536);
    fill_alone(alone[0], 1); fill_alone(alone[1], 0);
    for (int n = 0; n < 16; n++) {              /* asked of the chip itself: tone and noise off, a fixed volume */
        Ay38910 chip;
        uint8_t r[16] = {0};
        int levels[3];
        ay38910_reset(&chip);
        r[7] = 0x3f; r[8] = (uint8_t)n;
        ay38910_tick(&chip, r, levels);
        scale_of[n] = levels[0];
    }
    ready = 1;
}

static int level_of(int scale)
{
    int n = 8;
    if (!scale) return 0;
    for (int step = 4; step; step >>= 1) if (scale_of[n] != scale) n += scale > scale_of[n] ? step : -step;
    return scale_of[n] == scale ? n : scale > scale_of[n] ? n + 1 : n - 1;
}

/* ------------------------------------------------------------------ the registers */

/* The second AY's output ports hold the K005289's volumes and waveforms; an input port lets its lines rise. */
static void port_out(gx400_psg *psg, int voice, uint8_t value)
{
    k005289_voice *v = &psg->voice[voice];
    v->volume = value & 15;
    v->waveform = (uint8_t)((v->waveform & 0x1f) | (value & 0xe0));
}

static void write_register(gx400_psg *psg, int number, unsigned r, uint8_t value)
{
    gx400_ay *ay = &psg->ay[number];
    ay->regs[r] = value;
    if (r == 13) ay38910_shape_written(&ay->chip, value);
    if (!number) return;
    if (r == 7) {
        for (int port = 0; port < 2; port++) {
            const uint8_t bit = (uint8_t)(0x40 << port);
            if ((value ^ ay->last_enable) & bit) port_out(psg, port, value & bit ? ay->regs[PORT_A + port] : 0xff);
        }
        ay->last_enable = value;
    } else if (r >= PORT_A && ay->regs[7] & (0x40 << (r - PORT_A))) port_out(psg, (int)r - PORT_A, value);
}

void gx400_psg_init(gx400_psg *psg, const uint8_t *prom, int32_t voices_gain)
{
    fill_tables();
    memset(psg, 0, sizeof *psg);
    psg->prom = prom; psg->voices_gain = voices_gain;
    for (int n = 0; n < 2; n++) {
        ay38910_reset(&psg->ay[n].chip);
        psg->ay[n].last_enable = 0xc0;
        for (unsigned r = 0; r < PORT_A; r++) write_register(psg, n, r, 0);
    }
}

void gx400_ay_address(gx400_psg *psg, int ay, uint8_t value)
{
    psg->ay[ay].active = value < 16;
    if (value < 16) psg->ay[ay].selected = value;
}
void gx400_ay_write(gx400_psg *psg, int ay, uint8_t value) { if (psg->ay[ay].active) write_register(psg, ay, psg->ay[ay].selected, value); }

uint8_t gx400_ay_read(gx400_psg *psg, int number, uint8_t port_a)
{
    static const uint8_t wired[16] = {0xff, 0x0f, 0xff, 0x0f, 0xff, 0x0f, 0x1f, 0xff, 0x1f, 0x1f, 0x1f, 0xff, 0xff, 0x0f, 0xff, 0xff};
    gx400_ay *ay = &psg->ay[number];
    if (!ay->active) return 0xff;
    if (!number && ay->selected == PORT_A) ay->regs[PORT_A] = port_a;
    return ay->regs[ay->selected] & wired[ay->selected];
}

void k005289_latch(gx400_psg *psg, int voice, unsigned address) { psg->voice[voice].pitch = (uint16_t)(0xfff - (address & 0xfff)); }
void k005289_trigger(gx400_psg *psg, int voice) { psg->voice[voice].frequency = psg->voice[voice].pitch; }
void gx400_psg_set_filter(gx400_psg *psg, int in)
{
    psg->filtered = (uint8_t)!!in;
    if (!in) memset(psg->filter, 0, sizeof psg->filter);
}

/* ------------------------------------------------------------------ a sample */

int32_t gx400_psg_sample(gx400_psg *psg)
{
    int32_t together = 0, apart[3] = {0, 0, 0}, waves = 0;
    for (int tick = 0; tick < TICKS; tick++) {
        int levels[2][3];
        for (int n = 0; n < 2; n++) ay38910_tick(&psg->ay[n].chip, psg->ay[n].regs, levels[n]);
        const uint8_t *r = psg->ay[0].regs;
        together += tied[(r[8] >> 4 & 1) | (r[9] >> 3 & 2) | (r[10] >> 2 & 4)][level_of(levels[0][0])][level_of(levels[0][1])][level_of(levels[0][2])];
        r = psg->ay[1].regs;
        for (int c = 0; c < 3; c++) apart[c] += alone[r[8 + c] >> 4 & 1][level_of(levels[1][c])];
    }
    for (int n = 0; n < 2; n++) {                                       /* the mean over the sample's clocks */
        k005289_voice *v = &psg->voice[n];
        int32_t sum = 0;
        for (int left = CLOCKS; left; ) {                               /* a step lasts frequency + 1 clocks */
            int run = v->counter < left ? v->counter : left;
            sum += run * ((psg->prom[(n << 8) | v->waveform] & 15) - 8);
            left -= run; v->counter = (int16_t)(v->counter - run);
            if (!left) break;
            v->waveform = (uint8_t)((v->waveform & 0xe0) | ((v->waveform + 1) & 0x1f));
            v->counter = (int16_t)v->frequency;
            sum += (psg->prom[(n << 8) | v->waveform] & 15) - 8;
            left--;
        }
        waves += sum * v->volume;                                       /* 64 samples of 1/512 */
    }
    int64_t mixed = (int64_t)(together / TICKS) * TIED_GAIN >> 16;
    for (int c = 0; c < 3; c++) {
        int32_t level = apart[c] / TICKS;
        if (psg->filtered) level = psg->filter[c] += (int32_t)((int64_t)(level - psg->filter[c]) * FILTER_STEP >> 16);
        mixed += level;
    }
    mixed += (int64_t)waves * psg->voices_gain / (CLOCKS * 512);
    return (int32_t)(mixed >> 1);                                       /* 65536 to 32768 */
}

/* ------------------------------------------------------------------ state */

static void fields(walk *w, gx400_psg *psg)
{
    for (int n = 0; n < 2; n++) {
        gx400_ay *a = &psg->ay[n];
        FIELD(a->chip.ticks, 4); FIELD(a->chip.noise_count, 2); FIELD(a->chip.lfsr, 4); FIELD(a->chip.env_count, 2);
        FIELD(a->chip.env_step, 1); FIELD(a->chip.env_up, 1); FIELD(a->chip.env_holding, 1);
        for (int c = 0; c < 3; c++) { FIELD(a->chip.tone_count[c], 2); FIELD(a->chip.tone_out[c], 1); }
        block(w, a->regs, 16); FIELD(a->selected, 1); FIELD(a->active, 1); FIELD(a->last_enable, 1);
        k005289_voice *v = &psg->voice[n];
        FIELD(v->counter, 2); FIELD(v->frequency, 2); FIELD(v->pitch, 2); FIELD(v->waveform, 1); FIELD(v->volume, 1);
    }
    for (int c = 0; c < 3; c++) FIELD(psg->filter[c], 4);
    FIELD(psg->filtered, 1);
}

void gx400_psg_state_get(const gx400_psg *psg, uint8_t *out)
{
    gx400_psg copy = *psg;
    walk w = {out, 0};
    memset(out, 0, GX400_PSG_STATE_BYTES);
    fields(&w, &copy);
}

int gx400_psg_state_set(gx400_psg *psg, const uint8_t *in)
{
    gx400_psg copy = *psg;
    walk w = {(uint8_t *)in, 1};                /* read only: the walk is loading */
    fields(&w, &copy);
    if (copy.filtered > 1) return 0;
    for (int n = 0; n < 2; n++) {
        const gx400_ay *a = &copy.ay[n];
        const k005289_voice *v = &copy.voice[n];
        if (!a->chip.lfsr || a->chip.lfsr > 0x1ffff || a->chip.env_step > 15 || a->chip.env_up > 1 || a->chip.env_holding > 1 || a->selected > 15 || a->active > 1) return 0;
        if (a->chip.tone_out[0] > 1 || a->chip.tone_out[1] > 1 || a->chip.tone_out[2] > 1) return 0;
        if (v->counter < 0 || v->counter > 0xfff || v->frequency > 0xfff || v->pitch > 0xfff || v->volume > 15) return 0;
    }
    for (int c = 0; c < 3; c++) if (copy.filter[c] > 65536 || copy.filter[c] < -65536) return 0;
    *psg = copy;
    return 1;
}
