/* ER5911. See er5911.h for the source and the licence. */
#include "er5911.h"
#include <string.h>

enum { IN_RESET, WAIT_START, WAIT_COMMAND, READING, WAIT_DATA, WAIT_COMPLETION, STATES };
enum { COMMAND_BITS = 2 + 9, WRITE_US = 1750, ERASE_ALL_US = 8000 };           /* two bits of opcode, nine of address */

void er5911_reset(er5911 *chip, uint32_t khz)
{
    uint8_t kept[ER5911_BYTES];
    memcpy(kept, chip->data, sizeof kept);
    memset(chip, 0, sizeof *chip);
    memcpy(chip->data, kept, sizeof kept);
    chip->locked = 1;
    chip->khz = khz;
}

static void cycle(er5911 *chip, uint64_t now, uint32_t microseconds) { chip->ready_at = now + (uint64_t)chip->khz * microseconds / 1000; chip->state = WAIT_COMPLETION; }

static void execute(er5911 *chip, uint64_t now)
{
    const unsigned opcode = chip->accumulator >> 9 & 3, address = chip->accumulator & 0x1ff;
    chip->bits = 0;
    if (opcode == 2) { chip->address = address & 0x7f; chip->shift = 0; chip->state = READING; return; }
    if (opcode) { chip->address = address & 0x7f; chip->shift = 0; chip->state = WAIT_DATA; return; }
    switch (address >> 7) {
    case 2:
        if (!chip->locked) { memset(chip->data, 0xff, sizeof chip->data); cycle(chip, now, ERASE_ALL_US); return; }
        break;
    case 3: chip->locked = 0; break;
    default: chip->locked = 1; break;                           /* 1 is no command of this chip: MAME stops there, here it locks */
    }
    chip->state = IN_RESET;
}

static void clock_rise(er5911 *chip, uint64_t now)
{
    switch (chip->state) {
    case WAIT_START:
        if (chip->di && now >= chip->ready_at && now > chip->cs_rise) { chip->accumulator = 0; chip->bits = 0; chip->state = WAIT_COMMAND; }
        break;
    case WAIT_COMMAND:
        chip->accumulator = (uint16_t)(chip->accumulator << 1 | chip->di);
        if (++chip->bits == COMMAND_BITS) execute(chip, now);
        break;
    case READING:
        if (!chip->bits) { chip->shift = (uint32_t)chip->data[chip->address] << 24; chip->bits = 1; }       /* the bit before the first one was a 0 */
        else chip->shift = chip->shift << 1 | 1;
        break;
    case WAIT_DATA:
        chip->shift = chip->shift << 1 | chip->di;
        if (++chip->bits < 8) break;
        if (chip->locked) { chip->state = IN_RESET; break; }
        chip->data[chip->address] = (uint8_t)chip->shift;
        cycle(chip, now, WRITE_US);
        break;
    default: break;
    }
}

void er5911_write(er5911 *chip, unsigned lines, uint64_t now)
{
    chip->di = lines & 1;
    const uint8_t cs = lines >> 1 & 1, clk = lines >> 2 & 1;
    if (cs != chip->cs) {
        chip->cs = cs;
        if (cs) { chip->cs_rise = now; if (chip->state == IN_RESET) chip->state = WAIT_START; }
        else chip->state = IN_RESET;
    }
    if (clk != chip->clk) { chip->clk = clk; if (clk) clock_rise(chip, now); }
}

unsigned er5911_read(const er5911 *chip, uint64_t now)
{
    return (chip->state == READING ? chip->shift >> 31 : 1u) | (now >= chip->ready_at ? 2u : 0u);
}

void er5911_load(er5911 *chip, const uint8_t *contents, size_t size)
{
    memset(chip->data, 0xff, ER5911_BYTES);
    if (size == ER5911_BYTES) memcpy(chip->data, contents, ER5911_BYTES);
}
void er5911_walk(er5911 *e, walk *w)
{
    block(w, e->data, ER5911_BYTES); FIELD(e->state, 1); FIELD(e->command, 1); FIELD(e->locked, 1); FIELD(e->cs, 1); FIELD(e->clk, 1); FIELD(e->di, 1); FIELD(e->bits, 1);
    FIELD(e->address, 1); FIELD(e->accumulator, 2); FIELD(e->shift, 4); FIELD(e->cs_rise, 8); FIELD(e->ready_at, 8);
}
int er5911_plausible(const er5911 *e) { return e->state <= 5 && e->address < ER5911_BYTES && e->di <= 1; }
