/* Konami 054000. See k054000.h for the source and the licence. */
#include "k054000.h"
#include <string.h>

void k054000_reset(k054000 *chip)
{
    memset(chip->regs, 0, sizeof chip->regs);
    chip->regs[0x06] = chip->regs[0x07] = chip->regs[0x0e] = chip->regs[0x0f] = 1;
}
void k054000_write(k054000 *chip, unsigned offset, uint8_t value) { chip->regs[offset & 31] = value; }

static int32_t centre(const uint8_t *r) { return (int32_t)(r[0] << 16 | r[1] << 8 | r[2]); }
static int32_t corrected(const uint8_t *r) { return centre(r) + (r[3] & 0x80 ? r[3] - 0x100 : r[3]); }

static uint8_t apart(int32_t a, int32_t b, unsigned half_a, unsigned half_b)
{
    const int32_t distance = a - b;
    const int32_t size = distance < 0 ? -distance : distance;
    return distance > 511 || distance <= -1024 || (unsigned)(size & 0x1ff) > ((half_a + half_b) & 0x1ff);
}

uint8_t k054000_read(const k054000 *chip, unsigned offset)
{
    const uint8_t *r = chip->regs;
    if ((offset & 31) != 0x18) return 0;
    return apart(corrected(r + 0x01), centre(r + 0x15), r[0x06], r[0x0e]) | apart(corrected(r + 0x09), centre(r + 0x11), r[0x07], r[0x0f]);
}
