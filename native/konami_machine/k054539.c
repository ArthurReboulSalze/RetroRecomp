/* Konami 054539. See k054539.h for the source and the licence. */
#include "k054539.h"
#include "konami_volumes.h"
#include <string.h>

void k054539_init(k054539 *chip, const uint8_t *rom, size_t rom_size)
{
    memset(chip, 0, sizeof *chip);
    chip->rom = rom; chip->rom_size = rom_size;
}

static uint8_t rom_byte(const k054539 *chip, uint32_t address) { return chip->rom_size ? chip->rom[address & (chip->rom_size - 1)] : 0; }
static int updates(const k054539 *chip) { return !(chip->regs[0x22f] & 0x80); }
static uint32_t three(const uint8_t *r) { return r[0] | (uint32_t)r[1] << 8 | (uint32_t)r[2] << 16; }

/* The RAM as the Z80 sees it, a byte at a time, low byte first. */
static uint32_t ram_place(const k054539 *chip) { return (chip->pointer & 0x3fff) | (chip->pointer & 0x10000) >> 2; }
static uint8_t ram_read(const k054539 *chip, uint32_t at) { return (uint8_t)((uint16_t)chip->reverb[at >> 1] >> (at & 1 ? 8 : 0)); }
static void ram_write(k054539 *chip, uint32_t at, uint8_t value)
{
    const uint16_t old = (uint16_t)chip->reverb[at >> 1];
    chip->reverb[at >> 1] = (int16_t)(at & 1 ? (old & 0x00ff) | value << 8 : (old & 0xff00) | value);
}

uint8_t k054539_read(k054539 *chip, unsigned offset)
{
    if (offset >= sizeof chip->regs) return 0;
    if (offset != 0x22d) return chip->regs[offset];
    if (!(chip->regs[0x22f] & 0x10)) return 0;
    const uint8_t value = chip->bank == 0x80 ? ram_read(chip, ram_place(chip)) : rom_byte(chip, 0x20000u * chip->bank + chip->pointer);
    chip->pointer = (chip->pointer + 1) & 0x1ffff;
    return value;
}

void k054539_write(k054539 *chip, unsigned offset, uint8_t value)
{
    if (offset >= sizeof chip->regs) return;
    const int latched = chip->regs[0x22f] & 1;                  /* a position written while the chip plays is taken at the next key-on */
    if (latched && offset < 0x100 && (offset & 0x1f) >= 0x0c && (offset & 0x1f) <= 0x0e) {
        chip->latch[offset >> 5][(offset & 0x1f) - 0x0c] = value;
        return;
    }
    switch (latched && offset < 0x100 ? 0 : offset) {
    case 0x214:
        for (int n = 0; n < 8; n++) {
            if (!(value >> n & 1)) continue;
            if (latched) memcpy(chip->regs + 0x20 * n + 0x0c, chip->latch[n], 3);
            if (updates(chip)) chip->regs[0x22c] |= (uint8_t)(1 << n);
        }
        break;
    case 0x215: if (updates(chip)) chip->regs[0x22c] &= (uint8_t)~value; break;
    case 0x22d:
        if (chip->bank == 0x80) ram_write(chip, ram_place(chip), value);
        chip->pointer = (chip->pointer + 1) & 0x1ffff;
        break;
    case 0x22e: chip->bank = value; chip->pointer = 0; break;
    default: break;
    }
    chip->regs[offset] = value;
}

static double capped(double volume) { return volume > 1.80 ? 1.80 : volume; }

/* One sample of a voice; 0: it reached its end. */
static int step(const k054539 *chip, int type, int loops, const uint8_t *r, uint32_t *pos, int32_t *val, int32_t *pval)
{
    *pval = *val;
    if (type == 0x0) {
        *val = (int16_t)(uint16_t)(rom_byte(chip, *pos) << 8);
        if (*val == -32768 && loops) { *pos = three(r + 0x08); *val = (int16_t)(uint16_t)(rom_byte(chip, *pos) << 8); }
        return *val != -32768;
    }
    if (type == 0x4) {
        *val = (int16_t)(uint16_t)(rom_byte(chip, *pos) | rom_byte(chip, *pos + 1) << 8);
        if (*val == -32768 && loops) { *pos = three(r + 0x08); *val = (int16_t)(uint16_t)(rom_byte(chip, *pos) | rom_byte(chip, *pos + 1) << 8); }
        return *val != -32768;
    }
    static const int16_t steps[16] = {0, 0x100, 0x200, 0x400, 0x800, 0x1000, 0x2000, 0x4000, 0, -0x4000, -0x2000, -0x1000, -0x800, -0x400, -0x200, -0x100};
    int data = rom_byte(chip, *pos >> 1);                       /* the position counts nibbles */
    if (data == 0x88 && loops) { *pos = three(r + 0x08) << 1; data = rom_byte(chip, *pos >> 1); }
    if (data == 0x88) return 0;
    *val = *pval + steps[*pos & 1 ? data >> 4 : data & 15];
    if (*val < -32768) *val = -32768;
    if (*val > 32767) *val = 32767;
    return 1;
}

/* Double precision as in MAME: sums, products and truncations only, so the same on every x86-64 system. */
void k054539_sample(k054539 *chip, int32_t out[2])
{
    out[0] = out[1] = 0;
    if (!(chip->regs[0x22f] & 1)) return;
    double left = chip->reverb[chip->reverb_at], right = left;
    chip->reverb[chip->reverb_at] = 0;
    for (int n = 0; n < 8; n++) {
        if (!(chip->regs[0x22c] >> n & 1)) continue;
        uint8_t *r = chip->regs + 0x20 * n;
        const uint8_t *mode = chip->regs + 0x200 + 2 * n;
        k054539_voice *v = &chip->voice[n];
        int32_t delta = (int32_t)three(r);
        const int volume = r[3], echo = volume + r[4] > 255 ? 255 : volume + r[4];
        int pan = r[5];
        if (pan >= 0x81 && pan <= 0x8f) pan -= 0x81;
        else if (pan >= 0x11 && pan <= 0x1f) pan -= 0x11;
        else pan = 7;
        const double left_volume = capped(k054539_volume[volume] * k054539_pan[pan]), right_volume = capped(k054539_volume[volume] * k054539_pan[14 - pan]);
        const double echo_volume = capped(k054539_volume[echo] / 2);
        const uint32_t echo_at = (((r[6] | (uint32_t)r[7] << 8) >> 3) + chip->reverb_at) & 0x3fff;
        uint32_t pos = three(r + 0x0c);
        int32_t carry = -0x10000, direction = 1;
        if (mode[0] & 0x20) { delta = -delta; carry = 0x10000; direction = -1; }
        int32_t pfrac = v->pfrac, val = v->val, pval = v->pval;
        if (pos != v->pos) { v->pos = pos; pfrac = val = pval = 0; }
        const int type = mode[0] & 0x0c;
        if (type != 0x0c) {
            if (type == 0x4) direction *= 2;
            if (type == 0x8) {
                pos <<= 1; pfrac <<= 1;
                if (pfrac & 0x10000) { pfrac &= 0xffff; pos |= 1; }
            }
            pfrac += delta;
            while (pfrac & ~0xffff) {
                pfrac += carry;
                pos += (uint32_t)direction;
                if (!step(chip, type, mode[1] & 1, r, &pos, &val, &pval)) {
                    if (updates(chip)) chip->regs[0x22c] &= (uint8_t)~(1 << n);
                    val = 0;
                    break;
                }
            }
            if (type == 0x8) {
                pfrac >>= 1;
                if (pos & 1) pfrac |= 0x8000;
                pos >>= 1;
            }
        }
        left += val * left_volume;
        right += val * right_volume;
        int16_t *echoed = &chip->reverb[(echo_at + chip->reverb_at) & 0x1fff];
        *echoed = (int16_t)(*echoed + (int16_t)(val * echo_volume));
        v->pos = pos; v->pfrac = pfrac; v->pval = pval; v->val = val;
        if (updates(chip)) { r[0x0c] = (uint8_t)pos; r[0x0d] = (uint8_t)(pos >> 8); r[0x0e] = (uint8_t)(pos >> 16); }
    }
    chip->reverb_at = (chip->reverb_at + 1) & 0x1fff;
    out[0] = (int32_t)left;
    out[1] = (int32_t)right;
}

void k054539_walk(k054539 *p, walk *w)
{
    block(w, p->regs, sizeof p->regs); block(w, p->latch[0], sizeof p->latch);
    for (int n = 0; n < 8; n++) { FIELD(p->voice[n].pos, 4); FIELD(p->voice[n].pfrac, 4); FIELD(p->voice[n].val, 4); FIELD(p->voice[n].pval, 4); }
    FIELD(p->reverb_at, 4); FIELD(p->pointer, 4); FIELD(p->bank, 1);
}
void k054539_walk_memories(k054539 *chip, walk *w) { for (int n = 0; n < 0x4000; n++) FIELD(chip->reverb[n], 2); }
int k054539_plausible(const k054539 *chip)
{
    if (chip->reverb_at > 0x1fff || chip->pointer > 0x1ffff) return 0;
    for (int n = 0; n < 8; n++) if (chip->voice[n].pfrac > 1 << 28 || chip->voice[n].pfrac < -(1 << 28)) return 0;
    return 1;
}
