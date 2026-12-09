/* YM3438 (OPN2C) over ymfm (BSD-3-Clause, Aaron Giles), one object per chip. MIT, Retro-Recomp. Shared by the machines that have it.
 *
 * The chip knows nothing of the machine. The board keeps the time, in clocks of the chip (`now`), and the timers: the chip asks for one with
 * `set_timer`, the board calls ym_opn_timer when it has elapsed. One output sample is 144 clocks; the board takes the samples up to the clock of
 * a write before the write, so a register change lands between the right samples.
 *
 * `sync`: MAME puts a mode register write and an interrupt check made by a CPU off to its next synchronisation (src/devices/sound/ymfm_mame.h,
 * BSD-3-Clause, Aaron Giles). A board whose CPUs run in slices gives this callback and calls ym_opn_sync with the same values once every CPU has
 * reached the time of the access. Without it (NULL) both happen at once. Timers and interrupt checks made from ym_opn_timer are always immediate. */
#ifndef YM_OPN_H
#define YM_OPN_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

#define YM_OPN_CLOCKS_PER_SAMPLE 144

enum { YM_OPN_MODE_WRITE = 0, YM_OPN_CHECK_INTERRUPTS = 1 };
typedef struct ym_opn ym_opn;
typedef struct {
    void *context;
    void (*irq)(void *context, int asserted);                           /* the level of /IRQ, on a change only */
    void (*set_timer)(void *context, unsigned which, int32_t clocks);   /* 0 or 1; negative: stopped. A new value replaces the old one. */
    void (*sync)(void *context, int kind, uint8_t data);                /* may be NULL */
} ym_opn_board;

ym_opn *ym_opn_create(const ym_opn_board *board);                       /* NULL without memory */
void ym_opn_destroy(ym_opn *chip);
void ym_opn_reset(ym_opn *chip);
/* offset: 0 address, 1 data, 2 upper address, 3 upper data; a read gives the status (busy and the timer flags) at offset 0 only, else 0. */
uint8_t ym_opn_read(ym_opn *chip, unsigned offset, uint64_t now);
void ym_opn_write(ym_opn *chip, unsigned offset, uint8_t data, uint64_t now);
void ym_opn_timer(ym_opn *chip, unsigned which, uint64_t now);          /* the timer has elapsed; the chip sets it again when it runs on */
void ym_opn_sync(ym_opn *chip, int kind, uint8_t data);                 /* the put off write or check, now */
void ym_opn_generate(ym_opn *chip, int32_t *left, int32_t *right);      /* one sample, about -32768 to 32767 */
/* The state, the same bytes on every system. ym_opn_state_bytes gives its size, constant; nothing is allocated after the first save. The timers that run are
 * the board's: their remaining time is not in it. Valid between two calls of the board only. */
size_t ym_opn_state_bytes(ym_opn *chip);
void ym_opn_state_get(ym_opn *chip, uint8_t *block);
int ym_opn_state_set(ym_opn *chip, const uint8_t *block, size_t bytes); /* 0: refused, nothing changed */

/* For a board without a scheduler of its own: the two timers counted on the chip's clock. The board passes every set_timer to
 * ym_opn_timers_set (from its callback, at the clock it is at) and calls ym_opn_timers_run with each new clock. A plain structure: save its fields. */
typedef struct { uint64_t due[2]; uint8_t running[2]; } ym_opn_timers;
void ym_opn_timers_set(ym_opn_timers *timers, unsigned which, int32_t clocks, uint64_t now);
/* Fires, in order of time (timer A first at the same clock), the timers due at or before `now`. */
void ym_opn_timers_run(ym_opn_timers *timers, ym_opn *chip, uint64_t now, uint64_t *current);

#ifdef __cplusplus
}
#endif
#endif
