/* Konami K051649. See k051649.h for the source and the licence. */
#include "k051649.h"
#include "konami_walk.h"

enum { RELOAD = 0xffff };                       /* the clock of a voice whose period was just written: its next clock takes a new sample */

void k051649_reset(k051649 *chip)
{
    memset(chip, 0, sizeof *chip);
    for (int n = 0; n < 5; n++) chip->voice[n].volume = 15;
}

uint8_t k051649_read(k051649 *chip, uint8_t offset)
{
    if (offset >= 0xe0) { chip->test = 0; return 0; }           /* a read of the test register writes what is on the bus */
    if (offset >= 0x80) return 0;
    unsigned counter = 0;                       /* bits 6 and 7 of the test register show the counters */
    if (offset >= 0x60 && chip->test & 0xc0 && (chip->test & 0xc0) != 0xc0) counter = chip->voice[3 + (chip->test >> 6 & 1)].counter;
    else if (chip->test & 0x40) counter = chip->voice[offset >> 5].counter;
    return (uint8_t)chip->voice[offset >> 5].wave[(offset + counter) & 31];
}

void k051649_write(k051649 *chip, uint8_t offset, uint8_t value)
{
    if (offset < 0x80) {
        if (chip->test & 0x40 || (chip->test & 0x80 && offset >= 0x60)) return;
        chip->voice[offset >> 5].wave[offset & 31] = (int8_t)value;
        if (offset >= 0x60) chip->voice[4].wave[offset & 31] = (int8_t)value;
        return;
    }
    if (offset >= 0xe0) { chip->test = value; return; }
    if (offset >= 0xa0) return;
    const unsigned r = offset & 15;
    if (r < 10) {
        k051649_voice *v = &chip->voice[r >> 1];
        v->frequency = (uint16_t)(r & 1 ? (v->frequency & 0x0ff) | (value & 15) << 8 : (v->frequency & 0xf00) | value);
        if (chip->test & 0x20) v->counter = 0;
        v->clock = RELOAD;
    } else if (r < 15) chip->voice[r - 10].volume = value & 15;
    else for (int n = 0; n < 5; n++) chip->voice[n].key = value >> n & 1;
}

int32_t k051649_run(k051649 *chip, int clocks)
{
    int32_t sum = 0;
    for (int n = 0; n < 5; n++) {
        k051649_voice *v = &chip->voice[n];
        int left = clocks;
        if (v->frequency > 8) while (left) {                    /* slower periods only: the others are halted */
            const int quiet = v->clock == RELOAD ? 0 : v->clock < v->frequency ? v->frequency - v->clock : 0;      /* clocks before the next new sample */
            if (quiet >= left) { v->clock = (uint16_t)(v->clock + left); break; }
            sum += quiet * (v->sample >> 4);
            left -= quiet;
            if (v->clock != RELOAD) v->counter = (v->counter + 1) & 31;
            v->clock = 0;
            v->sample = (int16_t)((v->key ? v->wave[v->counter] : 0) * v->volume);
            sum += v->sample >> 4;
            left--;
        }
        sum += left * (v->sample >> 4);
    }
    return sum;
}

static void fields(walk *w, k051649 *chip)
{
    for (int n = 0; n < 5; n++) {
        k051649_voice *v = &chip->voice[n];
        FIELD(v->frequency, 2); FIELD(v->clock, 2); FIELD(v->counter, 1); FIELD(v->volume, 1); FIELD(v->key, 1); FIELD(v->sample, 2);
        for (int i = 0; i < 32; i++) FIELD(v->wave[i], 1);
    }
    FIELD(chip->test, 1);
}
void k051649_state_get(const k051649 *chip, uint8_t *out) { k051649 copy = *chip; walk w = {out, 0}; fields(&w, &copy); }
int k051649_state_set(k051649 *chip, const uint8_t *in)
{
    k051649 copy = *chip;
    walk w = {(uint8_t *)in, 1};                /* read only: the walk is loading */
    fields(&w, &copy);
    for (int n = 0; n < 5; n++) if (copy.voice[n].frequency > 0xfff || copy.voice[n].counter > 31 || copy.voice[n].volume > 15 || copy.voice[n].key > 1) return 0;
    *chip = copy;
    return 1;
}
