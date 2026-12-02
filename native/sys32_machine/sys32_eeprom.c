/* The 93C46 of the System 32 board (16-bit organisation), behind port D of the I/O chip: the chip model is the Capcom boards'
 * (native/cps1_eeprom.c). Original RetroRecomp code: MIT. */
#include "cps1_eeprom.h"
#include "sys32_board.h"
#include "sys32_sched.h"
#include "sys32_state.h"

#include <string.h>

static cps1_eeprom chip;
static int started, clock_line;

/* The chip counts its write cycles in nanoseconds of board time. */
static uint64_t now(void) {
    Sys32Time t = sys32_sched_time();
    return (uint64_t)t.seconds * 1000000000u + (uint64_t)t.atto / 1000000000u;
}

static void start(void) {
    if (started) return;
    started = 1;
    cps1_eeprom_reset(&chip, 1000);
    cps1_eeprom_set_wide(&chip, 1);
}

/* Bit 7 DI, bit 5 CS, bit 6 CLK: the board drives DI, then CS, then CLK. */
void sys32_eeprom_write(uint8_t port) {
    start();
    unsigned lines = (port & 0x80 ? 0x1000u : 0) | (port & 0x20 ? 0x4000u : 0);
    cps1_eeprom_write_port16(&chip, lines | (clock_line ? 0x2000u : 0), now());
    clock_line = port >> 6 & 1;
    cps1_eeprom_write_port16(&chip, lines | (clock_line ? 0x2000u : 0), now());
}

uint8_t sys32_eeprom_output(void) {
    start();
    return (uint8_t)(cps1_eeprom_read_port(&chip, now()) & 1);
}

/* What the cabinet keeps without power, as the 64 words of the chip, high byte first. */
void sys32_eeprom_get(uint8_t *out) {
    start();
    memcpy(out, chip.data, CPS1_EEPROM_BYTES);
}

void sys32_eeprom_put(const uint8_t *in) {
    start();
    if (memcmp(chip.data, in, CPS1_EEPROM_BYTES)) chip.changed = 1;
    memcpy(chip.data, in, CPS1_EEPROM_BYTES);
}

bool sys32_eeprom_changed(void) { return cps1_eeprom_take_changed(&chip) != 0; }

void sys32_eeprom_power_on(void) {
    uint8_t kept[CPS1_EEPROM_BYTES];
    sys32_eeprom_get(kept);
    started = clock_line = 0;
    sys32_eeprom_put(kept);
}

void sys32_eeprom_walk(Sys32StateWalk *w) {
    uint8_t block[CPS1_EEPROM_STATE_BYTES], before[CPS1_EEPROM_BYTES];
    start();
    memcpy(before, chip.data, sizeof(before));
    cps1_eeprom_state_put(&chip, block);
    SYS32_STATE_ARRAY(w, block);
    if (w->mode == SYS32_STATE_LOAD && !cps1_eeprom_state_get(&chip, block, 1000)) w->good = false;
    /* A state may bring other contents than the save file has: the writer must know. */
    if (w->mode == SYS32_STATE_LOAD && memcmp(before, chip.data, sizeof(before))) chip.changed = 1;
    sys32_state_small(w, &clock_line, 1);
}
