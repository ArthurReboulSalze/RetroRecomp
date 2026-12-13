/* Konami 053260. See k053260.h for the source and the licence. */
#include "k053260.h"
#include <string.h>

enum { CLOCKS_PER_SAMPLE = 64 };
static const int pan_table[8][2] = {{0, 0}, {127, 0}, {116, 52}, {104, 73}, {90, 90}, {73, 104}, {52, 116}, {0, 127}};

void k053260_init(k053260 *chip, const uint8_t *rom, size_t rom_size)
{
    memset(chip, 0, sizeof *chip);
    chip->rom = rom; chip->rom_size = rom_size;
}

static uint8_t rom_byte(const k053260 *chip, uint32_t address) { return chip->rom_size ? chip->rom[address & 0x1fffff & (chip->rom_size - 1)] : 0; }

uint8_t k053260_main_read(const k053260 *chip, unsigned offset) { return chip->port[2 + (offset & 1)]; }
void k053260_main_write(k053260 *chip, unsigned offset, uint8_t value) { chip->port[offset & 1] = value; }

uint8_t k053260_read(k053260 *chip, unsigned offset)
{
    offset &= 0x3f;
    if (offset < 2) return chip->port[offset];
    if (offset == 0x29) return (uint8_t)(chip->voice[0].playing | chip->voice[1].playing << 1 | chip->voice[2].playing << 2 | chip->voice[3].playing << 3);
    if (offset == 0x2e && chip->mode & 1) {                     /* the sample ROM, one byte after another */
        k053260_voice *v = &chip->voice[0];
        const uint32_t address = v->start + v->position;
        v->position = (v->position + 1) & 0xffff;
        return rom_byte(chip, address);
    }
    return 0;
}

void k053260_write(k053260 *chip, unsigned offset, uint8_t value)
{
    offset &= 0x3f;
    if (offset >= 0x08 && offset <= 0x27) {
        k053260_voice *v = &chip->voice[(offset - 8) / 8];
        switch (offset & 7) {
        case 0: v->pitch = (uint16_t)((v->pitch & 0x0f00) | value); break;
        case 1: v->pitch = (uint16_t)((v->pitch & 0x00ff) | (value << 8 & 0x0f00)); break;
        case 2: v->length = (uint16_t)((v->length & 0xff00) | value); break;
        case 3: v->length = (uint16_t)((v->length & 0x00ff) | value << 8); break;
        case 4: v->start = (v->start & 0x1fff00) | value; break;
        case 5: v->start = (v->start & 0x1f00ff) | (uint32_t)value << 8; break;
        case 6: v->start = (v->start & 0x00ffff) | ((uint32_t)value << 16 & 0x1f0000); break;
        default: v->volume = value & 0x7f; break;
        }
        return;
    }
    switch (offset) {
    case 0x02: case 0x03: chip->port[offset] = value; break;    /* to the 68000 */
    case 0x28:
        for (int i = 0; i < 4; i++) {
            k053260_voice *v = &chip->voice[i];
            v->reverse = value >> (i + 4) & 1;
            if (value & ~chip->key_on & 1 << i) {
                v->position = v->kadpcm;                        /* its lowest bit is the nibble; the first step is taken before the first byte */
                v->counter = 0x1000 - CLOCKS_PER_SAMPLE;
                v->output = 0;
                v->playing = 1;
            } else if (!(value & 1 << i)) { v->position = 0; v->output = 0; v->playing = 0; }
        }
        chip->key_on = value;
        break;
    case 0x2a: for (int i = 0; i < 4; i++) { chip->voice[i].loop = value >> i & 1; chip->voice[i].kadpcm = value >> (i + 4) & 1; } break;
    case 0x2c: chip->voice[0].pan = value & 7; chip->voice[1].pan = value >> 3 & 7; break;
    case 0x2d: chip->voice[2].pan = value & 7; chip->voice[3].pan = value >> 3 & 7; break;
    case 0x2f: chip->mode = value; break;                       /* bit 0: the ROM through 2e; bit 1: the sound on */
    default: break;
    }
}

static void play(const k053260 *chip, k053260_voice *v, int32_t out[2])
{
    static const int8_t steps[16] = {0, 1, 2, 4, 8, 16, 32, 64, -128, -64, -32, -16, -8, -4, -2, -1};
    v->counter = (uint16_t)(v->counter + CLOCKS_PER_SAMPLE);
    while (v->counter >= 0x1000) {
        v->counter = (uint16_t)(v->counter - 0x1000 + v->pitch);
        uint32_t at = ++v->position >> v->kadpcm;               /* the step before the byte: the first one played follows the start address */
        if (at > v->length) {
            if (!v->loop) { v->playing = 0; return; }
            v->position = at = 0;
            v->output = 0;
        }
        uint8_t data = rom_byte(chip, v->reverse ? v->start - at : v->start + at);
        if (v->kadpcm) {
            if (v->position & 1) data >>= 4;
            v->output = (int8_t)(v->output + steps[data & 15]);
        } else v->output = (int8_t)data;
    }
    out[0] += v->output * (v->volume * pan_table[v->pan][0]) >> 6;
    out[1] += v->output * (v->volume * pan_table[v->pan][1]) >> 6;
}

void k053260_sample(k053260 *chip, int32_t out[2])
{
    out[0] = out[1] = 0;
    if (!(chip->mode & 2)) return;                              /* the voices stand still */
    for (int i = 0; i < 4; i++) if (chip->voice[i].playing) play(chip, &chip->voice[i], out);
    for (int side = 0; side < 2; side++) {
        if (out[side] > 32767) out[side] = 32767;
        if (out[side] < -32768) out[side] = -32768;
    }
}

void k053260_walk(k053260 *chip, walk *w)
{
    for (int n = 0; n < 4; n++) {
        k053260_voice *v = &chip->voice[n];
        FIELD(v->position, 4); FIELD(v->start, 4); FIELD(v->counter, 2); FIELD(v->length, 2); FIELD(v->pitch, 2); FIELD(v->output, 1); FIELD(v->playing, 1);
        FIELD(v->volume, 1); FIELD(v->pan, 1); FIELD(v->loop, 1); FIELD(v->kadpcm, 1); FIELD(v->reverse, 1);
    }
    block(w, chip->port, 4); FIELD(chip->key_on, 1); FIELD(chip->mode, 1);
}

int k053260_plausible(const k053260 *chip)
{
    for (int n = 0; n < 4; n++) {
        const k053260_voice *v = &chip->voice[n];
        if (v->pitch > 0xfff || v->counter >= 0x2000 || v->pan > 7 || v->kadpcm > 1 || v->playing > 1 || v->loop > 1 || v->reverse > 1 || v->volume > 127) return 0;
    }
    return 1;
}
