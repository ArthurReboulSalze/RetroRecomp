/* NEC uPD7759 speech chip, adapted from MAME's src/devices/sound/upd7759.cpp (license:BSD-3-Clause, copyright-holders: Juergen Buchmueller, Mike
 * Balfour, Howie Cohen, Olivier Galibert, Aaron Giles; licenses/sega-arcade.md). Shared by the machines that have it.
 *
 * The chip knows nothing of the machine and calls nothing: the board passes the time, in clocks of the chip (640 kHz on the known boards), and reads
 * the lines. Every change of a pin is made after upd7759_run_until to its time. run_until(a) then run_until(b) is run_until(b).
 *
 * Stand-alone mode (/MD high): the samples come from the ROM; the chip moves on the grid of its output samples (4 clocks), exactly as in MAME, where a
 * start takes effect on that grid. Slave mode (/MD low): the CPU writes each byte to the port when /DRQ asks; the state moves at exact clocks. /DRQ is high for
 * 21 clocks only, so a board that uses it runs to upd7759_next_event first and reads upd7759_drq after each step.
 * In that mode a step shorter than the 21 clocks of /DRQ (a rate under 6) ends with them; MAME's timer has no useful value there. */
#ifndef UPD7759_H
#define UPD7759_H
#include <stddef.h>
#include <stdint.h>

#define UPD7759_CLOCKS_PER_SAMPLE 4
#define UPD7759_NEVER UINT64_MAX
#define UPD7759_STATE_BYTES 64u

typedef struct {
    const uint8_t *rom;                     /* the board's; not in the state */
    size_t rom_bytes;
    uint64_t clock, due;                    /* due: the next change of the slave mode */
    uint32_t offset, repeat_offset;
    int32_t clocks_left, post_clocks, position;
    uint16_t nibbles_left;
    int16_t sample, output;
    uint8_t fifo, reset, start, md, drq, state, post_state, mode;
    uint8_t repeat_count, requested, last, header, rate, valid_header, adpcm_state, adpcm_data;
} upd7759;

/* Power-on: pins /RESET, /START and /MD high, idle, clock 0. `rom` may be NULL for a board that only uses the slave mode. */
void upd7759_init(upd7759 *chip, const uint8_t *rom, size_t rom_bytes);
void upd7759_run_until(upd7759 *chip, uint64_t clock);               /* an earlier clock: nothing */
void upd7759_port_w(upd7759 *chip, uint8_t data);
void upd7759_start_w(upd7759 *chip, int level);                      /* the falling edge starts the sample of the port (stand-alone) */
void upd7759_reset_w(upd7759 *chip, int level);                      /* the falling edge resets */
void upd7759_md_w(upd7759 *chip, int level);                         /* the falling edge starts the slave mode, when idle */
int upd7759_busy(const upd7759 *chip);                               /* 1 while the chip works (the /BUSY pin is low) */
int upd7759_drq(const upd7759 *chip);                                /* 1 while it asks for a byte */
uint64_t upd7759_next_event(const upd7759 *chip);                    /* slave mode: the clock of the next change; UPD7759_NEVER otherwise */
int32_t upd7759_sample(const upd7759 *chip);                         /* the output now, nine bits signed (MAME scales it by 128) */
void upd7759_state_get(const upd7759 *chip, uint8_t *block);         /* UPD7759_STATE_BYTES, the same on every system */
int upd7759_state_set(upd7759 *chip, const uint8_t *block);          /* 0: refused, nothing changed; the ROM stays */
#endif
