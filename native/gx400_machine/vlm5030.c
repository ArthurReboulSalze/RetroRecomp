/* Sanyo VLM5030. See vlm5030.h for the source and the licence. */
#include "vlm5030.h"
#include "vlm5030_tables.h"
#include "konami_walk.h"

enum { IDLE, SETUP, WAIT, RUN, STOP };
enum { STEPS = 4 };                             /* the interpolations of a frame */
enum { WORD_LIMIT = 1 << 20 };

static const uint8_t samples_a_step[8] = {160 / STEPS, 120 / STEPS, 80 / STEPS, 80 / STEPS, 160 / STEPS, 240 / STEPS, 200 / STEPS, 200 / STEPS};

static uint8_t frame_samples(const vlm5030 *chip) { return samples_a_step[chip->parameter >> 3 & 7]; }
static uint8_t byte_at(const vlm5030 *chip, uint32_t address) { return chip->rom ? chip->rom[address & chip->mask] : 0; }

static unsigned bits_at(const vlm5030 *chip, unsigned first, unsigned count)
{
    const uint32_t at = chip->address + (first >> 3);
    return (unsigned)(byte_at(chip, at) | byte_at(chip, at + 1) << 8) >> (first & 7) & ((1u << count) - 1);
}

void vlm5030_init(vlm5030 *chip, const uint8_t *rom, size_t bytes)
{
    memset(chip, 0, sizeof *chip);
    chip->rom = bytes ? rom : NULL;
    chip->mask = bytes ? (uint32_t)bytes - 1 : 0;
    chip->noise = 1;
}

/* The next frame: its steps, 0 at the end mark. */
static uint8_t parse(vlm5030 *chip)
{
    chip->old_energy = chip->new_energy; chip->old_pitch = chip->new_pitch;
    memcpy(chip->old_k, chip->new_k, sizeof chip->old_k);
    const uint8_t command = byte_at(chip, chip->address);
    if (command & 1) {                          /* no speech: the end, or some silent frames */
        chip->new_energy = chip->new_pitch = 0;
        memset(chip->new_k, 0, sizeof chip->new_k);
        chip->address++;
        return command & 2 ? 0 : (uint8_t)(((command >> 2) + 1) * 2 * STEPS);
    }
    chip->new_pitch = vlm5030_pitch[bits_at(chip, 1, 5)];
    if (chip->new_pitch) chip->new_pitch += chip->parameter & 0x80 ? -8 : chip->parameter & 0x40 ? 8 : 0;
    chip->new_energy = vlm5030_energy[bits_at(chip, 6, 5)];
    for (int i = 0; i < 10; i++) chip->new_k[i] = vlm5030_k[i].value[bits_at(chip, vlm5030_k[i].first, vlm5030_k[i].bits)];
    chip->address += 6;
    return STEPS;
}

void vlm5030_data_write(vlm5030 *chip, uint8_t value) { chip->latch = value; }

void vlm5030_set_rst(vlm5030 *chip, int level)
{
    if (chip->rst == !!level) return;
    chip->rst = !!level;
    if (!level) chip->parameter = chip->latch;
    else if (chip->busy) {                      /* the chip restarts; its pins and its noise go on */
        const vlm5030 kept = *chip;
        vlm5030_init(chip, kept.rom, kept.rom ? (size_t)kept.mask + 1 : 0);
        chip->noise = kept.noise; chip->st = kept.st; chip->vcu = kept.vcu; chip->rst = kept.rst; chip->latch = kept.latch;
    }
}

void vlm5030_set_st(vlm5030 *chip, int level)
{
    if (chip->st == !!level) return;
    chip->st = !!level;
    if (level) { chip->phase = SETUP; chip->samples = 1; chip->busy = 1; return; }
    if (chip->vcu) { chip->vcu_high = (uint16_t)(chip->latch << 8 | 1); return; }
    if (chip->vcu_high) { chip->address = (uint16_t)((chip->vcu_high & 0xff00) + chip->latch); chip->vcu_high = 0; }
    else {
        const uint32_t entry = (chip->latch & 0xfeu) + ((chip->latch & 1u) << 8);       /* a table of addresses at the start of the memory */
        chip->address = (uint16_t)(byte_at(chip, entry) << 8 | byte_at(chip, entry + 1));
    }
    chip->samples = frame_samples(chip);
    chip->interpolation = STEPS;
    chip->phase = RUN;
}

/* A step of the interpolation is over: the next one, of this frame or of the next. 0: the speech is over too. */
static int next_step(vlm5030 *chip)
{
    if (chip->phase == STOP) { chip->phase = IDLE; chip->busy = 0; return 0; }
    chip->samples = frame_samples(chip);
    if (!chip->interpolation) {
        chip->interpolation = parse(chip);
        if (!chip->interpolation) { chip->interpolation = STEPS; chip->phase = STOP; }
        chip->energy = chip->old_energy; chip->pitch = chip->old_pitch;
        memcpy(chip->k, chip->old_k, sizeof chip->k);
        const int silent = !chip->energy;
        chip->target_energy = silent ? 0 : chip->new_energy; chip->target_pitch = silent ? chip->pitch : chip->new_pitch;
        memcpy(chip->target_k, silent ? chip->k : chip->new_k, sizeof chip->k);
    }
    chip->interpolation = (uint8_t)(chip->interpolation - (chip->parameter & 2 ? 4 : chip->parameter & 1 ? 2 : 1));
    const int part = STEPS - chip->interpolation % STEPS;
    chip->energy = (int16_t)(chip->old_energy + (chip->target_energy - chip->old_energy) * part / STEPS);
    if (chip->old_pitch > 1) chip->pitch = (int16_t)(chip->old_pitch + (chip->target_pitch - chip->old_pitch) * part / STEPS);
    for (int i = 0; i < 10; i++) chip->k[i] = (int16_t)(chip->old_k[i] + (chip->target_k[i] - chip->old_k[i]) * part / STEPS);
    return 1;
}

static int32_t held(int64_t value) { return value > WORD_LIMIT ? WORD_LIMIT : value < -WORD_LIMIT ? -WORD_LIMIT : (int32_t)value; }

int32_t vlm5030_sample(vlm5030 *chip)
{
    if (chip->phase == SETUP) { chip->samples = 0; chip->phase = WAIT; return 0; }
    if (chip->phase < RUN || (!chip->samples && !next_step(chip))) return 0;
    int32_t u[11];
    if (!chip->old_energy) u[10] = 0;
    else if (chip->old_pitch <= 1) {                                    /* unvoiced */
        chip->noise = chip->noise >> 1 ^ (chip->noise & 1 ? 0xd0000001u : 0);
        u[10] = chip->noise & 1 ? chip->energy : -chip->energy;
    } else u[10] = chip->pitch_count ? 0 : chip->energy;
    for (int i = 9; i >= 0; i--) u[i] = held(u[i + 1] - (int64_t)-chip->k[i] * chip->x[i] / 512);
    for (int i = 9; i >= 1; i--) chip->x[i] = held(chip->x[i - 1] + (int64_t)-chip->k[i - 1] * u[i - 1] / 512);
    chip->x[0] = u[0];
    chip->samples--;
    if (++chip->pitch_count >= chip->pitch) chip->pitch_count = 0;
    return u[0] > 511 ? 511 : u[0] < -512 ? -512 : u[0];
}

static void fields(walk *w, vlm5030 *c)
{
    uint8_t *const bytes[] = {&c->busy, &c->st, &c->vcu, &c->rst, &c->latch, &c->parameter, &c->phase, &c->interpolation, &c->samples, &c->pitch_count};
    int16_t *const words[] = {&c->old_energy, &c->old_pitch, &c->new_energy, &c->new_pitch, &c->target_energy, &c->target_pitch, &c->energy, &c->pitch};
    int16_t *const sets[] = {c->old_k, c->new_k, c->target_k, c->k};
    FIELD(c->address, 2); FIELD(c->vcu_high, 2); FIELD(c->noise, 4);
    for (unsigned i = 0; i < 10; i++) FIELD(*bytes[i], 1);
    for (unsigned i = 0; i < 8; i++) FIELD(*words[i], 2);
    for (unsigned s = 0; s < 4; s++) for (unsigned i = 0; i < 10; i++) FIELD(sets[s][i], 2);
    for (unsigned i = 0; i < 10; i++) FIELD(c->x[i], 4);
}

void vlm5030_state_get(const vlm5030 *chip, uint8_t *out)
{
    vlm5030 copy = *chip;
    walk w = {out, 0};
    fields(&w, &copy);
}

int vlm5030_state_set(vlm5030 *chip, const uint8_t *in)
{
    vlm5030 copy = *chip;
    walk w = {(uint8_t *)in, 1};                /* read only: the walk is loading */
    fields(&w, &copy);
    if (copy.busy > 1 || copy.st > 1 || copy.vcu > 1 || copy.rst > 1 || copy.phase > STOP || copy.samples > 60 || !copy.noise) return 0;
    for (int i = 0; i < 10; i++) if (copy.x[i] > WORD_LIMIT || copy.x[i] < -WORD_LIMIT) return 0;
    *chip = copy;
    return 1;
}
